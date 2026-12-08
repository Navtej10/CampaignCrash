export type PersonaKind = "audience" | "contrast" | "off_target";

export type Platform =
  | "instagram_feed"
  | "instagram_story"
  | "facebook_feed"
  | "youtube"
  | "google_search"
  | "email_inbox"
  | "linkedin_feed"
  | "other";

export type AdFormat =
  | "text_copy"
  | "cta_banner"
  | "single_image"
  | "carousel"
  | "video"
  | "search_ad"
  | "email"
  | "audio";

export interface Persona {
  id: string;
  name: string;
  description: string;
  kind: PersonaKind;
  age?: number | null;
  age_band?: string | null;
  segment_tags?: string[];
  region_note?: string | null;
  situation?: string | null;
  device?: string | null;
  mood?: string | null;
  prior_experience?: string | null;
  motivation?: string | null;
  skepticism_trigger?: string | null;
  language_region?: string | null;
}

export interface TextCopyContent { text: string; }
export interface CtaBannerContent { headline: string; subtext: string; button_text: string; }
export interface SingleImageContent { image: string; image_media_type: string; ad_platform?: string; }
export interface CarouselContent { images: string[]; image_media_type: string; image_media_types?: string[]; ad_platform?: string; }
export interface VideoFrameInput { image: string; image_media_type: string; time_seconds: number; }
export interface VideoContent { frames: VideoFrameInput[]; upload_id?: string; platform?: string; }
export interface SearchAdContent { headlines: string[]; descriptions: string[]; }
export interface EmailContent { subject: string; preview_text: string; body: string; }
export interface AudioContent { script: string; audio_platform: "podcast_preroll" | "radio" | "other"; }

export interface ImageInputItem {
  image: string;
  image_media_type: string;
}

export type TextBlockRole =
  | "headline"
  | "subhead"
  | "body"
  | "cta"
  | "legal"
  | "price"
  | "brand"
  | "ui_label"
  | "other";

export type TextBlockPosition = "top" | "middle" | "bottom" | "left" | "right" | "overlay";

export type TextBlockLegibility =
  | "clear"
  | "small"
  | "low_contrast"
  | "partially_hidden"
  | "illegible";

export type ProminenceLevel = "high" | "medium" | "low" | "none";

export interface CreativeTextBlock {
  text: string;
  role: TextBlockRole;
  position: TextBlockPosition;
  legibility: TextBlockLegibility;
  confidence: number;
  index?: number | null;
  time_seconds?: number | null;
}

export interface VisualHierarchyItem {
  element: string;
  reason: string;
}

export interface ImagerySummary {
  description: string;
  relation_to_text: string;
}

export interface BrandPresence {
  logo_visible: boolean;
  brand_name_text?: string | null;
  prominence: ProminenceLevel;
}

export interface CTAVisual {
  present: boolean;
  looks_clickable: boolean;
  prominence: ProminenceLevel;
}

export interface LegibilityIssue {
  id: string;
  element: string;
  issue: string;
  severity: "low" | "medium" | "high";
}

export interface CreativeReadingItem {
  index: number;
  time_seconds?: number | null;
  summary: string;
  text_blocks: CreativeTextBlock[];
}

export interface TimelineSummary {
  hook: string;
  text_changes: string;
  cta_first_seen_at?: string | null;
}

export interface CreativeReading {
  text_blocks: CreativeTextBlock[];
  full_text: string;
  visual_hierarchy: VisualHierarchyItem[];
  imagery: ImagerySummary;
  brand_presence: BrandPresence;
  cta_visual: CTAVisual;
  legibility_issues: LegibilityIssue[];
  first_two_seconds: string;
  platform_fit_notes: string[];
  uncertainties: string[];
  items: CreativeReadingItem[];
  timeline_summary?: TimelineSummary | null;
  needs_review: boolean;
  review_reasons: string[];
  user_edited_full_text?: string | null;
}

