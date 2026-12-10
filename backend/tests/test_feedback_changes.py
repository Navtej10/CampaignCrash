import logging
import os

os.environ["GROQ_API_KEY"] = ""

from app import engine
from app.models import (
    CampaignInput,
    ConfusionCluster,
    FixSuggestion,
    Persona,
    PersonaReaction,
)
from app.personas import derive_age_bands, ensure_unique_persona_identities


def _sample_campaign(**overrides) -> CampaignInput:
    base = dict(
        ad_format="text_copy",
        platform="instagram_feed",
        advertisement_content={
            "text": "Stop letting inflation eat your paycheck. Finley auto-optimizes your savings with zero effort."
        },
        landing_page="Welcome to Finley. Sign up in seconds.",
        target_audience="Young professionals aged 25-45",
        campaign_objective="Get app installs",
    )
    base.update(overrides)
    return CampaignInput(**base)


def test_unique_persona_identities_never_collide():
    colliding = [
        Persona(id="p1", name="Maya Chen", description="A", kind="audience", language_region="English (US)"),
        Persona(id="p1", name="Maya Patel", description="B", kind="audience", language_region="English (US)"),
        Persona(id="p2", name="maya chen", description="C", kind="audience", language_region="Spanish (LatAm)"),
        Persona(id="p3", name="Maya Smith", description="D", kind="contrast", language_region="English (UK)"),
    ]
    deduped = ensure_unique_persona_identities(colliding)
    ids = [p.id for p in deduped]
    first_names = [p.name.split()[0].lower() for p in deduped]
    assert len(ids) == len(set(ids))
    assert len(first_names) == len(set(first_names))


def test_audience_only_headline_metrics_and_summary():
    personas = [
        Persona(id="a1", name="Aud 1", description="", kind="audience", age_band="25-30"),
        Persona(id="a2", name="Aud 2", description="", kind="audience", age_band="31-38"),
        Persona(id="c1", name="Contrast", description="", kind="contrast"),
        Persona(id="ot", name="Off Target", description="", kind="off_target"),
    ]
    reactions = [
        PersonaReaction(persona_id="a1", persona_name="Aud 1", kind="audience", first_read="x", reaction="y", would_stop=True, would_continue=True, trust_level="high"),
        PersonaReaction(persona_id="a2", persona_name="Aud 2", kind="audience", first_read="x", reaction="y", would_stop=False, would_continue=False, trust_level="low"),
        PersonaReaction(persona_id="c1", persona_name="Contrast", kind="contrast", first_read="x", reaction="y", would_stop=False, would_continue=False, trust_level="low"),
        PersonaReaction(persona_id="ot", persona_name="Off Target", kind="off_target", first_read="x", reaction="y", would_stop=True, would_continue=True, trust_level="low"),
    ]
    metrics = engine.compute_headline_metrics(reactions, personas)
    assert metrics.total_personas == 2
    assert metrics.stop_count == 1
    assert metrics.continue_count == 1
    assert metrics.trust_distribution == {"low": 1, "medium": 0, "high": 1}

    summary = engine._build_summary([], reactions, personas)
    assert "1 of 2 would stop" in summary
    assert "Off-target check: Off Target engaged (targeting warning)." in summary


def test_evidence_verification_drops_and_marks_single_unverified(caplog):
    campaign = _sample_campaign()
    with caplog.at_level(logging.DEBUG, logger="app.engine"):
        flags, details, dropped = engine.verify_reaction_flags(
            [
                {"issue": "Inflation claim unclear", "issue_type": "quoted", "evidence": "inflation eat your paycheck"},
                {"issue": "Missing pricing", "issue_type": "missing_element", "evidence": ""},
                {"issue": "No shared token", "issue_type": "quoted", "evidence": "auto-optimizes your savings"},
                {"issue": "Hallucinated quote", "issue_type": "quoted", "evidence": "free lifetime diamond membership"},
            ],
            campaign,
            persona_id="a1",
        )
    assert dropped == 2
    assert flags == ["Inflation claim unclear", "Missing pricing"]
    assert details[0].issue_type == "quoted" and details[0].unverified is False
    assert details[1].issue_type == "missing_element" and details[1].evidence == ""

    # If only unverified issues exist, keep one and mark unverified=True
    flags2, details2, dropped2 = engine.verify_reaction_flags(
        [
            {"issue": "Only unverified", "issue_type": "quoted", "evidence": "nonexistent quote"},
            {"issue": "Second unverified", "issue_type": "quoted", "evidence": "another fake quote"},
        ],
        campaign,
        persona_id="a2",
    )
    assert dropped2 == 1
    assert flags2 == ["Only unverified"]
    assert details2[0].unverified is True


