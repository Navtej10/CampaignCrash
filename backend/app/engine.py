import asyncio
import json
import logging
import re
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal
from pydantic import BaseModel, Field

from app import prompts
from app.config import GROQ_API_KEY, CAMPAIGNCRASH_MODEL, MOCK_MODE
from app.models import (
    AgeGroupBreakdown,
    CampaignInput,
    ClusterChange,
    ConfusionCluster,
    CrashTestResult,
    DimensionScore,
    DisagreementPoint,
    FixSuggestion,
    HeadlineDelta,
    HeadlineMetrics,
    Persona,
    PersonaReaction,
    ReactionFlag,
    RetestDelta,
    RetestResult,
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

logger = logging.getLogger(__name__)

if not MOCK_MODE:
    import groq

    _client = groq.Groq(api_key=GROQ_API_KEY)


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
) -> None:
    _prune_run_store()
    _RUN_STORE[run_id] = {
        "personas": personas,
        "campaign": campaign,
        "result": result,
        "reactions": reactions if reactions is not None else (result.reactions if result else []),
        "created_at": time.time(),
    }


def get_run(run_id: str) -> dict[str, Any] | None:
    _prune_run_store()
    return _RUN_STORE.get(run_id)


# ---------------------------------------------------------------------------
# Tool schemas for structured LLM outputs
# ---------------------------------------------------------------------------

class GeneratedAudienceBatchResult(BaseModel):
    audience_personas: list[Persona] = Field(..., description="Exactly 2 distinct audience-derived personas")


class GeneratedOffTargetResult(BaseModel):
    off_target_persona: Persona = Field(..., description="Exactly 1 off-target persona")


class ReactionFlagInput(BaseModel):
    issue: str = Field(..., description="Specific issue this persona noticed")
    issue_type: Literal["quoted", "missing_element"] = Field(
        default="quoted", description="quoted | missing_element"
    )
    evidence: str = Field(default="", description="Exact quote (max 15 words) from ad/landing page, or '' if missing_element")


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


class ClusterMatchResult(BaseModel):
    changes: list[ClusterChange]


def _create_with_retry(kwargs: dict, max_attempts: int = 4):
    for attempt in range(max_attempts):
        try:
            return _client.chat.completions.create(**kwargs)
        except groq.RateLimitError as e:
            if attempt == max_attempts - 1:
                raise
            response = getattr(e, "response", None)
            retry_after = response.headers.get("retry-after") if response else None
            time.sleep(float(retry_after) if retry_after else 5 * 2**attempt)
        except groq.BadRequestError as e:
            if "tool_use_failed" not in str(e) or attempt == max_attempts - 1:
                raise
            time.sleep(1.0)


def _to_groq_user_content(user: Any) -> Any:
    if not isinstance(user, list):
        return user
    groq_user_content = []
    for item in user:
        if item["type"] == "text":
            groq_user_content.append({"type": "text", "text": item["text"]})
        elif item["type"] == "image":
            mime_type = item["source"]["media_type"]
            base64_data = item["source"]["data"]
            groq_user_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{base64_data}"},
            })
    return groq_user_content


def _call_json_fallback(sys_prompt: str, user: Any, schema: dict, max_tokens: int) -> dict:
    system = (
        sys_prompt
        + "\n\nReturn ONLY one JSON object matching this schema. No prose, no markdown fences:\n"
        + json.dumps(schema)
    )
    kwargs: dict[str, Any] = {
        "model": CAMPAIGNCRASH_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": _to_groq_user_content(user)},
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": min(max_tokens, 700),
        "temperature": 0.2,
    }
    if "qwen3" in CAMPAIGNCRASH_MODEL.lower():
        kwargs["reasoning_effort"] = "none"

    resp = _create_with_retry(kwargs)
    choice = resp.choices[0]
    if choice.finish_reason == "length":
        raise RuntimeError("Model output was cut off. Reduce output size or raise max_tokens.")
    return json.loads(choice.message.content)


