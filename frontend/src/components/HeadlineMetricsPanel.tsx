import type { HeadlineMetrics } from "../types";

export default function HeadlineMetricsPanel({ metrics }: { metrics: HeadlineMetrics }) {
  const stopPct = Math.round(metrics.stop_rate * 100);
  const contPct = Math.round(metrics.continue_rate * 100);
  const contOfStoppedPct =
    metrics.stop_count > 0
      ? Math.round((metrics.continue_count / metrics.stop_count) * 100)
      : 0;
  const { high = 0, medium = 0, low = 0 } = metrics.trust_distribution;

  return (
    <div className="headline-metrics">
      <div className="headline-metric-card">
        <span className="headline-metric-card__label">Stopped</span>
        <span className="headline-metric-card__value">{metrics.stop_summary}</span>
        <span className="headline-metric-card__sub">{stopPct}% stopped scroll</span>
      </div>
      <div className="headline-metric-card">
        <span className="headline-metric-card__label">Continued (of stopped)</span>
        <span className="headline-metric-card__value">
          {metrics.stop_count > 0
            ? `${metrics.continue_count}/${metrics.stop_count}`
            : metrics.continue_summary}
        </span>
        <span className="headline-metric-card__sub">
          {metrics.stop_count > 0
            ? `${contOfStoppedPct}% of stopped · ${contPct}% total`
            : `${contPct}% would continue`}
        </span>
      </div>
      <div className="headline-metric-card">
        <span className="headline-metric-card__label">Trust Distribution</span>
        <div className="trust-pills">
          <span className="trust-pill trust-pill--high">High: {high}</span>
          <span className="trust-pill trust-pill--medium">Med: {medium}</span>
          <span className="trust-pill trust-pill--low">Low: {low}</span>
        </div>
      </div>
    </div>
  );
}
