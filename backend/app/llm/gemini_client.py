from __future__ import annotations

import base64
import json
import logging
import math
import random
import re
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.config import (
    ALLOW_NON_GEMMA,
    ALLOWED_GEMMA_MODELS,
    GEMINI_API_KEY,
    GEMINI_TIMEOUT_SECONDS,
    GEMMA_MODEL,
)
from app.llm.base import LLMClient, LLMImage, LLMResponse, LLMUsage, RateLimitExceeded
from app.llm.governor import RateGovernor, seconds_until_pacific_reset

logger = logging.getLogger(__name__)

_RETRY_IN_RE = re.compile(
    r"(?:retry(?:\s+after|\s+in)?\s*:?\s*)(\d+(?:\.\d+)?)\s*(s|sec|seconds|m|min|minutes|ms)?",
    re.IGNORECASE,
)


def validate_gemma_model_id(model: str, allow_non_gemma: bool = ALLOW_NON_GEMMA) -> str:
    normalized = (model or "").strip()
    if normalized.startswith("models/"):
        normalized = normalized[len("models/") :]
    if not normalized:
        raise ValueError("GEMMA_MODEL must not be empty.")
    if not allow_non_gemma and normalized not in ALLOWED_GEMMA_MODELS:
        raise ValueError(
            f"Refusing non-allowlisted model '{model}'. Allowed Gemma models: {sorted(ALLOWED_GEMMA_MODELS)}. "
            "Set ALLOW_NON_GEMMA=1 only if you explicitly intend to use another model."
        )
    return normalized


def strip_code_fences(text: str) -> str:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    return cleaned.strip()


def _parse_and_validate(raw_text: str, schema_model: type[BaseModel]) -> dict[str, Any]:
    cleaned = strip_code_fences(raw_text)
    if not cleaned:
        raise ValueError("Empty response from model; expected JSON.")
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Attempt to extract outermost JSON object if surrounded by stray text
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            parsed = json.loads(cleaned[start : end + 1])
        else:
            raise
    validated = schema_model.model_validate(parsed)
    return validated.model_dump()


def _parse_gemini_retry_after(exc: Exception) -> int | None:
    match = _RETRY_IN_RE.search(str(exc))
    if not match:
        return None
    val = float(match.group(1))
    unit = (match.group(2) or "s").lower()
    if unit.startswith("m") and unit != "ms":
        val *= 60.0
    elif unit == "ms":
        val /= 1000.0
    return max(1, int(math.ceil(val)))


def _is_daily_quota_error(exc: Exception, retry_after: int | None) -> bool:
    msg = str(exc).lower()
    if "perday" in msg or "per_day" in msg or "requests_per_day" in msg or "daily" in msg:
        return True
    if "quota" in msg and ("exhausted" in msg or "exceeded" in msg) and "minute" not in msg:
        if retry_after is None or retry_after > 120:
            return True
    return retry_after is not None and retry_after > 120


