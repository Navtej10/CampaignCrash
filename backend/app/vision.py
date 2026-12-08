from __future__ import annotations

import base64
import hashlib
import logging
from typing import Any

from app import prompts
from app.config import MOCK_MODE
from app.llm import LLMImage, get_llm_client
from app.models import (
    BrandPresence,
    BriefVocabulary,
    CampaignInput,
    CreativeReading,
    CreativeReadingItem,
    CreativeTextBlock,
    CTAVisual,
    DiagnosedIssue,
    ImagerySummary,
    LegibilityIssue,
    TimelineSummary,
    VisualHierarchyItem,
)

logger = logging.getLogger(__name__)

_READING_CACHE: dict[str, CreativeReading] = {}
_MAX_READING_CACHE = 128


def clear_reading_cache() -> None:
    _READING_CACHE.clear()


def collect_campaign_images(campaign: CampaignInput) -> list[LLMImage]:
    """Collect all ad and landing-page images for a single batched vision call."""
    images: list[LLMImage] = []
    content = campaign.advertisement_content or {}

    if campaign.ad_format == "single_image" and content.get("image"):
        images.append(
            LLMImage(
                data_base64=str(content["image"]),
                media_type=str(content.get("image_media_type") or "image/jpeg"),
                label="Ad image",
            )
        )
    elif campaign.ad_format == "carousel":
        raw_imgs = content.get("images") or []
        media_types = content.get("image_media_types") or []
        default_mt = str(content.get("image_media_type") or "image/jpeg")
        for idx, img_b64 in enumerate(raw_imgs):
            if img_b64:
                mt = str(media_types[idx]) if idx < len(media_types) and media_types[idx] else default_mt
                images.append(
                    LLMImage(
                        data_base64=str(img_b64),
                        media_type=mt,
                        label=f"Carousel slide {idx + 1}",
                    )
                )
    elif campaign.ad_format == "video":
        frames = content.get("frames") or []
        for idx, frame in enumerate(frames):
            if isinstance(frame, dict) and frame.get("image"):
                t_sec = float(frame.get("time_seconds", 0.0) or 0.0)
                images.append(
                    LLMImage(
                        data_base64=str(frame["image"]),
                        media_type=str(frame.get("image_media_type") or "image/jpeg"),
                        label=f"Video frame {idx + 1} at {t_sec:.1f}s",
                    )
                )

    if campaign.landing_page_images:
        for idx, item in enumerate(campaign.landing_page_images):
            images.append(
                LLMImage(
                    data_base64=item.image,
                    media_type=item.image_media_type,
                    label=f"Landing page screenshot {idx + 1}",
                )
            )
    elif campaign.landing_page_image:
        images.append(
            LLMImage(
                data_base64=campaign.landing_page_image,
                media_type=campaign.landing_page_image_media_type or "image/jpeg",
                label="Landing page screenshot 1",
            )
        )

    return images


def compute_reading_cache_key(images: list[LLMImage], ad_format: str, platform: str) -> str:
    h = hashlib.sha256()
    h.update(ad_format.encode("utf-8"))
    h.update(b"|")
    h.update(platform.encode("utf-8"))
    for img in images:
        h.update(b"|")
        h.update((img.label or "").encode("utf-8"))
        h.update(b":")
        try:
            raw_bytes = base64.b64decode(img.data_base64, validate=False)
        except Exception:
            raw_bytes = img.data_base64.encode("utf-8")
        h.update(raw_bytes)
    return h.hexdigest()


def apply_creative_reading_rules(reading: CreativeReading) -> CreativeReading:
    """Deterministic decision rules over CreativeReading (no LLM calls)."""
    reasons: list[str] = []
    blocks = reading.text_blocks or []

    if blocks:
        mean_conf = sum(b.confidence for b in blocks) / len(blocks)
        if mean_conf < 0.7:
            reasons.append(f"Average text confidence is low ({mean_conf:.2f} < 0.70).")

    for b in blocks:
        if b.role in ("cta", "price", "legal") and b.legibility == "illegible":
            reasons.append(f"{b.role.upper()} text block is illegible.")
            break

    fixed_issues: list[LegibilityIssue] = []
    for idx, issue in enumerate(reading.legibility_issues or []):
        iid = issue.id.strip() if issue.id and issue.id.strip() else f"leg_{idx + 1}"
        fixed_issues.append(issue.model_copy(update={"id": iid}))

    effective_full = (
        reading.user_edited_full_text.strip()
        if reading.user_edited_full_text and reading.user_edited_full_text.strip()
        else reading.full_text
    )

    return reading.model_copy(
        update={
            "full_text": effective_full,
            "legibility_issues": fixed_issues,
            "needs_review": bool(reasons),
            "review_reasons": reasons,
        }
    )


