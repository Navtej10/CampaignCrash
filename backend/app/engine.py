import asyncio
import contextvars
import json
import logging
import re
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal
from pydantic import BaseModel, Field

from app import prompts
from app.config import (
    DEBUG_USAGE,
    DEV_LIGHT_MODE,
    FORMAT_CONSTRAINTS,
    GEMINI_MAX_CONCURRENCY,
    LLM_PROVIDER,
    MOCK_MODE,
)
from app.llm import LLMResponse, RateLimitExceeded, get_governor, get_llm_client
from app.models import (
    AdVsLandingConflict,
    AgeGroupBreakdown,
    BriefClaim,
    BriefCTA,
    BriefVocabulary,
    CampaignBrief,
    CampaignInput,
    ChangelogEntry,
    ClaimsDiff,
    ClusterChange,
    ConfusionCluster,
    CrashTestResult,
    CreativeReading,
    DiagnosedIssue,
    DimensionScore,
    DisagreementPoint,
    FixSuggestion,
    FormatConstraints,
    HeadlineDelta,
    HeadlineMetrics,
    Persona,
    PersonaReaction,
    ReactionFlag,
    RetestDelta,
    RetestResult,
    RewriteBudget,
    RewriteResult,
    ScoreDelta,
    StrengthPoint,
)
from app.personas import (
    FIXED_CONTRAST_PERSONAS,
    PLATFORM_CONTEXT,
    age_band_midpoint,
    build_language_lens_persona,
    derive_age_bands,
    ensure_unique_persona_identities,
    infer_primary_region,
)
from app.vision import (
    collect_campaign_images,
    derive_brief_signals_from_reading,
    effective_reading_full_text,
    format_visual_notes,
    understand_creative,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# In-memory run store with TTL for apples-to-apples re-testing
# ---------------------------------------------------------------------------

RUN_STORE_TTL_SECONDS = 3600
_RUN_STORE: dict[str, dict[str, Any]] = {}


def _prune_run_store() -> None:
    now = time.time()
    expired = [k for k, v in _RUN_STORE.items() if now - v["created_at"] > RUN_STORE_TTL_SECONDS]
    for k in expired:
        _RUN_STORE.pop(k, None)


def save_run(
    run_id: str,
    personas: list[Persona],
    campaign: CampaignInput,
    result: CrashTestResult | None = None,
    reactions: list[PersonaReaction] | None = None,
    brief: CampaignBrief | None = None,
    creative_reading: CreativeReading | None = None,
) -> None:
    _prune_run_store()
    _RUN_STORE[run_id] = {
        "personas": personas,
        "campaign": campaign,
        "result": result,
        "reactions": reactions if reactions is not None else (result.reactions if result else []),
        "brief": brief if brief is not None else (result.brief if result else None),
        "creative_reading": creative_reading if creative_reading is not None else (result.creative_reading if result else None),
        "created_at": time.time(),
    }


def get_run(run_id: str) -> dict[str, Any] | None:
    _prune_run_store()
    return _RUN_STORE.get(run_id)


# ---------------------------------------------------------------------------
# Tool schemas for structured LLM outputs
# ---------------------------------------------------------------------------

class BriefLLMResult(BaseModel):
    offer: str
    objective_restated: str
    tone: str
    cta_text: str | None = None
    claims: list[BriefClaim] = Field(default_factory=list)
    present_elements: list[BriefVocabulary] = Field(default_factory=list)
    missing_elements: list[BriefVocabulary] = Field(default_factory=list)
    ad_vs_landing_conflicts: list[AdVsLandingConflict] = Field(default_factory=list)


class GeneratedAudienceBatchResult(BaseModel):
    audience_personas: list[Persona] = Field(..., description="Exactly 2 distinct audience-derived personas")


class GeneratedOffTargetResult(BaseModel):
    off_target_persona: Persona = Field(..., description="Exactly 1 off-target persona")


class ReactionFlagInput(BaseModel):
    issue: str = Field(..., description="Specific issue this persona noticed")
    issue_type: Literal["quoted", "missing_element"] = Field(
        default="quoted", description="quoted | missing_element"
    )
    evidence_type: Literal["text", "visual"] = Field(
        default="text", description="text | visual"
    )
    evidence: str = Field(default="", description="Exact quote (max 15 words) or visual legibility/hierarchy id")


class ReactionResult(BaseModel):
    first_read: str = Field(..., description="What this persona thinks the ad/page is offering, in their own words")
    reaction: str = Field(..., description="In-character reaction, written as a quote")
    flags: list[ReactionFlagInput] = Field(default_factory=list, description="Specific issues with issue_type and evidence")
    would_stop: bool = Field(..., description="Would this stop the scroll / grab attention?")
    would_continue: bool = Field(..., description="Would this persona keep reading / click through?")
    trust_level: str = Field(..., description="low | medium | high")
    stop_likelihood: int = Field(default=5, ge=0, le=10, description="0-10 likelihood to stop scrolling")
    continue_likelihood: int = Field(default=5, ge=0, le=10, description="0-10 likelihood to click/continue")
    trust_score: int = Field(default=5, ge=0, le=10, description="0-10 trust score")
    objective_fit: int = Field(default=5, ge=0, le=10, description="0-10 fit for stated campaign objective")
    clarity_score: int = Field(default=5, ge=0, le=10, description="0-10 message clarity score")
    would_open: bool | None = Field(default=None, description="For emails only: would you open this based on subject/preview?")
    search_competitor_note: str | None = Field(default=None, description="For search ads only: how it compares to competitors")


class ClusteringResult(BaseModel):
    clusters: list[ConfusionCluster]
    disagreements: list[DisagreementPoint]


class StrengthsResult(BaseModel):
    strengths: list[StrengthPoint]


class ScoringResult(BaseModel):
    scores: list[DimensionScore]


class FixesResult(BaseModel):
    fixes: list[FixSuggestion]


class RewriteLLMResult(BaseModel):
    revised_ad_copy: str | None = None
    revised_landing_copy: str | None = None
    changelog: list[ChangelogEntry] = Field(default_factory=list)
    preserved: list[str] = Field(default_factory=list)
    needs_real_data: list[str] = Field(default_factory=list)


class ClusterMatchResult(BaseModel):
    changes: list[ClusterChange]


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


_USAGE_TRACKER: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "usage_tracker", default=None
)
_USAGE_STAGE: contextvars.ContextVar[str] = contextvars.ContextVar("usage_stage", default="other")
_USAGE_LOCK = threading.Lock()
_LAST_REMAINING_DAILY_TOKENS: int | None = None
_RUN_TOKEN_HISTORY: list[int] = []


def _new_usage_tracker() -> dict[str, Any]:
    return {
        "stages": {},
        "calls_by_stage": {},
        "total": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _record_usage_and_headers(resp: LLMResponse) -> None:
    global _LAST_REMAINING_DAILY_TOKENS
    if resp.remaining_daily_tokens is not None:
        _LAST_REMAINING_DAILY_TOKENS = resp.remaining_daily_tokens

    prompt = resp.usage.prompt_tokens
    completion = resp.usage.completion_tokens
    total = resp.usage.total_tokens

    tracker = _USAGE_TRACKER.get()
    if tracker is None:
        return
    stage = _USAGE_STAGE.get()
    with _USAGE_LOCK:
        tracker["calls_by_stage"][stage] = tracker["calls_by_stage"].get(stage, 0) + 1
        stage_bucket = tracker["stages"].setdefault(
            stage, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        )
        stage_bucket["prompt_tokens"] += prompt
        stage_bucket["completion_tokens"] += completion
        stage_bucket["total_tokens"] += total
        tracker["total"]["prompt_tokens"] += prompt
        tracker["total"]["completion_tokens"] += completion
        tracker["total"]["total_tokens"] += total


def _finalize_run_usage(run_id: str, tracker: dict[str, Any]) -> dict[str, Any]:
    total_tokens = tracker["total"]["total_tokens"]
    if total_tokens > 0:
        with _USAGE_LOCK:
            _RUN_TOKEN_HISTORY.append(total_tokens)
    remaining_daily: Any = "n/a"
    if LLM_PROVIDER == "gemini" and not MOCK_MODE:
        remaining_daily = get_governor().health().get("remaining_requests_today", "n/a")
    elif _LAST_REMAINING_DAILY_TOKENS is not None:
        remaining_daily = _LAST_REMAINING_DAILY_TOKENS

    logger.info(
        "Run %s summary: calls_by_stage=%s input_tokens=%d output_tokens=%d remaining_daily_budget=%s",
        run_id,
        json.dumps(tracker.get("calls_by_stage", {})),
        tracker["total"]["prompt_tokens"],
        tracker["total"]["completion_tokens"],
        remaining_daily,
    )
    return tracker


def _get_preflight_warning() -> str | None:
    if _LAST_REMAINING_DAILY_TOKENS is None or not _RUN_TOKEN_HISTORY:
        return None
    avg_tokens = sum(_RUN_TOKEN_HISTORY) / len(_RUN_TOKEN_HISTORY)
    if _LAST_REMAINING_DAILY_TOKENS < avg_tokens:
        return (
            f"Low daily token budget ({_LAST_REMAINING_DAILY_TOKENS:,} remaining vs "
            f"~{int(avg_tokens):,} avg per run). This run may hit the daily limit midway."
        )
    return None


def _estimate_run_calls(campaign: CampaignInput) -> int:
    has_images = bool(collect_campaign_images(campaign)) and campaign.creative_reading is None
    vision_calls = 1 if has_images else 0
    brief_calls = 1
    persona_gen_calls = 2 if DEV_LIGHT_MODE else 4
    reaction_calls = len(campaign.persona_ids) if campaign.persona_ids else (4 if DEV_LIGHT_MODE else 10)
    analysis_calls = 4  # clustering, strengths, scoring, fixes
    return vision_calls + brief_calls + persona_gen_calls + reaction_calls + analysis_calls


def _preflight_check(campaign: CampaignInput) -> None:
    if MOCK_MODE or LLM_PROVIDER != "gemini":
        return
    estimated_calls = _estimate_run_calls(campaign)
    get_governor().preflight_check(estimated_calls)


_TOOL_SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "brief_result": BriefLLMResult,
    "generated_audience_batch_result": GeneratedAudienceBatchResult,
    "generated_off_target_result": GeneratedOffTargetResult,
    "reaction_result": ReactionResult,
    "clustering_result": ClusteringResult,
    "strengths_result": StrengthsResult,
    "scoring_result": ScoringResult,
    "rewrite_result": RewriteLLMResult,
    "cluster_match_result": ClusterMatchResult,
}


def _call_tool(
    system: str,
    user: Any,
    schema: dict | type[BaseModel],
    tool_name: str,
    max_tokens: int = 1024,
    temperature: float | None = 0.2,
) -> dict:
    client = get_llm_client()
    if client is None:
        raise RuntimeError("LLM client unavailable in MOCK_MODE.")
    schema_model = schema if (isinstance(schema, type) and issubclass(schema, BaseModel)) else _TOOL_SCHEMA_MODELS.get(tool_name)
    if schema_model is None:
        raise ValueError(f"No Pydantic schema model registered for tool '{tool_name}'.")
    user_text = user if isinstance(user, str) else json.dumps(user)
    stage = _USAGE_STAGE.get()
    resp = client.generate_json(
        system=system,
        user=user_text,
        schema_model=schema_model,
        images=None,
        stage=stage,
        max_output_tokens=max_tokens,
        temperature=temperature,
    )
    _record_usage_and_headers(resp)
    return resp.data


# ---------------------------------------------------------------------------
# Stage 0: Campaign Brief
# ---------------------------------------------------------------------------

_BRIEF_VOCABULARY: tuple[BriefVocabulary, ...] = (
    "price",
    "terms",
    "disclaimer",
    "proof",
    "cta",
    "contact",
    "brand",
    "guarantee",
    "deadline",
)
_BRIEF_VOCAB_SET = set(_BRIEF_VOCABULARY)

_CTA_PHRASE_RE = re.compile(
    r"\b(download now|sign up|get started|learn more|buy now|shop now|try (?:it )?(?:free|now)|"
    r"claim (?:your|now)|book (?:a )?(?:demo|call)|start (?:now|today|free)|subscribe|join now)\b",
    re.IGNORECASE,
)


def _extract_ad_text_only(
    campaign: CampaignInput,
    creative_reading: CreativeReading | None = None,
) -> str:
    reading = creative_reading or campaign.creative_reading
    parts: list[str] = []

    def _collect(val: Any) -> None:
        if isinstance(val, str):
            if val and val != "[ATTACHED_IMAGE]":
                parts.append(val)
        elif isinstance(val, list):
            for item in val:
                _collect(item)
        elif isinstance(val, dict):
            for k, v in val.items():
                if k in ("image", "images", "image_media_type", "image_media_types", "frames", "upload_id"):
                    continue
                _collect(v)

    _collect(campaign.advertisement_content)
    reading_text = effective_reading_full_text(reading)
    if reading_text:
        parts.append(reading_text)
    return " ".join(parts)


def compute_format_constraints(
    campaign: CampaignInput,
    creative_reading: CreativeReading | None = None,
) -> FormatConstraints:
    """Compute word/char counts and look up static format limits."""
    ad_text = _extract_ad_text_only(campaign, creative_reading=creative_reading)
    words = ad_text.split()
    return FormatConstraints(
        format=campaign.ad_format,
        platform=campaign.platform,
        word_count=len(words),
        char_count=len(ad_text),
        limits=dict(FORMAT_CONSTRAINTS.get(campaign.ad_format, {})),
    )


