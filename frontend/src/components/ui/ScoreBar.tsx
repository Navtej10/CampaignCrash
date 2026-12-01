interface ScoreBarProps {
  label: string;
  score: number;
  max?: number;
  reason?: string;
  className?: string;
}

export function ScoreBar({
  label,
  score,
  max = 10,
  reason,
  className = "",
}: ScoreBarProps) {
  const pct = Math.max(0, Math.min(100, Math.round((score / max) * 100)));
  const tone = score >= 7 ? "good" : score >= 4 ? "warn" : "bad";

  return (
    <div className={`cc-score-bar ${className}`.trim()}>
      <div className="cc-score-bar__head">
        <span className="cc-score-bar__label">{label}</span>
        <span className={`cc-score-bar__val cc-score-bar__val--${tone}`}>
          {score}/{max}
        </span>
      </div>
      <div className="cc-score-bar__track" role="progressbar" aria-valuenow={score} aria-valuemin={0} aria-valuemax={max} aria-label={label}>
        <div
          className={`cc-score-bar__fill cc-score-bar__fill--${tone}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      {reason && <p className="cc-score-bar__reason">{reason}</p>}
    </div>
  );
}
