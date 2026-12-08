from typing import Optional, Literal
from pydantic import BaseModel, Field, model_validator

PersonaKind = Literal["audience", "contrast", "off_target"]

Platform = Literal[
    "instagram_feed",
    "instagram_story",
    "facebook_feed",
    "youtube",
    "google_search",
    "email_inbox",
    "linkedin_feed",
    "other",
]

AdFormat = Literal[
    "text_copy",
    "cta_banner",
    "single_image",
    "carousel",
    "video",
    "search_ad",
    "email",
    "audio",
]


class Persona(BaseModel):
    id: str
    name: str
    description: str
    kind: PersonaKind = Field(default="contrast", description="audience | contrast | off_target")
    age: int | None = Field(default=None)
    age_band: str | None = Field(default=None, description="Derived age band, e.g. '25-30'")
    segment_tags: list[str] = Field(default_factory=list, description="Diversity/segment tags")
    region_note: str | None = Field(default=None, description="Note if persona is from a different region than primary")
    situation: str | None = Field(default=None, description="Where/when they see the ad")
    device: str | None = Field(default=None)
    mood: str | None = Field(default=None)
    prior_experience: str | None = Field(default=None, description="Prior experience with the category")
    motivation: str | None = Field(default=None)
    skepticism_trigger: str | None = Field(default=None)
    language_region: str | None = Field(default=None)


class TextCopyContent(BaseModel):
    text: str


class CtaBannerContent(BaseModel):
    headline: str
    subtext: str
    button_text: str


class SingleImageContent(BaseModel):
    image: str
    image_media_type: str
    ad_platform: str = Field(default="other")


class CarouselContent(BaseModel):
    images: list[str]
    image_media_type: str
    ad_platform: str = Field(default="other")

    @model_validator(mode="after")
    def check_images_length(self) -> "CarouselContent":
        if not (2 <= len(self.images) <= 10):
            raise ValueError("Carousel must have between 2 and 10 images.")
        return self


class VideoContent(BaseModel):
    upload_id: str
    platform: str = Field(default="other")


class SearchAdContent(BaseModel):
    headlines: list[str]
    descriptions: list[str]

    @model_validator(mode="after")
    def check_limits(self) -> "SearchAdContent":
        if len(self.headlines) > 3:
            raise ValueError("Max 3 headlines allowed")
        for h in self.headlines:
            if len(h) > 30:
                raise ValueError("Headline must be 30 chars or less")
        if len(self.descriptions) > 2:
            raise ValueError("Max 2 descriptions allowed")
        for d in self.descriptions:
            if len(d) > 90:
                raise ValueError("Description must be 90 chars or less")
        return self


class EmailContent(BaseModel):
    subject: str
    preview_text: str
    body: str


class AudioContent(BaseModel):
    script: str
    audio_platform: Literal["podcast_preroll", "radio", "other"] = Field(default="other")


class CampaignInput(BaseModel):
    ad_format: AdFormat = Field(..., description="The format of the advertisement")
    platform: Platform = Field(default="other", description="Where the advertisement is seen")
    advertisement_content: dict = Field(..., description="The content of the advertisement")
    landing_page: Optional[str] = Field(default=None, description="Landing page copy the ad sends people to")
    landing_page_image: Optional[str] = Field(default=None, description="Base64-encoded image of the landing page")
    landing_page_image_media_type: Optional[str] = Field(default=None, description="Media type of the image, e.g. 'image/png'")
    target_audience: str = Field(default="", description="Who the company thinks this is for")
    campaign_objective: str = Field(..., description="What the company wants the campaign to do")
    persona_ids: list[str] | None = Field(
        default=None,
        description="Optional subset of persona IDs to run. Omit to run all generated + contrast personas.",
    )

    @model_validator(mode="after")
    def check_landing_page_source(self) -> "CampaignInput":
        has_text = bool(self.landing_page and self.landing_page.strip())
        has_image = bool(self.landing_page_image)
        if has_text and has_image:
            raise ValueError("At most one of landing_page or landing_page_image can be provided.")
        if has_image and not self.landing_page_image_media_type:
            raise ValueError("landing_page_image_media_type is required when landing_page_image is provided.")
        return self

    @model_validator(mode="after")
    def check_advertisement_content(self) -> "CampaignInput":
        format_map = {
            "text_copy": TextCopyContent,
            "cta_banner": CtaBannerContent,
            "single_image": SingleImageContent,
            "carousel": CarouselContent,
            "video": VideoContent,
            "search_ad": SearchAdContent,
            "email": EmailContent,
            "audio": AudioContent,
        }
        model_cls = format_map.get(self.ad_format)
        if not model_cls:
            raise ValueError(f"Unknown ad format: {self.ad_format}")
        try:
            model_cls(**self.advertisement_content)
        except Exception as e:
            raise ValueError(f"Invalid advertisement content for format {self.ad_format}: {e}")
        return self


