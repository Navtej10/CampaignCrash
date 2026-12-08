import type { RetestDelta } from "../types";

function formatPctDelta(change: number): string {
  const pct = Math.round(change * 100);
  return pct > 0 ? `+${pct}%` : `${pct}%`;
}

function deltaClass(val: number): string {
  if (val > 0) return "delta-val--up";
  if (val < 0) return "delta-val--down";
  return "delta-val--flat";
}

export default function DeltaPanel({ delta }: { delta: RetestDelta }) {
  const { headline_delta: h, score_deltas, cluster_changes, included_persona_kinds } = delta;
  const includesStressTests = Boolean(
    included_persona_kinds?.some((k) => k === "contrast" || k === "off_target")
  );

  const trustBeforeHigh = h.trust_before?.high ?? 0;
  const trustAfterHigh = h.trust_after?.high ?? 0;
  const trustBeforeMed = h.trust_before?.medium ?? 0;
  const trustAfterMed = h.trust_after?.medium ?? 0;
  const trustBeforeLow = h.trust_before?.low ?? 0;
  const trustAfterLow = h.trust_after?.low ?? 0;

  return (
    <div className="delta-panel">
      <p className="delta-scope-note">
        {includesStressTests
          ? "Personas included: Audience + Stress tests (Contrast & Off-target)"
          : "Personas included: Audience only (stress tests excluded)"}
      </p>

      <div className="delta-headline-row">
        <div className="delta-stat">
          <span className="delta-stat__label">Stop Rate</span>
          <span className="delta-stat__nums">
            {Math.round(h.stop_rate_before * 100)}% → {Math.round(h.stop_rate_after * 100)}%{" "}
            <strong className={deltaClass(h.stop_rate_change)}>
              ({formatPctDelta(h.stop_rate_change)})
            </strong>
          </span>
        </div>
        <div className="delta-stat">
          <span className="delta-stat__label">Continue Rate</span>
          <span className="delta-stat__nums">
            {Math.round(h.continue_rate_before * 100)}% → {Math.round(h.continue_rate_after * 100)}%{" "}
            <strong className={deltaClass(h.continue_rate_change)}>
              ({formatPctDelta(h.continue_rate_change)})
            </strong>
          </span>
        </div>
        <div className="delta-stat">
          <span className="delta-stat__label">Trust (High / Med / Low)</span>
          <span className="delta-stat__nums delta-stat__nums--compact">
            {trustBeforeHigh}/{trustBeforeMed}/{trustBeforeLow} →{" "}
            {trustAfterHigh}/{trustAfterMed}/{trustAfterLow}
          </span>
        </div>
      </div>

      <div className="delta-scores-grid">
        {score_deltas.map((sd) => (
          <div key={sd.dimension} className="delta-score-chip">
            <span className="delta-score-chip__dim">{sd.dimension}</span>
            <span className="delta-score-chip__val">
              {sd.before} → {sd.after}{" "}
              <strong className={deltaClass(sd.change)}>
                ({sd.change > 0 ? `+${sd.change}` : sd.change})
              </strong>
            </span>
          </div>
        ))}
      </div>

      {cluster_changes.length > 0 && (
        <div className="delta-clusters">
          {cluster_changes.map((cc) => (
            <div key={`${cc.status}-${cc.label}`} className={`delta-cluster delta-cluster--${cc.status}`}>
              <span className={`delta-cluster__badge delta-cluster__badge--${cc.status}`}>
                {cc.status}
              </span>
              <div>
                <strong>{cc.label}</strong>
                {cc.matched_with && cc.matched_with !== cc.label && (
                  <span className="delta-cluster__matched"> (was: {cc.matched_with})</span>
                )}
                <p className="delta-cluster__reason">{cc.reason}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {delta.claims_diff && (delta.claims_diff.added.length > 0 || delta.claims_diff.removed.length > 0) && (
        <div className="delta-clusters">
          {delta.claims_diff.added.map((c) => (
            <div key={`added-${c}`} className="delta-cluster delta-cluster--resolved">
              <span className="delta-cluster__badge delta-cluster__badge--resolved">claim added</span>
              <span>"{c}"</span>
            </div>
          ))}
          {delta.claims_diff.removed.map((c) => (
            <div key={`removed-${c}`} className="delta-cluster delta-cluster--new">
              <span className="delta-cluster__badge delta-cluster__badge--new">claim removed</span>
              <span>"{c}"</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
