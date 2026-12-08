from __future__ import annotations

import logging
import threading
from typing import Any

from pydantic import BaseModel

from app.config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    LLM_FALLBACK,
    LLM_PROVIDER,
    MOCK_MODE,
)
from app.llm.base import LLMClient, LLMImage, LLMResponse, RateLimitExceeded
from app.llm.gemini_client import GeminiClient
from app.llm.governor import IPRateLimiter, RateGovernor
from app.llm.groq_client import GroqClient

logger = logging.getLogger(__name__)


class FallbackLLMClient(LLMClient):
    """Wraps primary LLMClient and optionally routes to fallback on daily quota exhaustion."""

    def __init__(self, primary: LLMClient, fallback: LLMClient | None = None) -> None:
        self.primary = primary
        self.fallback = fallback
        self.provider_name = primary.provider_name
        self.model_name = primary.model_name

    def generate_json(
        self,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        images: list[LLMImage] | None = None,
        stage: str = "other",
        max_output_tokens: int = 1024,
        temperature: float | None = 0.2,
    ) -> LLMResponse:
        try:
            return self.primary.generate_json(
                system=system,
                user=user,
                schema_model=schema_model,
                images=images,
                stage=stage,
                max_output_tokens=max_output_tokens,
                temperature=temperature,
            )
        except RateLimitExceeded as exc:
            if exc.kind == "daily" and self.fallback is not None:
                logger.warning(
                    "Primary provider (%s) daily quota exhausted; routing stage '%s' to fallback (%s).",
                    self.primary.provider_name,
                    stage,
                    self.fallback.provider_name,
                )
                return self.fallback.generate_json(
                    system=system,
                    user=user,
                    schema_model=schema_model,
                    images=images,
                    stage=stage,
                    max_output_tokens=max_output_tokens,
                    temperature=temperature,
                )
            raise

    def validate_startup(self) -> None:
        self.primary.validate_startup()

    def health_info(self) -> dict[str, Any]:
        return self.primary.health_info()


_CLIENT_LOCK = threading.Lock()
_CACHED_CLIENT: LLMClient | None = None
_GOVERNOR_INSTANCE: RateGovernor | None = None
_IP_LIMITER_INSTANCE: IPRateLimiter | None = None


def get_governor() -> RateGovernor:
    global _GOVERNOR_INSTANCE
    with _CLIENT_LOCK:
        if _GOVERNOR_INSTANCE is None:
            _GOVERNOR_INSTANCE = RateGovernor()
        return _GOVERNOR_INSTANCE


def get_ip_limiter() -> IPRateLimiter:
    global _IP_LIMITER_INSTANCE
    with _CLIENT_LOCK:
        if _IP_LIMITER_INSTANCE is None:
            _IP_LIMITER_INSTANCE = IPRateLimiter()
        return _IP_LIMITER_INSTANCE


def get_llm_client() -> LLMClient | None:
    """Return the configured LLM client, or None in MOCK_MODE."""
    if MOCK_MODE:
        return None
    global _CACHED_CLIENT
    with _CLIENT_LOCK:
        if _CACHED_CLIENT is not None:
            return _CACHED_CLIENT

        governor = get_governor()
        if LLM_PROVIDER == "gemini":
            primary: LLMClient = GeminiClient(api_key=GEMINI_API_KEY, governor=governor)
            fallback: LLMClient | None = None
            if LLM_FALLBACK == "groq" and GROQ_API_KEY:
                fallback = GroqClient(api_key=GROQ_API_KEY)
            _CACHED_CLIENT = FallbackLLMClient(primary=primary, fallback=fallback) if fallback else primary
        elif LLM_PROVIDER == "groq":
            _CACHED_CLIENT = GroqClient(api_key=GROQ_API_KEY)
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER: '{LLM_PROVIDER}'. Expected 'gemini' or 'groq'.")
        return _CACHED_CLIENT