export type AdvertisementContent =
  | TextCopyContent
  | CtaBannerContent
  | SingleImageContent
  | CarouselContent
  | VideoContent
  | SearchAdContent
  | EmailContent
  | AudioContent
  | Record<string, unknown>;

export interface CampaignInput {
  ad_format: AdFormat;
  platform: Platform;
  advertisement_content: AdvertisementContent;
  landing_page?: string;
  landing_page_image?: string;
  landing_page_image_media_type?: string;
  landing_page_images?: ImageInputItem[];
  creative_reading?: CreativeReading | null;
  target_audience: string;
  campaign_objective: string;
  persona_ids?: string[] | null;
}

export type BriefVocabulary =
  | "price"
  | "terms"
  | "disclaimer"
  | "proof"
  | "cta"
  | "contact"
  | "brand"
  | "guarantee"
  | "deadline";

export type ClaimType =
  | "factual"
  | "superlative"
  | "social_proof"
  | "price"
  | "guarantee"
  | "urgency"
  | "feature";

export interface BriefCTA {
  text: string | null;
  present: boolean;
}

export interface BriefClaim {
  id: string;
  text: string;
  type: ClaimType;
  verifiable_in_text: boolean;
}

export interface AdVsLandingConflict {
  ad_quote: string;
  landing_quote: string;
  issue: string;
}

export interface FormatConstraints {
  format: AdFormat;
  platform: Platform;
  word_count: number;
  char_count: number;
  limits: Record<string, number>;
}

export interface CampaignBrief {
  offer: string;
  objective_restated: string;
  tone: string;
  cta: BriefCTA;
  claims: BriefClaim[];
  present_elements: BriefVocabulary[];
  missing_elements: BriefVocabulary[];
  ad_vs_landing_conflicts: AdVsLandingConflict[];
  format_constraints: FormatConstraints;
  implied_region?: string | null;
}