def _detect_cta_in_code(campaign: CampaignInput, ad_text: str) -> tuple[bool, str | None]:
    if campaign.ad_format == "cta_banner":
        btn = str(campaign.advertisement_content.get("button_text", "") or "").strip()
        if btn:
            return True, btn
    match = _CTA_PHRASE_RE.search(ad_text)
    if match:
        return True, match.group(0)
    return False, None


def _has_numbers_or_currency(text: str) -> bool:
    return bool(re.search(r"([$€£₹]|\b(?:USD|EUR|GBP|INR)\b|\d)", text or "", re.IGNORECASE))


def _trim_words(text: str, max_words: int) -> str:
    words = (text or "").strip().split()
    return " ".join(words[:max_words]) if len(words) > max_words else " ".join(words)


def build_brief(
    campaign: CampaignInput,
    creative_reading: CreativeReading | None = None,
) -> CampaignBrief:
    """Stage 0: Extract a structured CampaignBrief before persona generation."""
    reading = creative_reading or campaign.creative_reading
    ad_text = _extract_ad_text_only(campaign, creative_reading=reading)
    full_text = _extract_campaign_text(campaign, creative_reading=reading)
    format_constraints = compute_format_constraints(campaign, creative_reading=reading)
    cta_present_code, cta_text_code = _detect_cta_in_code(campaign, full_text)
    reading_signals = derive_brief_signals_from_reading(reading) if reading else None
    if reading_signals:
        if reading_signals["cta_present"]:
            cta_present_code = True
        if not cta_text_code and reading_signals["cta_text"]:
            cta_text_code = reading_signals["cta_text"]
    has_num_or_curr = _has_numbers_or_currency(full_text)
    implied_region, _ = infer_primary_region(full_text, campaign.target_audience)

    if MOCK_MODE:
        brief = _mock_brief(campaign, format_constraints, cta_present_code, cta_text_code, implied_region)
        if reading_signals:
            present_set = list(brief.present_elements)
            for el in reading_signals["present_elements"]:
                if el not in present_set:
                    present_set.append(el)
            missing_set = [el for el in brief.missing_elements if el not in present_set]
            for buried_el in reading_signals["buried_elements"]:
                if buried_el not in missing_set:
                    missing_set.append(buried_el)
            brief = brief.model_copy(update={"present_elements": present_set, "missing_elements": missing_set})
        return brief

    lp_text = (campaign.landing_page or "").strip()
    lp_section = f"--- LANDING PAGE ---\n{lp_text}" if lp_text else "(No landing page text)"
    user = prompts.BRIEF_USER_TEMPLATE.format(
        ad_format=campaign.ad_format,
        platform=campaign.platform,
        campaign_objective=campaign.campaign_objective,
        target_audience=campaign.target_audience or "General audience",
        cta_detected=cta_present_code,
        has_numbers_or_currency=has_num_or_curr,
        advertisement=_format_ad_content_for_prompt(campaign, creative_reading=reading),
        landing_page_section=lp_section,
    )
    data = _call_tool(
        prompts.BRIEF_SYSTEM,
        user,
        BriefLLMResult,
        "brief_result",
        max_tokens=1024,
        temperature=0.1,
    )

    campaign_norm = _normalize_ws(full_text)
    ad_norm = _normalize_ws(ad_text)
    lp_norm = _normalize_ws(lp_text)

    verified_claims: list[BriefClaim] = []
    for raw_c in (data.get("claims") or [])[:8]:
        c_text = _trim_words(str(raw_c.get("text", "")), 15)
        if not c_text:
            continue
        if campaign_norm and _normalize_ws(c_text) not in campaign_norm:
            continue
        c_type = raw_c.get("type", "factual")
        if c_type not in ("factual", "superlative", "social_proof", "price", "guarantee", "urgency", "feature"):
            c_type = "factual"
        verified_claims.append(
            BriefClaim(
                id=f"c{len(verified_claims) + 1}",
                text=c_text,
                type=c_type,
                verifiable_in_text=bool(raw_c.get("verifiable_in_text", False)),
            )
        )

    verified_conflicts: list[AdVsLandingConflict] = []
    if lp_norm:
        for raw_conf in (data.get("ad_vs_landing_conflicts") or [])[:4]:
            ad_q = str(raw_conf.get("ad_quote", "")).strip()
            lp_q = str(raw_conf.get("landing_quote", "")).strip()
            issue = _trim_words(str(raw_conf.get("issue", "")), 15)
            if not (ad_q and lp_q and issue):
                continue
            if _normalize_ws(ad_q) in ad_norm and _normalize_ws(lp_q) in lp_norm:
                verified_conflicts.append(
                    AdVsLandingConflict(ad_quote=ad_q, landing_quote=lp_q, issue=issue)
                )

    raw_cta_text = data.get("cta_text")
    cta_text = str(raw_cta_text).strip() if raw_cta_text else cta_text_code
    cta_present = bool(cta_text) or cta_present_code

    present_set: list[BriefVocabulary] = []
    for el in data.get("present_elements") or []:
        if el in _BRIEF_VOCAB_SET and el not in present_set:
            present_set.append(el)
    if reading_signals:
        for el in reading_signals["present_elements"]:
            if el not in present_set:
                present_set.append(el)
    if cta_present and "cta" not in present_set:
        present_set.append("cta")

    missing_set: list[BriefVocabulary] = []
    for el in data.get("missing_elements") or []:
        if el in _BRIEF_VOCAB_SET and el not in present_set and el not in missing_set:
            missing_set.append(el)
    if reading_signals:
        for buried_el in reading_signals["buried_elements"]:
            if buried_el in present_set:
                present_set.remove(buried_el)
            if buried_el not in missing_set:
                missing_set.append(buried_el)

    return CampaignBrief(
        offer=_trim_words(str(data.get("offer", "")), 25),
        objective_restated=str(data.get("objective_restated", campaign.campaign_objective)).strip(),
        tone=_trim_words(str(data.get("tone", "")), 6),
        cta=BriefCTA(text=cta_text, present=cta_present),
        claims=verified_claims,
        present_elements=present_set,
        missing_elements=missing_set,
        ad_vs_landing_conflicts=verified_conflicts,
        format_constraints=format_constraints,
        implied_region=implied_region,
    )


# ---------------------------------------------------------------------------
# Stage 1: Persona generation
# ---------------------------------------------------------------------------

def _extract_campaign_text(
    campaign: CampaignInput,
    creative_reading: CreativeReading | None = None,
) -> str:
    """Collect all human-readable text from advertisement_content, landing_page, and creative_reading."""
    reading = creative_reading or campaign.creative_reading
    parts: list[str] = []

    def _collect(val: Any) -> None:
        if isinstance(val, str):
            if val and val != "[ATTACHED_IMAGE]":
                parts.append(val)
        elif isinstance(val, list):
            for item in val:
                _collect(item)
        elif isinstance(val, dict):
            for k, v in val.items():
                if k in ("image", "images", "image_media_type", "image_media_types", "frames", "upload_id"):
                    continue
                _collect(v)

    _collect(campaign.advertisement_content)
    reading_text = effective_reading_full_text(reading)
    if reading_text:
        parts.append(reading_text)
    if campaign.landing_page:
        parts.append(campaign.landing_page)
    return " ".join(parts)


def _persona_matches_region(language_region: str | None, primary_region: str) -> bool:
    if not language_region:
        return True
    lr = language_region.lower()
    region_keywords: dict[str, tuple[str, ...]] = {
        "US": ("us", "u.s.", "united states", "american", "general", "english"),
        "India": ("india", "indian", "hindi", "bengali", "tamil", "mumbai", "bangalore"),
        "UK": ("uk", "u.k.", "british", "england", "london"),
        "Europe": ("eu", "europe", "german", "french", "spanish", "dutch", "italian"),
        "Canada": ("canada", "canadian", "toronto", "vancouver"),
    }
    kws = region_keywords.get(primary_region, (primary_region.lower(),))
    return any(k in lr for k in kws)


def _enforce_region_policy(
    audience_personas: list[Persona],
    primary_region: str,
) -> list[Persona]:
    """Allow at most 1 audience persona from a different region, tagged with region_note."""
    out: list[Persona] = []
    foreign_used = False
    for p in audience_personas:
        if _persona_matches_region(p.language_region, primary_region):
            out.append(p)
        elif not foreign_used:
            foreign_used = True
            note = p.region_note or f"Different region ({p.language_region}) vs primary {primary_region}"
            out.append(p.model_copy(update={"region_note": note}))
        else:
            out.append(p.model_copy(update={"language_region": f"English ({primary_region})", "region_note": None}))
    return out


