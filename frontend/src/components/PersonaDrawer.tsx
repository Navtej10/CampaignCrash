import { useEffect, useRef } from "react";
import type { Persona, PersonaReaction, ReactionFlag } from "../types";

interface Props {
  reaction: PersonaReaction | null;
  persona?: Persona;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  hasPrev: boolean;
  hasNext: boolean;
  currentIndex: number;
  totalCount: number;
}

const KIND_LABELS: Record<string, string> = {
  audience: "Audience",
  contrast: "Contrast",
  off_target: "Off-target",
};

export default function PersonaDrawer({
  reaction,
  persona,
  onClose,
  onPrev,
  onNext,
  hasPrev,
  hasNext,
  currentIndex,
  totalCount,
}: Props) {
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!reaction) return;

    closeBtnRef.current?.focus();

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }

      if (e.key === "Tab" && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === first || !drawerRef.current.contains(document.activeElement)) {
            e.preventDefault();
            last.focus();
          }
        } else if (document.activeElement === last || !drawerRef.current.contains(document.activeElement)) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [reaction, onClose]);

  if (!reaction) return null;

  const kind = reaction.kind || persona?.kind;
  const displayName = persona?.name || reaction.persona_name;
  const flagItems: ReactionFlag[] =
    reaction.flag_details && reaction.flag_details.length > 0
      ? reaction.flag_details
      : reaction.flags.map((f): ReactionFlag => ({ issue: f, evidence: "", unverified: false }));

  const situationParts = [
    persona?.age ? `Age ${persona.age}` : null,
    persona?.situation ?? null,
    persona?.device ?? null,
  ].filter(Boolean);

  return (
    <div
      className="persona-drawer-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={drawerRef}
        className="persona-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="persona-drawer-title"
      >
        <div className="persona-drawer__header">
          <div className="persona-drawer__title-block">
            <div className="persona-drawer__title-row">
              <h2 id="persona-drawer-title" className="persona-drawer__name">
                {displayName}
              </h2>
              {persona?.age_band && (
                <span className="persona-card__age-band">{persona.age_band}</span>
              )}
              {kind && (
                <span className={`persona-card__kind persona-card__kind--${kind}`}>
                  {KIND_LABELS[kind] ?? kind}
                </span>
              )}
            </div>
            {persona?.region_note && (
              <p className="persona-card__region-note">{persona.region_note}</p>
            )}
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            className="persona-drawer__close"
            onClick={onClose}
            aria-label="Close persona details"
          >
            ×
          </button>
        </div>

        <div className="persona-drawer__nav">
          <button
            type="button"
            className="persona-drawer__nav-btn"
            onClick={onPrev}
            disabled={!hasPrev}
          >
            ← Prev
          </button>
          <span className="persona-drawer__nav-count">
            {currentIndex + 1} of {totalCount}
          </span>
          <button
            type="button"
            className="persona-drawer__nav-btn"
            onClick={onNext}
            disabled={!hasNext}
          >
            Next →
          </button>
        </div>

        <div className="persona-drawer__body">
          {situationParts.length > 0 && (
            <p className="persona-card__context">{situationParts.join(" · ")}</p>
          )}

          <div className="persona-drawer__scores">
            <span
              className={`persona-card__continue persona-card__continue--${
                reaction.would_stop ? "yes" : "no"
              }`}
            >
              {reaction.would_stop ? "Stops scroll" : "Scrolls past"}
              {reaction.stop_likelihood !== undefined && reaction.stop_likelihood !== null
                ? ` (${reaction.stop_likelihood})`
                : ""}
            </span>
            <span
              className={`persona-card__continue persona-card__continue--${
                reaction.would_continue ? "yes" : "no"
              }`}
            >
              {reaction.would_continue ? "Would continue" : "Would bounce"}
              {reaction.continue_likelihood !== undefined && reaction.continue_likelihood !== null
                ? ` (${reaction.continue_likelihood})`
                : ""}
            </span>
            <span className={`persona-card__trust persona-card__trust--${reaction.trust_level}`}>
              Trust: {reaction.trust_level}
              {reaction.trust_score !== undefined && reaction.trust_score !== null
                ? ` (${reaction.trust_score})`
                : ""}
            </span>
            {reaction.objective_fit !== undefined && reaction.objective_fit !== null && (
              <span className="persona-card__kind">Fit: {reaction.objective_fit}</span>
            )}
            {reaction.clarity_score !== undefined && reaction.clarity_score !== null && (
              <span className="persona-card__kind">Clarity: {reaction.clarity_score}</span>
            )}
          </div>

          {reaction.would_open !== undefined && reaction.would_open !== null && (
            <p className="persona-card__first-read">
              <span>Would Open Email:</span> {reaction.would_open ? "Yes" : "No"}
            </p>
          )}

          {reaction.search_competitor_note && (
            <p className="persona-card__first-read">
              <span>Competitor Comparison:</span> {reaction.search_competitor_note}
            </p>
          )}

          <div className="persona-drawer__section">
            <span className="persona-drawer__label">Understood offer as</span>
            <p className="persona-drawer__text">{reaction.first_read}</p>
          </div>

          <div className="persona-drawer__section">
            <span className="persona-drawer__label">Full reaction</span>
            <blockquote className="persona-card__quote">{reaction.reaction}</blockquote>
          </div>

          {flagItems.length > 0 && (
            <div className="persona-drawer__section">
              <span className="persona-drawer__label">Flags & evidence ({flagItems.length})</span>
              <ul className="persona-card__flags">
                {flagItems.map((item, idx) => {
                  const flag = item.issue;
                  const lowerFlag = flag.toLowerCase();
                  const isPlatformNote =
                    lowerFlag.includes("platform note") ||
                    lowerFlag.includes("scroll") ||
                    lowerFlag.includes("illegible");
                  const isVideoHook =
                    lowerFlag.includes("3-second hook assessment") ||
                    lowerFlag.includes("hook assessment");
                  const isVideoMuted =
                    lowerFlag.includes("muted viewing assessment") || lowerFlag.includes("muted");

                  const cleanFlag = flag.replace(/^Platform Note:\s*/i, "");
                  const isMissing = item.issue_type === "missing_element";
                  const displayFlag =
                    isMissing && !/^missing:/i.test(cleanFlag)
                      ? `Missing: ${cleanFlag.replace(/^missing\s+/i, "")}`
                      : cleanFlag;

                  return (
                    <li key={`${flag}-${idx}`}>
                      {isPlatformNote && (
                        <span className="flag-tag flag-tag--platform">Platform</span>
                      )}
                      {isVideoHook && (
                        <span className="flag-tag flag-tag--hook">First 3 Seconds</span>
                      )}
                      {isVideoMuted && (
                        <span className="flag-tag flag-tag--muted">Muted Viewing</span>
                      )}
                      <span>{displayFlag}</span>
                      {!isMissing && item.unverified && (
                        <span className="flag-unverified">unverified</span>
                      )}
                      {!isMissing && item.evidence && (
                        <span className="flag-evidence">“{item.evidence}”</span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
