import type { ConfusionCluster, Persona, PersonaReaction } from "../types";

interface Props {
  clusters: ConfusionCluster[];
  reactions: PersonaReaction[];
  personas?: Persona[];
}

function nameFor(id: string, reactions: PersonaReaction[], personas?: Persona[]): string {
  return (
    personas?.find((p) => p.id === id)?.name ??
    reactions.find((r) => r.persona_id === id)?.persona_name ??
    id
  );
}

export default function ConfusionClusters({ clusters, reactions, personas }: Props) {
  if (clusters.length === 0) return null;

  const audienceIds = new Set(
    (personas && personas.length > 0
      ? personas.filter((p) => p.kind === "audience").map((p) => p.id)
      : reactions.filter((r) => r.kind === "audience").map((r) => r.persona_id))
  );
  const totalAudience = audienceIds.size;

  return (
    <div className="cluster-list">
      {clusters.map((cluster) => {
        const audienceRaised = cluster.raised_by.filter((id) => audienceIds.has(id)).length;
        const stressRaised = cluster.raised_by.length - audienceRaised;
        return (
          <div key={cluster.label} className={`cluster-card cluster-card--${cluster.severity}`}>
            <div className="cluster-card__head">
              <span className="cluster-card__label">{cluster.label}</span>
              <span className="cluster-card__severity">{cluster.severity}</span>
            </div>
            <p className="cluster-card__description">{cluster.description}</p>
            <div className="cluster-card__counts">
              <span>{audienceRaised} of {totalAudience} audience</span>
              <span>·</span>
              <span>{stressRaised} stress test{stressRaised === 1 ? "" : "s"}</span>
            </div>
            <p className="cluster-card__raised-by">
              Raised by {cluster.raised_by.map((id) => nameFor(id, reactions, personas)).join(", ")}
            </p>
          </div>
        );
      })}
    </div>
  );
}