def generate_personas_with_meta(
    campaign: CampaignInput,
    brief: CampaignBrief | None = None,
) -> tuple[list[Persona], str | None, list[str]]:
    """Generate 6 audience-derived personas + 1 off_target + 3 contrast personas, plus assumptions."""
    audience_text = (campaign.target_audience or "").strip()
    ad_text = _extract_campaign_text(campaign)
    age_bands, audience_assumption = derive_age_bands(
        audience_text, ad_text=ad_text, objective=campaign.campaign_objective
    )
    primary_region, region_assumption = infer_primary_region(ad_text, audience_text)
    if brief and brief.implied_region:
        primary_region = brief.implied_region
    assumptions: list[str] = [region_assumption]
    if audience_assumption:
        assumptions.append(audience_assumption)

    if not audience_text:
        audience_text = "General digital consumers evaluating an online product or service"

    if len(age_bands) == 3:
        assigned_bands = [age_bands[i // 2] for i in range(6)]
    else:
        assigned_bands = [age_bands[i % len(age_bands)] for i in range(6)]

    if MOCK_MODE:
        roster = _mock_generate_personas(
            audience_text, campaign, assigned_bands, primary_region, light_mode=DEV_LIGHT_MODE
        )
    else:
        audience_personas: list[Persona] = []
        if DEV_LIGHT_MODE:
            light_bands = [age_bands[0], age_bands[-1]] if len(age_bands) >= 2 else [age_bands[0], age_bands[0]]
            user = prompts.PERSONA_GEN_AUDIENCE_BATCH_TEMPLATE.format(
                target_audience=audience_text,
                campaign_objective=campaign.campaign_objective,
                platform=campaign.platform,
                ad_format=campaign.ad_format,
                primary_region=primary_region,
                age_bands=", ".join(light_bands),
                existing_names="none yet",
            )
            data = _call_tool(
                prompts.PERSONA_GEN_SYSTEM,
                user,
                GeneratedAudienceBatchResult.model_json_schema(),
                "generated_audience_batch_result",
                max_tokens=700,
            )
            for idx, p in enumerate(data.get("audience_personas", [])[:2]):
                p_copy = dict(p)
                p_copy["kind"] = "audience"
                p_copy.setdefault("id", f"audience_{idx + 1}")
                target_band = light_bands[idx % len(light_bands)]
                if not p_copy.get("age_band"):
                    p_copy["age_band"] = target_band
                if not p_copy.get("age"):
                    p_copy["age"] = age_band_midpoint(p_copy["age_band"])
                audience_personas.append(Persona(**p_copy))
        else:
            for batch_idx in range(3):
                existing_names = ", ".join(p.name for p in audience_personas) or "none yet"
                batch_bands = assigned_bands[batch_idx * 2 : batch_idx * 2 + 2]
                user = prompts.PERSONA_GEN_AUDIENCE_BATCH_TEMPLATE.format(
                    target_audience=audience_text,
                    campaign_objective=campaign.campaign_objective,
                    platform=campaign.platform,
                    ad_format=campaign.ad_format,
                    primary_region=primary_region,
                    age_bands=", ".join(batch_bands),
                    existing_names=existing_names,
                )
                data = _call_tool(
                    prompts.PERSONA_GEN_SYSTEM,
                    user,
                    GeneratedAudienceBatchResult.model_json_schema(),
                    "generated_audience_batch_result",
                    max_tokens=700,
                )
                for idx, p in enumerate(data.get("audience_personas", [])[:2]):
                    p_copy = dict(p)
                    p_copy["kind"] = "audience"
                    p_copy.setdefault("id", f"audience_{batch_idx * 2 + idx + 1}")
                    target_band = batch_bands[idx % len(batch_bands)]
                    if not p_copy.get("age_band"):
                        p_copy["age_band"] = target_band
                    if not p_copy.get("age"):
                        p_copy["age"] = age_band_midpoint(p_copy["age_band"])
                    audience_personas.append(Persona(**p_copy))

        audience_personas = _enforce_region_policy(audience_personas, primary_region)

        off_target_user = prompts.PERSONA_GEN_OFF_TARGET_TEMPLATE.format(
            target_audience=audience_text,
            campaign_objective=campaign.campaign_objective,
            platform=campaign.platform,
            ad_format=campaign.ad_format,
        )
        off_target_data = _call_tool(
            prompts.PERSONA_GEN_SYSTEM,
            off_target_user,
            GeneratedOffTargetResult.model_json_schema(),
            "generated_off_target_result",
            max_tokens=700,
        )
        off_target_raw = dict(off_target_data.get("off_target_persona", {}))
        off_target_raw["kind"] = "off_target"
        off_target_raw.setdefault("id", "off_target")
        off_target_persona = Persona(**off_target_raw)

        if DEV_LIGHT_MODE:
            contrast = [FIXED_CONTRAST_PERSONAS[0]]
        else:
            contrast = list(FIXED_CONTRAST_PERSONAS) + [build_language_lens_persona(audience_text)]
        roster = audience_personas + contrast + [off_target_persona]

    roster = ensure_unique_persona_identities(roster)

    if campaign.persona_ids:
        wanted = set(campaign.persona_ids)
        filtered = [p for p in roster if p.id in wanted]
        if filtered:
            return filtered, audience_assumption, assumptions
    return roster, audience_assumption, assumptions


def generate_personas(campaign: CampaignInput) -> list[Persona]:
    """Generate 6 audience-derived personas + 1 off_target + 3 contrast personas."""
    roster, _, _ = generate_personas_with_meta(campaign)
    return roster


# ---------------------------------------------------------------------------
# Stage 2: Persona reactions
# ---------------------------------------------------------------------------

def _build_user_message(
    campaign: CampaignInput,
    text_prompt: str,
    creative_reading: CreativeReading | None = None,
) -> str:
    """Personas react to canonical campaign text + visual notes, NOT raw images."""
    return text_prompt


def _get_sys_prompt(ad_format: str) -> str:
    format_prompts = {
        "text_copy": prompts.PERSONA_REACTION_SYSTEM,
        "cta_banner": prompts.PERSONA_REACTION_CTA_SYSTEM,
        "single_image": prompts.PERSONA_REACTION_SINGLE_IMAGE_SYSTEM,
        "carousel": prompts.PERSONA_REACTION_CAROUSEL_SYSTEM,
        "video": prompts.PERSONA_REACTION_VIDEO_SYSTEM,
        "search_ad": prompts.PERSONA_REACTION_SEARCH_SYSTEM,
        "email": prompts.PERSONA_REACTION_EMAIL_SYSTEM,
        "audio": prompts.PERSONA_REACTION_AUDIO_SYSTEM,
    }
    return format_prompts.get(ad_format, prompts.PERSONA_REACTION_SYSTEM)


def _format_ad_content_for_prompt(
    campaign: CampaignInput,
    creative_reading: CreativeReading | None = None,
) -> str:
    reading = creative_reading or campaign.creative_reading
    if reading is not None:
        full_text = effective_reading_full_text(reading)
        visual_notes = format_visual_notes(reading)
        return f"Canonical creative text:\n{full_text or '[No readable text]'}\n\n{visual_notes}"

    content_copy = campaign.advertisement_content.copy()
    if "image" in content_copy:
        content_copy["image"] = "[ATTACHED_IMAGE]"
    if "images" in content_copy:
        content_copy["images"] = ["[ATTACHED_IMAGE]"] * len(content_copy["images"])
    if "frames" in content_copy:
        content_copy["frames"] = [
            {"time_seconds": f.get("time_seconds", 0.0), "image": "[VIDEO_FRAME]"}
            for f in (content_copy.get("frames") or [])
            if isinstance(f, dict)
        ]
    return json.dumps(content_copy, indent=2)


def _build_reaction_prompt(
    campaign: CampaignInput,
    persona: Persona,
    ad_text: str,
    creative_reading: CreativeReading | None = None,
) -> str:
    reading = creative_reading or campaign.creative_reading
    has_lp_img = bool(campaign.landing_page_image or campaign.landing_page_images)
    has_lp = bool((campaign.landing_page and campaign.landing_page.strip()) or has_lp_img)
    if has_lp:
        if campaign.landing_page and campaign.landing_page.strip():
            lp_section = "--- LANDING PAGE ---\n" + campaign.landing_page
        else:
            lp_section = "--- LANDING PAGE ---\n(Landing page screenshot text & visual notes are included in the creative reading above.)"
        flags_inst = "a short list of specific things that confused you, felt hidden, or didn't match between the ad and the landing page"
    else:
        lp_section = "No landing page was provided — react to the ad on its own; don't assume or invent what happens after a click."
        flags_inst = "a short list of specific things that confused you, felt hidden, or didn't make sense in the ad"

    platform_ctx = PLATFORM_CONTEXT.get(campaign.platform, PLATFORM_CONTEXT["other"])
    if reading and reading.platform_fit_notes:
        platform_ctx = f"{platform_ctx} Visual platform notes: {'; '.join(reading.platform_fit_notes[:3])}"
    return prompts.PERSONA_REACTION_USER_TEMPLATE.format(
        persona_name=persona.name,
        persona_kind=persona.kind,
        persona_description=persona.description,
        age=persona.age or "Adult",
        situation=persona.situation or "Browsing online",
        device=persona.device or "Mobile phone",
        mood=persona.mood or "Skimming",
        prior_experience=persona.prior_experience or "Familiar with similar ads",
        motivation=persona.motivation or "Decide quickly if this is relevant",
        skepticism_trigger=persona.skepticism_trigger or "Vague claims or hidden pricing",
        language_region=persona.language_region or "English (General)",
        platform=campaign.platform,
        platform_context=platform_ctx,
        campaign_objective=campaign.campaign_objective,
        target_audience=campaign.target_audience or "General audience",
        advertisement=ad_text,
        landing_page_section=lp_section,
        flags_instruction=flags_inst,
    )


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


_STOPWORDS = {
    "about", "above", "after", "again", "against", "because", "before", "being", "below",
    "between", "both", "could", "does", "doing", "down", "during", "each", "from", "further",
    "have", "having", "here", "hers", "herself", "himself", "into", "itself", "just", "more",
    "most", "myself", "once", "only", "other", "ours", "ourselves", "over", "same", "should",
    "some", "such", "than", "that", "their", "theirs", "them", "themselves", "then", "there",
    "these", "they", "this", "those", "through", "under", "until", "very", "what", "when",
    "where", "which", "while", "whom", "will", "with", "would", "your", "yours", "yourself",
}


def _significant_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]{4,}", (text or "").lower())
    return {t for t in tokens if t not in _STOPWORDS}


def _strip_stray_label_lines(text: str) -> str:
    """Remove stray title/label lines (e.g. 'Competitor Comparison: Finley') from reaction text."""
    lines = (text or "").splitlines()
    cleaned: list[str] = []
    for line in lines:
        stripped = line.strip()
        if re.match(
            r"^(competitor comparison|first read|reaction|summary|verdict|note|title)\s*:\s*\S+.*$",
            stripped,
            re.IGNORECASE,
        ):
            # If the label has actual sentence content after ':', strip only the prefix if long, or drop short title lines
            after = stripped.split(":", 1)[1].strip()
            if len(after.split()) <= 4:
                continue
            cleaned.append(after)
        else:
            cleaned.append(line)
    return "\n".join(cleaned).strip()


def verify_reaction_flags(
    raw_flags: list[Any],
    campaign: CampaignInput,
    persona_id: str = "",
    creative_reading: CreativeReading | None = None,
) -> tuple[list[str], list[ReactionFlag], int]:
    """Verify each flag against campaign text or creative_reading:
    - missing_element: no quote required, kept as verified.
    - quoted + evidence_type=='visual': requires evidence to match a legibility_issues id
      or visual_hierarchy id ('vh_1'..) / element in creative_reading.
    - quoted + evidence_type=='text': requires evidence in campaign text AND >=1 shared
      non-stopword token (len>=4) between issue and evidence; otherwise marked unverified.
    """
    reading = creative_reading or campaign.creative_reading
    campaign_norm = _normalize_ws(_extract_campaign_text(campaign, creative_reading=reading))
    valid_visual_ids: set[str] = set()
    if reading:
        for iss in reading.legibility_issues:
            if iss.id:
                valid_visual_ids.add(iss.id.strip().lower())
        for idx, vh in enumerate(reading.visual_hierarchy):
            valid_visual_ids.add(f"vh_{idx + 1}")
            if vh.element:
                valid_visual_ids.add(vh.element.strip().lower())

    verified: list[ReactionFlag] = []
    unverified_candidates: list[ReactionFlag] = []

    for item in raw_flags:
        if isinstance(item, ReactionFlag):
            issue = item.issue.strip()
            issue_type = item.issue_type
            evidence_type = item.evidence_type
            evidence = item.evidence.strip()
        elif isinstance(item, dict):
            issue = str(item.get("issue", "")).strip()
            raw_type = str(item.get("issue_type", "quoted")).strip().lower()
            issue_type = "missing_element" if raw_type == "missing_element" else "quoted"
            raw_ev_type = str(item.get("evidence_type", "text")).strip().lower()
            evidence_type = "visual" if raw_ev_type == "visual" else "text"
            evidence = str(item.get("evidence", "")).strip()
        else:
            issue = str(item).strip()
            issue_type = "missing_element" if issue.lower().startswith("missing") else "quoted"
            evidence_type = "text"
            evidence = ""
        if not issue:
            continue

        if issue_type == "missing_element":
            verified.append(
                ReactionFlag(
                    issue=issue,
                    issue_type="missing_element",
                    evidence_type=evidence_type,
                    evidence="",
                    unverified=False,
                )
            )
            continue

        if evidence_type == "visual":
            ev_lower = evidence.strip().lower()
            if ev_lower and ev_lower in valid_visual_ids:
                verified.append(
                    ReactionFlag(
                        issue=issue,
                        issue_type="quoted",
                        evidence_type="visual",
                        evidence=evidence,
                        unverified=False,
                    )
                )
            else:
                unverified_candidates.append(
                    ReactionFlag(
                        issue=issue,
                        issue_type="quoted",
                        evidence_type="visual",
                        evidence=evidence,
                        unverified=True,
                    )
                )
            continue

        words = evidence.split()
        if len(words) > 15:
            evidence = " ".join(words[:15])

        ev_norm = _normalize_ws(evidence)
        in_campaign = bool(campaign_norm and ev_norm and ev_norm in campaign_norm)
        shared_token = bool(_significant_tokens(issue) & _significant_tokens(evidence))

        if in_campaign and shared_token:
            verified.append(
                ReactionFlag(
                    issue=issue,
                    issue_type="quoted",
                    evidence_type="text",
                    evidence=evidence,
                    unverified=False,
                )
            )
        else:
            unverified_candidates.append(
                ReactionFlag(
                    issue=issue,
                    issue_type="quoted",
                    evidence_type="text",
                    evidence=evidence,
                    unverified=True,
                )
            )

    dropped_count = 0
    if verified:
        kept = verified
        dropped_count = len(unverified_candidates)
    elif unverified_candidates:
        kept = [unverified_candidates[0]]
        dropped_count = len(unverified_candidates) - 1
    else:
        kept = []

    if dropped_count:
        logger.debug("Dropped %d unverified reaction flag(s) for persona %s", dropped_count, persona_id)

    return [f.issue for f in kept], kept, dropped_count


def _clamp_0_10(val: Any, default: int = 5) -> int:
    try:
        return max(0, min(10, int(round(float(val)))))
    except (TypeError, ValueError):
        return default


def _react_single_persona(
    campaign: CampaignInput,
    persona: Persona,
    sys_prompt: str,
    ad_text: str,
    creative_reading: CreativeReading | None = None,
) -> PersonaReaction:
    text_prompt = _build_reaction_prompt(campaign, persona, ad_text, creative_reading=creative_reading)
    user = _build_user_message(campaign, text_prompt, creative_reading=creative_reading)
    data = _call_tool(sys_prompt, user, ReactionResult, "reaction_result", max_tokens=1024, temperature=0.3)
    trust = str(data.get("trust_level", "medium")).lower()
    if trust not in ("low", "medium", "high"):
        trust = "medium"
    flags_str, flag_details, _ = verify_reaction_flags(
        data.get("flags", []),
        campaign,
        persona_id=persona.id,
        creative_reading=creative_reading,
    )
    would_stop = bool(data.get("would_stop", False))
    would_continue = bool(data.get("would_continue", False))
    trust_fallback = {"low": 2, "medium": 5, "high": 8}[trust]
    return PersonaReaction(
        persona_id=persona.id,
        persona_name=persona.name,
        kind=persona.kind,
        first_read=_strip_stray_label_lines(data["first_read"]),
        reaction=_strip_stray_label_lines(data["reaction"]),
        flags=flags_str,
        flag_details=flag_details,
        would_stop=would_stop,
        would_continue=would_continue,
        trust_level=trust,  # type: ignore[arg-type]
        stop_likelihood=_clamp_0_10(data.get("stop_likelihood"), 8 if would_stop else 3),
        continue_likelihood=_clamp_0_10(data.get("continue_likelihood"), 8 if would_continue else 3),
        trust_score=_clamp_0_10(data.get("trust_score"), trust_fallback),
        objective_fit=_clamp_0_10(data.get("objective_fit"), 7 if would_continue else 4),
        clarity_score=_clamp_0_10(data.get("clarity_score"), 6),
        would_open=data.get("would_open"),
        search_competitor_note=data.get("search_competitor_note"),
    )


def generate_reactions(
    campaign: CampaignInput,
    personas: list[Persona],
    creative_reading: CreativeReading | None = None,
) -> list[PersonaReaction]:
    if MOCK_MODE:
        return _mock_reactions(campaign, personas)

    reading = creative_reading or campaign.creative_reading
    sys_prompt = _get_sys_prompt(campaign.ad_format)
    ad_text = _format_ad_content_for_prompt(campaign, creative_reading=reading)
    max_workers = max(1, GEMINI_MAX_CONCURRENCY)
    if max_workers == 1 or len(personas) <= 1:
        return [_react_single_persona(campaign, p, sys_prompt, ad_text, creative_reading=reading) for p in personas]

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [
            pool.submit(contextvars.copy_context().run, _react_single_persona, campaign, p, sys_prompt, ad_text, reading)
            for p in personas
        ]
        return [f.result() for f in futures]


async def generate_reactions_stream(
    campaign: CampaignInput,
    personas: list[Persona],
    creative_reading: CreativeReading | None = None,
):
    if MOCK_MODE:
        for r in _mock_reactions(campaign, personas):
            yield r
            await asyncio.sleep(0.25)
        return

    reading = creative_reading or campaign.creative_reading
    sys_prompt = _get_sys_prompt(campaign.ad_format)
    ad_text = _format_ad_content_for_prompt(campaign, creative_reading=reading)
    sem = asyncio.Semaphore(max(1, GEMINI_MAX_CONCURRENCY))

    async def _run_one(p: Persona) -> PersonaReaction:
        async with sem:
            return await asyncio.to_thread(_react_single_persona, campaign, p, sys_prompt, ad_text, reading)

    tasks = [asyncio.create_task(_run_one(p)) for p in personas]
    try:
        for fut in asyncio.as_completed(tasks):
            yield await fut
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()


# ---------------------------------------------------------------------------
# Stage 3a & 3b: Clustering & Strengths (parallel)
# ---------------------------------------------------------------------------

def _compact_brief_for_clustering(brief: CampaignBrief | None) -> str:
    if not brief:
        return ""
    compact = {
        "offer": brief.offer,
        "claims": [{"id": c.id, "text": c.text, "type": c.type} for c in brief.claims],
        "missing_elements": brief.missing_elements,
        "ad_vs_landing_conflicts": [c.model_dump() for c in brief.ad_vs_landing_conflicts],
    }
    return "Campaign brief (reference claim_ids where applicable):\n" + json.dumps(compact) + "\n"


def cluster_confusion(
    reactions: list[PersonaReaction],
    brief: CampaignBrief | None = None,
) -> tuple[list[ConfusionCluster], list[DisagreementPoint]]:
    if MOCK_MODE:
        return _mock_clusters(reactions, brief=brief)

    reactions_json = json.dumps([r.model_dump() for r in reactions], indent=2)
    user = prompts.CLUSTER_USER_TEMPLATE.format(
        reactions_json=reactions_json,
        brief_section=_compact_brief_for_clustering(brief),
    )
    data = _call_tool(prompts.CLUSTER_SYSTEM, user, ClusteringResult.model_json_schema(), "clustering_result", max_tokens=700)

    clusters = [ConfusionCluster(**c) for c in data.get("clusters", [])]
    disagreements = [DisagreementPoint(**d) for d in data.get("disagreements", [])]
    return clusters, disagreements


def identify_strengths(reactions: list[PersonaReaction]) -> list[StrengthPoint]:
    if MOCK_MODE:
        return _mock_strengths(reactions)

    reactions_json = json.dumps([r.model_dump() for r in reactions], indent=2)
    user = prompts.STRENGTHS_USER_TEMPLATE.format(reactions_json=reactions_json)
    data = _call_tool(prompts.STRENGTHS_SYSTEM, user, StrengthsResult.model_json_schema(), "strengths_result", max_tokens=700)
    return [StrengthPoint(**s) for s in data.get("strengths", [])]


# ---------------------------------------------------------------------------
# Stage 4: Deterministic Headline Metrics + Anchored Scoring (low temp)
# ---------------------------------------------------------------------------

def _audience_only_reactions(
    reactions: list[PersonaReaction],
    personas: list[Persona] | None = None,
) -> list[PersonaReaction]:
    """Return reactions belonging to personas with kind == 'audience'."""
    kind_by_id = {p.id: p.kind for p in (personas or [])}
    return [
        r for r in reactions
        if (r.kind or kind_by_id.get(r.persona_id)) == "audience"
    ]


def compute_headline_metrics(
    reactions: list[PersonaReaction],
    personas: list[Persona] | None = None,
) -> HeadlineMetrics:
    audience_reactions = _audience_only_reactions(reactions, personas)
    total = len(audience_reactions)
    stop_count = sum(1 for r in audience_reactions if r.would_stop)
    continue_count = sum(1 for r in audience_reactions if r.would_continue)
    trust_dist = {"low": 0, "medium": 0, "high": 0}
    for r in audience_reactions:
        if r.trust_level in trust_dist:
            trust_dist[r.trust_level] += 1

    stop_rate = round(stop_count / total, 2) if total else 0.0
    continue_rate = round(continue_count / total, 2) if total else 0.0
    return HeadlineMetrics(
        total_personas=total,
        stop_count=stop_count,
        continue_count=continue_count,
        stop_rate=stop_rate,
        continue_rate=continue_rate,
        trust_distribution=trust_dist,
        stop_summary=f"{stop_count} of {total} would stop",
        continue_summary=f"{continue_count} of {total} would continue",
    )


CODE_COMPUTED_DIMENSIONS = (
    "Message Clarity",
    "Freedom from confusion",
    "Attention",
    "Objective Fit",
    "Trust",
)


def compute_dimension_means(reactions: list[PersonaReaction]) -> dict[str, float]:
    """Single source of truth for overall and per-band dimension means (rounded to 1 decimal)."""
    if not reactions:
        return {}
    n = len(reactions)
    trust_fallback = {"low": 2.0, "medium": 5.0, "high": 8.0}

    stop_vals = [
        float(r.stop_likelihood) if r.stop_likelihood is not None else (8.0 if r.would_stop else 3.0)
        for r in reactions
    ]
    trust_vals = [
        float(r.trust_score) if r.trust_score is not None else trust_fallback.get(r.trust_level, 5.0)
        for r in reactions
    ]
    obj_vals = [
        float(r.objective_fit) if r.objective_fit is not None else (8.0 if r.would_continue else 3.0)
        for r in reactions
    ]
    clarity_vals = [
        float(r.clarity_score) if r.clarity_score is not None else 6.0
        for r in reactions
    ]
    confusion_vals = [
        max(0.0, min(10.0, c - 1.0 * len(r.flags)))
        for r, c in zip(reactions, clarity_vals)
    ]

    return {
        "Attention": round(sum(stop_vals) / n, 1),
        "Trust": round(sum(trust_vals) / n, 1),
        "Objective Fit": round(sum(obj_vals) / n, 1),
        "Message Clarity": round(sum(clarity_vals) / n, 1),
        "Freedom from confusion": round(sum(confusion_vals) / n, 1),
    }


def compute_age_group_breakdown(
    personas: list[Persona],
    reactions: list[PersonaReaction],
    clusters: list[ConfusionCluster] | None = None,
) -> list[AgeGroupBreakdown]:
    """Compute deterministic per-age-band counts and dimension means for audience personas."""
    reaction_by_id = {r.persona_id: r for r in reactions}
    cluster_by_persona: dict[str, list[str]] = {}
    for c in (clusters or []):
        for pid in c.raised_by:
            cluster_by_persona.setdefault(pid, []).append(c.label)

    groups: dict[str, list[Persona]] = {}
    for p in personas:
        if p.kind != "audience":
            continue
        band = p.age_band or (f"{p.age}" if p.age else "Unspecified")
        groups.setdefault(band, []).append(p)

    out: list[AgeGroupBreakdown] = []
    for band, members in groups.items():
        band_reactions = [reaction_by_id[m.id] for m in members if m.id in reaction_by_id]
        n = len(band_reactions) or len(members)
        stop_count = sum(1 for r in band_reactions if r.would_stop)
        continue_count = sum(1 for r in band_reactions if r.would_continue)

        objections: Counter[str] = Counter()
        for m in members:
            for lbl in cluster_by_persona.get(m.id, []):
                objections[lbl] += 1
        if not objections:
            for r in band_reactions:
                for f in r.flags:
                    objections[f] += 1
        top_objection = objections.most_common(1)[0][0] if objections else None

        mean_scores = compute_dimension_means(band_reactions)

        out.append(
            AgeGroupBreakdown(
                age_band=band,
                persona_count=n,
                stop_count=stop_count,
                continue_count=continue_count,
                top_objection=top_objection,
                mean_scores=mean_scores,
            )
        )
    return out


def _brief_scoring_facts(brief: CampaignBrief | None) -> str:
    if not brief:
        return ""
    unverifiable_count = sum(1 for c in brief.claims if not c.verifiable_in_text)
    missing_proof = [el for el in brief.missing_elements if el in ("proof", "terms", "price", "guarantee")]
    return (
        f"Campaign brief facts for Claim Evidence: total_claims={len(brief.claims)}, "
        f"unverifiable_claims={unverifiable_count}, missing_proof_elements={missing_proof}.\n"
    )


def score_dimensions(
    reactions: list[PersonaReaction],
    clusters: list[ConfusionCluster],
    campaign_objective: str = "",
    brief: CampaignBrief | None = None,
) -> list[DimensionScore]:
    code_means = compute_dimension_means(reactions)
    if MOCK_MODE:
        return _mock_scores(reactions, clusters, campaign_objective)

    user = prompts.SCORING_USER_TEMPLATE.format(
        campaign_objective=campaign_objective or "Not specified",
        brief_facts=_brief_scoring_facts(brief),
        reactions_json=json.dumps([r.model_dump() for r in reactions], indent=2),
        clusters_json=json.dumps([c.model_dump() for c in clusters], indent=2),
    )
    data = _call_tool(
        prompts.SCORING_SYSTEM,
        user,
        ScoringResult.model_json_schema(),
        "scoring_result",
        max_tokens=700,
        temperature=0.1,
    )
    raw_scores = [DimensionScore(**s) for s in data.get("scores", [])]
    out: list[DimensionScore] = []
    seen_dims: set[str] = set()
    for s in raw_scores:
        seen_dims.add(s.dimension)
        if s.dimension in code_means:
            out.append(s.model_copy(update={"score": code_means[s.dimension]}))
        else:
            out.append(s)
    for dim, val in code_means.items():
        if dim not in seen_dims:
            out.append(
                DimensionScore(
                    dimension=dim,
                    score=val,
                    reason="Computed as mean of audience persona ratings.",
                )
            )
    return out


# ---------------------------------------------------------------------------
# Stage 5: Fix Suggestions
# ---------------------------------------------------------------------------

_COMMON_CAPS_ALLOWLIST = {
    "I", "A", "An", "The", "And", "Or", "But", "For", "Nor", "On", "At", "To", "From", "By", "In",
    "Of", "With", "No", "Yes", "Not", "All", "Any", "More", "Less", "New", "Free", "Get", "Start",
    "Try", "Join", "Sign", "Learn", "Click", "Book", "Save", "See", "View", "Read", "Watch",
    "Buy", "Shop", "Order", "Claim", "Open", "Keep", "Use", "Make", "Find", "Build", "Grow",
    "CTA", "URL", "FAQ", "AI", "API", "ROI", "B2B", "B2C", "SaaS", "USD", "EUR", "GBP", "INR",
    "PDF", "TV", "SMS", "VIP", "OK",
}


_CAPABILITY_TERMS = {
    "automate", "automates", "automated", "automation", "sync", "syncs", "synced",
    "encrypt", "encrypts", "encrypted", "encryption", "integrate", "integrates", "integration",
    "track", "tracks", "tracking", "analyze", "analyzes", "analytics", "rebalance", "rebalances",
    "backtest", "backtesting", "hedge", "hedging", "audit", "audited", "certified", "certification",
    "guarantee", "guarantees", "guaranteed", "warranty", "refund", "webhook", "webhooks",
    "dashboard", "algorithm", "algorithms", "encryption", "compliance", "fdic", "sebi", "soc2",
    "iso", "hipaa", "gdpr", "ml", "ai", "bot", "autopilot", "blockchain", "crypto",
}


def _word_in_origin(word_lower: str, orig_words_lower: set[str]) -> bool:
    if word_lower in orig_words_lower:
        return True
    stem = word_lower.rstrip("s").rstrip("ed").rstrip("ing")
    if len(stem) >= 4 and any(ow.startswith(stem) for ow in orig_words_lower):
        return True
    return False


def _sanitize_text_with_placeholders(
    text: str,
    orig_lower: str,
    orig_words: set[str],
    orig_words_lower: set[str],
    placeholders: list[str],
) -> str:
    """Scan text outside [brackets] for ungrounded digits, years, proper nouns, and capabilities."""
    parts = re.split(r"(\[[^\]]+\])", text)
    out_parts: list[str] = []

    for part in parts:
        if not part:
            continue
        if part.startswith("[") and part.endswith("]"):
            if part not in placeholders:
                placeholders.append(part)
            out_parts.append(part)
            continue

        def _replace_num(match: re.Match[str]) -> str:
            tok = match.group(0)
            if tok.lower() in orig_lower or tok.strip("$€£%,.") in orig_words_lower:
                return tok
            if tok.startswith(("$", "€", "£")):
                ph = "[price]"
            elif tok.endswith("%"):
                ph = "[percentage]"
            elif re.fullmatch(r"(19|20)\d{2}", tok):
                ph = "[year]"
            else:
                ph = "[number]"
            if ph not in placeholders:
                placeholders.append(ph)
            return ph

        part_nums = re.sub(r"[$€£]?\d[\d,]*(?:\.\d+)?%?", _replace_num, part)

        def _replace_capability(match: re.Match[str]) -> str:
            word = match.group(0)
            if word.lower() in _CAPABILITY_TERMS and not _word_in_origin(word.lower(), orig_words_lower):
                ph = "[product capability]"
                if ph not in placeholders:
                    placeholders.append(ph)
                return ph
            return word

        part_caps = re.sub(r"\b[A-Za-z]{2,}\b", _replace_capability, part_nums)

        def _replace_proper(match: re.Match[str]) -> str:
            word = match.group(0)
            start = match.start()
            prefix = part_caps[:start]
            is_sentence_start = not prefix.strip() or bool(re.search(r"[.!?:\n]\s*$", prefix))
            if is_sentence_start:
                return word
            if word in _COMMON_CAPS_ALLOWLIST or word in orig_words or word.lower() in orig_words_lower:
                return word
            ph = "[name/brand]"
            if ph not in placeholders:
                placeholders.append(ph)
            return ph

        part_clean = re.sub(r"\b[A-Z][a-zA-Z0-9]{2,}\b", _replace_proper, part_caps)
        out_parts.append(part_clean)

    return "".join(out_parts)


def sanitize_fix_suggestions(
    fixes: list[FixSuggestion],
    campaign: CampaignInput,
) -> list[FixSuggestion]:
    """Scan each rewrite outside [brackets] for ungrounded digits, years, capitalized proper nouns,
    and product-capability verbs/nouns not present in the original campaign text.
    Replaces offending tokens with bracketed placeholders and records all placeholders in needs_real_data.
    """
    orig_text = _extract_campaign_text(campaign)
    orig_lower = orig_text.lower()
    orig_words = set(re.findall(r"[A-Za-z0-9]+", orig_text))
    orig_words_lower = {w.lower() for w in orig_words}

    sanitized: list[FixSuggestion] = []
    for fix in fixes:
        placeholders: list[str] = list(fix.needs_real_data or [])
        cleaned = _sanitize_text_with_placeholders(
            fix.suggestion, orig_lower, orig_words, orig_words_lower, placeholders
        )
        deduped = list(dict.fromkeys(placeholders))
        sanitized.append(
            fix.model_copy(update={"suggestion": cleaned, "needs_real_data": deduped})
        )
    return sanitized


_SEVERITY_WEIGHT: dict[str, int] = {"high": 3, "medium": 2, "low": 1}
_HIGH_VALUE_MISSING: tuple[BriefVocabulary, ...] = ("price", "terms", "proof", "cta")
_MISSING_ELEMENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "price": ("pric", "cost", "fee", "$", "free"),
    "terms": ("term", "condition", "lock-in", "cancel"),
    "proof": ("proof", "claim", "verif", "number", "data", "evidence"),
    "cta": ("cta", "call to action", "button", "next step"),
}