class ReactionFlag(BaseModel):
    issue: str = Field(..., description="Specific issue this persona noticed")
    issue_type: Literal["quoted", "missing_element"] = Field(
        default="quoted", description="quoted | missing_element"
    )
    evidence: str = Field(default="", description="Exact quote (max 15 words) from the ad or landing page")
    unverified: bool = Field(default=False, description="True if evidence could not be verified in campaign text")


class PersonaReaction(BaseModel):
    persona_id: str
    persona_name: str
    kind: PersonaKind | None = Field(default=None, description="audience | contrast | off_target")
    first_read: str = Field(..., description="What this persona thinks the ad/page is offering, in their own words")
    reaction: str = Field(..., description="In-character reaction, written as a quote")
    flags: list[str] = Field(default_factory=list, description="Specific issues this persona noticed")
    flag_details: list[ReactionFlag] | None = Field(default=None, description="Structured flags with verified evidence quotes")
    would_stop: bool = Field(default=False, description="Would this stop the scroll / grab attention?")
    would_continue: bool = Field(..., description="Would this persona keep reading / click through?")
    trust_level: Literal["low", "medium", "high"] = Field(
        default="medium", description="Trust level after reading: low | medium | high"
    )
    stop_likelihood: int | None = Field(default=None, ge=0, le=10, description="Graded 0-10 scroll-stop likelihood")
    continue_likelihood: int | None = Field(default=None, ge=0, le=10, description="Graded 0-10 continue/click likelihood")
    trust_score: int | None = Field(default=None, ge=0, le=10, description="Graded 0-10 trust score")
    objective_fit: int | None = Field(default=None, ge=0, le=10, description="Graded 0-10 objective fit")
    clarity_score: int | None = Field(default=None, ge=0, le=10, description="Graded 0-10 message clarity")
    would_open: bool | None = Field(default=None, description="For emails only: whether they would open the email")
    search_competitor_note: str | None = Field(default=None, description="For search ads only: comparison to competitors")


BriefVocabulary = Literal[
    "price",
    "terms",
    "disclaimer",
    "proof",
    "cta",
    "contact",
    "brand",
    "guarantee",
    "deadline",
]

ClaimType = Literal[
    "factual",
    "superlative",
    "social_proof",
    "price",
    "guarantee",
    "urgency",
    "feature",
]


class BriefCTA(BaseModel):
    text: str | None = None
    present: bool = False


class BriefClaim(BaseModel):
    id: str
    text: str
    type: ClaimType
    verifiable_in_text: bool = False


class AdVsLandingConflict(BaseModel):
    ad_quote: str
    landing_quote: str
    issue: str


class FormatConstraints(BaseModel):
    format: AdFormat
    platform: Platform
    word_count: int
    char_count: int
    limits: dict[str, int] = Field(default_factory=dict)


class CampaignBrief(BaseModel):
    offer: str
    objective_restated: str
    tone: str
    cta: BriefCTA
    claims: list[BriefClaim] = Field(default_factory=list)
    present_elements: list[BriefVocabulary] = Field(default_factory=list)
    missing_elements: list[BriefVocabulary] = Field(default_factory=list)
    ad_vs_landing_conflicts: list[AdVsLandingConflict] = Field(default_factory=list)
    format_constraints: FormatConstraints
    implied_region: str | None = Field(default=None, description="Primary region inferred for the campaign")


class ConfusionCluster(BaseModel):
    label: str = Field(..., description="Short name for the issue, e.g. 'Hidden pricing'")
    description: str = Field(..., description="What's actually confusing or misleading")
    raised_by: list[str] = Field(..., description="persona_ids who raised this")
    severity: str = Field(..., description="low | medium | high")
    claim_ids: list[str] = Field(default_factory=list, description="Optional brief claim ids referenced by this cluster")


class DisagreementPoint(BaseModel):
    topic: str = Field(..., description="What the personas disagree about")
    positions: dict[str, str] = Field(
        ..., description="persona_id -> that persona's stance on the topic"
    )


class StrengthPoint(BaseModel):
    element: str = Field(..., description="What part of the campaign is working well")
    why_it_works: str = Field(..., description="Why it resonated with personas")
    personas_who_noticed: list[str] = Field(default_factory=list, description="persona_ids who noticed this strength")
    keep_note: str = Field(..., description="Guidance on what to preserve when revising")


