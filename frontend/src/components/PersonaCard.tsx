import { useState } from "react";
import type { Persona, PersonaReaction, ReactionFlag } from "../types";

interface Props {
  reaction: PersonaReaction;
  persona?: Persona;
}

const KIND_LABELS: Record<string, string> = {
  audience: "Audience",
  contrast: "Contrast",
  off_target: "Off-target",
};

export default function PersonaCard({ reaction, persona }: Props) {
  const [expanded, setExpanded] = useState(true);
  const kind = reaction.kind || persona?.kind;
  const displayName = persona?.name || reaction.persona_name;
  const firstLine = reaction.reaction.split(/\r?\n/)[0] || reaction.reaction;
  const flagItems: ReactionFlag[] =
    reaction.flag_details && reaction.flag_details.length > 0
      ? reaction.flag_details
      : reaction.flags.map((f): ReactionFlag => ({ issue: f, evidence: "", unverified: false }));

  return (
    <div className={`persona-card ${expanded ? "" : "persona-card--collapsed"}`}>
      <button
        type="button"
        className="persona-card__head"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
      >
        <div className="persona-card__title-group">
          <span className="persona-card__chevron" aria-hidden="true">
            {expanded ? "▾" : "▸"}
          </span>
          <span className="persona-card__name">{displayName}</span>
          {persona?.age_band && (
            <span className="persona-card__age-band">{persona.age_band}</span>
          )}
          {persona?.region_note && (
            <span className="persona-card__region-note">{persona.region_note}</span>
          )}
          {kind && (
            <span className={`persona-card__kind persona-card__kind--${kind}`}>
              {KIND_LABELS[kind] ?? kind}
            </span>
          )}
          {kind === "off_target" && (
            <span
              className={`off-target-status ${
                reaction.would_continue ? "off-target-status--warn" : "off-target-status--good"
              }`}
            >
              {reaction.would_continue ? "Off-target persona engaged" : "Correctly filtered out"}
            </span>
          )}
        </div>
        <div className="persona-card__badges">
          <span
            className={`persona-card__continue persona-card__continue--${
              reaction.would_stop ? "yes" : "no"
            }`}
          >
            {reaction.would_stop ? "Stops scroll" : "Scrolls past"}
          </span>
          <span
            className={`persona-card__continue persona-card__continue--${
              reaction.would_continue ? "yes" : "no"
            }`}
          >
            {reaction.would_continue ? "Would continue" : "Would bounce"}
          </span>
          <span className={`persona-card__trust persona-card__trust--${reaction.trust_level}`}>
            Trust: {reaction.trust_level}
          </span>
        </div>
      </button>

      {!expanded && (
        <p className="persona-card__preview">{firstLine}</p>
      )}

      {expanded && (
        <div className="persona-card__body">
          {persona?.situation && (
            <p className="persona-card__context">
              {persona.age ? `${persona.age} · ` : ""}
              {persona.situation}
              {persona.device ? ` · ${persona.device}` : ""}
            </p>
          )}

          {reaction.stop_likelihood !== undefined && reaction.stop_likelihood !== null && (
            <p className="persona-card__graded">
              Stop {reaction.stop_likelihood} · Continue {reaction.continue_likelihood ?? "–"} · Trust {reaction.trust_score ?? "–"}
              {reaction.objective_fit !== undefined && reaction.objective_fit !== null ? ` · Fit ${reaction.objective_fit}` : ""}
              {reaction.clarity_score !== undefined && reaction.clarity_score !== null ? ` · Clarity ${reaction.clarity_score}` : ""}
            </p>
          )}

          {reaction.would_open !== undefined && reaction.would_open !== null && (
            <p className="persona-card__first-read" style={{ marginBottom: "8px" }}>
              <span>Would Open Email:</span> {reaction.would_open ? "Yes" : "No"}
            </p>
          )}

          {reaction.search_competitor_note && (
            <p className="persona-card__first-read" style={{ marginBottom: "8px" }}>
              <span>Competitor Comparison:</span> {reaction.search_competitor_note}
            </p>
          )}

          <p className="persona-card__first-read">
            <span>Understood offer as:</span> {reaction.first_read}
          </p>

          <blockquote className="persona-card__quote">{reaction.reaction}</blockquote>

          {flagItems.length > 0 && (
            <ul className="persona-card__flags">
              {flagItems.map((item, idx) => {
                const flag = item.issue;
                const lowerFlag = flag.toLowerCase();
                const isPlatformNote = lowerFlag.includes("platform note") || lowerFlag.includes("scroll") || lowerFlag.includes("illegible");
                const isVideoHook = lowerFlag.includes("3-second hook assessment") || lowerFlag.includes("hook assessment");
                const isVideoMuted = lowerFlag.includes("muted viewing assessment") || lowerFlag.includes("muted");

                const cleanFlag = flag.replace(/^Platform Note:\s*/i, "");
                const isMissing = item.issue_type === "missing_element";
                const displayFlag =
                  isMissing && !/^missing:/i.test(cleanFlag)
                    ? `Missing: ${cleanFlag.replace(/^missing\s+/i, "")}`
                    : cleanFlag;

                return (
                  <li key={`${flag}-${idx}`}>
                    {isPlatformNote && (
                      <span style={{ backgroundColor: "#e2e8f0", color: "#475569", padding: "2px 6px", borderRadius: "4px", fontSize: "0.85em", marginRight: "6px", fontWeight: 500 }}>📱 Platform</span>
                    )}
                    {isVideoHook && (
                      <span style={{ backgroundColor: "#fef08a", color: "#854d0e", padding: "2px 6px", borderRadius: "4px", fontSize: "0.85em", marginRight: "6px", fontWeight: 500 }}>⏱️ First 3 Seconds</span>
                    )}
                    {isVideoMuted && (
                      <span style={{ backgroundColor: "#d9f99d", color: "#3f6212", padding: "2px 6px", borderRadius: "4px", fontSize: "0.85em", marginRight: "6px", fontWeight: 500 }}>🔇 Muted Viewing</span>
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
          )}
        </div>
      )}
    </div>
  );
}