def diagnose_issues(
    clusters: list[ConfusionCluster],
    brief: CampaignBrief | None = None,
    personas: list[Persona] | None = None,
    creative_reading: CreativeReading | None = None,
) -> list[DiagnosedIssue]:
    """Build top-5 ranked issues from clusters and CampaignBrief (no LLM)."""
    audience_ids = {p.id for p in (personas or []) if p.kind == "audience"}

    def _aud_count(raised_by: list[str]) -> int:
        if audience_ids:
            return sum(1 for pid in raised_by if pid in audience_ids)
        return sum(1 for pid in raised_by if pid not in ("claim_skeptic", "competitor_loyalist", "language_lens", "off_target"))

    # Merge clusters sharing any claim_id via connected components
    n = len(clusters)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    claim_owner: dict[str, int] = {}
    for idx, c in enumerate(clusters):
        for cid in c.claim_ids:
            if cid in claim_owner:
                union(idx, claim_owner[cid])
            else:
                claim_owner[cid] = idx

    groups: dict[int, list[ConfusionCluster]] = {}
    for idx, c in enumerate(clusters):
        groups.setdefault(find(idx), []).append(c)

    raw_issues: list[DiagnosedIssue] = []
    for grp in groups.values():
        grp_sorted = sorted(grp, key=lambda c: _SEVERITY_WEIGHT.get(c.severity, 1), reverse=True)
        top_c = grp_sorted[0]
        sev = top_c.severity if top_c.severity in _SEVERITY_WEIGHT else "medium"
        raised_union = list(dict.fromkeys(pid for c in grp for pid in c.raised_by))
        claim_union = list(dict.fromkeys(cid for c in grp for cid in c.claim_ids))
        aud_cnt = _aud_count(raised_union)
        weight = _SEVERITY_WEIGHT.get(sev, 2)
        raw_issues.append(
            DiagnosedIssue(
                issue_id="",
                label=top_c.label,
                severity=sev,  # type: ignore[arg-type]
                audience_count=aud_cnt,
                claim_ids=claim_union,
                source="cluster",
                score=weight * max(1, aud_cnt) if aud_cnt > 0 else weight,
            )
        )

    covered_text = " ".join(f"{c.label} {c.description}".lower() for c in clusters)
    if brief:
        for conf in brief.ad_vs_landing_conflicts:
            raw_issues.append(
                DiagnosedIssue(
                    issue_id="",
                    label=f"Ad vs. landing conflict: {conf.issue}",
                    severity="high",
                    audience_count=1,
                    claim_ids=[],
                    source="conflict",
                    score=3,
                )
            )
        for el in brief.missing_elements:
            if el not in _HIGH_VALUE_MISSING:
                continue
            kws = _MISSING_ELEMENT_KEYWORDS.get(el, (el,))
            if any(k in covered_text for k in kws):
                continue
            raw_issues.append(
                DiagnosedIssue(
                    issue_id="",
                    label=f"Missing {el}",
                    severity="medium",
                    audience_count=1,
                    claim_ids=[],
                    source="missing_element",
                    score=2,
                )
            )

    if creative_reading:
        signals = derive_brief_signals_from_reading(creative_reading)
        for cand in signals.get("legibility_candidates", []):
            if cand.label.lower() not in covered_text:
                raw_issues.append(cand)

    raw_issues.sort(key=lambda i: (i.score, _SEVERITY_WEIGHT.get(i.severity, 1)), reverse=True)
    top5 = raw_issues[:5]
    return [issue.model_copy(update={"issue_id": f"iss_{idx + 1}"}) for idx, issue in enumerate(top5)]


