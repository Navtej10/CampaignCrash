import { useEffect, useMemo, useRef, useState } from "react";
import type { ConfusionCluster, Persona, PersonaReaction } from "../types";

interface Props {
  clusters: ConfusionCluster[];
  reactions: PersonaReaction[];
  personas?: Persona[];
  focusedClusterLabel?: string | null;
}

const SEVERITY_ORDER: Record<ConfusionCluster["severity"], number> = {
  high: 0,
  medium: 1,
  low: 2,
};

function nameFor(id: string, reactions: PersonaReaction[], personas?: Persona[]): string {
  return (
    personas?.find((p) => p.id === id)?.name ??
    reactions.find((r) => r.persona_id === id)?.persona_name ??
    id
  );
}

function getEvidenceQuotes(
  personaId: string,
  cluster: ConfusionCluster,
  reactions: PersonaReaction[]
): string[] {
  const reaction = reactions.find((r) => r.persona_id === personaId);
  if (!reaction) return [];

  const quotes: string[] = [];
  if (reaction.flag_details && reaction.flag_details.length > 0) {
    const labelWords = cluster.label.toLowerCase().split(/\s+/).filter((w) => w.length > 3);
    for (const fd of reaction.flag_details) {
      if (!fd.evidence) continue;
      const issueLower = fd.issue.toLowerCase();
      if (labelWords.some((w) => issueLower.includes(w))) {
        quotes.push(fd.evidence);
      }
    }
    if (quotes.length === 0) {
      for (const fd of reaction.flag_details) {
        if (fd.evidence) quotes.push(fd.evidence);
      }
    }
  }

  if (quotes.length === 0 && reaction.reaction) {
    const firstSentence = reaction.reaction.trim().split(/(?<=[.!?])\s+/)[0];
    if (firstSentence) quotes.push(firstSentence);
  }

  return quotes.slice(0, 2);
}

export default function ConfusionClusters({
  clusters,
  reactions,
  personas,
  focusedClusterLabel,
}: Props) {
  const [expandedLabels, setExpandedLabels] = useState<Record<string, boolean>>({});
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const sortedClusters = useMemo(() => {
    return [...clusters].sort((a, b) => {
      const sevDiff = SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity];
      if (sevDiff !== 0) return sevDiff;
      return b.raised_by.length - a.raised_by.length;
    });
  }, [clusters]);

  useEffect(() => {
    if (!focusedClusterLabel) return;
    setExpandedLabels((prev) => ({ ...prev, [focusedClusterLabel]: true }));
    const el = cardRefs.current[focusedClusterLabel];
    if (el) {
      requestAnimationFrame(() => {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
  }, [focusedClusterLabel]);

  if (sortedClusters.length === 0) return null;

  const audienceIds = new Set(
    (personas && personas.length > 0
      ? personas.filter((p) => p.kind === "audience").map((p) => p.id)
      : reactions.filter((r) => r.kind === "audience").map((r) => r.persona_id))
  );
  const totalAudience = audienceIds.size;

  return (
    <div className="cluster-list">
      {sortedClusters.map((cluster) => {
        const audienceRaised = cluster.raised_by.filter((id) => audienceIds.has(id)).length;
        const stressRaised = cluster.raised_by.length - audienceRaised;
        const isExpanded = Boolean(expandedLabels[cluster.label]);
        const isFocused = focusedClusterLabel === cluster.label;

        return (
          <div
            key={cluster.label}
            ref={(el) => {
              cardRefs.current[cluster.label] = el;
            }}
            className={`cluster-card cluster-card--${cluster.severity} ${
              isFocused ? "cluster-card--focused" : ""
            }`}
          >
            <button
              type="button"
              className="cluster-card__toggle"
              onClick={() =>
                setExpandedLabels((prev) => ({
                  ...prev,
                  [cluster.label]: !prev[cluster.label],
                }))
              }
              aria-expanded={isExpanded}
            >
              <div className="cluster-card__head">
                <span className="cluster-card__label">{cluster.label}</span>
                <div className="cluster-card__head-right">
                  <span className="cluster-card__severity">{cluster.severity}</span>
                  <span className="cluster-card__chevron" aria-hidden="true">
                    {isExpanded ? "▾" : "▸"}
                  </span>
                </div>
              </div>
              <p className="cluster-card__description">{cluster.description}</p>
              <div className="cluster-card__counts">
                <span>{audienceRaised} of {totalAudience} audience</span>
                <span>·</span>
                <span>{stressRaised} stress test{stressRaised === 1 ? "" : "s"}</span>
              </div>
            </button>

            {isExpanded && (
              <div className="cluster-card__evidence">
                <span className="cluster-card__evidence-label">
                  Raised by ({cluster.raised_by.length})
                </span>
                <ul className="cluster-evidence-list">
                  {cluster.raised_by.map((id) => {
                    const quotes = getEvidenceQuotes(id, cluster, reactions);
                    return (
                      <li key={id} className="cluster-evidence-item">
                        <span className="cluster-evidence-item__name">
                          {nameFor(id, reactions, personas)}
                        </span>
                        {quotes.map((q, idx) => (
                          <span key={idx} className="flag-evidence">
                            “{q}”
                          </span>
                        ))}
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
