import { useMemo, useRef, useState } from "react";
import type { AgeGroupBreakdown, Persona, PersonaKind, PersonaReaction } from "../types";
import AgeGroupBreakdownPanel from "./AgeGroupBreakdownPanel";
import PersonaCard from "./PersonaCard";
import PersonaDrawer from "./PersonaDrawer";

interface Props {
  personas: Persona[];
  reactions: PersonaReaction[];
  ageGroups?: AgeGroupBreakdown[];
  audienceAssumption?: string | null;
  isRunning: boolean;
}

type KindFilter = "all" | "audience" | "stress";

export default function PersonasTab({
  personas,
  reactions,
  ageGroups,
  audienceAssumption,
  isRunning,
}: Props) {
  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [ageFilter, setAgeFilter] = useState<string>("all");
  const [selectedPersonaId, setSelectedPersonaId] = useState<string | null>(null);
  const lastTriggerRef = useRef<HTMLButtonElement | null>(null);

  const personaById = useMemo(() => {
    const map = new Map<string, Persona>();
    for (const p of personas) {
      map.set(p.id, p);
    }
    return map;
  }, [personas]);

  const ageBands = useMemo(() => {
    const set = new Set<string>();
    for (const p of personas) {
      if (p.age_band) set.add(p.age_band);
    }
    for (const g of ageGroups ?? []) {
      if (g.age_band) set.add(g.age_band);
    }
    return Array.from(set);
  }, [personas, ageGroups]);

  function getReactionKind(reaction: PersonaReaction): PersonaKind | undefined {
    return reaction.kind || personaById.get(reaction.persona_id)?.kind;
  }

  const filteredReactions = useMemo(() => {
    return reactions.filter((r) => {
      const kind = getReactionKind(r);
      if (kindFilter === "audience" && kind !== "audience") return false;
      if (kindFilter === "stress" && kind !== "contrast" && kind !== "off_target") return false;

      if (ageFilter !== "all") {
        const band = personaById.get(r.persona_id)?.age_band;
        if (band !== ageFilter) return false;
      }
      return true;
    });
  }, [reactions, kindFilter, ageFilter, personaById]);

  const pendingPersonas = useMemo(() => {
    const reactedIds = new Set(reactions.map((r) => r.persona_id));
    return personas.filter((p) => {
      if (reactedIds.has(p.id)) return false;
      if (kindFilter === "audience" && p.kind !== "audience") return false;
      if (kindFilter === "stress" && p.kind !== "contrast" && p.kind !== "off_target") return false;
      if (ageFilter !== "all" && p.age_band !== ageFilter) return false;
      return true;
    });
  }, [personas, reactions, kindFilter, ageFilter]);

  const selectedIndex = selectedPersonaId
    ? filteredReactions.findIndex((r) => r.persona_id === selectedPersonaId)
    : -1;
  const activeReaction = selectedIndex >= 0 ? filteredReactions[selectedIndex] : null;
  const activePersona = activeReaction ? personaById.get(activeReaction.persona_id) : undefined;

  function handleCloseDrawer() {
    setSelectedPersonaId(null);
    const trigger = lastTriggerRef.current;
    if (trigger) {
      requestAnimationFrame(() => trigger.focus());
    }
  }

  if (personas.length === 0 && reactions.length === 0) {
    return (
      <div className="tab-empty-state">
        {isRunning ? (
          <>
            <span className="spinner" aria-hidden="true" />
            <p>Generating personas and running reactions…</p>
          </>
        ) : (
          <p>Persona reactions will appear here once the crash test runs.</p>
        )}
      </div>
    );
  }

  return (
    <div className="tab-panel-stack">
      {ageGroups && ageGroups.length > 0 && (
        <AgeGroupBreakdownPanel groups={ageGroups} assumption={audienceAssumption} />
      )}

      <div className="personas-filter-bar">
        <div className="segmented-control" role="group" aria-label="Filter personas by type">
          <button
            type="button"
            className={`segmented-control__btn ${kindFilter === "all" ? "segmented-control__btn--active" : ""}`}
            onClick={() => setKindFilter("all")}
          >
            All
          </button>
          <button
            type="button"
            className={`segmented-control__btn ${kindFilter === "audience" ? "segmented-control__btn--active" : ""}`}
            onClick={() => setKindFilter("audience")}
          >
            Audience
          </button>
          <button
            type="button"
            className={`segmented-control__btn ${kindFilter === "stress" ? "segmented-control__btn--active" : ""}`}
            onClick={() => setKindFilter("stress")}
          >
            Stress tests
          </button>
        </div>

        <div className="personas-filter-bar__right">
          {ageBands.length > 1 && (
            <label className="personas-age-select-wrap">
              <span className="sr-only">Filter by age band</span>
              <select
                className="personas-age-select"
                value={ageFilter}
                onChange={(e) => setAgeFilter(e.target.value)}
                aria-label="Filter by age band"
              >
                <option value="all">All ages</option>
                {ageBands.map((band) => (
                  <option key={band} value={band}>
                    {band}
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="personas-count-label" aria-live="polite">
            {filteredReactions.length} persona{filteredReactions.length === 1 ? "" : "s"}
          </span>
        </div>
      </div>

      {filteredReactions.length === 0 && pendingPersonas.length === 0 ? (
        <div className="tab-empty-state">
          <p>No personas match the current filter.</p>
        </div>
      ) : (
        <div className="persona-grid">
          {filteredReactions.map((r) => (
            <PersonaCard
              key={r.persona_id}
              reaction={r}
              persona={personaById.get(r.persona_id)}
              onSelect={(triggerEl) => {
                lastTriggerRef.current = triggerEl;
                setSelectedPersonaId(r.persona_id);
              }}
            />
          ))}
          {pendingPersonas.map((p) => (
            <div key={p.id} className="persona-compact-card persona-compact-card--pending" aria-busy="true">
              <div className="persona-compact-card__top">
                <span className="persona-compact-card__name">{p.name}</span>
                {p.age_band && <span className="persona-card__age-band">{p.age_band}</span>}
              </div>
              <p className="persona-compact-card__status">
                <span className="spinner" aria-hidden="true" /> Reading ad…
              </p>
            </div>
          ))}
        </div>
      )}

      <PersonaDrawer
        reaction={activeReaction}
        persona={activePersona}
        onClose={handleCloseDrawer}
        hasPrev={selectedIndex > 0}
        hasNext={selectedIndex >= 0 && selectedIndex < filteredReactions.length - 1}
        onPrev={() => {
          if (selectedIndex > 0) {
            setSelectedPersonaId(filteredReactions[selectedIndex - 1].persona_id);
          }
        }}
        onNext={() => {
          if (selectedIndex >= 0 && selectedIndex < filteredReactions.length - 1) {
            setSelectedPersonaId(filteredReactions[selectedIndex + 1].persona_id);
          }
        }}
        currentIndex={Math.max(0, selectedIndex)}
        totalCount={filteredReactions.length}
      />
    </div>
  );
}