class GeminiClient(LLMClient):
    provider_name = "gemini"

    def __init__(
        self,
        api_key: str = GEMINI_API_KEY,
        model: str = GEMMA_MODEL,
        allow_non_gemma: bool = ALLOW_NON_GEMMA,
        timeout_seconds: float = GEMINI_TIMEOUT_SECONDS,
        governor: RateGovernor | None = None,
        client: Any = None,
    ) -> None:
        self.model_name = validate_gemma_model_id(model, allow_non_gemma=allow_non_gemma)
        self.allow_non_gemma = allow_non_gemma
        self.governor = governor or RateGovernor()
        self._schema_mode_unsupported = False
        self._system_instruction_unsupported = False
        self._thinking_config_unsupported = False

        if client is not None:
            self._client = client
        else:
            if not api_key:
                raise ValueError("GEMINI_API_KEY is not configured.")
            self._client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=max(1000, int(timeout_seconds * 1000))),
            )

    def validate_startup(self) -> None:
        available: list[str] = []
        for m in self._client.models.list():
            name = getattr(m, "name", "") or ""
            short = name[len("models/") :] if name.startswith("models/") else name
            if short:
                available.append(short)

        gemma_ids = sorted(m for m in available if "gemma" in m.lower())
        logger.info("Gemini API available Gemma models: %s", gemma_ids)
        if self.model_name not in available:
            raise RuntimeError(
                f"Configured GEMMA_MODEL '{self.model_name}' was not found via Gemini models.list(). "
                f"Available Gemma models: {gemma_ids}"
            )

    def _build_contents(
        self,
        user_text: str,
        images: list[LLMImage] | None,
    ) -> list[Any] | str:
        if not images:
            return user_text
        parts: list[Any] = []
        for idx, img in enumerate(images):
            if img.label:
                parts.append(img.label)
            else:
                parts.append(f"Image {idx + 1}:")
            parts.append(
                types.Part.from_bytes(
                    data=base64.b64decode(img.data_base64),
                    mime_type=img.media_type,
                )
            )
        parts.append(user_text)
        return parts

    def _build_config(
        self,
        system: str,
        schema_model: type[BaseModel],
        max_output_tokens: int,
        temperature: float | None,
    ) -> tuple[types.GenerateContentConfig, str | None]:
        prepended_system: str | None = None
        cfg_kwargs: dict[str, Any] = {
            "max_output_tokens": max_output_tokens,
        }
        if temperature is not None:
            cfg_kwargs["temperature"] = temperature

        if not self._system_instruction_unsupported and system:
            cfg_kwargs["system_instruction"] = system
        elif system:
            prepended_system = system

        if not self._schema_mode_unsupported:
            cfg_kwargs["response_mime_type"] = "application/json"
            cfg_kwargs["response_schema"] = schema_model

        if not self._thinking_config_unsupported:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)

        return types.GenerateContentConfig(**cfg_kwargs), prepended_system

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
        # Re-verify allowlist before every call
        validate_gemma_model_id(self.model_name, allow_non_gemma=self.allow_non_gemma)

        max_attempts = 3
        last_exc: Exception | None = None

        for attempt in range(max_attempts):
            effective_user = user
            if self._schema_mode_unsupported:
                schema_hint = (
                    "\n\nReturn ONLY one valid JSON object matching this schema. "
                    "No prose, no markdown code fences:\n"
                    + json.dumps(schema_model.model_json_schema())
                )
                effective_user = f"{effective_user}{schema_hint}"

            config, prepended_system = self._build_config(
                system=system,
                schema_model=schema_model,
                max_output_tokens=max_output_tokens,
                temperature=temperature,
            )
            if prepended_system:
                effective_user = f"{prepended_system}\n\n{effective_user}"

            contents = self._build_contents(effective_user, images)
            estimated_tokens = self.governor.estimate_tokens(system, effective_user, images)

            token_ts = self.governor.acquire(estimated_tokens)
            try:
                resp = self._client.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=config,
                )
                usage_meta = getattr(resp, "usage_metadata", None)
                prompt_toks = int(getattr(usage_meta, "prompt_token_count", 0) or 0) if usage_meta else 0
                comp_toks = int(getattr(usage_meta, "candidates_token_count", 0) or 0) if usage_meta else 0
                total_toks = int(getattr(usage_meta, "total_token_count", 0) or (prompt_toks + comp_toks)) if usage_meta else 0
                if prompt_toks > 0:
                    self.governor.reconcile(token_ts, prompt_toks)

                parsed_obj = getattr(resp, "parsed", None)
                if isinstance(parsed_obj, BaseModel):
                    data = parsed_obj.model_dump()
                elif isinstance(parsed_obj, dict):
                    data = schema_model.model_validate(parsed_obj).model_dump()
                else:
                    raw_text = getattr(resp, "text", "") or ""
                    data = _parse_and_validate(raw_text, schema_model)

                return LLMResponse(
                    data=data,
                    usage=LLMUsage(
                        prompt_tokens=prompt_toks,
                        completion_tokens=comp_toks,
                        total_tokens=total_toks,
                    ),
                    provider=self.provider_name,
                    model=self.model_name,
                )

            except genai_errors.APIError as exc:
                last_exc = exc
                status_code = getattr(exc, "code", None)
                msg = str(exc).lower()

                # Capability fallbacks on 400 INVALID_ARGUMENT
                if status_code == 400:
                    changed = False
                    if not self._thinking_config_unsupported and "thinking" in msg:
                        logger.info("Model %s does not support thinking_config; disabling it.", self.model_name)
                        self._thinking_config_unsupported = True
                        changed = True
                    if not self._system_instruction_unsupported and (
                        "system_instruction" in msg or "developer instruction" in msg or "system instruction" in msg
                    ):
                        logger.info("Model %s does not support system_instruction; prepending to user.", self.model_name)
                        self._system_instruction_unsupported = True
                        changed = True
                    if not self._schema_mode_unsupported and (
                        "response_schema" in msg or "response_mime_type" in msg or "json mode" in msg or "schema" in msg
                    ):
                        logger.info("Model %s rejected schema mode; falling back to prompt JSON.", self.model_name)
                        self._schema_mode_unsupported = True
                        changed = True
                    if changed and attempt < max_attempts - 1:
                        continue
                    raise

                # 429 / RESOURCE_EXHAUSTED
                if status_code == 429 or "resource_exhausted" in msg or "429" in msg:
                    retry_after = _parse_gemini_retry_after(exc)
                    if _is_daily_quota_error(exc, retry_after):
                        self.governor.trip_daily_breaker()
                        raise RateLimitExceeded(
                            kind="daily",
                            retry_after_seconds=retry_after or seconds_until_pacific_reset(),
                            message="Daily Gemini/Gemma quota exhausted. Try again after Pacific midnight reset.",
                        ) from exc
                    if attempt == max_attempts - 1:
                        raise RateLimitExceeded(
                            kind="minute",
                            retry_after_seconds=retry_after or 60,
                            message="Gemini/Gemma per-minute rate limit reached. Please wait and retry.",
                        ) from exc
                    backoff = (float(retry_after) if retry_after else (2.0 * (2**attempt))) + random.uniform(0.1, 1.0)
                    time.sleep(min(backoff, 30.0))
                    continue

                raise
            finally:
                self.governor.release()

        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"GeminiClient failed to generate JSON for stage '{stage}'.")

    def health_info(self) -> dict[str, Any]:
        info = super().health_info()
        info.update(self.governor.health())
        return info
