import base64
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors as genai_errors

from app import engine, vision
from app.llm.base import RateLimitExceeded
from app.llm.gemini_client import GeminiClient, validate_gemma_model_id
from app.llm.governor import PACIFIC_TZ, RateGovernor
from app.models import (
    CampaignInput,
    CreativeReading,
    CreativeTextBlock,
    LegibilityIssue,
)


def _dummy_b64() -> str:
    return base64.b64encode(b"fake-jpeg-bytes-123").decode("ascii")


def test_allowlist_enforcement():
    assert validate_gemma_model_id("gemma-4-31b-it", allow_non_gemma=False) == "gemma-4-31b-it"
    assert validate_gemma_model_id("models/gemma-4-26b-a4b-it", allow_non_gemma=False) == "gemma-4-26b-a4b-it"

    with pytest.raises(ValueError, match="Refusing non-allowlisted model"):
        validate_gemma_model_id("gemini-2.5-pro", allow_non_gemma=False)

    assert validate_gemma_model_id("gemini-2.5-pro", allow_non_gemma=True) == "gemini-2.5-pro"


def test_governor_sliding_window_and_pacific_reset(tmp_path):
    now_holder = [datetime(2026, 6, 1, 23, 59, 0, tzinfo=PACIFIC_TZ)]
    clock_holder = [1000.0]

    gov = RateGovernor(
        rpm=2,
        tpm=5000,
        rpd=2,
        max_concurrency=2,
        max_wait_seconds=0.05,
        max_calls_per_run=10,
        db_path=str(tmp_path / "usage.db"),
        clock=lambda: clock_holder[0],
        now_fn=lambda: now_holder[0],
    )

    ts1 = gov.acquire(100)
    gov.release()
    ts2 = gov.acquire(100)
    gov.release()
    assert ts1 <= ts2

    # 3rd call hits daily limit (rpd=2)
    with pytest.raises(RateLimitExceeded) as exc_info:
        gov.acquire(100)
    assert exc_info.value.kind == "daily"

    # Advance past Pacific midnight -> daily counter resets!
    now_holder[0] = now_holder[0] + timedelta(minutes=2)
    clock_holder[0] += 120.0
    ts3 = gov.acquire(100)
    gov.release()
    assert ts3 > ts2

    # Sliding RPM window on a governor with higher RPD: 2 calls in same second -> 3rd hits minute limit
    gov_rpm = RateGovernor(
        rpm=2,
        tpm=5000,
        rpd=10,
        max_concurrency=2,
        max_wait_seconds=0.05,
        db_path=str(tmp_path / "usage_rpm.db"),
        clock=lambda: clock_holder[0],
        now_fn=lambda: now_holder[0],
    )
    gov_rpm.acquire(100)
    gov_rpm.release()
    gov_rpm.acquire(100)
    gov_rpm.release()
    with pytest.raises(RateLimitExceeded) as exc_min:
        gov_rpm.acquire(100)
    assert exc_min.value.kind == "minute"


def test_governor_circuit_breaker_and_preflight(tmp_path):
    now_holder = [datetime(2026, 6, 1, 12, 0, 0, tzinfo=PACIFIC_TZ)]
    gov = RateGovernor(
        rpm=10,
        tpm=10000,
        rpd=15,
        max_calls_per_run=12,
        db_path=str(tmp_path / "usage.db"),
        now_fn=lambda: now_holder[0],
    )

    # Preflight refuses > max_calls_per_run
    with pytest.raises(RateLimitExceeded, match="Light mode"):
        gov.preflight_check(14)

    # Preflight passes <= 12
    gov.preflight_check(12)

    # Trip daily breaker -> preflight and acquire fail fast
    gov.trip_daily_breaker()
    with pytest.raises(RateLimitExceeded) as exc_info:
        gov.preflight_check(1)
    assert exc_info.value.kind == "daily"
    assert gov.health()["breaker_state"] == "open"


