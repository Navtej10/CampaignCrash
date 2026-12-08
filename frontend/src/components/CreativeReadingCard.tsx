import type { CreativeReading } from "../types";

interface Props {
  reading: CreativeReading;
}

export default function CreativeReadingCard({ reading }: Props) {
  return (
    <div className="brief-card" style={{ padding: "14px" }}>
      <div className="brief-card__title-group" style={{ marginBottom: "10px" }}>
        <span className="brief-card__title">Creative reading</span>
        <span className="brief-card__meta">
          {reading.text_blocks.length} text block{reading.text_blocks.length === 1 ? "" : "s"}
          {reading.legibility_issues.length > 0
            ? ` · ${reading.legibility_issues.length} legibility issue${reading.legibility_issues.length === 1 ? "" : "s"}`
            : ""}
        </span>
      </div>

      <div className="brief-card__grid">
        {reading.first_two_seconds && (
          <div className="brief-card__field">
            <span className="brief-card__label">First 2 seconds</span>
            <p className="brief-card__value">{reading.first_two_seconds}</p>
          </div>
        )}

        {reading.imagery?.description && (
          <div className="brief-card__field">
            <span className="brief-card__label">Imagery</span>
            <p className="brief-card__value">
              {reading.imagery.description}
              {reading.imagery.relation_to_text ? ` (${reading.imagery.relation_to_text})` : ""}
            </p>
          </div>
        )}
      </div>

      {reading.visual_hierarchy.length > 0 && (
        <div className="brief-card__block" style={{ marginTop: "10px" }}>
          <span className="brief-card__label">Visual hierarchy (eye order)</span>
          <ol style={{ margin: "6px 0 0 18px", padding: 0, fontSize: "0.88rem" }}>
            {reading.visual_hierarchy.slice(0, 5).map((item, idx) => (
              <li key={idx} style={{ marginBottom: "3px" }}>
                <strong>{item.element}</strong> — {item.reason}
              </li>
            ))}
          </ol>
        </div>
      )}

      {reading.legibility_issues.length > 0 && (
        <div className="brief-card__block" style={{ marginTop: "10px" }}>
          <span className="brief-card__label">Legibility issues</span>
          <ul className="brief-claims-list">
            {reading.legibility_issues.map((iss) => (
              <li key={iss.id} className="brief-claim">
                <span className="brief-claim__id">{iss.id}</span>
                <span className="brief-claim__type">{iss.severity}</span>
                <span className="brief-claim__text">
                  {iss.element}: {iss.issue}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {reading.timeline_summary && (
        <div className="brief-card__block" style={{ marginTop: "10px" }}>
          <span className="brief-card__label">Timeline summary</span>
          <p className="brief-card__value" style={{ marginTop: "4px" }}>
            Hook: {reading.timeline_summary.hook} · Changes: {reading.timeline_summary.text_changes}
            {reading.timeline_summary.cta_first_seen_at
              ? ` · CTA first seen: ${reading.timeline_summary.cta_first_seen_at}`
              : ""}
          </p>
        </div>
      )}
    </div>
  );
}