export interface TokenUsageBucket {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface TokenUsageSummary {
  stages: Record<string, TokenUsageBucket>;
  total: TokenUsageBucket;
}

export type StreamEvent =
  | { type: "start"; data: { run_id: string; light_mode?: boolean; warning?: string } }
  | { type: "creative_reading"; data: CreativeReading }
  | { type: "brief"; data: CampaignBrief }
  | { type: "persona"; data: Persona }
  | { type: "reaction"; data: PersonaReaction }
  | { type: "clusters"; data: { confusion_clusters: ConfusionCluster[]; disagreements: DisagreementPoint[] } }
  | { type: "strengths"; data: { strengths: StrengthPoint[] } }
  | {
      type: "headline";
      data: {
        headline_metrics: HeadlineMetrics;
        age_group_breakdown?: AgeGroupBreakdown[];
        audience_assumption?: string | null;
        assumptions?: string[];
      };
    }
  | { type: "scores"; data: { scores: DimensionScore[] } }
  | { type: "issues"; data: { issues: DiagnosedIssue[] } }
  | { type: "fixes"; data: { fixes: FixSuggestion[]; rewrite?: RewriteResult | null } }
  | { type: "done"; data: { summary: string; run_id?: string; usage?: TokenUsageSummary } }
  | {
      type: "stage_error";
      stage: string;
      message: string;
      kind?: "rate_limit";
      retry_after_seconds?: number | null;
    }
  | { type: "error"; message: string };

export interface ReactionFlag {
  issue: string;
  issue_type?: "quoted" | "missing_element";
  evidence_type?: "text" | "visual";
  evidence: string;
  unverified?: boolean;
}

export interface PersonaReaction {
  persona_id: string;
  persona_name: string;
  kind?: PersonaKind | null;
  first_read: string;
  reaction: string;
  flags: string[];
  flag_details?: ReactionFlag[] | null;
  would_stop: boolean;
  would_continue: boolean;
  trust_level: "low" | "medium" | "high";
  stop_likelihood?: number | null;
  continue_likelihood?: number | null;
  trust_score?: number | null;
  objective_fit?: number | null;
  clarity_score?: number | null;
  would_open?: boolean | null;
  search_competitor_note?: string | null;
}

export interface ConfusionCluster {
  label: string;
  description: string;
  raised_by: string[];
  severity: "low" | "medium" | "high";
  claim_ids?: string[];
}

export interface DisagreementPoint {
  topic: string;
  positions: Record<string, string>;
}

export interface StrengthPoint {
  element: string;
  why_it_works: string;
  personas_who_noticed: string[];
  keep_note: string;
}

export interface HeadlineMetrics {
  total_personas: number;
  stop_count: number;
  continue_count: number;
  stop_rate: number;
  continue_rate: number;
  trust_distribution: Record<string, number>;
  stop_summary: string;
  continue_summary: string;
}

export interface DimensionScore {
  dimension: string;
  score: number;
  reason: string;
}

export interface FixSuggestion {
  target: string;
  issue: string;
  suggestion: string;
  rationale: string;
  needs_real_data?: string[];
}

export interface DiagnosedIssue {
  issue_id: string;
  label: string;
  severity: "low" | "medium" | "high";
  audience_count: number;
  claim_ids: string[];
  source: "cluster" | "missing_element" | "conflict" | "legibility";
  score: number;
}

export interface ChangelogEntry {
  issue_id: string;
  location: string;
  change_type: "replace" | "add" | "remove" | "reorder";
  before: string;
  after: string;
  why: string;
  expected_effect: string;
  effort: "low" | "medium" | "high";
  unverified?: boolean;
}

export interface RewriteBudget {
  original_words: number;
  revised_words: number;
}

export interface RewriteResult {
  mode: "text_rewrite" | "direction_notes";
  revised_ad_copy?: string | null;
  revised_landing_copy?: string | null;
  changelog: ChangelogEntry[];
  preserved: string[];
  needs_real_data: string[];
  budget: RewriteBudget;
  over_budget: boolean;
  warnings: string[];
}

export interface AgeGroupBreakdown {
  age_band: string;
  persona_count: number;
  stop_count: number;
  continue_count: number;
  top_objection?: string | null;
  mean_scores: Record<string, number>;
}

export interface CrashTestResult {
  run_id?: string | null;
  creative_reading?: CreativeReading | null;
  brief?: CampaignBrief | null;
  personas: Persona[];
  reactions: PersonaReaction[];
  confusion_clusters: ConfusionCluster[];
  disagreements: DisagreementPoint[];
  strengths: StrengthPoint[];
  headline_metrics?: HeadlineMetrics | null;
  scores: DimensionScore[];
  issues?: DiagnosedIssue[];
  rewrite?: RewriteResult | null;
  fixes: FixSuggestion[];
  summary: string;
  age_group_breakdown?: AgeGroupBreakdown[];
  audience_assumption?: string | null;
  assumptions?: string[];
  light_mode?: boolean;
}

export interface ScoreDelta {
  dimension: string;
  before: number;
  after: number;
  change: number;
  reason_after: string;
}

export interface HeadlineDelta {
  stop_rate_before: number;
  stop_rate_after: number;
  stop_rate_change: number;
  continue_rate_before: number;
  continue_rate_after: number;
  continue_rate_change: number;
  trust_before: Record<string, number>;
  trust_after: Record<string, number>;
}

export interface ClusterChange {
  label: string;
  status: "resolved" | "persisting" | "new";
  matched_with?: string | null;
  reason: string;
}

export interface ClaimsDiff {
  added: string[];
  removed: string[];
}

export interface RetestDelta {
  score_deltas: ScoreDelta[];
  headline_delta: HeadlineDelta;
  cluster_changes: ClusterChange[];
  claims_diff?: ClaimsDiff | null;
  included_persona_kinds?: PersonaKind[];
}

export interface RetestResult {
  run_id: string;
  result: CrashTestResult;
  delta: RetestDelta;
}
