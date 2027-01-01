import { FINLEY_BENTO_QUOTE, PRODUCT_FACTS } from "../../data/finleyDemo";
import { CountUp, Reveal } from "../ui";

const AVATAR_SPECS = [
  { initials: "MR", bg: "#3B7DDD" },
  { initials: "AK", bg: "#EB7A30" },
  { initials: "JL", bg: "#5AA469" },
  { initials: "PS", bg: "#7C5CE0" },
  { initials: "TN", bg: "#EA5C7A" },
  { initials: "CS", bg: "#232527" },
];

export function BentoSection() {
  return (
    <section id="how-it-works" className="cc-section" aria-label="The simulation engine">
      <div id="personas" className="cc-container">
        <div className="cc-section-header">
          <h2 className="cc-section-heading">
            Simulated by real buyer personas.
            <br />
            Scored on real dimensions.
          </h2>
        </div>

        <div className="cc-bento-grid">
          <Reveal className="cc-bento__a" delayMs={0}>
            <div className="cc-bento-card cc-bento-card--dark cc-dark-surface">
              <div className="cc-bento-bar cc-bento-bar--dark">// 01 PANEL SIZE</div>

              <div className="cc-bento__panel-body">
                <div className="cc-bento__big-num-wrap">
                  <span className="cc-bento__big-num cc-bento__big-num--dark">
                    <CountUp value={PRODUCT_FACTS.personasPerTest} />
                  </span>
                  <span className="cc-bento__lime-dot" aria-hidden="true" />
                </div>
                <p className="cc-bento__lead cc-bento__lead--dark">
                  Simulated people read every campaign.
                </p>
              </div>

              <img
                src="/bento-personas.jpg"
                alt=""
                aria-hidden="true"
                className="cc-bento__personas-img"
              />
            </div>
          </Reveal>

          <Reveal className="cc-bento__b" delayMs={60}>
            <div className="cc-bento-card cc-bento-card--light">
              <div className="cc-bento-bar">// 02 MIX</div>

              <div className="cc-avatar-stack" aria-hidden="true">
                {AVATAR_SPECS.map((av) => (
                  <span
                    key={av.initials}
                    className="cc-avatar"
                    style={{ backgroundColor: av.bg }}
                  >
                    {av.initials}
                  </span>
                ))}
              </div>

              <div className="cc-bento__mix-foot">
                <div className="cc-mix-pills">
                  <span className="cc-mix-pill">{PRODUCT_FACTS.audiencePersonas} AUDIENCE</span>
                  <span className="cc-mix-dot" aria-hidden="true">•</span>
                  <span className="cc-mix-pill">{PRODUCT_FACTS.contrastPersonas} CONTRAST</span>
                  <span className="cc-mix-dot" aria-hidden="true">•</span>
                  <span className="cc-mix-pill">{PRODUCT_FACTS.offTargetPersonas} OFF-TARGET</span>
                </div>
                <img
                  src="/bento-megaphone.jpg"
                  alt=""
                  aria-hidden="true"
                  className="cc-bento__sticker-img"
                />
              </div>
            </div>
          </Reveal>

          <Reveal className="cc-bento__c" delayMs={100}>
            <div className="cc-bento-card cc-bento-card--light cc-bento-card--rubric">
              <div className="cc-bento-bar">// 03 RUBRIC</div>

              <div className="cc-bento__rubric-foot">
                <div>
                  <div className="cc-bento__big-num">
                    <CountUp value={PRODUCT_FACTS.scoredDimensions} />
                  </div>
                  <p className="cc-bento__sub">Scored dimensions</p>
                </div>
                <img
                  src="/bento-checklist.jpg"
                  alt=""
                  aria-hidden="true"
                  className="cc-bento__sticker-img cc-bento__sticker-img--rubric"
                />
              </div>
            </div>
          </Reveal>

          <Reveal className="cc-bento__d" delayMs={140}>
            <div className="cc-bento-card cc-bento-card--light">
              <div className="cc-bento__quote-head">
                <span className="cc-bento-pill">{FINLEY_BENTO_QUOTE.tag}</span>
                <span className="cc-mono cc-bento__demo-label">FINLEY V1 DEMO</span>
              </div>

              <blockquote className="cc-bento__quote">
                {FINLEY_BENTO_QUOTE.quote}
              </blockquote>

              <div className="cc-bento__quote-meta">
                <span>
                  <strong className="cc-bento__quote-author">
                    {FINLEY_BENTO_QUOTE.personaName}
                  </strong>{" "}
                  · {FINLEY_BENTO_QUOTE.personaMeta}
                </span>
                <span className="cc-trust-badge cc-trust-badge--warn">
                  <span>TRUST: LOW</span>
                  <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M8 2.2L14.3 13.2H1.7L8 2.2Z"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinejoin="round"
                    />
                    <path d="M8 6.4V9.4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                    <circle cx="8" cy="11.3" r="0.8" fill="currentColor" />
                  </svg>
                </span>
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
