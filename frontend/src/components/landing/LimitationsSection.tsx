import { LIMITATIONS_ITEMS } from "../../data/finleyDemo";
import { Reveal } from "../ui";

export function LimitationsSection() {
  return (
    <section id="limitations" className="cc-section" aria-label="What it can't tell you">
      <div className="cc-container">
        <div className="cc-limits-panel">
          <div className="cc-limits-panel__header">
            <span className="cc-section-badge">Honest scope</span>
            <h2 className="cc-section-heading">What it can&rsquo;t tell you</h2>
            <p className="cc-section-sub">
              Simulated panels are useful for finding message gaps early—not for forecasting live
              campaign performance.
            </p>
          </div>

          <div className="cc-limits-grid">
            {LIMITATIONS_ITEMS.map((item, idx) => (
              <Reveal key={item.title} delayMs={idx * 60}>
                <div className="cc-limit-card">
                  <span className="cc-mono cc-limit-card__label">{item.label}</span>
                  <h3 className="cc-limit-card__title">{item.title}</h3>
                  <p className="cc-limit-card__body">{item.body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
