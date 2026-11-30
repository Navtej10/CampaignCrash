import type { DisagreementPoint, Persona, PersonaReaction } from "../types";

interface Props {
  disagreements: DisagreementPoint[];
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

export default function DisagreementPanel({ disagreements, reactions, personas }: Props) {
  if (disagreements.length === 0) return null;

  return (
    <div className="disagreement-panel">
      {disagreements.map((d) => (
        <div key={d.topic} className="disagreement-card">
          <p className="disagreement-card__topic">{d.topic}</p>
          <div className="disagreement-card__positions">
            {Object.entries(d.positions).map(([personaId, stance]) => (
              <div key={personaId} className="disagreement-card__position">
                <span className="disagreement-card__persona">{nameFor(personaId, reactions, personas)}</span>
                <span>{stance}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
