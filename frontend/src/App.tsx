import { useEffect, useState } from "react";
import {
  RateLimitError,
  getHealth,
  retestCampaign,
  retryAnalysisStream,
  runCrashTestStream,
} from "./api/client";
import AgeGroupBreakdownPanel from "./components/AgeGroupBreakdownPanel";
import CampaignBriefCard from "./components/CampaignBriefCard";
import ConfusionClusters from "./components/ConfusionClusters";
import DeltaPanel from "./components/DeltaPanel";
import DisagreementPanel from "./components/DisagreementPanel";
import ErrorBanner from "./components/ErrorBanner";
import FixSuggestions from "./components/FixSuggestions";
import HeadlineMetricsPanel from "./components/HeadlineMetricsPanel";
import PersonaCard from "./components/PersonaCard";
import ScoreBar from "./components/ScoreBar";
import StrengthsPanel from "./components/StrengthsPanel";
import UploadForm from "./components/UploadForm";
import { BentoSection } from "./components/landing/BentoSection";
import { ExampleReportsSection } from "./components/landing/ExampleReportsSection";
import { HeroSection } from "./components/landing/HeroSection";
import { PillNav } from "./components/ui";
import type {
  CampaignInput,
  ChangelogEntry,
  CrashTestResult,
  FixSuggestion,
  PersonaKind,
  PersonaReaction,
  RetestDelta,
  StreamEvent,
} from "./types";

const initialForm: CampaignInput = {
  ad_format: "text_copy",
  platform: "linkedin_feed",
  advertisement_content: {},
  landing_page: "",
  target_audience: "",
  campaign_objective: "",
};

const DEMO_CAMPAIGN: CampaignInput = {
  ad_format: "text_copy",
  platform: "instagram_feed",
  advertisement_content: {
    text: "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Join 50,000+ smart investors building generational wealth today. Download now and get a free $50 bonus!",
  },
  landing_page:
    "Welcome to Finley — Wealth on Autopilot.\n\nSign up in 60 seconds and let our proprietary smart engine do the rest. No finance degree required. Terms apply to promotional bonus. Investing involves risk.",
  target_audience: "Young professionals aged 24-35 who want to grow their savings without spending hours researching stocks",
  campaign_objective: "Get app installs and funded accounts",
};

const PERSONA_KIND_GROUPS: { kind: PersonaKind; label: string }[] = [
  { kind: "audience", label: "Audience" },
  { kind: "contrast", label: "Contrast" },
  { kind: "off_target", label: "Off-target" },
];

const EMPTY_RESULT: CrashTestResult = {
  run_id: null,
  brief: null,
  personas: [],
  reactions: [],
  confusion_clusters: [],
  disagreements: [],
  strengths: [],
  headline_metrics: null,
  scores: [],
  issues: [],
  rewrite: null,
  fixes: [],
  summary: "",
  age_group_breakdown: [],
  audience_assumption: null,
  assumptions: [],
};

function getIsWorkspaceHash(): boolean {
  return typeof window !== "undefined" && window.location.hash.startsWith("#/app");
}

