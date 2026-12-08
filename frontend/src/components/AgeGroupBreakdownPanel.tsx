import type { AgeGroupBreakdown } from "../types";

interface Props {
  groups: AgeGroupBreakdown[];
  assumption?: string | null;
}

export default function AgeGroupBreakdownPanel({ groups, assumption }: Props) {
  if (groups.length === 0) return null;

  return (
    <div className="age-group-section">
      {(assumption || groups.length > 0) && (
        <div className="age-group-meta-row">
          {assumption && <p className="audience-assumption">{assumption}</p>}
          <p className="age-group-note">Small sample: directional only</p>
        </div>
      )}
      <div className="age-group-segmented">
        {groups.map((g) => {
          const keyScores = Object.entries(g.mean_scores).slice(0, 3);
          return (
            <div key={g.age_band} className="age-segment-tile">
              <div className="age-segment-tile__head">
                <span className="age-segment-tile__band">{g.age_band}</span>
                <span className="age-segment-tile__count">
                  {g.persona_count}p
                </span>
              </div>
              <div className="age-segment-tile__funnel">
                <span>{g.stop_count}/{g.persona_count} stop</span>
                <span aria-hidden="true">·</span>
                <span>{g.continue_count}/{g.persona_count} cont</span>
              </div>
              {keyScores.length > 0 && (
                <div className="age-segment-tile__scores">
                  {keyScores.map(([dim, val]) => (
                    <span key={dim} className="age-segment-tile__score">
                      {dim}: <strong>{val}</strong>
                    </span>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
