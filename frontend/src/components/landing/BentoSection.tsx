import { FINLEY_BENTO_QUOTE, PRODUCT_FACTS, SCORED_DIMENSIONS } from "../../data/finleyDemo";
import { CountUp, Reveal } from "../ui";

const MIX_GROUPS = [
  {
    label: "6 Audience",
    avatars: [
      { initials: "ML", bg: "#3B7DDD", title: "Audience buyer 1" },
      { initials: "DB", bg: "#EB7A30", title: "Audience buyer 2" },
      { initials: "PN", bg: "#5AA469", title: "Audience buyer 3" },
      { initials: "JA", bg: "#7C5CE0", title: "Audience buyer 4" },
      { initials: "HK", bg: "#EA5C7A", title: "Audience buyer 5" },
      { initials: "SP", bg: "#2B7A78", title: "Audience buyer 6" },
    ],
  },
  {
    label: "3 Contrast",
    avatars: [
      { initials: "CS", bg: "#232527", title: "Claim skeptic" },
      { initials: "CL", bg: "#4E555B", title: "Competitor loyalist" },
      { initials: "LL", bg: "#6F746E", title: "Language & local-trust lens" },
    ],
  },
  {
    label: "1 Off-target",
    avatars: [{ initials: "OT", bg: "#A4633A", title: "Off-target reader" }],
  },
] as const;

export function BentoSection() {
  return (
    <section id="panel" className="cc-section" aria-label="The simulation panel">
      <div className="cc-container">
        <div className="cc-section-header">
          <h2 className="cc-section-heading">
            Read by simulated buyers.
            <br />
            Scored on eight dimensions.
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
                  Simulated people read every campaign independently.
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
              <div className="cc-bento-bar">// 02 MIX (6 · 3 · 1)</div>

              <div className="cc-avatar-groups" aria-label="10 personas grouped as 6 audience, 3 contrast, 1 off-target">
                {MIX_GROUPS.map((group) => (
                  <div key={group.label} className="cc-avatar-group">
                    <div className="cc-avatar-stack" aria-hidden="true">
                      {group.avatars.map((av) => (
                        <span
                          key={av.initials}
                          className="cc-avatar"
                          style={{ backgroundColor: av.bg }}
                          title={av.title}
                        >
                          {av.initials}
                        </span>
                      ))}
                    </div>
                    <span className="cc-avatar-group__label">{group.label}</span>
                  </div>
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

              <div className="cc-bento__rubric-head">
                <div className="cc-bento__big-num">
                  <CountUp value={PRODUCT_FACTS.scoredDimensions} />
                </div>
                <p className="cc-bento__sub">Scored dimensions</p>
              </div>

              <ul className="cc-dimension-list" aria-label="Eight scored dimensions">
                {SCORED_DIMENSIONS.map((dim) => (
                  <li key={dim} className="cc-dimension-chip">
                    {dim}
                  </li>
                ))}
              </ul>
            </div>
          </Reveal>

          <Reveal className="cc-bento__d" delayMs={140}>
            <div className="cc-bento-card cc-bento-card--light">
              <div className="cc-bento__quote-head">
                <span className="cc-bento-pill">{FINLEY_BENTO_QUOTE.tag}</span>
                <span className="cc-mono cc-bento__demo-label">FINLEY (FICTIONAL) V1 DEMO</span>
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