class HeadlineMetrics(BaseModel):
    total_personas: int
    stop_count: int
    continue_count: int
    stop_rate: float
    continue_rate: float
    trust_distribution: dict[str, int]
    stop_summary: str
    continue_summary: str


class DimensionScore(BaseModel):
    dimension: str = Field(..., description="e.g. 'Message Clarity'")
    score: float = Field(..., ge=0, le=10)
    reason: str = Field(
        ..., description="Must reference specific persona reactions. Never a bare number."
    )


class FixSuggestion(BaseModel):
    target: str = Field(..., description="What this fix applies to, e.g. 'Headline' or 'CTA'")
    issue: str = Field(..., description="The confusion cluster this addresses")
    suggestion: str = Field(..., description="Concrete rewrite or change")
    rationale: str = Field(..., description="Why this fixes the issue, one line")
    needs_real_data: list[str] = Field(
        default_factory=list,
        description="Bracketed placeholders in suggestion that need real facts before using",
    )


class DiagnosedIssue(BaseModel):
    issue_id: str
    label: str
    severity: Literal["low", "medium", "high"]
    audience_count: int = 0
    claim_ids: list[str] = Field(default_factory=list)
    source: Literal["cluster", "missing_element", "conflict"]
    score: int = 0


class ChangelogEntry(BaseModel):
    issue_id: str
    location: str
    change_type: Literal["replace", "add", "remove", "reorder"]
    before: str
    after: str
    why: str
    expected_effect: str
    effort: Literal["low", "medium", "high"]
    unverified: bool = False


class RewriteBudget(BaseModel):
    original_words: int
    revised_words: int


class RewriteResult(BaseModel):
    mode: Literal["text_rewrite", "direction_notes"]
    revised_ad_copy: str | None = None
    revised_landing_copy: str | None = None
    changelog: list[ChangelogEntry] = Field(default_factory=list)
    preserved: list[str] = Field(default_factory=list)
    needs_real_data: list[str] = Field(default_factory=list)
    budget: RewriteBudget
    over_budget: bool = False
    warnings: list[str] = Field(default_factory=list)


class AgeGroupBreakdown(BaseModel):
    age_band: str
    persona_count: int
    stop_count: int
    continue_count: int
    top_objection: str | None = None
    mean_scores: dict[str, float] = Field(default_factory=dict)


class CrashTestResult(BaseModel):
    run_id: str | None = Field(default=None, description="Unique ID for this crash test run")
    brief: CampaignBrief | None = Field(default=None, description="Structured campaign brief extracted before persona generation")
    personas: list[Persona] = Field(default_factory=list)
    reactions: list[PersonaReaction]
    confusion_clusters: list[ConfusionCluster]
    disagreements: list[DisagreementPoint]
    strengths: list[StrengthPoint] = Field(default_factory=list)
    headline_metrics: HeadlineMetrics | None = Field(default=None)
    scores: list[DimensionScore]
    issues: list[DiagnosedIssue] = Field(default_factory=list)
    rewrite: RewriteResult | None = Field(default=None)
    fixes: list[FixSuggestion]
    summary: str = Field(..., description="One-line closer, e.g. 'Three parts of the campaign may be misunderstood.'")
    age_group_breakdown: list[AgeGroupBreakdown] = Field(default_factory=list)
    audience_assumption: str | None = Field(default=None, description="Assumed age range if target audience omitted it")
    assumptions: list[str] = Field(default_factory=list, description="Inferred assumptions such as primary region or age range")
    light_mode: bool = Field(default=False, description="True when DEV_LIGHT_MODE=1 reduced the persona roster")


class ScoreDelta(BaseModel):
    dimension: str
    before: float
    after: float
    change: float
    reason_after: str


class HeadlineDelta(BaseModel):
    stop_rate_before: float
    stop_rate_after: float
    stop_rate_change: float
    continue_rate_before: float
    continue_rate_after: float
    continue_rate_change: float
    trust_before: dict[str, int]
    trust_after: dict[str, int]


class ClusterChange(BaseModel):
    label: str
    status: Literal["resolved", "persisting", "new"]
    matched_with: str | None = None
    reason: str


class ClaimsDiff(BaseModel):
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


class RetestDelta(BaseModel):
    score_deltas: list[ScoreDelta]
    headline_delta: HeadlineDelta
    cluster_changes: list[ClusterChange]
    claims_diff: ClaimsDiff | None = Field(default=None)
    included_persona_kinds: list[PersonaKind] = Field(default_factory=lambda: ["audience"])


class RetestRequest(BaseModel):
    run_id: str
    revised_input: CampaignInput
    include_stress_tests: bool = False


class RetestResult(BaseModel):
    run_id: str
    result: CrashTestResult
    delta: RetestDelta
