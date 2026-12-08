import type { ConfusionCluster, CrashTestResult } from "../types";
import HeadlineMetricsPanel from "./HeadlineMetricsPanel";
import ScoreBar from "./ScoreBar";

interface Props {
  result: CrashTestResult;
  isRunning: boolean;
  runStageLabel: string | null;
  lightMode: boolean;
  onOpenIssue: (clusterLabel: string) => void;
  onOpenFix: (changelogIndex: number) => void;
}

const SEVERITY_ORDER: Record<ConfusionCluster["severity"], number> = {
  high: 0,
  medium: 1,
  low: 2,
};

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

export default function OverviewTab({
  result,
  isRunning,
  runStageLabel,
  lightMode,
  onOpenIssue,
  onOpenFix,
}: Props) {
  const audienceIds = new Set(
    (result.personas.length > 0
      ? result.personas.filter((p) => p.kind === "audience").map((p) => p.id)
      : result.reactions.filter((r) => r.kind === "audience").map((r) => r.persona_id))
  );
  const totalAudience = audienceIds.size;

  const topIssues = [...result.confusion_clusters]
    .sort((a, b) => {
      const sevDiff = SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity];
      if (sevDiff !== 0) return sevDiff;
      return b.raised_by.length - a.raised_by.length;
    })
    .slice(0, 3);

  const issueLabelById: Record<string, string> = {};
  for (const iss of result.issues ?? []) {
    issueLabelById[iss.issue_id] = iss.label;
  }

  const topChanges = (result.rewrite?.changelog ?? []).slice(0, 3);

  const stages = [
    { id: "brief", label: "Brief", done: Boolean(result.brief) },
    { id: "personas", label: "Personas", done: result.personas.length > 0 && result.reactions.length > 0 },
    {
      id: "reactions",
      label: "Reactions",
      done: result.personas.length > 0 && result.reactions.length >= result.personas.length,
    },
    {
      id: "analysis",
      label: "Analysis",
      done: result.scores.length > 0 || result.confusion_clusters.length > 0,
    },
    {
      id: "fixes",
      label: "Fixes",
      done: Boolean(result.rewrite || result.fixes.length > 0 || result.summary),
    },
  ];

  const reactedIds = new Set(result.reactions.map((r) => r.persona_id));

  return (
    <div className="tab-panel-stack">
      {isRunning && (
        <div className="progress-strip" aria-live="polite">
          <div className="progress-strip__top">
            <span className="spinner" aria-hidden="true" />
            <span className="progress-strip__label">
              {runStageLabel || "Running personas against the campaign…"}
            </span>
          </div>
          <ol className="progress-strip__stages">
            {stages.map((st, idx) => {
              const prevDone = idx === 0 || stages[idx - 1].done;
              const state = st.done ? "done" : prevDone ? "active" : "pending";
              return (
                <li key={st.id} className={`progress-stage progress-stage--${state}`}>
                  <span className="progress-stage__dot" aria-hidden="true" />
                  <span>{st.label}</span>
                </li>
              );
            })}
          </ol>
          {result.personas.length > 0 && (
            <div className="progress-strip__avatars" aria-label="Streaming personas">
              {result.personas.map((p) => {
                const reacted = reactedIds.has(p.id);
                return (
                  <span
                    key={p.id}
                    className={`persona-avatar-pill ${reacted ? "persona-avatar-pill--done" : ""}`}
                    title={`${p.name}${reacted ? " (reacted)" : " (reading…)"}`}
                  >
                    {getInitials(p.name)}
                  </span>
                );
              })}
            </div>
          )}
        </div>
      )}

      {((result.assumptions && result.assumptions.length > 0) || lightMode || result.light_mode) && (
        <div className="assumptions-row" aria-label="Inferred assumptions">
          {(lightMode || result.light_mode) && (
            <span
              className="assumption-chip"
              title="DEV_LIGHT_MODE=1: reduced persona roster (2 audience, 1 contrast, 1 off-target)"
            >
              Light mode
            </span>
          )}
          {result.assumptions?.map((a) => (
            <span key={a} className="assumption-chip">
              {a}
            </span>
          ))}
        </div>
      )}

      {result.summary && <p className="report__summary">{result.summary}</p>}

      {result.headline_metrics ? (
        <section className="report__section">
          <h2>Funnel</h2>
          <HeadlineMetricsPanel metrics={result.headline_metrics} />
        </section>
      ) : (
        isRunning && (
          <div className="tab-loading-card">
            <span className="spinner" aria-hidden="true" />
            <span>Calculating funnel metrics…</span>
          </div>
        )
      )}

      {result.scores.length > 0 && (
        <section className="report__section">
          <div className="section-head-inline">
            <h2>Scores</h2>
            <span className="scores-helper">Higher is better</span>
          </div>
          <div className="score-grid">
            {result.scores.map((s) => (
              <ScoreBar key={s.dimension} {...s} />
            ))}
          </div>
        </section>
      )}

      {topIssues.length > 0 && (
        <section className="report__section">
          <h2>Top issues</h2>
          <div className="overview-links-list">
            {topIssues.map((cluster) => {
              const audienceRaised = cluster.raised_by.filter((id) => audienceIds.has(id)).length;
              return (
                <button
                  key={cluster.label}
                  type="button"
                  className={`overview-issue-row overview-issue-row--${cluster.severity}`}
                  onClick={() => onOpenIssue(cluster.label)}
                >
                  <div className="overview-issue-row__main">
                    <span className={`cluster-card__severity cluster-severity--${cluster.severity}`}>
                      {cluster.severity}
                    </span>
                    <span className="overview-issue-row__title">{cluster.label}</span>
                  </div>
                  <div className="overview-issue-row__meta">
                    <span>
                      {totalAudience > 0
                        ? `${audienceRaised} of ${totalAudience} audience`
                        : `${cluster.raised_by.length} raised`}
                    </span>
                    <span aria-hidden="true">→</span>
                  </div>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {topChanges.length > 0 && (
        <section className="report__section">
          <h2>Top changes</h2>
          <div className="top-changes-row__chips">
            {topChanges.map((entry, idx) => (
              <button
                key={`${entry.issue_id}-${idx}`}
                type="button"
                className="top-change-chip top-change-chip--link"
                onClick={() => onOpenFix(idx)}
              >
                <span>{issueLabelById[entry.issue_id] || entry.location}</span>
                <span className={`effort-tag effort-tag--${entry.effort}`}>{entry.effort}</span>
                <span aria-hidden="true">→</span>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