def test_fix_sanitizer_replaces_ungrounded_facts():
    campaign = _sample_campaign()
    fixes = [
        FixSuggestion(
            target="Headline",
            issue="Unbacked claims",
            suggestion="Trusted by 50,000 users since 2019 at $19/mo with 99% uptime on Stripe; encrypts and syncs.",
            rationale="Adds concrete proof.",
            needs_real_data=[],
        )
    ]
    sanitized = engine.sanitize_fix_suggestions(fixes, campaign)
    s = sanitized[0]
    assert "50,000" not in s.suggestion
    assert "2019" not in s.suggestion
    assert "$19" not in s.suggestion
    assert "99%" not in s.suggestion
    assert "Stripe" not in s.suggestion
    assert "encrypts" not in s.suggestion
    assert "syncs" not in s.suggestion
    assert "[number]" in s.suggestion
    assert "[year]" in s.suggestion
    assert "[price]" in s.suggestion
    assert "[percentage]" in s.suggestion
    assert "[name/brand]" in s.suggestion
    assert "[product capability]" in s.suggestion
    assert len(s.needs_real_data) >= 5


def test_age_bands_and_full_mock_pipeline():
    bands_18_24, assumption1 = derive_age_bands("College students 18-24")
    assert bands_18_24 == ["18-21", "22-24"]
    assert assumption1 is None

    bands_blank, assumption2 = derive_age_bands("", ad_text="Enterprise B2B workflow", objective="Demo requests")
    assert len(bands_blank) >= 2
    assert assumption2 is not None

    campaign = _sample_campaign(
        target_audience="Professionals 25-45",
        advertisement_content={"text": "Stop letting inflation eat your paycheck for $10/mo."},
    )
    result = engine.run_crash_test(campaign)
    audience = [p for p in result.personas if p.kind == "audience"]
    contrast = [p for p in result.personas if p.kind == "contrast"]
    off_target = [p for p in result.personas if p.kind == "off_target"]
    assert len(audience) == 6
    assert {p.id for p in contrast} == {"claim_skeptic", "competitor_loyalist", "language_lens"}
    assert len(off_target) == 1
    assert any("Assuming US" in a for a in result.assumptions)
    assert sum(1 for p in audience if p.region_note) <= 1
    assert all(b.persona_count == 2 for b in result.age_group_breakdown)

    dim_names = [s.dimension for s in result.scores]
    assert "Freedom from confusion" in dim_names
    assert "Potential Confusion" not in dim_names

    retest = engine.retest_campaign(result.run_id, campaign)
    assert retest.result.headline_metrics is not None


def test_band_means_differ_for_different_persona_scores():
    personas = [
        Persona(id="a1", name="A1", description="", kind="audience", age_band="25-31"),
        Persona(id="a2", name="A2", description="", kind="audience", age_band="25-31"),
        Persona(id="b1", name="B1", description="", kind="audience", age_band="32-38"),
        Persona(id="b2", name="B2", description="", kind="audience", age_band="32-38"),
    ]
    reactions = [
        PersonaReaction(persona_id="a1", persona_name="A1", kind="audience", first_read="x", reaction="y", would_stop=True, would_continue=True, trust_level="high", stop_likelihood=9, continue_likelihood=9, trust_score=8, objective_fit=9, clarity_score=9),
        PersonaReaction(persona_id="a2", persona_name="A2", kind="audience", first_read="x", reaction="y", would_stop=True, would_continue=True, trust_level="high", stop_likelihood=8, continue_likelihood=8, trust_score=8, objective_fit=8, clarity_score=8),
        PersonaReaction(persona_id="b1", persona_name="B1", kind="audience", first_read="x", reaction="y", would_stop=False, would_continue=False, trust_level="low", stop_likelihood=2, continue_likelihood=2, trust_score=3, objective_fit=2, clarity_score=4),
        PersonaReaction(persona_id="b2", persona_name="B2", kind="audience", first_read="x", reaction="y", would_stop=False, would_continue=False, trust_level="low", stop_likelihood=3, continue_likelihood=2, trust_score=3, objective_fit=3, clarity_score=4),
    ]
    breakdown = engine.compute_age_group_breakdown(personas, reactions)
    by_band = {b.age_band: b for b in breakdown}
    assert by_band["25-31"].mean_scores["Attention"] == 8.5
    assert by_band["32-38"].mean_scores["Attention"] == 2.5
    assert by_band["25-31"].mean_scores["Trust"] != by_band["32-38"].mean_scores["Trust"]
    assert engine._strip_stray_label_lines("Competitor Comparison: Finley\nActual reaction here.") == "Actual reaction here."