export default function App() {
  const [isWorkspace, setIsWorkspace] = useState<boolean>(getIsWorkspaceHash);
  const [form, setForm] = useState<CampaignInput>(initialForm);
  const [result, setResult] = useState<CrashTestResult | null>(null);
  const [runInput, setRunInput] = useState<CampaignInput | null>(null);
  const [retestDelta, setRetestDelta] = useState<RetestDelta | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [isRetryingAnalysis, setIsRetryingAnalysis] = useState(false);
  const [isRetesting, setIsRetesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rateLimitError, setRateLimitError] = useState<RateLimitError | null>(null);
  const [preflightWarning, setPreflightWarning] = useState<string | null>(null);
  const [lightMode, setLightMode] = useState(false);
  const [includeStressTests, setIncludeStressTests] = useState(false);
  const [stageErrors, setStageErrors] = useState<Record<string, string>>({});
  const [runStageLabel, setRunStageLabel] = useState<string | null>(null);

  useEffect(() => {
    function onHashChange() {
      setIsWorkspace(getIsWorkspaceHash());
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (!isWorkspace) return;
    getHealth()
      .then((h) => {
        if (typeof h.light_mode === "boolean") {
          setLightMode(h.light_mode);
        }
      })
      .catch(() => {});
  }, [isWorkspace]);

  function handleNavigateSection(sectionId: string) {
    if (getIsWorkspaceHash()) {
      window.location.hash = "#/";
      setTimeout(() => {
        document.getElementById(sectionId)?.scrollIntoView({ behavior: "smooth" });
      }, 40);
    } else {
      document.getElementById(sectionId)?.scrollIntoView({ behavior: "smooth" });
    }
  }

  function handleStreamEvent(event: StreamEvent) {
    if (event.type === "start") {
      if (typeof event.data.light_mode === "boolean") {
        setLightMode(event.data.light_mode);
      }
      if (event.data.warning) {
        setPreflightWarning(event.data.warning);
      }
      setResult((prev) => (prev ? { ...prev, run_id: event.data.run_id, light_mode: event.data.light_mode } : prev));
      return;
    }
    if (event.type === "error") {
      setError(event.message);
      return;
    }
    if (event.type === "stage_error") {
      setStageErrors((prev) => ({ ...prev, [event.stage]: event.message }));
      return;
    }

    if (event.type === "brief") {
      setRunStageLabel("Understanding campaign...");
    } else if (event.type === "persona") {
      setRunStageLabel("Generating personas...");
    } else if (event.type === "reaction") {
      setRunStageLabel("Reading ads...");
    } else if (
      event.type === "clusters" ||
      event.type === "strengths" ||
      event.type === "headline" ||
      event.type === "scores"
    ) {
      setRunStageLabel("Analyzing reactions...");
    } else if (event.type === "issues") {
      setRunStageLabel("Diagnosing issues...");
    } else if (event.type === "fixes") {
      setRunStageLabel("Generating rewrite...");
    }

    setResult((prev) => {
      if (!prev) return prev;

      if (event.type === "brief") {
        return { ...prev, brief: event.data };
      } else if (event.type === "persona") {
        return { ...prev, personas: [...prev.personas, event.data] };
      } else if (event.type === "reaction") {
        return { ...prev, reactions: [...prev.reactions, event.data] };
      } else if (event.type === "clusters") {
        return {
          ...prev,
          confusion_clusters: event.data.confusion_clusters,
          disagreements: event.data.disagreements,
        };
      } else if (event.type === "strengths") {
        return { ...prev, strengths: event.data.strengths };
      } else if (event.type === "headline") {
        return {
          ...prev,
          headline_metrics: event.data.headline_metrics,
          age_group_breakdown: event.data.age_group_breakdown ?? prev.age_group_breakdown,
          audience_assumption: event.data.audience_assumption ?? prev.audience_assumption,
          assumptions: event.data.assumptions ?? prev.assumptions,
        };
      } else if (event.type === "scores") {
        return { ...prev, scores: event.data.scores };
      } else if (event.type === "issues") {
        return { ...prev, issues: event.data.issues };
      } else if (event.type === "fixes") {
        return { ...prev, fixes: event.data.fixes, rewrite: event.data.rewrite ?? prev.rewrite };
      } else if (event.type === "done") {
        return { ...prev, summary: event.data.summary, run_id: event.data.run_id ?? prev.run_id };
      }
      return prev;
    });
  }

  async function handleSubmit(input: CampaignInput) {
    setIsRunning(true);
    setError(null);
    setRateLimitError(null);
    setPreflightWarning(null);
    setStageErrors({});
    setRunStageLabel("Understanding campaign...");
    setRetestDelta(null);
    setRunInput(structuredClone(input));
    setResult({ ...EMPTY_RESULT });
    try {
      await runCrashTestStream(input, handleStreamEvent);
    } catch (err) {
      if (err instanceof RateLimitError) {
        setRateLimitError(err);
      } else {
        setError(err instanceof Error ? err.message : "Something went wrong.");
      }
    } finally {
      setIsRunning(false);
      setRunStageLabel(null);
    }
  }

  async function handleRetryAnalysis() {
    if (!result?.run_id) return;
    setIsRetryingAnalysis(true);
    setError(null);
    setRateLimitError(null);
    setStageErrors({});
    setResult((prev) =>
      prev
        ? {
          ...prev,
          confusion_clusters: [],
          disagreements: [],
          strengths: [],
          scores: [],
          issues: [],
          rewrite: null,
          fixes: [],
          summary: "",
        }
        : prev
    );
    try {
      await retryAnalysisStream(result.run_id, handleStreamEvent);
    } catch (err) {
      if (err instanceof RateLimitError) {
        setRateLimitError(err);
      } else {
        setError(err instanceof Error ? err.message : "Retry analysis failed.");
      }
    } finally {
      setIsRetryingAnalysis(false);
    }
  }

  function handleApplyFix(fix: FixSuggestion): "patched" | "copied" {
    if (form.ad_format === "single_image" || form.ad_format === "carousel" || form.ad_format === "video") {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(fix.suggestion).catch(() => { });
      }
      return "copied";
    }

    const targetLower = fix.target.toLowerCase();
    setForm((prev) => {
      if (targetLower.includes("landing")) {
        const existing = prev.landing_page || "";
        return {
          ...prev,
          landing_page: existing ? `${existing}\n\n${fix.suggestion}` : fix.suggestion,
        };
      }

      const content = { ...(prev.advertisement_content || {}) };
      if (prev.ad_format === "text_copy") {
        content.text = content.text ? `${content.text}\n\n${fix.suggestion}` : fix.suggestion;
      } else if (prev.ad_format === "cta_banner") {
        if (targetLower.includes("button") || targetLower.includes("cta")) {
          content.button_text = fix.suggestion;
        } else if (targetLower.includes("subtext")) {
          content.subtext = fix.suggestion;
        } else {
          content.headline = fix.suggestion;
        }
      } else if (prev.ad_format === "email") {
        if (targetLower.includes("subject")) {
          content.subject = fix.suggestion;
        } else if (targetLower.includes("preview")) {
          content.preview_text = fix.suggestion;
        } else {
          content.body = content.body ? `${content.body}\n\n${fix.suggestion}` : fix.suggestion;
        }
      } else if (prev.ad_format === "search_ad") {
        if (targetLower.includes("headline")) {
          const headlines = [...(content.headlines || [""])];
          headlines[0] = fix.suggestion.slice(0, 30);
          content.headlines = headlines;
        } else {
          const descriptions = [...(content.descriptions || [""])];
          descriptions[0] = fix.suggestion.slice(0, 90);
          content.descriptions = descriptions;
        }
      } else if (prev.ad_format === "audio") {
        content.script = content.script ? `${content.script}\n\n${fix.suggestion}` : fix.suggestion;
      }
      return { ...prev, advertisement_content: content };
    });

    return "patched";
  }

  function handleApplyAllRewrite(revisedAd: string, revisedLanding?: string | null) {
    setForm((prev) => {
      const content = { ...(prev.advertisement_content || {}) } as Record<string, unknown>;
      if (prev.ad_format === "text_copy") {
        content.text = revisedAd;
      } else if (prev.ad_format === "audio") {
        content.script = revisedAd;
      } else if (prev.ad_format === "cta_banner") {
        const lines = revisedAd.split("\n").map((l) => l.trim()).filter(Boolean);
        if (lines.length >= 3) {
          content.headline = lines[0];
          content.subtext = lines.slice(1, -1).join(" ");
          content.button_text = lines[lines.length - 1];
        } else {
          content.headline = revisedAd;
        }
      } else if (prev.ad_format === "email") {
        const lines = revisedAd.split("\n");
        if (lines.length >= 3) {
          content.subject = lines[0];
          content.preview_text = lines[1];
          content.body = lines.slice(2).join("\n").trim();
        } else {
          content.body = revisedAd;
        }
      } else if (prev.ad_format === "search_ad") {
        const lines = revisedAd.split("\n").map((l) => l.trim()).filter(Boolean);
        if (lines.length >= 2) {
          content.headlines = [lines[0].slice(0, 30)];
          content.descriptions = [lines.slice(1).join(" ").slice(0, 90)];
        } else {
          content.headlines = [revisedAd.slice(0, 30)];
        }
      }
      return {
        ...prev,
        advertisement_content: content,
        landing_page: revisedLanding !== undefined && revisedLanding !== null ? revisedLanding : prev.landing_page,
      };
    });
  }

  function handleApplyChange(entry: ChangelogEntry): boolean {
    if (!entry.before) return false;
    let replaced = false;

    const replaceOnce = (text: string): string => {
      const idx = text.indexOf(entry.before);
      if (idx === -1 || text.indexOf(entry.before, idx + entry.before.length) !== -1) {
        return text;
      }
      replaced = true;
      return text.slice(0, idx) + entry.after + text.slice(idx + entry.before.length);
    };

    setForm((prev) => {
      const nextLanding = prev.landing_page ? replaceOnce(prev.landing_page) : prev.landing_page;
      const content = { ...(prev.advertisement_content || {}) } as Record<string, unknown>;
      for (const key of ["text", "script", "headline", "subtext", "button_text", "subject", "preview_text", "body"]) {
        if (typeof content[key] === "string") {
          content[key] = replaceOnce(content[key] as string);
        }
      }
      if (Array.isArray(content.headlines)) {
        content.headlines = (content.headlines as string[]).map((h) => replaceOnce(h).slice(0, 30));
      }
      if (Array.isArray(content.descriptions)) {
        content.descriptions = (content.descriptions as string[]).map((d) => replaceOnce(d).slice(0, 90));
      }
      return { ...prev, advertisement_content: content, landing_page: nextLanding };
    });

    return replaced;
  }

  async function handleRetest() {
    if (!result?.run_id) return;
    setIsRetesting(true);
    setError(null);
    setRateLimitError(null);
    try {
      const rt = await retestCampaign(result.run_id, form, includeStressTests);
      setRunInput(structuredClone(form));
      setResult(rt.result);
      setRetestDelta(rt.delta);
    } catch (err) {
      if (err instanceof RateLimitError) {
        setRateLimitError(err);
      } else {
        setError(err instanceof Error ? err.message : "Re-test failed.");
      }
    } finally {
      setIsRetesting(false);
    }
  }

  function handleLoadDemo() {
    setForm(DEMO_CAMPAIGN);
    setError(null);
    setRateLimitError(null);
  }

  function handleDismissError() {
    setError(null);
    setRateLimitError(null);
    setStageErrors({});
  }

  function handleBannerRetry() {
    if (result?.run_id && (Object.keys(stageErrors).length > 0 || (result.reactions.length > 0 && !result.summary))) {
      handleRetryAnalysis();
    } else {
      handleSubmit(form);
    }
  }

  const hasAnyResultData = Boolean(
    result &&
    (result.brief ||
      result.personas.length > 0 ||
      result.reactions.length > 0 ||
      result.summary ||
      result.scores.length > 0 ||
      result.fixes.length > 0 ||
      result.headline_metrics ||
      result.confusion_clusters.length > 0 ||
      result.strengths.length > 0)
  );

  const reactionList = result?.reactions ?? [];

  function getReactionKind(reaction: PersonaReaction): PersonaKind | undefined {
    return (
      reaction.kind ||
      result?.personas.find((p) => p.id === reaction.persona_id)?.kind
    );
  }

  const audienceReactions = reactionList.filter((r) => getReactionKind(r) === "audience");
  const stressTestGroups = PERSONA_KIND_GROUPS.filter((g) => g.kind !== "audience")
    .map((group) => ({
      ...group,
      items: reactionList.filter((r) => getReactionKind(r) === group.kind),
    }))
    .filter((g) => g.items.length > 0);
  const ungroupedReactions = reactionList.filter((r) => !getReactionKind(r));

  const stopCount = audienceReactions.filter((r) => r.would_stop).length;
  const continueCount = audienceReactions.filter((r) => r.would_continue).length;
  const highTrustCount = audienceReactions.filter((r) => r.trust_level === "high").length;

  function handleOpenExampleCampaign(input: CampaignInput) {
    setForm(input);
    setError(null);
    window.location.hash = "#/app";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (!isWorkspace) {
    return (
      <div className="cc-shell">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <PillNav onNavigateSection={handleNavigateSection} />
        <main id="main-content" className="cc-landing">
          <HeroSection />
          <BentoSection />
          <ExampleReportsSection onLoadExample={handleOpenExampleCampaign} />
        </main>
      </div>
    );
  }

  return (
    <div className="app" style={{ paddingTop: "80px" }}>
      <a href="#workspace-main" className="skip-link">
        Skip to workspace
      </a>
      <PillNav
        onNavigateSection={handleNavigateSection}
        tagline="Crash-test your marketing campaign before you spend money on it."
      />

      <div className="app-body">
        <aside className="app-sidebar">
          <UploadForm
            form={form}
            onChange={setForm}
            onSubmit={handleSubmit}
            onRetest={handleRetest}
            canRetest={Boolean(result?.run_id)}
            includeStressTests={includeStressTests}
            onIncludeStressTestsChange={setIncludeStressTests}
            isRunning={isRunning}
            isRetesting={isRetesting}
            runStageLabel={runStageLabel}
          />
        </aside>

        <main id="workspace-main" className="app-report">
          <div className="report-container">
            <ErrorBanner
              error={error}
              rateLimitError={rateLimitError}
              stageErrors={stageErrors}
              onDismiss={handleDismissError}
              onRetry={!isRunning ? handleBannerRetry : undefined}
              isRetrying={isRetryingAnalysis || isRunning}
            />

            {preflightWarning && (
              <div className="results-error-banner" role="status">
                <div className="results-error-banner__top">
                  <p className="results-error-banner__message">{preflightWarning}</p>
                  <button
                    type="button"
                    className="results-error-banner__dismiss"
                    onClick={() => setPreflightWarning(null)}
                    aria-label="Dismiss warning"
                  >
                    ×
                  </button>
                </div>
              </div>
            )}

            {(lightMode || result?.light_mode) && (
              <div className="assumptions-row" style={{ marginBottom: "12px" }}>
                <span className="assumption-chip" title="DEV_LIGHT_MODE=1: reduced persona roster (2 audience, 1 contrast, 1 off-target)">
                  Light mode
                </span>
              </div>
            )}

            {!hasAnyResultData && !isRunning && (
              <div className="empty-state">
                <div className="empty-state__hero">
                  <h1 className="empty-state__title">Test your campaign before you spend</h1>
                  <p className="empty-state__sub">
                    See where your ad loses attention, triggers skepticism, or breaks on the landing page.
                  </p>
                  <button
                    type="button"
                    className="demo-button"
                    onClick={handleLoadDemo}
                  >
                    Load demo campaign
                  </button>
                </div>

                <ol className="steps-strip">
                  <li className="steps-strip__item">
                    <span className="steps-strip__num">1</span>
                    <span className="steps-strip__text">Personas are built from your audience</span>
                  </li>
                  <li className="steps-strip__item">
                    <span className="steps-strip__num">2</span>
                    <span className="steps-strip__text">They each read the ad independently</span>
                  </li>
                  <li className="steps-strip__item">
                    <span className="steps-strip__num">3</span>
                    <span className="steps-strip__text">You see where it breaks and what to fix</span>
                  </li>
                </ol>
              </div>
            )}

            {isRunning && (
              <div className="running-banner">
                <span className="spinner" aria-hidden="true" />
                <span>
                  {runStageLabel || "Running personas against the campaign…"}
                  {result && result.personas.length > 0 && (
                    <span className="running-banner__counts">
                      {" "}({result.personas.length} personas generated, {result.reactions.length} reacted)
                    </span>
                  )}
                </span>
              </div>
            )}

            {result && hasAnyResultData && (
              <div className="report">
                {result.assumptions && result.assumptions.length > 0 && (
                  <div className="assumptions-row" aria-label="Inferred assumptions">
                    {result.assumptions.map((a) => (
                      <span key={a} className="assumption-chip">
                        {a}
                      </span>
                    ))}
                  </div>
                )}
                {result.brief && <CampaignBriefCard brief={result.brief} />}
                {result.summary && <p className="report__summary">{result.summary}</p>}

                {result.headline_metrics && (
                  <section className="report__section">
                    <h2>Headline metrics</h2>
                    <HeadlineMetricsPanel metrics={result.headline_metrics} />
                  </section>
                )}

                {retestDelta && (
                  <section className="report__section">
                    <h2>Before / After Re-test Delta</h2>
                    <DeltaPanel delta={retestDelta} />
                  </section>
                )}

                {result.scores.length > 0 && (
                  <section className="report__section">
                    <h2>Scores</h2>
                    <p className="scores-helper">All scores: higher is better.</p>
                    <div className="score-list">
                      {result.scores.map((s) => (
                        <ScoreBar key={s.dimension} {...s} />
                      ))}
                    </div>
                  </section>
                )}

                {result.age_group_breakdown && result.age_group_breakdown.length > 0 && (
                  <section className="report__section">
                    <h2>By age group</h2>
                    <AgeGroupBreakdownPanel
                      groups={result.age_group_breakdown}
                      assumption={result.audience_assumption}
                    />
                  </section>
                )}

                {result.strengths.length > 0 && (
                  <section className="report__section">
                    <h2>What's working, keep this</h2>
                    <StrengthsPanel
                      strengths={result.strengths}
                      reactions={result.reactions}
                      personas={result.personas}
                    />
                  </section>
                )}

                {result.confusion_clusters.length > 0 && (
                  <section className="report__section">
                    <h2>Confusion points</h2>
                    <ConfusionClusters
                      clusters={result.confusion_clusters}
                      reactions={result.reactions}
                      personas={result.personas}
                    />
                  </section>
                )}

                {result.disagreements.length > 0 && (
                  <section className="report__section">
                    <h2>Where personas disagree</h2>
                    <DisagreementPanel
                      disagreements={result.disagreements}
                      reactions={result.reactions}
                      personas={result.personas}
                    />
                  </section>
                )}

                {(result.personas.length > 0 || audienceReactions.length > 0) && (
                  <section className="report__section">
                    <h2>Persona reactions</h2>

                    <div className="persona-summary-bar" aria-live="polite">
                      <span className="persona-summary-bar__stat">
                        <strong>{audienceReactions.length}</strong> audience reacted
                      </span>
                      {audienceReactions.length > 0 && (
                        <>
                          <span className="persona-summary-bar__sep" aria-hidden="true">·</span>
                          <span className="persona-summary-bar__stat persona-summary-bar__stat--good">
                            <strong>{stopCount}</strong> stop scroll
                          </span>
                          <span className="persona-summary-bar__sep" aria-hidden="true">·</span>
                          <span className="persona-summary-bar__stat persona-summary-bar__stat--good">
                            <strong>{continueCount}</strong> continue
                          </span>
                          <span className="persona-summary-bar__sep" aria-hidden="true">·</span>
                          <span className="persona-summary-bar__stat">
                            <strong>{highTrustCount}</strong> high trust
                          </span>
                        </>
                      )}
                    </div>

                    {audienceReactions.length > 0 && (
                      <div className="persona-group">
                        <h3 className="persona-group__heading">Audience</h3>
                        <div className="persona-list">
                          {audienceReactions.map((r) => (
                            <PersonaCard
                              key={r.persona_id}
                              reaction={r}
                              persona={result.personas.find((p) => p.id === r.persona_id)}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {ungroupedReactions.length > 0 && (
                      <div className="persona-group">
                        <div className="persona-list">
                          {ungroupedReactions.map((r) => (
                            <PersonaCard
                              key={r.persona_id}
                              reaction={r}
                              persona={result.personas.find((p) => p.id === r.persona_id)}
                            />
                          ))}
                        </div>
                      </div>
                    )}
                  </section>
                )}

                {stressTestGroups.length > 0 && (
                  <section className="report__section">
                    <h2>Stress tests</h2>
                    {stressTestGroups.map((group) => (
                      <div key={group.kind} className="persona-group">
                        <h3 className="persona-group__heading">{group.label}</h3>
                        <div className="persona-list">
                          {group.items.map((r) => (
                            <PersonaCard
                              key={r.persona_id}
                              reaction={r}
                              persona={result.personas.find((p) => p.id === r.persona_id)}
                            />
                          ))}
                        </div>
                      </div>
                    ))}
                  </section>
                )}

                {(result.rewrite || result.fixes.length > 0) && (
                  <section className="report__section">
                    <h2>{result.rewrite ? "Suggested rewrite" : "Suggested fixes"}</h2>
                    <FixSuggestions
                      fixes={result.fixes}
                      rewrite={result.rewrite}
                      issues={result.issues}
                      form={form}
                      originalInput={runInput}
                      adFormat={form.ad_format}
                      onApplyFix={handleApplyFix}
                      onApplyAllRewrite={handleApplyAllRewrite}
                      onApplyChange={handleApplyChange}
                      onRetest={handleRetest}
                      canRetest={Boolean(result.run_id)}
                      includeStressTests={includeStressTests}
                      onIncludeStressTestsChange={setIncludeStressTests}
                      isRetesting={isRetesting}
                    />
                  </section>
                )}
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
