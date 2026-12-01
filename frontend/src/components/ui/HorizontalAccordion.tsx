import { useState, type KeyboardEvent, type ReactNode } from "react";

export interface HorizontalAccordionPanel {
  id: string;
  number: string;
  label: string;
  title: string;
  description: string;
  visual?: ReactNode;
}

interface HorizontalAccordionProps {
  panels: HorizontalAccordionPanel[];
  defaultActiveId?: string;
  className?: string;
}

export function HorizontalAccordion({
  panels,
  defaultActiveId,
  className = "",
}: HorizontalAccordionProps) {
  const [activeId, setActiveId] = useState<string>(defaultActiveId ?? panels[0]?.id ?? "");

  function handleKeyDown(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      const next = panels[(index + 1) % panels.length];
      if (next) setActiveId(next.id);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      const prev = panels[(index - 1 + panels.length) % panels.length];
      if (prev) setActiveId(prev.id);
    }
  }

  return (
    <div className={`cc-h-accordion ${className}`.trim()} role="region" aria-label="Capabilities">
      {panels.map((panel, index) => {
        const isActive = panel.id === activeId;
        return (
          <div
            key={panel.id}
            className="cc-h-accordion__panel"
            data-active={isActive}
          >
            <button
              type="button"
              className="cc-h-accordion__trigger"
              aria-expanded={isActive}
              onClick={() => setActiveId(panel.id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
            >
              {isActive ? (
                <div className="cc-h-accordion__content">
                  <div>
                    <span className="cc-h-accordion__num">{panel.number}</span>
                    <h3 className="cc-h-accordion__title">{panel.title}</h3>
                    <p className="cc-h-accordion__desc">{panel.description}</p>
                  </div>
                  {panel.visual && (
                    <div className="cc-h-accordion__visual" aria-hidden="true">
                      {panel.visual}
                    </div>
                  )}
                </div>
              ) : (
                <>
                  <span className="cc-h-accordion__num">{panel.number}</span>
                  <span className="cc-h-accordion__collapsed-label">{panel.label}</span>
                </>
              )}
            </button>
          </div>
        );
      })}
    </div>
  );
}
