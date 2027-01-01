import { useEffect, useRef, useState } from "react";
import {
  RateLimitError,
  getHealth,
  retestCampaign,
  retryAnalysisStream,
  runCrashTestStream,
} from "./api/client";
import DeltaPanel from "./components/DeltaPanel";
import ErrorBanner from "./components/ErrorBanner";
import FixSuggestions from "./components/FixSuggestions";
import IssuesTab from "./components/IssuesTab";
import OverviewTab from "./components/OverviewTab";
import PersonasTab from "./components/PersonasTab";
import ResultsTabs, { type ResultsTabId, type ResultsTabItem } from "./components/ResultsTabs";
import UploadForm from "./components/UploadForm";
import { BentoSection } from "./components/landing/BentoSection";
import { CtaFooterSection } from "./components/landing/CtaFooterSection";
import { ExampleReportsSection } from "./components/landing/ExampleReportsSection";
import { FaqSection } from "./components/landing/FaqSection";
import { HeroSection } from "./components/landing/HeroSection";
import { HowItWorksSection } from "./components/landing/HowItWorksSection";
import { LimitationsSection } from "./components/landing/LimitationsSection";
import { WhatYouGetSection } from "./components/landing/WhatYouGetSection";
import { PillNav } from "./components/ui";
import { DEMO_MOCK_RESULT } from "./data/demoMockResult";
import type {
  CampaignInput,
  ChangelogEntry,
  CrashTestResult,
  FixSuggestion,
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

const VALID_TABS: ResultsTabId[] = ["overview", "personas", "issues", "fixes", "compare"];

function getIsWorkspaceHash(): boolean {
  return typeof window !== "undefined" && window.location.hash.startsWith("#/app");
}

function getTabFromHash(): ResultsTabId {
  if (typeof window === "undefined") return "overview";
  const match = window.location.hash.match(/^#\/app\/([a-z]+)/i);
  if (match) {
    const candidate = match[1].toLowerCase() as ResultsTabId;
    if (VALID_TABS.includes(candidate)) {
      return candidate;
    }
  }
  return "overview";
}

export default function App() {
  const [isWorkspace, setIsWorkspace] = useState<boolean>(getIsWorkspaceHash);
  const [activeTab, setActiveTab] = useState<ResultsTabId>(getTabFromHash);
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
  const [focusedClusterLabel, setFocusedClusterLabel] = useState<string | null>(null);
  const [focusedChangelogIndex, setFocusedChangelogIndex] = useState<number | null>(null);
  const [demoMode, setDemoMode] = useState<"live" | "mock">("live");

  const reportTopRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function onHashChange() {
      setIsWorkspace(getIsWorkspaceHash());
      setActiveTab(getTabFromHash());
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

  const effectiveTab: ResultsTabId =
    activeTab === "compare" && !retestDelta ? "overview" : activeTab;

  function scrollReportToTop() {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const el = reportTopRef.current;
    if (el) {
      const rect = el.getBoundingClientRect();
      if (rect.top < 156 || window.scrollY > 120) {
        const targetY = Math.max(0, window.scrollY + rect.top - 168);
        window.scrollTo({ top: targetY, behavior: prefersReduced ? "auto" : "smooth" });
      }
    }
  }

  function navigateToTab(tab: ResultsTabId) {
    setActiveTab(tab);
    const targetHash = `#/app/${tab}`;
    if (window.location.hash !== targetHash) {
      window.location.hash = targetHash;
    }
    if (tab !== "issues") setFocusedClusterLabel(null);
    if (tab !== "fixes") setFocusedChangelogIndex(null);
    scrollReportToTop();
  }

  function handleOpenIssue(clusterLabel: string) {
    setFocusedClusterLabel(clusterLabel);
    navigateToTab("issues");
  }

  function handleOpenFix(changelogIndex: number) {
    setFocusedChangelogIndex(changelogIndex);
    navigateToTab("fixes");
  }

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
      setResult((prev) =>
        prev ? { ...prev, run_id: event.data.run_id, light_mode: event.data.light_mode } : prev
      );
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
    setError(null);
    setRateLimitError(null);
    setPreflightWarning(null);
    setStageErrors({});
    setRetestDelta(null);
    setFocusedClusterLabel(null);
    setFocusedChangelogIndex(null);
    setRunInput(structuredClone(input));

    if (demoMode === "mock") {
      setResult(DEMO_MOCK_RESULT);
      navigateToTab("overview");
      return;
    }

    setIsRunning(true);
    setRunStageLabel("Understanding campaign...");
    setResult({ ...EMPTY_RESULT });
    navigateToTab("overview");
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
        navigator.clipboard.writeText(fix.suggestion).catch(() => {});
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
      navigateToTab("compare");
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

  function handleClear() {
    setForm(initialForm);
    setResult(null);
    setRunInput(null);
    setRetestDelta(null);
    setError(null);
    setRateLimitError(null);
    setPreflightWarning(null);
    setStageErrors({});
    setRunStageLabel(null);
    setFocusedClusterLabel(null);
    setFocusedChangelogIndex(null);
    setActiveTab("overview");
    if (typeof window !== "undefined" && window.location.hash !== "#/app") {
      window.location.hash = "#/app";
    }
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

  function handleOpenExampleCampaign(input: CampaignInput) {
    setForm(input);
    setError(null);
    window.location.hash = "#/app/overview";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const personasCount = result ? result.reactions.length || result.personas.length : 0;
  const issuesCount = result ? result.confusion_clusters.length : 0;
  const fixesCount = result
    ? result.rewrite
      ? result.rewrite.changelog.length
      : result.fixes.length
    : 0;

  const tabs: ResultsTabItem[] = [
    {
      id: "overview",
      label: "Overview",
      isStreaming: isRunning && (!result?.summary || !result?.headline_metrics || result.scores.length === 0),
    },
    {
      id: "personas",
      label: "Personas",
      count: personasCount,
      isStreaming:
        isRunning &&
        (!result || result.personas.length === 0 || result.reactions.length < result.personas.length),
    },
    {
      id: "issues",
      label: "Issues",
      count: issuesCount,
      isStreaming:
        isRunning &&
        (!result || (result.confusion_clusters.length === 0 && result.strengths.length === 0 && !result.summary)),
    },
    {
      id: "fixes",
      label: "Fixes",
      count: fixesCount,
      isStreaming:
        isRunning &&
        (!result || (!result.rewrite && result.fixes.length === 0 && !result.summary)),
    },
    ...(retestDelta
      ? [
          {
            id: "compare" as const,
            label: "Compare",
          },
        ]
      : []),
  ];

  if (!isWorkspace) {
    return (
      <div className="cc-shell">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <PillNav onNavigateSection={handleNavigateSection} />
        <main id="main-content" className="cc-landing">
          <HeroSection />
          <HowItWorksSection />
          <BentoSection />
          <ExampleReportsSection onLoadExample={handleOpenExampleCampaign} />
          <WhatYouGetSection />
          <LimitationsSection />
          <FaqSection />
        </main>
        <CtaFooterSection />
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

        <main
          id="workspace-main"
          className={`app-report ${result && (hasAnyResultData || isRunning) ? "app-report--with-tabs" : ""}`}
        >
          <div className="report-container" ref={reportTopRef}>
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

            {!hasAnyResultData && !isRunning && (
              <>
                {(lightMode || result?.light_mode) && (
                  <div className="assumptions-row">
                    <span
                      className="assumption-chip"
                      title="DEV_LIGHT_MODE=1: reduced persona roster (2 audience, 1 contrast, 1 off-target)"
                    >
                      Light mode
                    </span>
                  </div>
                )}
                <div className="empty-state">
                  <div className="empty-state__hero">
                    <h1 className="empty-state__title">Test your campaign before you spend</h1>
                    <p className="empty-state__sub">
                      See where your ad loses attention, triggers skepticism, or breaks on the landing page.
                    </p>
                    <div className="demo-actions">
                      <button type="button" className="demo-button" onClick={handleLoadDemo}>
                        {demoMode === "mock" ? "Load demo campaign (Mock)" : "Load demo campaign"}
                      </button>
                      <div className="demo-mode-toggle" role="radiogroup" aria-label="Demo campaign mode">
                        <label
                          className={`demo-mode-option ${demoMode === "live" ? "demo-mode-option--active" : ""}`}
                        >
                          <input
                            type="radio"
                            name="demo-mode"
                            value="live"
                            checked={demoMode === "live"}
                            onChange={() => setDemoMode("live")}
                          />
                          <span>Form only</span>
                        </label>
                        <label
                          className={`demo-mode-option ${demoMode === "mock" ? "demo-mode-option--active" : ""}`}
                        >
                          <input
                            type="radio"
                            name="demo-mode"
                            value="mock"
                            checked={demoMode === "mock"}
                            onChange={() => setDemoMode("mock")}
                          />
                          <span>Mock mode (instant UI, no API)</span>
                        </label>
                      </div>
                    </div>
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
              </>
            )}

            {result && (hasAnyResultData || isRunning) && (
              <div className="report">
                <ResultsTabs
                  tabs={tabs}
                  activeTab={effectiveTab}
                  onSelectTab={navigateToTab}
                  onClear={!isRunning ? handleClear : undefined}
                  isClearDisabled={isRunning || isRetesting}
                />

                <div
                  role="tabpanel"
                  id={`results-panel-${effectiveTab}`}
                  aria-labelledby={`results-tab-${effectiveTab}`}
                  tabIndex={0}
                  className="results-tabpanel"
                >
                  {effectiveTab === "overview" && (
                    <OverviewTab
                      result={result}
                      isRunning={isRunning}
                      runStageLabel={runStageLabel}
                      lightMode={lightMode}
                      onOpenIssue={handleOpenIssue}
                      onOpenFix={handleOpenFix}
                    />
                  )}

                  {effectiveTab === "personas" && (
                    <PersonasTab
                      personas={result.personas}
                      reactions={result.reactions}
                      ageGroups={result.age_group_breakdown}
                      audienceAssumption={result.audience_assumption}
                      isRunning={isRunning}
                    />
                  )}

                  {effectiveTab === "issues" && (
                    <IssuesTab
                      result={result}
                      isRunning={isRunning}
                      focusedClusterLabel={focusedClusterLabel}
                    />
                  )}

                  {effectiveTab === "fixes" && (
                    <div className="tab-panel-stack">
                      {result.rewrite || result.fixes.length > 0 ? (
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
                            focusedChangelogIndex={focusedChangelogIndex}
                          />
                        </section>
                      ) : (
                        <div className="tab-empty-state">
                          {isRunning ? (
                            <>
                              <span className="spinner" aria-hidden="true" />
                              <p>Fixes will appear when the analysis finishes.</p>
                            </>
                          ) : (
                            <p>No fixes were generated for this run.</p>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {effectiveTab === "compare" && retestDelta && (
                    <div className="tab-panel-stack">
                      <section className="report__section">
                        <h2>Before / After Re-test Delta</h2>
                        <DeltaPanel delta={retestDelta} />
                      </section>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