def test_creative_reading_decision_rules():
    # Low mean confidence (< 0.7) -> needs_review=True
    low_conf = CreativeReading(
        text_blocks=[
            CreativeTextBlock(text="Save 20%", role="headline", confidence=0.5),
            CreativeTextBlock(text="Shop Now", role="cta", confidence=0.6),
        ],
        full_text="Save 20% | Shop Now",
    )
    ruled = vision.apply_creative_reading_rules(low_conf)
    assert ruled.needs_review is True
    assert any("confidence" in r.lower() for r in ruled.review_reasons)

    # Illegible CTA/price/legal -> needs_review=True even if mean confidence >= 0.7
    illegible_cta = CreativeReading(
        text_blocks=[
            CreativeTextBlock(text="Big Sale", role="headline", confidence=0.95, legibility="clear"),
            CreativeTextBlock(text="[illegible]", role="cta", confidence=0.9, legibility="illegible"),
        ],
        full_text="Big Sale | [illegible]",
        legibility_issues=[LegibilityIssue(id="", element="CTA", issue="Too blurry", severity="high")],
    )
    ruled2 = vision.apply_creative_reading_rules(illegible_cta)
    assert ruled2.needs_review is True
    assert ruled2.legibility_issues[0].id == "leg_1"


def test_image_cache_hit_and_mock_mode_zero_calls(monkeypatch):
    vision.clear_reading_cache()
    mock_client = MagicMock()
    monkeypatch.setattr(vision, "get_llm_client", lambda: mock_client)
    monkeypatch.setattr(vision, "MOCK_MODE", True)
    monkeypatch.setattr(engine, "MOCK_MODE", True)

    campaign = CampaignInput(
        ad_format="single_image",
        platform="instagram_feed",
        advertisement_content={
            "image": _dummy_b64(),
            "image_media_type": "image/jpeg",
        },
        target_audience="Young professionals 25-35",
        campaign_objective="Get app installs",
    )

    reading1 = vision.understand_creative(campaign)
    reading2 = vision.understand_creative(campaign)
    assert reading1 is not None
    assert reading1 == reading2
    mock_client.generate_json.assert_not_called()

    result = engine.run_crash_test(campaign)
    assert result.creative_reading is not None
    assert result.brief is not None
    mock_client.generate_json.assert_not_called()


def test_gemini_client_fallbacks_and_startup_validation(tmp_path):
    fake_models = [
        SimpleNamespace(name="models/gemma-4-31b-it"),
        SimpleNamespace(name="models/gemma-4-26b-a4b-it"),
    ]
    fake_sdk = MagicMock()
    fake_sdk.models.list.return_value = fake_models

    gov = RateGovernor(db_path=str(tmp_path / "g.db"))
    client = GeminiClient(
        api_key="dummy-key",
        model="gemma-4-31b-it",
        governor=gov,
        client=fake_sdk,
    )
    client.validate_startup()

    # Missing model fails startup clearly
    bad_client = GeminiClient(
        api_key="dummy-key",
        model="gemma-3-1b-it",
        governor=gov,
        client=fake_sdk,
    )
    with pytest.raises(RuntimeError, match="not found"):
        bad_client.validate_startup()

    # Simulate system_instruction unsupported on first call, then success with fenced JSON
    err_400 = genai_errors.ClientError(400, {"error": {"message": "system_instruction is not supported"}})
    ok_resp = SimpleNamespace(
        parsed=None,
        text='```json\n{"text_blocks": [], "full_text": "Hello"}\n```',
        usage_metadata=SimpleNamespace(prompt_token_count=42, candidates_token_count=12, total_token_count=54),
    )
    fake_sdk.models.generate_content.side_effect = [err_400, ok_resp]

    resp = client.generate_json(
        system="Be neutral",
        user="Read image",
        schema_model=CreativeReading,
        stage="understand_creative",
    )
    assert client._system_instruction_unsupported is True
    assert resp.data["full_text"] == "Hello"
    assert resp.usage.prompt_tokens == 42
