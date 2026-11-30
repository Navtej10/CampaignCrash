import type { AgeGroupBreakdown } from "../types";

interface Props {
  groups: AgeGroupBreakdown[];
  assumption?: string | null;
}

export default function AgeGroupBreakdownPanel({ groups, assumption }: Props) {
  if (groups.length === 0) return null;

  return (
    <div className="age-group-section">
      {assumption && <p className="audience-assumption">{assumption}</p>}
      <p className="age-group-note">Small sample: directional only</p>
      <div className="age-group-grid">
        {groups.map((g) => (
          <div key={g.age_band} className="age-group-card">
            <div className="age-group-card__head">
              <span className="age-group-card__band">{g.age_band}</span>
              <span className="age-group-card__count">
                {g.persona_count} persona{g.persona_count === 1 ? "" : "s"}
              </span>
            </div>
            <div className="age-group-card__counts">
              <span>{g.stop_count} of {g.persona_count} stopped</span>
              <span>·</span>
              <span>{g.continue_count} of {g.persona_count} continued</span>
            </div>
            {g.top_objection && (
              <p className="age-group-card__objection">
                <strong>Top objection:</strong> {g.top_objection}
              </p>
            )}
            {Object.keys(g.mean_scores).length > 0 && (
              <div className="age-group-card__scores">
                {Object.entries(g.mean_scores).map(([dim, val]) => (
                  <span key={dim} className="age-group-card__score-chip">
                    {dim}: {val}/10
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