def _derive_legacy_fixes(
    rewrite: RewriteResult,
    issues: list[DiagnosedIssue],
) -> list[FixSuggestion]:
    issue_map = {i.issue_id: i.label for i in issues}
    fixes: list[FixSuggestion] = []
    for entry in rewrite.changelog:
        fixes.append(
            FixSuggestion(
                target=entry.location,
                issue=issue_map.get(entry.issue_id, entry.issue_id),
                suggestion=entry.after,
                rationale=entry.why,
                needs_real_data=[ph for ph in rewrite.needs_real_data if ph in entry.after],
            )
        )
    return fixes


def _check_length_budget(
    revised_ad_copy: str | None,
    original_words: int,
    brief: CampaignBrief | None,
) -> tuple[int, bool]:
    revised_words = len((revised_ad_copy or "").split())
    if not revised_ad_copy:
        return 0, False
    max_words = max(int(original_words * 1.15), original_words + 5) if original_words > 0 else 150
    over = revised_words > max_words
    if brief and brief.format_constraints.limits:
        limits = brief.format_constraints.limits
        rec_words = limits.get("recommended_max_words")
        if rec_words and revised_words > rec_words:
            over = True
        head_max = limits.get("headline_max_chars")
        if head_max and brief.format_constraints.format == "search_ad":
            first_line = revised_ad_copy.splitlines()[0] if revised_ad_copy.splitlines() else revised_ad_copy
            if len(first_line) > head_max:
                over = True
    return revised_words, over


def _validate_rewrite_result(
    raw: RewriteLLMResult,
    campaign: CampaignInput,
    mode: Literal["text_rewrite", "direction_notes"],
    original_words: int,
    brief: CampaignBrief | None,
    strengths: list[StrengthPoint] | None,
) -> RewriteResult:
    orig_full = _extract_campaign_text(campaign)
    orig_full_norm = _normalize_ws(orig_full)
    orig_lower = orig_full.lower()
    orig_words_set = set(re.findall(r"[A-Za-z0-9]+", orig_full))
    orig_words_lower = {w.lower() for w in orig_words_set}

    placeholders: list[str] = list(raw.needs_real_data or [])
    rev_ad = raw.revised_ad_copy
    rev_lp = raw.revised_landing_copy

    if mode == "text_rewrite" and rev_ad is not None:
        rev_ad = _sanitize_text_with_placeholders(
            rev_ad, orig_lower, orig_words_set, orig_words_lower, placeholders
        )
    if mode == "text_rewrite" and rev_lp is not None:
        rev_lp = _sanitize_text_with_placeholders(
            rev_lp, orig_lower, orig_words_set, orig_words_lower, placeholders
        )

    cleaned_changelog: list[ChangelogEntry] = []
    unverified_count = 0
    for entry in raw.changelog:
        cleaned_after = _sanitize_text_with_placeholders(
            entry.after, orig_lower, orig_words_set, orig_words_lower, placeholders
        )
        is_unverified = False
        if mode == "text_rewrite":
            before_norm = _normalize_ws(entry.before)
            if not before_norm or before_norm not in orig_full_norm:
                is_unverified = True
                unverified_count += 1
        cleaned_changelog.append(
            entry.model_copy(update={"after": cleaned_after, "unverified": is_unverified})
        )

    warnings: list[str] = []
    if unverified_count:
        warnings.append(f"{unverified_count} changelog item(s) could not be matched to an exact quote in the original copy.")

    if mode == "text_rewrite" and strengths and rev_ad:
        rev_combined_norm = _normalize_ws(f"{rev_ad} {rev_lp or ''}")
        for st in strengths:
            el_norm = _normalize_ws(st.element)
            sig_tokens = _significant_tokens(st.element)
            found = bool(el_norm and el_norm in rev_combined_norm) or (
                len(sig_tokens) >= 2 and sum(1 for t in sig_tokens if t in rev_combined_norm) >= 2
            )
            if not found:
                warnings.append(f"Strength '{st.element}' may not be preserved verbatim in the revised copy.")

    revised_words, over_budget = _check_length_budget(rev_ad, original_words, brief)
    return RewriteResult(
        mode=mode,
        revised_ad_copy=rev_ad if mode == "text_rewrite" else None,
        revised_landing_copy=rev_lp if (mode == "text_rewrite" and campaign.landing_page) else None,
        changelog=cleaned_changelog,
        preserved=raw.preserved,
        needs_real_data=list(dict.fromkeys(placeholders)),
        budget=RewriteBudget(original_words=original_words, revised_words=revised_words),
        over_budget=over_budget,
        warnings=warnings,
    )


def suggest_fixes(
    campaign: CampaignInput,
    clusters: list[ConfusionCluster],
    brief: CampaignBrief | None = None,
    strengths: list[StrengthPoint] | None = None,
    issues: list[DiagnosedIssue] | None = None,
    creative_reading: CreativeReading | None = None,
) -> tuple[list[FixSuggestion], RewriteResult | None]:
    reading = creative_reading or campaign.creative_reading
    if issues is None:
        issues = diagnose_issues(clusters, brief, creative_reading=reading)
    if not issues and not any(c.severity in ("medium", "high") for c in clusters):
        return [], None

    mode: Literal["text_rewrite", "direction_notes"] = (
        "direction_notes" if campaign.ad_format in ("single_image", "carousel", "video") else "text_rewrite"
    )
    original_words = len(_extract_ad_text_only(campaign, creative_reading=reading).split())

    if MOCK_MODE:
        rewrite = _mock_rewrite(campaign, issues, brief, strengths or [], mode, original_words)
        validated = _validate_rewrite_result(
            RewriteLLMResult(
                revised_ad_copy=rewrite.revised_ad_copy,
                revised_landing_copy=rewrite.revised_landing_copy,
                changelog=rewrite.changelog,
                preserved=rewrite.preserved,
                needs_real_data=rewrite.needs_real_data,
            ),
            campaign,
            mode,
            original_words,
            brief,
            strengths,
        )
        return _derive_legacy_fixes(validated, issues), validated

    ad_text = _format_ad_content_for_prompt(campaign, creative_reading=reading)
    constraints_json = json.dumps(brief.format_constraints.model_dump() if brief else {"format": campaign.ad_format, "word_count": original_words})
    issues_json = json.dumps([i.model_dump() for i in issues])
    strengths_json = json.dumps([{"element": s.element, "keep_note": s.keep_note} for s in (strengths or [])])

    def _call_rewrite(shorten_instruction: str = "") -> RewriteLLMResult:
        user = prompts.FIX_USER_TEMPLATE.format(
            mode=mode,
            tone=brief.tone if brief else "Preserve original tone",
            format_constraints_json=constraints_json,
            issues_json=issues_json,
            strengths_json=strengths_json,
            advertisement=ad_text,
            landing_page=campaign.landing_page or "(No landing page)",
            shorten_instruction=shorten_instruction,
        )
        data = _call_tool(prompts.FIX_SYSTEM, user, RewriteLLMResult.model_json_schema(), "rewrite_result", max_tokens=700)
        return RewriteLLMResult(**data)

    raw = _call_rewrite()
    rewrite = _validate_rewrite_result(raw, campaign, mode, original_words, brief, strengths)
    if rewrite.over_budget and mode == "text_rewrite":
        max_allowed = max(int(original_words * 1.15), original_words + 5)
        raw_retry = _call_rewrite(
            f"\nIMPORTANT: Previous draft was {rewrite.budget.revised_words} words. Shorten revised_ad_copy to <= {max_allowed} words while preserving strengths."
        )
        rewrite = _validate_rewrite_result(raw_retry, campaign, mode, original_words, brief, strengths)

    return _derive_legacy_fixes(rewrite, issues), rewrite


# ---------------------------------------------------------------------------
# Pipeline Orchestrators
# ---------------------------------------------------------------------------

