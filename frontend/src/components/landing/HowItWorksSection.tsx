import { HOW_IT_WORKS_STEPS, PRODUCT_FACTS } from "../../data/finleyDemo";
import { Reveal } from "../ui";

export function HowItWorksSection() {
  return (
    <section id="how-it-works" className="cc-section" aria-label="How it works">
      <div className="cc-container">
        <div className="cc-section-header">
          <span className="cc-section-badge">How it works</span>
          <h2 className="cc-section-heading">
            Paste, simulate, fix, and re-test
            <br />
            on the same ten personas.
          </h2>
          <p className="cc-section-sub">
            Supports {PRODUCT_FACTS.adFormats.length} ad formats plus an optional landing page,
            evaluated by {PRODUCT_FACTS.audiencePersonas} target buyers,{" "}
            {PRODUCT_FACTS.contrastPersonas} contrast readers, and{" "}
            {PRODUCT_FACTS.offTargetPersonas} off-target viewer.
          </p>
        </div>

        <ol className="cc-steps-grid">
          {HOW_IT_WORKS_STEPS.map((item, idx) => (
            <li key={item.step} className="cc-steps-grid__item">
              <Reveal delayMs={idx * 60}>
                <div className="cc-step-card">
                  <div className="cc-step-card__head">
                    <span className="cc-mono cc-step-card__num">STEP {item.step}</span>
                    {idx < HOW_IT_WORKS_STEPS.length - 1 && (
                      <span className="cc-step-card__arrow" aria-hidden="true">
                        →
                      </span>
                    )}
                  </div>
                  <h3 className="cc-step-card__title">{item.title}</h3>
                  <p className="cc-step-card__desc">{item.description}</p>
                  <p className="cc-step-card__detail">{item.detail}</p>
                </div>
              </Reveal>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
