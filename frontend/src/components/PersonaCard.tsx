import type { Persona, PersonaReaction } from "../types";

interface Props {
  reaction: PersonaReaction;
  persona?: Persona;
  onSelect: (triggerEl: HTMLButtonElement) => void;
}

const KIND_LABELS: Record<string, string> = {
  audience: "Audience",
  contrast: "Contrast",
  off_target: "Off-target",
};

function toPct(val: number | null | undefined, fallback: number): number {
  if (val === null || val === undefined || Number.isNaN(val)) return fallback;
  if (val <= 10) return Math.max(0, Math.min(100, Math.round((val / 10) * 100)));
  return Math.max(0, Math.min(100, Math.round(val)));
}

function getFirstSentence(text: string): string {
  const clean = text.trim().replace(/\s+/g, " ");
  const match = clean.match(/^[^.!?]+[.!?]/);
  return match ? match[0] : clean;
}

export default function PersonaCard({ reaction, persona, onSelect }: Props) {
  const kind = reaction.kind || persona?.kind;
  const displayName = persona?.name || reaction.persona_name;
  const firstSentence = getFirstSentence(reaction.reaction);

  const stopPct = toPct(reaction.stop_likelihood, reaction.would_stop ? 85 : 20);
  const contPct = toPct(reaction.continue_likelihood, reaction.would_continue ? 85 : 20);
  const trustFallback =
    reaction.trust_level === "high" ? 85 : reaction.trust_level === "medium" ? 55 : 25;
  const trustPct = toPct(reaction.trust_score, trustFallback);

  const statusLine =
    kind === "off_target"
      ? reaction.would_continue
        ? "Off-target persona engaged"
        : "Correctly filtered out"
      : `${reaction.would_stop ? "Stops" : "Scrolls past"} · ${
          reaction.would_continue ? "Continues" : "Bounces"
        } · ${reaction.trust_level} trust`;

  return (
    <button
      type="button"
      className="persona-compact-card"
      onClick={(e) => onSelect(e.currentTarget)}
      aria-label={`View details for ${displayName}`}
    >
      <div className="persona-compact-card__top">
        <div className="persona-compact-card__identity">
          <span className="persona-compact-card__name">{displayName}</span>
          {persona?.age_band && (
            <span className="persona-card__age-band">{persona.age_band}</span>
          )}
        </div>
        {kind && (
          <span className={`persona-card__kind persona-card__kind--${kind}`}>
            {KIND_LABELS[kind] ?? kind}
          </span>
        )}
      </div>

      <p className="persona-compact-card__status">{statusLine}</p>

      <div className="persona-mini-bars" aria-label="Persona scores">
        <div className="persona-mini-bar">
          <span className="persona-mini-bar__label">Stop</span>
          <div className="persona-mini-bar__track">
            <div
              className={`persona-mini-bar__fill ${
                reaction.would_stop ? "persona-mini-bar__fill--good" : "persona-mini-bar__fill--bad"
              }`}
              style={{ width: `${stopPct}%` }}
            />
          </div>
        </div>
        <div className="persona-mini-bar">
          <span className="persona-mini-bar__label">Cont</span>
          <div className="persona-mini-bar__track">
            <div
              className={`persona-mini-bar__fill ${
                reaction.would_continue ? "persona-mini-bar__fill--good" : "persona-mini-bar__fill--bad"
              }`}
              style={{ width: `${contPct}%` }}
            />
          </div>
        </div>
        <div className="persona-mini-bar">
          <span className="persona-mini-bar__label">Trust</span>
          <div className="persona-mini-bar__track">
            <div
              className={`persona-mini-bar__fill ${
                reaction.trust_level === "high"
                  ? "persona-mini-bar__fill--good"
                  : reaction.trust_level === "medium"
                    ? "persona-mini-bar__fill--mid"
                    : "persona-mini-bar__fill--bad"
              }`}
              style={{ width: `${trustPct}%` }}
            />
          </div>
        </div>
      </div>

      <p className="persona-compact-card__quote">“{firstSentence}”</p>
    </button>
  );
}