def _build_summary(
    clusters: list[ConfusionCluster],
    reactions: list[PersonaReaction] | None = None,
    personas: list[Persona] | None = None,
) -> str:
    high_severity = [c for c in clusters if c.severity in ("medium", "high")]
    cluster_sentence = (
        f"{len(high_severity)} part{'s' if len(high_severity) != 1 else ''} "
        f"of the campaign may be misunderstood."
        if high_severity
        else "No major misunderstandings surfaced across personas."
    )
    parts = [cluster_sentence]

    if reactions is not None:
        audience_reactions = _audience_only_reactions(reactions, personas)
        if audience_reactions:
            metrics = compute_headline_metrics(audience_reactions, personas)
            td = metrics.trust_distribution
            parts.append(
                f"Audience attention & trust: {metrics.stop_count} of {metrics.total_personas} would stop, "
                f"{metrics.continue_count} of {metrics.total_personas} would continue "
                f"({td.get('high', 0)} high, {td.get('medium', 0)} medium, {td.get('low', 0)} low trust)."
            )

        kind_by_id = {p.id: p.kind for p in (personas or [])}
        off_target_reactions = [
            r for r in reactions
            if (r.kind or kind_by_id.get(r.persona_id)) == "off_target"
        ]
        for ot in off_target_reactions:
            if ot.would_continue:
                parts.append(
                    f"Off-target check: {ot.persona_name} engaged (targeting warning)."
                )
            else:
                parts.append(
                    f"Off-target check: {ot.persona_name} bounced (correctly filtered out)."
                )

    return " ".join(parts)


def _run_evaluation_with_personas(
    campaign: CampaignInput,
    personas: list[Persona],
    run_id: str,
    audience_assumption: str | None = None,
    assumptions: list[str] | None = None,
    brief: CampaignBrief | None = None,
    creative_reading: CreativeReading | None = None,
) -> CrashTestResult:
    reading = creative_reading or campaign.creative_reading
    if brief is None:
        _USAGE_STAGE.set("brief")
        brief = build_brief(campaign, creative_reading=reading)
    _USAGE_STAGE.set("reactions")
    reactions = generate_reactions(campaign, personas, creative_reading=reading)

    def _run_clusters() -> tuple[list[ConfusionCluster], list[DisagreementPoint]]:
        _USAGE_STAGE.set("clustering")
        return cluster_confusion(reactions, brief)

    def _run_strengths() -> list[StrengthPoint]:
        _USAGE_STAGE.set("strengths")
        return identify_strengths(reactions)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_clusters = pool.submit(contextvars.copy_context().run, _run_clusters)
        f_strengths = pool.submit(contextvars.copy_context().run, _run_strengths)
        clusters, disagreements = f_clusters.result()
        strengths = f_strengths.result()

    audience_reactions = _audience_only_reactions(reactions, personas) or reactions
    headline_metrics = compute_headline_metrics(reactions, personas)
    age_group_breakdown = compute_age_group_breakdown(personas, reactions, clusters)
    _USAGE_STAGE.set("scoring")
    scores = score_dimensions(audience_reactions, clusters, campaign.campaign_objective, brief=brief)
    issues = diagnose_issues(clusters, brief, personas=personas, creative_reading=reading)
    _USAGE_STAGE.set("fixes")
    fixes, rewrite = suggest_fixes(campaign, clusters, brief=brief, strengths=strengths, issues=issues, creative_reading=reading)
    summary = _build_summary(clusters, reactions, personas)

    return CrashTestResult(
        run_id=run_id,
        creative_reading=reading,
        brief=brief,
        personas=personas,
        reactions=reactions,
        confusion_clusters=clusters,
        disagreements=disagreements,
        strengths=strengths,
        headline_metrics=headline_metrics,
        scores=scores,
        issues=issues,
        rewrite=rewrite,
        fixes=fixes,
        summary=summary,
        age_group_breakdown=age_group_breakdown,
        audience_assumption=audience_assumption,
        assumptions=assumptions or [],
        light_mode=DEV_LIGHT_MODE,
    )


def run_crash_test(campaign: CampaignInput) -> CrashTestResult:
    _preflight_check(campaign)
    run_id = str(uuid.uuid4())
    tracker = _new_usage_tracker()
    token = _USAGE_TRACKER.set(tracker)
    try:
        _USAGE_STAGE.set("understand_creative")
        creative_reading = understand_creative(campaign)
        _USAGE_STAGE.set("brief")
        brief = build_brief(campaign, creative_reading=creative_reading)
        _USAGE_STAGE.set("personas")
        personas, audience_assumption, assumptions = generate_personas_with_meta(campaign, brief=brief)
        result = _run_evaluation_with_personas(
            campaign,
            personas,
            run_id,
            audience_assumption=audience_assumption,
            assumptions=assumptions,
            brief=brief,
            creative_reading=creative_reading,
        )
        save_run(run_id, personas, campaign, result, brief=brief, creative_reading=creative_reading)
        return result
    finally:
        _finalize_run_usage(run_id, tracker)
        _USAGE_TRACKER.reset(token)


def _format_stage_error(exc: Exception) -> str:
    if isinstance(exc, RateLimitExceeded):
        return exc.message
    return str(exc)


def _stage_error_event(stage: str, exc: Exception) -> dict[str, Any]:
    if isinstance(exc, RateLimitExceeded):
        return {
            "type": "stage_error",
            "stage": stage,
            "kind": "rate_limit",
            "retry_after_seconds": exc.retry_after_seconds,
            "message": exc.message,
        }
    return {
        "type": "stage_error",
        "stage": stage,
        "message": _format_stage_error(exc),
    }


async def _stream_analysis_stages(
    run_id: str,
    campaign: CampaignInput,
    personas: list[Persona],
    reactions: list[PersonaReaction],
    audience_assumption: str | None = None,
    assumptions: list[str] | None = None,
    brief: CampaignBrief | None = None,
    creative_reading: CreativeReading | None = None,
    usage_tracker: dict[str, Any] | None = None,
):
    tracker = usage_tracker or _new_usage_tracker()
    clusters: list[ConfusionCluster] = []
    disagreements: list[DisagreementPoint] = []
    strengths: list[StrengthPoint] = []
    scores: list[DimensionScore] = []
    issues: list[DiagnosedIssue] = []
    rewrite: RewriteResult | None = None
    fixes: list[FixSuggestion] = []

    def _run_clusters():
        _USAGE_STAGE.set("clustering")
        return cluster_confusion(reactions, brief)

    def _run_strengths():
        _USAGE_STAGE.set("strengths")
        return identify_strengths(reactions)

    cluster_res, strengths_res = await asyncio.gather(
        asyncio.to_thread(_run_clusters),
        asyncio.to_thread(_run_strengths),
        return_exceptions=True,
    )

    if isinstance(cluster_res, Exception):
        yield _stage_error_event("clustering", cluster_res)
    else:
        clusters, disagreements = cluster_res
        yield {
            "type": "clusters",
            "data": {
                "confusion_clusters": [c.model_dump() for c in clusters],
                "disagreements": [d.model_dump() for d in disagreements],
            },
        }

    if isinstance(strengths_res, Exception):
        yield _stage_error_event("strengths", strengths_res)
    else:
        strengths = strengths_res
        yield {"type": "strengths", "data": {"strengths": [s.model_dump() for s in strengths]}}

    headline_metrics = compute_headline_metrics(reactions, personas)
    age_group_breakdown = compute_age_group_breakdown(personas, reactions, clusters)
    yield {
        "type": "headline",
        "data": {
            "headline_metrics": headline_metrics.model_dump(),
            "age_group_breakdown": [b.model_dump() for b in age_group_breakdown],
            "audience_assumption": audience_assumption,
            "assumptions": assumptions or [],
        },
    }

    audience_reactions = _audience_only_reactions(reactions, personas) or reactions
    def _run_scoring():
        _USAGE_STAGE.set("scoring")
        return score_dimensions(audience_reactions, clusters, campaign.campaign_objective, brief)

    try:
        scores = await asyncio.to_thread(_run_scoring)
        yield {"type": "scores", "data": {"scores": [s.model_dump() for s in scores]}}
    except Exception as exc:
        yield _stage_error_event("scoring", exc)

    issues = diagnose_issues(clusters, brief, personas=personas, creative_reading=creative_reading)
    yield {"type": "issues", "data": {"issues": [i.model_dump() for i in issues]}}

    def _run_fixes():
        _USAGE_STAGE.set("fixes")
        return suggest_fixes(campaign, clusters, brief, strengths, issues, creative_reading=creative_reading)

    try:
        fixes, rewrite = await asyncio.to_thread(_run_fixes)
        yield {
            "type": "fixes",
            "data": {
                "fixes": [f.model_dump() for f in fixes],
                "rewrite": rewrite.model_dump() if rewrite else None,
            },
        }
    except Exception as exc:
        yield _stage_error_event("fixes", exc)

    summary = _build_summary(clusters, reactions, personas)
    result = CrashTestResult(
        run_id=run_id,
        creative_reading=creative_reading,
        brief=brief,
        personas=personas,
        reactions=reactions,
        confusion_clusters=clusters,
        disagreements=disagreements,
        strengths=strengths,
        headline_metrics=headline_metrics,
        scores=scores,
        issues=issues,
        rewrite=rewrite,
        fixes=fixes,
        summary=summary,
        age_group_breakdown=age_group_breakdown,
        audience_assumption=audience_assumption,
        assumptions=assumptions or [],
        light_mode=DEV_LIGHT_MODE,
    )
    save_run(run_id, personas, campaign, result, reactions=reactions, brief=brief, creative_reading=creative_reading)
    usage_summary = _finalize_run_usage(run_id, tracker)
    done_data: dict[str, Any] = {"summary": summary, "run_id": run_id}
    if DEBUG_USAGE:
        done_data["usage"] = usage_summary
    yield {"type": "done", "data": done_data}


async def run_crash_test_stream(campaign: CampaignInput):
    _preflight_check(campaign)
    run_id = str(uuid.uuid4())
    tracker = _new_usage_tracker()
    token = _USAGE_TRACKER.set(tracker)
    preflight_warning = _get_preflight_warning()
    start_data: dict[str, Any] = {"run_id": run_id, "light_mode": DEV_LIGHT_MODE}
    if preflight_warning:
        start_data["warning"] = preflight_warning
    yield {"type": "start", "data": start_data}

    completed_analysis = False
    creative_reading: CreativeReading | None = None
    try:
        def _run_creative():
            _USAGE_STAGE.set("understand_creative")
            return understand_creative(campaign)

        try:
            creative_reading = await asyncio.to_thread(_run_creative)
        except RateLimitExceeded as exc:
            yield _stage_error_event("understand_creative", exc)
            return
        if creative_reading is not None:
            yield {"type": "creative_reading", "data": creative_reading.model_dump()}

        def _run_brief():
            _USAGE_STAGE.set("brief")
            return build_brief(campaign, creative_reading=creative_reading)

        try:
            brief = await asyncio.to_thread(_run_brief)
        except RateLimitExceeded as exc:
            yield _stage_error_event("brief", exc)
            return
        yield {"type": "brief", "data": brief.model_dump()}

        def _run_personas():
            _USAGE_STAGE.set("personas")
            return generate_personas_with_meta(campaign, brief)

        try:
            personas, audience_assumption, assumptions = await asyncio.to_thread(_run_personas)
        except RateLimitExceeded as exc:
            yield _stage_error_event("personas", exc)
            return
        for p in personas:
            yield {"type": "persona", "data": p.model_dump()}
            if MOCK_MODE:
                await asyncio.sleep(0.08)

        reactions: list[PersonaReaction] = []
        _USAGE_STAGE.set("reactions")
        try:
            async for reaction in generate_reactions_stream(campaign, personas, creative_reading=creative_reading):
                reactions.append(reaction)
                yield {"type": "reaction", "data": reaction.model_dump()}
        except RateLimitExceeded as exc:
            if reactions:
                save_run(run_id, personas, campaign, result=None, reactions=reactions, brief=brief, creative_reading=creative_reading)
            yield _stage_error_event("reactions", exc)
            return

        # Persist reactions immediately so analysis can be retried if any later stage fails.
        save_run(run_id, personas, campaign, result=None, reactions=reactions, brief=brief, creative_reading=creative_reading)

        async for event in _stream_analysis_stages(
            run_id,
            campaign,
            personas,
            reactions,
            audience_assumption=audience_assumption,
            assumptions=assumptions,
            brief=brief,
            creative_reading=creative_reading,
            usage_tracker=tracker,
        ):
            yield event
        completed_analysis = True
    finally:
        if not completed_analysis:
            _finalize_run_usage(run_id, tracker)
        _USAGE_TRACKER.reset(token)


async def retry_analysis_stream(run_id: str):
    entry = get_run(run_id)
    if not entry:
        raise KeyError(f"Run {run_id} not found or expired")

    personas: list[Persona] = entry["personas"]
    campaign: CampaignInput = entry["campaign"]
    reactions: list[PersonaReaction] = entry.get("reactions") or (
        entry["result"].reactions if entry.get("result") else []
    )
    brief: CampaignBrief | None = entry.get("brief") or (
        entry["result"].brief if entry.get("result") else None
    )
    creative_reading: CreativeReading | None = entry.get("creative_reading") or (
        entry["result"].creative_reading if entry.get("result") else None
    )
    audience_assumption = entry["result"].audience_assumption if entry.get("result") else None
    assumptions = entry["result"].assumptions if entry.get("result") else []

    tracker = _new_usage_tracker()
    token = _USAGE_TRACKER.set(tracker)
    try:
        async for event in _stream_analysis_stages(
            run_id,
            campaign,
            personas,
            reactions,
            audience_assumption=audience_assumption,
            assumptions=assumptions,
            brief=brief,
            creative_reading=creative_reading,
            usage_tracker=tracker,
        ):
            yield event
    finally:
        _USAGE_TRACKER.reset(token)


# ---------------------------------------------------------------------------
# Phase 3: Re-test & Delta computation
# ---------------------------------------------------------------------------