def effective_reading_full_text(reading: CreativeReading | None) -> str:
    if not reading:
        return ""
    if reading.user_edited_full_text and reading.user_edited_full_text.strip():
        return reading.user_edited_full_text.strip()
    return (reading.full_text or "").strip()


def format_visual_notes(reading: CreativeReading) -> str:
    """Compact visual notes block appended to canonical campaign text for personas."""
    lines: list[str] = ["--- VISUAL NOTES ---"]
    if reading.first_two_seconds:
        lines.append(f"First 2 seconds: {reading.first_two_seconds}")
    if reading.visual_hierarchy:
        vh_parts = [f"[vh_{idx + 1}] {item.element} ({item.reason})" for idx, item in enumerate(reading.visual_hierarchy[:5])]
        lines.append("Visual hierarchy: " + " -> ".join(vh_parts))
    if reading.imagery and (reading.imagery.description or reading.imagery.relation_to_text):
        lines.append(f"Imagery: {reading.imagery.description} | Relation to text: {reading.imagery.relation_to_text}")
    lines.append(
        f"Brand presence: logo_visible={reading.brand_presence.logo_visible}, "
        f"brand_name={reading.brand_presence.brand_name_text or 'none'}, "
        f"prominence={reading.brand_presence.prominence}"
    )
    lines.append(
        f"CTA visual: present={reading.cta_visual.present}, "
        f"looks_clickable={reading.cta_visual.looks_clickable}, "
        f"prominence={reading.cta_visual.prominence}"
    )
    if reading.legibility_issues:
        leg_parts = [f"[{iss.id}] ({iss.severity}) {iss.element}: {iss.issue}" for iss in reading.legibility_issues]
        lines.append("Legibility issues: " + "; ".join(leg_parts))
    if reading.platform_fit_notes:
        lines.append("Platform fit notes: " + "; ".join(reading.platform_fit_notes[:3]))
    if reading.timeline_summary:
        ts = reading.timeline_summary
        lines.append(
            f"Timeline: hook='{ts.hook}', changes='{ts.text_changes}', "
            f"cta_first_seen_at={ts.cta_first_seen_at or 'none'}"
        )
    if reading.uncertainties:
        lines.append("Uncertainties: " + "; ".join(reading.uncertainties))
    return "\n".join(lines)


def derive_brief_signals_from_reading(reading: CreativeReading) -> dict[str, Any]:
    """Extract deterministic brief signals & legibility issue candidates from CreativeReading."""
    cta_present = reading.cta_visual.present or any(b.role == "cta" for b in reading.text_blocks)
    cta_blocks = [b.text.strip() for b in reading.text_blocks if b.role == "cta" and b.text.strip() and b.text.strip() != "[illegible]"]
    cta_text = cta_blocks[0] if cta_blocks else None

    present: list[BriefVocabulary] = []
    buried: list[BriefVocabulary] = []

    if cta_present:
        present.append("cta")
    if any(b.role == "price" for b in reading.text_blocks):
        if all(b.legibility in ("small", "low_contrast", "partially_hidden", "illegible") for b in reading.text_blocks if b.role == "price"):
            buried.append("price")
        else:
            present.append("price")
    if reading.brand_presence.logo_visible or reading.brand_presence.brand_name_text or any(b.role == "brand" for b in reading.text_blocks):
        present.append("brand")
    legal_blocks = [b for b in reading.text_blocks if b.role == "legal"]
    if legal_blocks:
        if all(b.legibility in ("small", "low_contrast", "partially_hidden", "illegible") for b in legal_blocks):
            buried.append("terms")
        else:
            present.append("terms")

    sev_weight = {"high": 3, "medium": 2, "low": 1}
    legibility_candidates: list[DiagnosedIssue] = []
    for iss in reading.legibility_issues:
        legibility_candidates.append(
            DiagnosedIssue(
                issue_id="",
                label=f"Legibility ({iss.element}): {iss.issue}",
                severity=iss.severity,
                audience_count=1,
                claim_ids=[],
                source="legibility",
                score=sev_weight.get(iss.severity, 2),
            )
        )
    for b_el in buried:
        legibility_candidates.append(
            DiagnosedIssue(
                issue_id="",
                label=f"Buried {b_el} (small or low-contrast text)",
                severity="medium",
                audience_count=1,
                claim_ids=[],
                source="legibility",
                score=2,
            )
        )

    return {
        "cta_present": cta_present,
        "cta_text": cta_text,
        "present_elements": present,
        "buried_elements": buried,
        "legibility_candidates": legibility_candidates,
        "platform_notes": reading.platform_fit_notes,
    }


