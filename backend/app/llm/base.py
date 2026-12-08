from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel


class RateLimitExceeded(Exception):
    def __init__(
        self,
        kind: Literal["daily", "minute"],
        retry_after_seconds: int | None = None,
        message: str = "AI usage limit reached.",
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.retry_after_seconds = retry_after_seconds
        self.message = message


@dataclass
class LLMImage:
    data_base64: str
    media_type: str
    label: str | None = None


@dataclass
class LLMUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class LLMResponse:
    data: dict[str, Any]
    usage: LLMUsage = field(default_factory=LLMUsage)
    provider: str = ""
    model: str = ""
    remaining_daily_tokens: int | None = None


class LLMClient(ABC):
    provider_name: str = "base"
    model_name: str = ""

    @abstractmethod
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
        """Generate structured JSON matching schema_model."""

    def validate_startup(self) -> None:
        """Optional startup validation (e.g. model availability check)."""
        return None

    def health_info(self) -> dict[str, Any]:
        """Return non-secret health and quota metadata."""
        return {
            "provider": self.provider_name,
            "model": self.model_name,
        }