def match_clusters(
    before_clusters: list[ConfusionCluster],
    after_clusters: list[ConfusionCluster],
) -> list[ClusterChange]:
    if MOCK_MODE:
        return _mock_match_clusters(before_clusters, after_clusters)

    user = prompts.CLUSTER_MATCH_USER_TEMPLATE.format(
        before_clusters_json=json.dumps([c.model_dump() for c in before_clusters], indent=2),
        after_clusters_json=json.dumps([c.model_dump() for c in after_clusters], indent=2),
    )
    data = _call_tool(
        prompts.CLUSTER_MATCH_SYSTEM,
        user,
        ClusterMatchResult.model_json_schema(),
        "cluster_match_result",
        max_tokens=700,
        temperature=0.1,
    )
    return [ClusterChange(**c) for c in data.get("changes", [])]


def _diff_claims(before_brief: CampaignBrief | None, after_brief: CampaignBrief | None) -> ClaimsDiff | None:
    if not before_brief and not after_brief:
        return None
    before_claims = {c.text: _normalize_ws(c.text) for c in (before_brief.claims if before_brief else [])}
    after_claims = {c.text: _normalize_ws(c.text) for c in (after_brief.claims if after_brief else [])}
    before_norm_set = set(before_claims.values())
    after_norm_set = set(after_claims.values())
    added = [text for text, norm in after_claims.items() if norm not in before_norm_set]
    removed = [text for text, norm in before_claims.items() if norm not in after_norm_set]
    return ClaimsDiff(added=added, removed=removed)


def retest_campaign(
    run_id: str,
    revised_input: CampaignInput,
    include_stress_tests: bool = False,
) -> RetestResult:
    entry = get_run(run_id)
    if not entry:
        raise KeyError(f"Run {run_id} not found or expired")

    all_personas: list[Persona] = entry["personas"]
    if include_stress_tests:
        retest_personas = all_personas
        included_kinds = [
            k for k in ("audience", "contrast", "off_target")
            if any(p.kind == k for p in retest_personas)
        ]
    else:
        audience_only = [p for p in all_personas if p.kind == "audience"]
        retest_personas = audience_only or all_personas
        included_kinds = ["audience"] if audience_only else [
            k for k in ("audience", "contrast", "off_target")
            if any(p.kind == k for p in retest_personas)
        ]

    before_result: CrashTestResult = entry["result"]
    before_brief = before_result.brief or entry.get("brief")

    tracker = _new_usage_tracker()
    token = _USAGE_TRACKER.set(tracker)
    try:
        _USAGE_STAGE.set("understand_creative")
        after_reading = understand_creative(revised_input)
        _USAGE_STAGE.set("brief")
        after_brief = build_brief(revised_input, creative_reading=after_reading)
        after_result = _run_evaluation_with_personas(
            revised_input,
            retest_personas,
            run_id,
            audience_assumption=before_result.audience_assumption,
            assumptions=before_result.assumptions,
            brief=after_brief,
            creative_reading=after_reading,
        )

        before_scores_map = {s.dimension: s.score for s in before_result.scores}
        score_deltas = [
            ScoreDelta(
                dimension=s.dimension,
                before=before_scores_map.get(s.dimension, s.score),
                after=s.score,
                change=round(s.score - before_scores_map.get(s.dimension, s.score), 1),
                reason_after=s.reason,
            )
            for s in after_result.scores
        ]

        bh = before_result.headline_metrics or compute_headline_metrics(before_result.reactions, all_personas)
        ah = after_result.headline_metrics or compute_headline_metrics(after_result.reactions, retest_personas)
        headline_delta = HeadlineDelta(
            stop_rate_before=bh.stop_rate,
            stop_rate_after=ah.stop_rate,
            stop_rate_change=round(ah.stop_rate - bh.stop_rate, 2),
            continue_rate_before=bh.continue_rate,
            continue_rate_after=ah.continue_rate,
            continue_rate_change=round(ah.continue_rate - bh.continue_rate, 2),
            trust_before=bh.trust_distribution,
            trust_after=ah.trust_distribution,
        )

        _USAGE_STAGE.set("retest_match")
        cluster_changes = match_clusters(before_result.confusion_clusters, after_result.confusion_clusters)
        claims_diff = _diff_claims(before_brief, after_brief)
        delta = RetestDelta(
            score_deltas=score_deltas,
            headline_delta=headline_delta,
            cluster_changes=cluster_changes,
            claims_diff=claims_diff,
            included_persona_kinds=included_kinds,
        )

        save_run(run_id, all_personas, revised_input, after_result, brief=after_brief, creative_reading=after_reading)
        return RetestResult(run_id=run_id, result=after_result, delta=delta)
    finally:
        _finalize_run_usage(run_id, tracker)
        _USAGE_TRACKER.reset(token)


# ---------------------------------------------------------------------------
# Mock mode
# ---------------------------------------------------------------------------

def _mock_brief(
    campaign: CampaignInput,
    format_constraints: FormatConstraints,
    cta_present_code: bool,
    cta_text_code: str | None,
    implied_region: str,
) -> CampaignBrief:
    full_text = _extract_campaign_text(campaign)
    ad_text = _extract_ad_text_only(campaign)
    lp_text = (campaign.landing_page or "").strip()
    full_norm = _normalize_ws(full_text)
    is_finley = "finley" in full_norm

    claims: list[BriefClaim] = []
    if is_finley:
        candidates = [
            ("c1", "institutional-grade AI algorithms to auto-optimize your portfolio 24/7", "superlative", False),
            ("c2", "Join 50,000+ smart investors building generational wealth today", "social_proof", False),
            ("c3", "get a free $50 bonus!", "price", False),
            ("c4", "Sign up in 60 seconds", "factual", True),
        ]
        for cid, txt, ctype, ver in candidates:
            if _normalize_ws(txt) in full_norm:
                claims.append(BriefClaim(id=cid, text=txt, type=ctype, verifiable_in_text=ver))
    if not claims and ad_text.strip():
        snippet = _trim_words(ad_text, 12)
        claims.append(BriefClaim(id="c1", text=snippet, type="factual", verifiable_in_text=_has_numbers_or_currency(snippet)))

    present: list[BriefVocabulary] = []
    if cta_present_code:
        present.append("cta")
    if "$" in full_text or "free" in full_norm or "fee" in full_norm:
        present.append("price")
    if "terms" in full_norm:
        present.append("terms")
    if "risk" in full_norm:
        present.append("disclaimer")
    if is_finley or "brand" in full_norm:
        present.append("brand")

    expected: list[BriefVocabulary] = ["price", "terms", "proof", "cta", "guarantee"]
    missing: list[BriefVocabulary] = [el for el in expected if el not in present]

    conflicts: list[AdVsLandingConflict] = []
    if lp_text and "bonus" in _normalize_ws(ad_text) and "terms apply to promotional bonus" in _normalize_ws(lp_text):
        conflicts.append(
            AdVsLandingConflict(
                ad_quote="get a free $50 bonus!",
                landing_quote="Terms apply to promotional bonus.",
                issue="Ad promises a free $50 bonus while landing page adds unspecified terms.",
            )
        )

    offer = (
        "Automated portfolio optimization app with a $50 signup bonus"
        if is_finley
        else _trim_words(ad_text or campaign.campaign_objective, 20)
    )
    return CampaignBrief(
        offer=offer,
        objective_restated=campaign.campaign_objective,
        tone="Confident, promotional, urgent" if is_finley else "Direct, promotional",
        cta=BriefCTA(text=cta_text_code or ("Download now" if is_finley else None), present=cta_present_code or is_finley),
        claims=claims,
        present_elements=present,
        missing_elements=missing,
        ad_vs_landing_conflicts=conflicts,
        format_constraints=format_constraints,
        implied_region=implied_region,
    )

def _mock_generate_personas(
    audience_text: str,
    campaign: CampaignInput,
    assigned_bands: list[str] | None = None,
    primary_region: str = "US",
    light_mode: bool = False,
) -> list[Persona]:
    bands = assigned_bands or ["24-27", "24-27", "28-31", "28-31", "32-35", "32-35"]
    audience_personas = [
        Persona(
            id="audience_maya",
            name="Maya Chen",
            kind="audience",
            description=f"First-time/novice buyer ({audience_text}) needing plain language and clear pricing.",
            age=age_band_midpoint(bands[0]),
            age_band=bands[0],
            segment_tags=["Novice", "Budget-conscious", "Mobile-first"],
            situation=f"Scrolling {campaign.platform.replace('_', ' ')} during a 5-minute coffee break",
            device="iPhone 15",
            mood="Curious, time-pressed",
            prior_experience="None with this category; first-time evaluator",
            motivation=f"Achieve: {campaign.campaign_objective or 'solve workflow friction'}",
            skepticism_trigger="Vague promises without concrete proof or upfront price",
            language_region=f"English ({primary_region})",
        ),
        Persona(
            id="audience_david",
            name="David Okafor",
            kind="audience",
            description=f"Decision-maker in ({audience_text}) looking for clear ROI before clicking.",
            age=age_band_midpoint(bands[1]),
            age_band=bands[1],
            segment_tags=["Experienced", "ROI-focused", "Desktop"],
            situation=f"Checking {campaign.platform.replace('_', ' ')} between meetings",
            device="MacBook Pro",
            mood="Analytical, focused",
            prior_experience="Currently paying for an older category tool",
            motivation="Reduce wasted spend and get clear outcomes",
            skepticism_trigger="Missing pricing or unclear target fit",
            language_region=f"English ({primary_region})",
        ),
        Persona(
            id="audience_sofia",
            name="Sofia Alvarez",
            kind="audience",
            description=f"Hands-on practitioner in ({audience_text}) who wants immediate clarity.",
            age=age_band_midpoint(bands[2]),
            age_band=bands[2],
            segment_tags=["Mid-experience", "Low-patience", "Android"],
            situation="Browsing on the train home after work",
            device="Android phone",
            mood="Tired, impatient with fluff",
            prior_experience="Follows category creators but rarely clicks ads",
            motivation="Spot something genuinely useful in under 3 seconds",
            skepticism_trigger="Generic buzzwords and stock-sounding claims",
            language_region=f"English / Spanish bilingual ({primary_region})",
        ),
        Persona(
            id="audience_liam",
            name="Liam Patel",
            kind="audience",
            description=f"Early adopter in ({audience_text}) comparing modern alternatives.",
            age=age_band_midpoint(bands[3]),
            age_band=bands[3],
            segment_tags=["Tech-savvy", "Detail-oriented", "Premium-tolerant"],
            situation="Late-night browsing while researching solutions",
            device="iPad / Mobile",
            mood="Exploratory, detail-oriented",
            prior_experience="Reads reviews and landing pages closely",
            motivation="Verify whether the offer actually matches the headline",
            skepticism_trigger="Headline-to-landing-page mismatch",
            language_region=f"English ({primary_region})",
        ),
        Persona(
            id="audience_priya",
            name="Priya Nair",
            kind="audience",
            description=f"Value-focused buyer in ({audience_text}) comparing free vs paid options.",
            age=age_band_midpoint(bands[4]),
            age_band=bands[4],
            segment_tags=["Price-sensitive", "Low-tech", "Mobile"],
            situation="Checking feed on lunch break",
            device="Mid-range Android",
            mood="Guarded, cost-conscious",
            prior_experience="Burned by hidden subscription fees before",
            motivation="Know total cost upfront before investing time",
            skepticism_trigger="Missing price or 'free' without clear terms",
            language_region=f"English ({primary_region})",
        ),
        Persona(
            id="audience_oliver",
            name="Oliver Bennett",
            kind="audience",
            description=f"Cross-market reader in ({audience_text}) checking regional availability.",
            age=age_band_midpoint(bands[5]),
            age_band=bands[5],
            segment_tags=["Cross-region", "Tech-savvy", "Desktop"],
            region_note=f"Different region (UK) vs primary {primary_region}",
            situation="Browsing at work between tasks",
            device="Windows laptop",
            mood="Pragmatic, skeptical of regional fit",
            prior_experience="Uses similar tools locally",
            motivation="Confirm whether it works in their region and currency",
            skepticism_trigger="Missing regional availability or currency clarity",
            language_region="English (UK)",
        ),
    ]
    off_target = Persona(
        id="off_target",
        name="Harold Jenkins (Off-target)",
        kind="off_target",
        description=(
            f"Retiree outside '{audience_text}' who stumbled on the ad in his feed and "
            "reads the copy literally with zero category context."
        ),
        age=68,
        age_band="65+",
        segment_tags=["Off-target", "Low-tech"],
        situation="Scrolling feed in the evening while watching TV",
        device="iPad",
        mood="Relaxed, easily confused by tech/insider phrasing",
        prior_experience="None in this category",
        motivation="Only clicks if it clearly explains what it is in plain English",
        skepticism_trigger="Insider jargon or unclear who this is even for",
        language_region=f"English ({primary_region})",
    )
    if light_mode:
        return [audience_personas[0], audience_personas[-1], FIXED_CONTRAST_PERSONAS[0], off_target]
    contrast = list(FIXED_CONTRAST_PERSONAS) + [build_language_lens_persona(audience_text)]
    return audience_personas + contrast + [off_target]


def _pick_mock_evidence(campaign: CampaignInput) -> str:
    text = _extract_campaign_text(campaign).strip()
    if not text:
        return ""
    words = text.split()
    return " ".join(words[: min(6, len(words))])


