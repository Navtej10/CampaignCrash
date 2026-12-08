from __future__ import annotations

import json
import math
import re
import time
from typing import Any

from pydantic import BaseModel

from app.config import CAMPAIGNCRASH_MODEL, GROQ_API_KEY
from app.llm.base import LLMClient, LLMImage, LLMResponse, LLMUsage, RateLimitExceeded

_TRY_AGAIN_RE = re.compile(
    r"try again in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s|(\d+)ms)?",
    re.IGNORECASE,
)


def parse_groq_retry_after(exc: Exception) -> int | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers:
        raw_header = headers.get("retry-after")
        if raw_header is not None:
            try:
                return max(1, int(math.ceil(float(raw_header))))
            except (TypeError, ValueError):
                pass

    match = _TRY_AGAIN_RE.search(str(exc))
    if not match:
        return None
    hours, minutes, seconds, millis = match.groups()
    if not any((hours, minutes, seconds, millis)):
        return None
    total = 0.0
    if hours:
        total += int(hours) * 3600
    if minutes:
        total += int(minutes) * 60
    if seconds:
        total += float(seconds)
    if millis:
        total += int(millis) / 1000.0
    return max(1, int(math.ceil(total)))


class GroqClient(LLMClient):
    provider_name = "groq"

    def __init__(
        self,
        api_key: str = GROQ_API_KEY,
        model: str = CAMPAIGNCRASH_MODEL,
        client: Any = None,
    ) -> None:
        self.model_name = model
        if client is not None:
            self._client = client
        else:
            if not api_key:
                raise ValueError("GROQ_API_KEY is not configured.")
            import groq
            self._client = groq.Groq(api_key=api_key)

    def _to_groq_user_content(self, user: str, images: list[LLMImage] | None) -> Any:
        if not images:
            return user
        content: list[dict[str, Any]] = []
        for idx, img in enumerate(images):
            if img.label:
                content.append({"type": "text", "text": img.label})
            else:
                content.append({"type": "text", "text": f"Image {idx + 1}:"})
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.media_type};base64,{img.data_base64}"},
                }
            )
        content.append({"type": "text", "text": user})
        return content

    def _create_with_retry(self, kwargs: dict[str, Any], max_attempts: int = 4) -> Any:
        import groq
        for attempt in range(max_attempts):
            try:
                return self._client.chat.completions.create(**kwargs)
            except groq.RateLimitError as exc:
                msg = str(exc)
                retry_after = parse_groq_retry_after(exc)
                is_daily = "tokens per day" in msg.lower() or (
                    retry_after is not None and retry_after > 60
                )
                if is_daily:
                    raise RateLimitExceeded(
                        kind="daily",
                        retry_after_seconds=retry_after,
                        message=msg,
                    ) from exc
                if attempt == max_attempts - 1:
                    raise RateLimitExceeded(
                        kind="minute",
                        retry_after_seconds=retry_after,
                        message=msg,
                    ) from exc
                time.sleep(float(retry_after) if retry_after else 5 * 2**attempt)
            except groq.BadRequestError as exc:
                if "tool_use_failed" not in str(exc) or attempt == max_attempts - 1:
                    raise
                time.sleep(1.0)
        raise RuntimeError("Groq request failed after retries.")

    def _extract_usage_and_headers(self, resp: Any) -> tuple[LLMUsage, int | None]:
        rem_tokens: int | None = None
        raw_resp = getattr(resp, "_response", None)
        headers = getattr(resp, "headers", None) or (getattr(raw_resp, "headers", None) if raw_resp else None)
        if headers:
            rem = headers.get("x-ratelimit-remaining-tokens")
            if rem is not None:
                try:
                    rem_tokens = int(rem)
                except (TypeError, ValueError):
                    pass

        usage_obj = getattr(resp, "usage", None)
        if usage_obj is None:
            return LLMUsage(), rem_tokens
        prompt = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
        completion = int(getattr(usage_obj, "completion_tokens", 0) or 0)
        total = int(getattr(usage_obj, "total_tokens", 0) or (prompt + completion))
        return LLMUsage(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total), rem_tokens

    def _call_json_fallback(
        self,
        sys_prompt: str,
        user_content: Any,
        schema: dict[str, Any],
        max_tokens: int,
        temperature: float | None,
    ) -> LLMResponse:
        system = (
            sys_prompt
            + "\n\nReturn ONLY one JSON object matching this schema. No prose, no markdown fences:\n"
            + json.dumps(schema)
        )
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": min(max_tokens, 700),
            "temperature": temperature if temperature is not None else 0.2,
        }
        if "qwen3" in self.model_name.lower():
            kwargs["reasoning_effort"] = "none"

        resp = self._create_with_retry(kwargs)
        choice = resp.choices[0]
        if choice.finish_reason == "length":
            raise RuntimeError("Model output was cut off. Reduce output size or raise max_tokens.")
        usage, rem = self._extract_usage_and_headers(resp)
        return LLMResponse(
            data=json.loads(choice.message.content),
            usage=usage,
            provider=self.provider_name,
            model=self.model_name,
            remaining_daily_tokens=rem,
        )

    def generate_json(
        self,
        system: str,
        user: str,
        schema_model: type[BaseModel],
        images: list[LLMImage] | None = None,
        stage: str = "other",
        max_output_tokens: int = 700,
        temperature: float | None = 0.2,
    ) -> LLMResponse:
        schema = schema_model.model_json_schema()
        user_content = self._to_groq_user_content(user, images)
        tool_name = f"{stage}_result"
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "max_tokens": min(max_output_tokens, 700),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool_name,
                        "description": f"Output for {tool_name}",
                        "parameters": schema,
                    },
                }
            ],
            "tool_choice": {"type": "function", "function": {"name": tool_name}},
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if "qwen3" in self.model_name.lower():
            kwargs["reasoning_effort"] = "none"

        try:
            response = self._create_with_retry(kwargs)
        except Exception as exc:
            if type(exc).__name__ == "BadRequestError" and "tool_use_failed" in str(exc):
                return self._call_json_fallback(system, user_content, schema, max_output_tokens, temperature)
            raise

        usage, rem = self._extract_usage_and_headers(response)
        tool_calls = response.choices[0].message.tool_calls
        if tool_calls:
            for tc in tool_calls:
                if tc.function.name == tool_name:
                    return LLMResponse(
                        data=json.loads(tc.function.arguments),
                        usage=usage,
                        provider=self.provider_name,
                        model=self.model_name,
                        remaining_daily_tokens=rem,
                    )
        raise RuntimeError(f"Model failed to return tool use for {tool_name}")