def test_build_brief_and_claims_diff_in_mock_mode():
    campaign = _sample_campaign(
        advertisement_content={
            "text": "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Download now and get a free $50 bonus!"
        },
        landing_page="Welcome to Finley. Terms apply to promotional bonus. Investing involves risk.",
    )
    brief = engine.build_brief(campaign)
    assert brief.cta.present is True
    assert brief.format_constraints.format == "text_copy"
    assert brief.format_constraints.word_count > 0
    assert "max_headlines" not in brief.format_constraints.limits
    assert len(brief.claims) >= 1
    assert len(brief.ad_vs_landing_conflicts) == 1

    result = engine.run_crash_test(campaign)
    assert result.brief is not None
    assert any(c.claim_ids for c in result.confusion_clusters)

    revised = _sample_campaign(
        advertisement_content={
            "text": "Automated index-fund rebalancing for salaried savers at 0.25% annual fee."
        },
        landing_page="Finley — 0.25% flat annual fee. Investing involves risk.",
    )
    retest = engine.retest_campaign(result.run_id, revised)
    assert retest.delta.claims_diff is not None
    assert len(retest.delta.claims_diff.removed) >= 1
    assert len(retest.delta.claims_diff.added) >= 1


def test_phase2_diagnose_and_rewrite_in_mock_mode():
    campaign = _sample_campaign(
        advertisement_content={
            "text": "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Join 50,000+ smart investors building generational wealth today. Download now and get a free $50 bonus!"
        },
        landing_page="Welcome to Finley. Terms apply to promotional bonus. Investing involves risk.",
    )
    result = engine.run_crash_test(campaign)
    assert 1 <= len(result.issues) <= 5
    assert result.rewrite is not None
    assert result.rewrite.mode == "text_rewrite"
    assert result.rewrite.revised_ad_copy is not None
    assert len(result.rewrite.changelog) >= 1
    assert len(result.fixes) == len(result.rewrite.changelog)

    # Cluster merging by shared claim_id
    c1 = ConfusionCluster(label="A", description="d1", raised_by=["a1", "a2"], severity="medium", claim_ids=["c1"])
    c2 = ConfusionCluster(label="B", description="d2", raised_by=["a3"], severity="high", claim_ids=["c1"])
    personas = [
        Persona(id="a1", name="P1", description="", kind="audience"),
        Persona(id="a2", name="P2", description="", kind="audience"),
        Persona(id="a3", name="P3", description="", kind="audience"),
    ]
    merged = engine.diagnose_issues([c1, c2], brief=None, personas=personas)
    assert len(merged) == 1
    assert merged[0].audience_count == 3
    assert merged[0].severity == "high"
    assert merged[0].score == 9

    # Direction notes mode for single_image
    img_campaign = _sample_campaign(
        ad_format="single_image",
        advertisement_content={"image": "ZmFrZQ==", "image_media_type": "image/png", "ad_platform": "instagram_feed"},
        landing_page=None,
    )
    _, img_rewrite = engine.suggest_fixes(img_campaign, [c2])
    assert img_rewrite is not None
    assert img_rewrite.mode == "direction_notes"
    assert img_rewrite.revised_ad_copy is None


def test_suggest_fixes_retries_on_incomplete_rewrite_and_avoids_empty_shell(monkeypatch):
    schema = engine.RewriteLLMResult.model_json_schema()
    assert "changelog" in schema.get("required", [])

    campaign = _sample_campaign(
        advertisement_content={"text": "Save smarter today with Finley."},
        landing_page=None,
    )
    cluster = ConfusionCluster(
        label="Missing fee details",
        description="No pricing shown",
        raised_by=["a1"],
        severity="high",
    )

    monkeypatch.setattr(engine, "MOCK_MODE", False)

    calls = {"count": 0}

    def fake_call_tool(system, user, schema_arg, tool_name, max_tokens=700, temperature=0.3):
        calls["count"] += 1
        assert max_tokens == 1600
        if calls["count"] == 1:
            return {"revised_ad_copy": None, "changelog": []}
        return {
            "revised_ad_copy": "Save smarter today with Finley ([price/mo]).",
            "changelog": [
                {
                    "issue_id": "iss_1",
                    "location": "Ad body",
                    "change_type": "add",
                    "before": "Save smarter today with Finley.",
                    "after": "Save smarter today with Finley ([price/mo]).",
                    "why": "Surfaces pricing upfront.",
                    "expected_effect": "Reduces fee skepticism.",
                    "effort": "low",
                }
            ],
            "preserved": [],
            "needs_real_data": ["[price/mo]"],
        }

    monkeypatch.setattr(engine, "_call_tool", fake_call_tool)
    fixes, rewrite = engine.suggest_fixes(campaign, [cluster])
    assert calls["count"] == 2
    assert rewrite is not None
    assert rewrite.revised_ad_copy
    assert len(rewrite.changelog) == 1
    assert len(fixes) == 1

    # If the model still returns empty after retry, do not emit an empty RewriteResult shell
    monkeypatch.setattr(engine, "_call_tool", lambda *a, **kw: {"revised_ad_copy": None, "changelog": []})
    fixes_empty, rewrite_empty = engine.suggest_fixes(campaign, [cluster])
    assert fixes_empty == []
    assert rewrite_empty is None