def _call_tool(
    system: str,
    user: Any,
    schema: dict,
    tool_name: str,
    max_tokens: int = 700,
    temperature: float | None = 0.3,
) -> dict:
    user_msg = _to_groq_user_content(user)

    kwargs: dict[str, Any] = {
        "model": CAMPAIGNCRASH_MODEL,
        "max_tokens": min(max_tokens, 700),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        "tools": [{
            "type": "function",
            "function": {
                "name": tool_name,
                "description": f"Output for {tool_name}",
                "parameters": schema,
            },
        }],
        "tool_choice": {"type": "function", "function": {"name": tool_name}},
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    if "qwen3" in CAMPAIGNCRASH_MODEL.lower():
        kwargs["reasoning_effort"] = "none"

    try:
        response = _create_with_retry(kwargs)
    except groq.BadRequestError as e:
        if "tool_use_failed" in str(e):
            return _call_json_fallback(system, user, schema, kwargs.get("max_tokens", 700))
        raise

    tool_calls = response.choices[0].message.tool_calls
    if tool_calls:
        for tool_call in tool_calls:
            if tool_call.function.name == tool_name:
                return json.loads(tool_call.function.arguments)

    raise RuntimeError(f"Model failed to return tool use for {tool_name}")


# ---------------------------------------------------------------------------
# Stage 1: Persona generation
# ---------------------------------------------------------------------------

def _extract_campaign_text(campaign: CampaignInput) -> str:
    """Collect all human-readable text from advertisement_content and landing_page."""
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
                if k in ("image", "images", "image_media_type"):
                    continue
                _collect(v)

    _collect(campaign.advertisement_content)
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


def generate_personas_with_meta(campaign: CampaignInput) -> tuple[list[Persona], str | None, list[str]]:
    """Generate 6 audience-derived personas + 1 off_target + 3 contrast personas, plus assumptions."""
    audience_text = (campaign.target_audience or "").strip()
    ad_text = _extract_campaign_text(campaign)
    age_bands, audience_assumption = derive_age_bands(
        audience_text, ad_text=ad_text, objective=campaign.campaign_objective
    )
    primary_region, region_assumption = infer_primary_region(ad_text, audience_text)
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
        roster = _mock_generate_personas(audience_text, campaign, assigned_bands, primary_region)
    else:
        audience_personas: list[Persona] = []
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

def _build_user_message(campaign: CampaignInput, text_prompt: str) -> list[dict] | str:
    msg = []

    if campaign.ad_format == "single_image":
        content = campaign.advertisement_content
        if content.get("image"):
            msg.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": content.get("image_media_type", "image/png"),
                    "data": content["image"],
                },
            })
    elif campaign.ad_format == "carousel":
        content = campaign.advertisement_content
        for img in content.get("images", []):
            if img:
                msg.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": content.get("image_media_type", "image/png"),
                        "data": img,
                    },
                })
    elif campaign.ad_format == "video":
        upload_id = campaign.advertisement_content.get("upload_id")
        import glob
        import os
        import base64
        from app.video import extract_frames, transcribe_audio, get_video_metadata

        temp_dir = os.path.join(os.getcwd(), "temp_videos")
        video_files = glob.glob(os.path.join(temp_dir, f"{upload_id}_*")) if upload_id else []
        if video_files:
            video_path = video_files[0]
            frames = extract_frames(video_path, interval_seconds=1.0)
            transcript = transcribe_audio(video_path)
            meta = get_video_metadata(video_path)

            for i, frame in enumerate(frames):
                msg.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": base64.b64encode(frame).decode("utf-8"),
                    },
                })
                msg.append({"type": "text", "text": f"Frame at ~{i}s"})

            text_prompt += f"\n\nVideo Metadata: {meta}\nTranscript: {transcript}\nPlatform Context: {campaign.platform}"

    if campaign.landing_page_image:
        msg.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": campaign.landing_page_image_media_type,
                "data": campaign.landing_page_image,
            },
        })

    if msg:
        msg.append({"type": "text", "text": text_prompt})
        return msg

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