def _mock_reactions(campaign: CampaignInput, personas: list[Persona]) -> list[PersonaReaction]:
    out = []
    has_lp = bool(campaign.landing_page or campaign.landing_page_image)
    ad_str = json.dumps(campaign.advertisement_content).lower()
    has_price = "$" in ad_str or "free" in ad_str or "price" in ad_str
    has_proof = any(ch.isdigit() for ch in ad_str)
    snippet = _pick_mock_evidence(campaign)
    snippet_token = next((w for w in re.findall(r"[a-zA-Z]{4,}", snippet)), "product")

    for i, p in enumerate(personas):
        raw_flags: list[dict[str, str]] = []
        would_stop = i % 2 == 0 or p.kind == "audience"
        would_continue = p.kind == "audience" and (i % 3 != 2)
        trust_level: str = "high" if (p.kind == "audience" and has_proof) else "medium"
        stop_likelihood = 7 if would_stop else 3
        continue_likelihood = 7 if would_continue else 3
        trust_score = 7 if trust_level == "high" else 5
        objective_fit = 7 if would_continue else 4
        clarity_score = 7 if p.kind == "audience" else 5

        if p.id == "claim_skeptic" and not has_proof:
            reaction_text = "Lots of broad promises without concrete numbers or methodology—why should I believe this works?"
            raw_flags = [{"issue": "Missing verifiable proof or numbers", "issue_type": "missing_element", "evidence": ""}]
            would_continue = False
            trust_level = "low"
            trust_score, continue_likelihood, objective_fit = 3, 2, 3
        elif p.id == "competitor_loyalist":
            reaction_text = "I already use a tool for this; the ad doesn't explain why switching is worth the hassle."
            raw_flags = [{"issue": "Missing differentiation vs existing alternatives", "issue_type": "missing_element", "evidence": ""}]
            would_continue = False
            trust_level = "medium"
            trust_score, continue_likelihood, objective_fit = 5, 3, 4
        elif p.kind == "off_target":
            reaction_text = "I'm not sure who this is for—the phrasing feels aimed at insiders and doesn't explain the basics."
            raw_flags = [{"issue": f"Unclear {snippet_token} target fit", "issue_type": "quoted", "evidence": snippet}]
            would_stop = False
            would_continue = False
            trust_level = "low"
            stop_likelihood, continue_likelihood, trust_score, objective_fit, clarity_score = 2, 1, 3, 2, 3
        elif campaign.ad_format == "email":
            reaction_text = "The subject caught my eye in my inbox, though the body needs a clearer next step."
            raw_flags = [{"issue": "Missing clear CTA in email body", "issue_type": "missing_element", "evidence": ""}]
        elif campaign.ad_format == "video":
            reaction_text = "Watched muted in feed—first 3 seconds hook okay, captions carry the message."
            raw_flags = [{"issue": f"Check {snippet_token} pacing in captions", "issue_type": "quoted", "evidence": snippet}]
        else:
            if not has_price and i % 2 == 1:
                raw_flags = [{"issue": "Missing upfront pricing", "issue_type": "missing_element", "evidence": ""}]
                trust_score = 4
            else:
                raw_flags = [{"issue": f"Wants clearer {snippet_token} proof", "issue_type": "quoted", "evidence": snippet}]
            reaction_text = f"In {campaign.platform.replace('_', ' ')}, the main hook lands, though {'the landing page needs tighter alignment' if has_lp else 'I want clearer proof before clicking'}."
            if p.kind == "audience":
                stop_likelihood = max(4, min(9, 8 - (i % 3)))
                continue_likelihood = max(3, min(9, 7 - (i % 4)))
                trust_score = max(3, min(9, (8 if has_proof else 6) - (i % 3)))
                objective_fit = max(3, min(9, 7 - (i % 3)))
                clarity_score = max(4, min(9, 8 - (i % 3)))

        flags_str, flag_details, _ = verify_reaction_flags(raw_flags, campaign, persona_id=p.id)
        out.append(
            PersonaReaction(
                persona_id=p.id,
                persona_name=p.name,
                kind=p.kind,
                first_read=f"Interprets {campaign.ad_format} on {campaign.platform} as an offer for {campaign.campaign_objective or 'this product'}.",
                reaction=_strip_stray_label_lines(reaction_text),
                flags=flags_str,
                flag_details=flag_details,
                would_stop=would_stop,
                would_continue=would_continue,
                trust_level=trust_level,  # type: ignore[arg-type]
                stop_likelihood=stop_likelihood,
                continue_likelihood=continue_likelihood,
                trust_score=trust_score,
                objective_fit=objective_fit,
                clarity_score=clarity_score,
                would_open=(i % 2 == 0) if campaign.ad_format == "email" else None,
                search_competitor_note="Needs stronger numeric differentiation vs top 3 search results." if campaign.ad_format == "search_ad" else None,
            )
        )
    return out


def _mock_clusters(
    reactions: list[PersonaReaction],
    brief: CampaignBrief | None = None,
) -> tuple[list[ConfusionCluster], list[DisagreementPoint]]:
    raised_price = [r.persona_id for r in reactions if "pricing" in " ".join(r.flags).lower()] or [reactions[0].persona_id]
    raised_proof = [r.persona_id for r in reactions if "proof" in " ".join(r.flags).lower() or "claim" in " ".join(r.flags).lower()] or [reactions[-1].persona_id]
    price_claim_ids = [c.id for c in (brief.claims if brief else []) if c.type == "price"][:2]
    proof_claim_ids = [c.id for c in (brief.claims if brief else []) if c.type in ("superlative", "social_proof", "factual")][:2]
    clusters = [
        ConfusionCluster(
            label="Hidden or unclear pricing",
            description="Price-sensitive and analytical readers cannot tell what this costs upfront.",
            raised_by=raised_price,
            severity="high",
            claim_ids=price_claim_ids,
        ),
        ConfusionCluster(
            label="Unbacked claims",
            description="Key benefits lack concrete numbers, proof, or differentiation from alternatives.",
            raised_by=raised_proof,
            severity="medium",
            claim_ids=proof_claim_ids,
        ),
    ]
    disagreements = []
    if len(reactions) >= 2:
        disagreements.append(
            DisagreementPoint(
                topic="Hook clarity vs. skepticism",
                positions={
                    reactions[0].persona_id: "Found the opening hook relevant enough to pause.",
                    reactions[-1].persona_id: "Did not understand who the offer is actually for.",
                },
            )
        )
    return clusters, disagreements


def _mock_strengths(reactions: list[PersonaReaction]) -> list[StrengthPoint]:
    noticed = [r.persona_id for r in reactions if r.would_stop][:3]
    return [
        StrengthPoint(
            element="Opening hook framing",
            why_it_works="Target audience personas immediately recognized the problem space in-feed.",
            personas_who_noticed=noticed,
            keep_note="Keep the core problem framing when tightening pricing and proof.",
        )
    ]


def _mock_scores(
    reactions: list[PersonaReaction],
    clusters: list[ConfusionCluster],
    campaign_objective: str = "",
) -> list[DimensionScore]:
    means = compute_dimension_means(reactions)
    obj_label = campaign_objective or "stated objective"
    return [
        DimensionScore(dimension="Message Clarity", score=means.get("Message Clarity", 6.0), reason="Mean of audience persona clarity ratings."),
        DimensionScore(dimension="Value Proposition", score=6.0, reason="Benefit is clear to Maya Chen, though differentiation could be sharper."),
        DimensionScore(dimension="Freedom from confusion", score=means.get("Freedom from confusion", 5.0), reason="Mean of audience persona clarity adjusted for flagged confusion points."),
        DimensionScore(dimension="Accessibility", score=7.0, reason="Audience readers followed the main point with minimal friction."),
        DimensionScore(dimension="Claim Evidence", score=4.0, reason="Audience personas want more concrete numbers or verifiable proof."),
        DimensionScore(dimension="Attention", score=means.get("Attention", 6.0), reason="Mean of audience persona scroll-stop ratings."),
        DimensionScore(dimension="Objective Fit", score=means.get("Objective Fit", 6.0), reason=f"Mean of audience persona fit ratings for '{obj_label}'."),
        DimensionScore(dimension="Trust", score=means.get("Trust", 5.0), reason="Mean of audience persona trust ratings."),
    ]


def _mock_rewrite(
    campaign: CampaignInput,
    issues: list[DiagnosedIssue],
    brief: CampaignBrief | None,
    strengths: list[StrengthPoint],
    mode: Literal["text_rewrite", "direction_notes"],
    original_words: int,
) -> RewriteResult:
    ad_text = _extract_ad_text_only(campaign).strip()
    lp_text = (campaign.landing_page or "").strip()
    is_finley = "finley" in ad_text.lower()
    preserved = [s.element for s in strengths]

    iss1 = issues[0].issue_id if len(issues) > 0 else "iss_1"
    iss2 = issues[1].issue_id if len(issues) > 1 else iss1
    iss3 = issues[2].issue_id if len(issues) > 2 else iss1

    if mode == "direction_notes":
        changelog = [
            ChangelogEntry(
                issue_id=iss1,
                location="Visual hierarchy",
                change_type="add",
                before="Current visual layout",
                after="Surface transparent pricing ([price/mo]) near the primary headline.",
                why="Readers need upfront cost clarity before engaging.",
                expected_effect="Reduces fee skepticism and raises continue rate.",
                effort="medium",
            ),
            ChangelogEntry(
                issue_id=iss2,
                location="CTA / Proof overlay",
                change_type="replace",
                before="Broad benefit callout",
                after="Add one concrete proof metric ([verified metric]) next to the CTA.",
                why="Gives skeptical scrollers a specific reason to trust.",
                expected_effect="Improves Claim Evidence and trust.",
                effort="low",
            ),
        ]
        return RewriteResult(
            mode="direction_notes",
            revised_ad_copy=None,
            revised_landing_copy=None,
            changelog=changelog,
            preserved=preserved,
            needs_real_data=["[price/mo]", "[verified metric]"],
            budget=RewriteBudget(original_words=original_words, revised_words=0),
        )

    if is_finley and "institutional-grade AI algorithms" in ad_text:
        revised_ad = (
            "Stop letting inflation eat your paycheck. Finley helps you grow your savings with "
            "[rebalancing method] — [annual fee]% annual fee, [minimum deposit] minimum. "
            "Join [verified user count] investors. Download now and get a $50 bonus ([bonus terms])."
        )
        revised_lp = (
            "Welcome to Finley — Wealth on Autopilot.\n\n"
            "Sign up in 60 seconds. [annual fee]% annual fee, [minimum deposit] minimum, withdraw anytime. "
            "No finance degree required. Bonus terms: [bonus terms]. Investing involves risk."
            if lp_text
            else None
        )
        changelog = [
            ChangelogEntry(
                issue_id=iss2,
                location="Body claim",
                change_type="replace",
                before="institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort",
                after="helps you grow your savings with [rebalancing method]",
                why="Replaces unverified AI hype with concrete mechanics placeholder.",
                expected_effect="Reduces claim skepticism among analytical readers.",
                effort="low",
            ),
            ChangelogEntry(
                issue_id=iss1,
                location="Pricing",
                change_type="add",
                before="Join 50,000+ smart investors building generational wealth today.",
                after="[annual fee]% annual fee, [minimum deposit] minimum. Join [verified user count] investors.",
                why="Surfaces upfront fee and minimum deposit before click.",
                expected_effect="Eliminates hidden-fee suspicion.",
                effort="medium",
            ),
            ChangelogEntry(
                issue_id=iss3,
                location="Bonus CTA",
                change_type="replace",
                before="get a free $50 bonus!",
                after="get a $50 bonus ([bonus terms]).",
                why="Resolves ad-vs-landing-page conflict on bonus conditions.",
                expected_effect="Improves trust and landing page alignment.",
                effort="low",
            ),
        ]
        needs = ["[rebalancing method]", "[annual fee]", "[minimum deposit]", "[verified user count]", "[bonus terms]"]
    else:
        first_sentence = ad_text.split(".")[0].strip() if ad_text else "Your offer"
        revised_ad = f"{ad_text} ([price/mo], [key proof metric]).".strip()
        revised_lp = f"{lp_text}\n\nPricing: [price/mo]. Terms: [key terms]." if lp_text else None
        changelog = [
            ChangelogEntry(
                issue_id=iss1,
                location="Ad body",
                change_type="add",
                before=first_sentence,
                after=f"{first_sentence} ([price/mo], [key proof metric])",
                why="Adds upfront pricing and proof while keeping the opening hook.",
                expected_effect="Reduces price and proof friction.",
                effort="low",
            )
        ]
        needs = ["[price/mo]", "[key proof metric]"] + (["[key terms]"] if lp_text else [])

    return RewriteResult(
        mode="text_rewrite",
        revised_ad_copy=revised_ad,
        revised_landing_copy=revised_lp,
        changelog=changelog,
        preserved=preserved,
        needs_real_data=needs,
        budget=RewriteBudget(original_words=original_words, revised_words=len(revised_ad.split())),
    )


def _mock_match_clusters(
    before_clusters: list[ConfusionCluster],
    after_clusters: list[ConfusionCluster],
) -> list[ClusterChange]:
    before_labels = {c.label for c in before_clusters}
    after_labels = {c.label for c in after_clusters}
    changes: list[ClusterChange] = []
    for c in before_clusters:
        if c.label not in after_labels:
            changes.append(
                ClusterChange(
                    label=c.label,
                    status="resolved",
                    matched_with=None,
                    reason="No longer flagged by personas after the revision.",
                )
            )
    for c in after_clusters:
        if c.label in before_labels:
            changes.append(
                ClusterChange(
                    label=c.label,
                    status="persisting",
                    matched_with=c.label,
                    reason="Still surfaced in persona flags after the revision.",
                )
            )
        else:
            changes.append(
                ClusterChange(
                    label=c.label,
                    status="new",
                    matched_with=None,
                    reason="New issue surfaced by personas on the revised copy.",
                )
            )
    return changes