def _mock_creative_reading(campaign: CampaignInput, images: list[LLMImage]) -> CreativeReading:
    is_seq = campaign.ad_format in ("carousel", "video")
    blocks = [
        CreativeTextBlock(
            text="Wealth on Autopilot — Start with $10",
            role="headline",
            position="top",
            legibility="clear",
            confidence=0.95,
            index=0 if is_seq else None,
            time_seconds=0.0 if campaign.ad_format == "video" else None,
        ),
        CreativeTextBlock(
            text="Get Started",
            role="cta",
            position="bottom",
            legibility="clear",
            confidence=0.92,
            index=(len(images) - 1) if is_seq else None,
            time_seconds=3.0 if campaign.ad_format == "video" else None,
        ),
        CreativeTextBlock(
            text="Terms apply. Past performance does not guarantee future results.",
            role="legal",
            position="bottom",
            legibility="small",
            confidence=0.78,
            index=(len(images) - 1) if is_seq else None,
            time_seconds=3.0 if campaign.ad_format == "video" else None,
        ),
    ]
    items: list[CreativeReadingItem] = []
    if is_seq:
        for idx, _ in enumerate(images):
            items.append(
                CreativeReadingItem(
                    index=idx,
                    time_seconds=float(idx * 1.5) if campaign.ad_format == "video" else None,
                    summary=f"{'Opening hook' if idx == 0 else f'Item {idx + 1}'} showing offer details.",
                    text_blocks=[b for b in blocks if b.index == idx],
                )
            )
    timeline = (
        TimelineSummary(
            hook="Opens with 'Wealth on Autopilot — Start with $10' headline.",
            text_changes="Transitions from headline hook to CTA and fine-print terms.",
            cta_first_seen_at="3.0s" if campaign.ad_format == "video" else f"Slide {len(images)}",
        )
        if is_seq
        else None
    )
    return CreativeReading(
        text_blocks=blocks,
        full_text=" | ".join(b.text for b in blocks),
        visual_hierarchy=[
            VisualHierarchyItem(element="Headline banner", reason="Largest high-contrast text at top"),
            VisualHierarchyItem(element="Primary CTA button", reason="Contrasting pill button near bottom"),
            VisualHierarchyItem(element="Legal footnote", reason="Tiny low-contrast text along bottom edge"),
        ],
        imagery=ImagerySummary(
            description="Clean product UI card on a dark gradient background.",
            relation_to_text="Reinforces mobile app context for the headline.",
        ),
        brand_presence=BrandPresence(logo_visible=True, brand_name_text="Finley", prominence="medium"),
        cta_visual=CTAVisual(present=True, looks_clickable=True, prominence="high"),
        legibility_issues=[
            LegibilityIssue(
                id="leg_1",
                element="Legal footnote",
                issue="Small font size at bottom edge may be unreadable on mobile feeds.",
                severity="medium",
            )
        ],
        first_two_seconds="Automated investing app promising $10 start with a Get Started button.",
        platform_fit_notes=[
            f"Check {campaign.platform} safe zones near bottom edge where legal text sits.",
            "Readable with sound off via on-screen headline." if campaign.ad_format == "video" else "Text contrast is strong on headline.",
        ],
        uncertainties=[],
        items=items,
        timeline_summary=timeline,
    )


def understand_creative(
    campaign: CampaignInput,
    force_refresh: bool = False,
) -> CreativeReading | None:
    """Stage 0a: Batched multimodal reading of all ad + landing-page images."""
    if campaign.creative_reading is not None and not force_refresh:
        return apply_creative_reading_rules(campaign.creative_reading)

    images = collect_campaign_images(campaign)
    if not images:
        return None

    cache_key = compute_reading_cache_key(images, campaign.ad_format, campaign.platform)
    if not force_refresh and cache_key in _READING_CACHE:
        logger.debug("CreativeReading cache hit for key %s", cache_key[:12])
        return _READING_CACHE[cache_key]

    if MOCK_MODE:
        reading = apply_creative_reading_rules(_mock_creative_reading(campaign, images))
    else:
        client = get_llm_client()
        assert client is not None
        item_desc = ", ".join(img.label or f"Image {i + 1}" for i, img in enumerate(images))
        seq_inst = (
            " Include per-item entries in `items` (with 0-based `index` and `time_seconds` for video) and a `timeline_summary`."
            if campaign.ad_format in ("carousel", "video")
            else ""
        )
        user_prompt = prompts.CREATIVE_READING_USER_TEMPLATE.format(
            ad_format=campaign.ad_format,
            platform=campaign.platform,
            campaign_objective=campaign.campaign_objective,
            item_description=item_desc,
            sequence_instruction=seq_inst,
        )
        resp = client.generate_json(
            system=prompts.CREATIVE_READING_SYSTEM,
            user=user_prompt,
            schema_model=CreativeReading,
            images=images,
            stage="understand_creative",
            max_output_tokens=2048,
            temperature=0.1,
        )
        reading = apply_creative_reading_rules(CreativeReading.model_validate(resp.data))

    if len(_READING_CACHE) >= _MAX_READING_CACHE:
        _READING_CACHE.pop(next(iter(_READING_CACHE)))
    _READING_CACHE[cache_key] = reading
    return reading