def _format_ad_content_for_prompt(campaign: CampaignInput) -> str:
    content_copy = campaign.advertisement_content.copy()
    if "image" in content_copy:
        content_copy["image"] = "[ATTACHED_IMAGE]"
    if "images" in content_copy:
        content_copy["images"] = ["[ATTACHED_IMAGE]"] * len(content_copy["images"])
    return json.dumps(content_copy, indent=2)


def _build_reaction_prompt(campaign: CampaignInput, persona: Persona, ad_text: str) -> str:
    has_lp = bool(campaign.landing_page or campaign.landing_page_image)
    if has_lp:
        lp_section = "--- LANDING PAGE ---\n" + (campaign.landing_page or "(See attached image)")
        flags_inst = "a short list of specific things that confused you, felt hidden, or didn't match between the ad and the landing page"
    else:
        lp_section = "No landing page was provided — react to the ad on its own; don't assume or invent what happens after a click."
        flags_inst = "a short list of specific things that confused you, felt hidden, or didn't make sense in the ad"

    platform_ctx = PLATFORM_CONTEXT.get(campaign.platform, PLATFORM_CONTEXT["other"])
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
) -> tuple[list[str], list[ReactionFlag], int]:
    """Verify each flag against campaign text:
    - missing_element: no quote required, kept as verified.
    - quoted: requires evidence in campaign text AND >=1 shared non-stopword token (len>=4)
      between issue and evidence; otherwise marked unverified (dropped if other verified flags exist,
      or kept as single unverified flag).
    """
    campaign_norm = _normalize_ws(_extract_campaign_text(campaign))
    verified: list[ReactionFlag] = []
    unverified_candidates: list[ReactionFlag] = []

    for item in raw_flags:
        if isinstance(item, ReactionFlag):
            issue = item.issue.strip()
            issue_type = item.issue_type
            evidence = item.evidence.strip()
        elif isinstance(item, dict):
            issue = str(item.get("issue", "")).strip()
            raw_type = str(item.get("issue_type", "quoted")).strip().lower()
            issue_type = "missing_element" if raw_type == "missing_element" else "quoted"
            evidence = str(item.get("evidence", "")).strip()
        else:
            issue = str(item).strip()
            issue_type = "missing_element" if issue.lower().startswith("missing") else "quoted"
            evidence = ""
        if not issue:
            continue

        if issue_type == "missing_element":
            verified.append(
                ReactionFlag(issue=issue, issue_type="missing_element", evidence="", unverified=False)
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
                ReactionFlag(issue=issue, issue_type="quoted", evidence=evidence, unverified=False)
            )
        else:
            unverified_candidates.append(
                ReactionFlag(issue=issue, issue_type="quoted", evidence=evidence, unverified=True)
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


def _react_single_persona(campaign: CampaignInput, persona: Persona, sys_prompt: str, ad_text: str) -> PersonaReaction:
    text_prompt = _build_reaction_prompt(campaign, persona, ad_text)
    user = _build_user_message(campaign, text_prompt)
    data = _call_tool(sys_prompt, user, ReactionResult.model_json_schema(), "reaction_result")
    trust = str(data.get("trust_level", "medium")).lower()
    if trust not in ("low", "medium", "high"):
        trust = "medium"
    flags_str, flag_details, _ = verify_reaction_flags(data.get("flags", []), campaign, persona_id=persona.id)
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


def generate_reactions(campaign: CampaignInput, personas: list[Persona]) -> list[PersonaReaction]:
    if MOCK_MODE:
        return _mock_reactions(campaign, personas)

    sys_prompt = _get_sys_prompt(campaign.ad_format)
    ad_text = _format_ad_content_for_prompt(campaign)
    return [_react_single_persona(campaign, p, sys_prompt, ad_text) for p in personas]


async def generate_reactions_stream(campaign: CampaignInput, personas: list[Persona]):
    if MOCK_MODE:
        for r in _mock_reactions(campaign, personas):
            yield r
            await asyncio.sleep(0.25)
        return

    sys_prompt = _get_sys_prompt(campaign.ad_format)
    ad_text = _format_ad_content_for_prompt(campaign)
    for p in personas:
        yield await asyncio.to_thread(_react_single_persona, campaign, p, sys_prompt, ad_text)


# ---------------------------------------------------------------------------
# Stage 3a & 3b: Clustering & Strengths (parallel)
# ---------------------------------------------------------------------------

def cluster_confusion(reactions: list[PersonaReaction]) -> tuple[list[ConfusionCluster], list[DisagreementPoint]]:
    if MOCK_MODE:
        return _mock_clusters(reactions)

    reactions_json = json.dumps([r.model_dump() for r in reactions], indent=2)
    user = prompts.CLUSTER_USER_TEMPLATE.format(reactions_json=reactions_json)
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


def score_dimensions(
    reactions: list[PersonaReaction],
    clusters: list[ConfusionCluster],
    campaign_objective: str = "",
) -> list[DimensionScore]:
    code_means = compute_dimension_means(reactions)
    if MOCK_MODE:
        return _mock_scores(reactions, clusters, campaign_objective)

    user = prompts.SCORING_USER_TEMPLATE.format(
        campaign_objective=campaign_objective or "Not specified",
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
        parts = re.split(r"(\[[^\]]+\])", fix.suggestion)
        out_parts: list[str] = []

        for part in parts:
            if not part:
                continue
            if part.startswith("[") and part.endswith("]"):
                if part not in placeholders:
                    placeholders.append(part)
                out_parts.append(part)
                continue

            # Replace ungrounded prices/percentages/years/numbers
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

            # Replace ungrounded product-capability verbs/nouns
            def _replace_capability(match: re.Match[str]) -> str:
                word = match.group(0)
                if word.lower() in _CAPABILITY_TERMS and not _word_in_origin(word.lower(), orig_words_lower):
                    ph = "[product capability]"
                    if ph not in placeholders:
                        placeholders.append(ph)
                    return ph
                return word

            part_caps = re.sub(r"\b[A-Za-z]{2,}\b", _replace_capability, part_nums)

            # Replace ungrounded capitalized proper nouns (not sentence-initial)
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

        deduped = list(dict.fromkeys(placeholders))
        sanitized.append(
            fix.model_copy(update={"suggestion": "".join(out_parts), "needs_real_data": deduped})
        )
    return sanitized


def suggest_fixes(campaign: CampaignInput, clusters: list[ConfusionCluster]) -> list[FixSuggestion]:
    if MOCK_MODE:
        return sanitize_fix_suggestions(_mock_fixes(clusters), campaign)

    relevant = [c for c in clusters if c.severity in ("medium", "high")]
    if not relevant:
        return []

    ad_text = _format_ad_content_for_prompt(campaign)
    user = prompts.FIX_USER_TEMPLATE.format(
        clusters_json=json.dumps([c.model_dump() for c in relevant], indent=2),
        advertisement=ad_text,
        landing_page=campaign.landing_page or "(No landing page)",
    )
    data = _call_tool(prompts.FIX_SYSTEM, user, FixesResult.model_json_schema(), "fixes_result", max_tokens=700)
    raw_fixes = [FixSuggestion(**f) for f in data.get("fixes", [])]
    return sanitize_fix_suggestions(raw_fixes, campaign)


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
) -> CrashTestResult:
    reactions = generate_reactions(campaign, personas)
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_clusters = pool.submit(cluster_confusion, reactions)
        f_strengths = pool.submit(identify_strengths, reactions)
        clusters, disagreements = f_clusters.result()
        strengths = f_strengths.result()

    audience_reactions = _audience_only_reactions(reactions, personas) or reactions
    headline_metrics = compute_headline_metrics(reactions, personas)
    age_group_breakdown = compute_age_group_breakdown(personas, reactions, clusters)
    scores = score_dimensions(audience_reactions, clusters, campaign.campaign_objective)
    fixes = suggest_fixes(campaign, clusters)
    summary = _build_summary(clusters, reactions, personas)

    return CrashTestResult(
        run_id=run_id,
        personas=personas,
        reactions=reactions,
        confusion_clusters=clusters,
        disagreements=disagreements,
        strengths=strengths,
        headline_metrics=headline_metrics,
        scores=scores,
        fixes=fixes,
        summary=summary,
        age_group_breakdown=age_group_breakdown,
        audience_assumption=audience_assumption,
        assumptions=assumptions or [],
    )


def run_crash_test(campaign: CampaignInput) -> CrashTestResult:
    run_id = str(uuid.uuid4())
    personas, audience_assumption, assumptions = generate_personas_with_meta(campaign)
    result = _run_evaluation_with_personas(
        campaign,
        personas,
        run_id,
        audience_assumption=audience_assumption,
        assumptions=assumptions,
    )
    save_run(run_id, personas, campaign, result)
    return result


def _format_stage_error(exc: Exception) -> str:
    if not MOCK_MODE and isinstance(exc, groq.RateLimitError):
        return "Rate limit hit. Wait a minute and retry, or switch model."
    return str(exc)


async def _stream_analysis_stages(
    run_id: str,
    campaign: CampaignInput,
    personas: list[Persona],
    reactions: list[PersonaReaction],
    audience_assumption: str | None = None,
    assumptions: list[str] | None = None,
):
    clusters: list[ConfusionCluster] = []
    disagreements: list[DisagreementPoint] = []
    strengths: list[StrengthPoint] = []
    scores: list[DimensionScore] = []
    fixes: list[FixSuggestion] = []

    cluster_res, strengths_res = await asyncio.gather(
        asyncio.to_thread(cluster_confusion, reactions),
        asyncio.to_thread(identify_strengths, reactions),
        return_exceptions=True,
    )

    if isinstance(cluster_res, Exception):
        yield {
            "type": "stage_error",
            "stage": "clustering",
            "message": _format_stage_error(cluster_res),
        }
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
        yield {
            "type": "stage_error",
            "stage": "strengths",
            "message": _format_stage_error(strengths_res),
        }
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
    try:
        scores = await asyncio.to_thread(score_dimensions, audience_reactions, clusters, campaign.campaign_objective)
        yield {"type": "scores", "data": {"scores": [s.model_dump() for s in scores]}}
    except Exception as exc:
        yield {
            "type": "stage_error",
            "stage": "scoring",
            "message": _format_stage_error(exc),
        }

    try:
        fixes = await asyncio.to_thread(suggest_fixes, campaign, clusters)
        yield {"type": "fixes", "data": {"fixes": [f.model_dump() for f in fixes]}}
    except Exception as exc:
        yield {
            "type": "stage_error",
            "stage": "fixes",
            "message": _format_stage_error(exc),
        }

    summary = _build_summary(clusters, reactions, personas)
    result = CrashTestResult(
        run_id=run_id,
        personas=personas,
        reactions=reactions,
        confusion_clusters=clusters,
        disagreements=disagreements,
        strengths=strengths,
        headline_metrics=headline_metrics,
        scores=scores,
        fixes=fixes,
        summary=summary,
        age_group_breakdown=age_group_breakdown,
        audience_assumption=audience_assumption,
        assumptions=assumptions or [],
    )
    save_run(run_id, personas, campaign, result, reactions=reactions)
    yield {"type": "done", "data": {"summary": summary, "run_id": run_id}}


async def run_crash_test_stream(campaign: CampaignInput):
    run_id = str(uuid.uuid4())
    personas, audience_assumption, assumptions = await asyncio.to_thread(generate_personas_with_meta, campaign)
    for p in personas:
        yield {"type": "persona", "data": p.model_dump()}
        if MOCK_MODE:
            await asyncio.sleep(0.08)

    reactions: list[PersonaReaction] = []
    async for reaction in generate_reactions_stream(campaign, personas):
        reactions.append(reaction)
        yield {"type": "reaction", "data": reaction.model_dump()}

    # Persist reactions immediately so analysis can be retried if any later stage fails.
    save_run(run_id, personas, campaign, result=None, reactions=reactions)

    async for event in _stream_analysis_stages(
        run_id,
        campaign,
        personas,
        reactions,
        audience_assumption=audience_assumption,
        assumptions=assumptions,
    ):
        yield event


async def retry_analysis_stream(run_id: str):
    entry = get_run(run_id)
    if not entry:
        raise KeyError(f"Run {run_id} not found or expired")

    personas: list[Persona] = entry["personas"]
    campaign: CampaignInput = entry["campaign"]
    reactions: list[PersonaReaction] = entry.get("reactions") or (
        entry["result"].reactions if entry.get("result") else []
    )
    audience_assumption = entry["result"].audience_assumption if entry.get("result") else None
    assumptions = entry["result"].assumptions if entry.get("result") else []

    async for event in _stream_analysis_stages(
        run_id,
        campaign,
        personas,
        reactions,
        audience_assumption=audience_assumption,
        assumptions=assumptions,
    ):
        yield event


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


def retest_campaign(run_id: str, revised_input: CampaignInput) -> RetestResult:
    entry = get_run(run_id)
    if not entry:
        raise KeyError(f"Run {run_id} not found or expired")

    personas: list[Persona] = entry["personas"]
    before_result: CrashTestResult = entry["result"]

    after_result = _run_evaluation_with_personas(
        revised_input,
        personas,
        run_id,
        audience_assumption=before_result.audience_assumption,
        assumptions=before_result.assumptions,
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

    bh = before_result.headline_metrics or compute_headline_metrics(before_result.reactions, personas)
    ah = after_result.headline_metrics or compute_headline_metrics(after_result.reactions, personas)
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

    cluster_changes = match_clusters(before_result.confusion_clusters, after_result.confusion_clusters)
    delta = RetestDelta(
        score_deltas=score_deltas,
        headline_delta=headline_delta,
        cluster_changes=cluster_changes,
    )

    save_run(run_id, personas, revised_input, after_result)
    return RetestResult(run_id=run_id, result=after_result, delta=delta)


# ---------------------------------------------------------------------------
# Mock mode
# ---------------------------------------------------------------------------

def _mock_generate_personas(
    audience_text: str,
    campaign: CampaignInput,
    assigned_bands: list[str] | None = None,
    primary_region: str = "US",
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


def _mock_clusters(reactions: list[PersonaReaction]) -> tuple[list[ConfusionCluster], list[DisagreementPoint]]:
    raised_price = [r.persona_id for r in reactions if "pricing" in " ".join(r.flags).lower()] or [reactions[0].persona_id]
    raised_proof = [r.persona_id for r in reactions if "proof" in " ".join(r.flags).lower() or "claim" in " ".join(r.flags).lower()] or [reactions[-1].persona_id]
    clusters = [
        ConfusionCluster(
            label="Hidden or unclear pricing",
            description="Price-sensitive and analytical readers cannot tell what this costs upfront.",
            raised_by=raised_price,
            severity="high",
        ),
        ConfusionCluster(
            label="Unbacked claims",
            description="Key benefits lack concrete numbers, proof, or differentiation from alternatives.",
            raised_by=raised_proof,
            severity="medium",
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


def _mock_fixes(clusters: list[ConfusionCluster]) -> list[FixSuggestion]:
    fixes = []
    for c in clusters:
        if c.severity in ("medium", "high"):
            if "pric" in c.label.lower():
                fixes.append(
                    FixSuggestion(
                        target="Body / Pricing line",
                        issue=c.label,
                        suggestion="Add transparent pricing (e.g., '[price/mo], cancel anytime — [trial days]-day free trial, no card required').",
                        rationale="Removes fee suspicion for price-sensitive and first-time readers.",
                        needs_real_data=["[price/mo]", "[trial days]"],
                    )
                )
            else:
                fixes.append(
                    FixSuggestion(
                        target="Headline",
                        issue=c.label,
                        suggestion="Replace broad adjectives with one concrete metric (e.g., 'Cut onboarding time by [percentage] in [timeframe]').",
                        rationale="Gives skeptical readers a verifiable reason to consider switching.",
                        needs_real_data=["[percentage]", "[timeframe]"],
                    )
                )
    return fixes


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
