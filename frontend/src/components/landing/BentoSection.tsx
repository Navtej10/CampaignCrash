import { FINLEY_BENTO_QUOTE, PRODUCT_FACTS } from "../../data/finleyDemo";
import { Card, CountUp, Reveal, Tag } from "../ui";

const AVATAR_SPECS = [
  { initials: "MR", bg: "linear-gradient(135deg, #2b2b2b, #525252)" },
  { initials: "AK", bg: "linear-gradient(135deg, #3c4a3e, #1f2b22)" },
  { initials: "JL", bg: "linear-gradient(135deg, #4b463d, #26231e)" },
  { initials: "PS", bg: "linear-gradient(135deg, #3a404a, #1d2128)" },
  { initials: "TN", bg: "linear-gradient(135deg, #4f3d3d, #291e1e)" },
  { initials: "CS", bg: "linear-gradient(135deg, #151515, #3a3a3a)" },
];

export function BentoSection() {
  return (
    <section className="cc-section" aria-label="How every test is structured">
      <div className="cc-container">
        <div className="cc-bento-grid">
          <Reveal className="cc-bento__a" delayMs={0}>
            <Card variant="dark" size="lg" className="cc-dark-surface" style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "24px" }}>
              <Tag tone="dark">// 01 PANEL SIZE</Tag>
              <div>
                <div className="cc-bento__big-num">
                  <CountUp value={PRODUCT_FACTS.personasPerTest} />
                </div>
                <p className="cc-bento__lead" style={{ marginTop: "10px", color: "var(--muted-on-dark)" }}>
                  Simulated people read every campaign.
                </p>
              </div>
            </Card>
          </Reveal>

          <Reveal className="cc-bento__b" delayMs={60}>
            <Card variant="dashed" size="lg" style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "24px" }}>
              <Tag>// 02 MIX</Tag>
              <div className="cc-avatar-stack" aria-hidden="true">
                {AVATAR_SPECS.map((av) => (
                  <span
                    key={av.initials}
                    className="cc-avatar"
                    style={{ background: av.bg }}
                  >
                    {av.initials}
                  </span>
                ))}
              </div>
              <p className="cc-mono" style={{ margin: 0, color: "var(--ink)" }}>
                {PRODUCT_FACTS.audiencePersonas} audience · {PRODUCT_FACTS.contrastPersonas} contrast · {PRODUCT_FACTS.offTargetPersonas} off-target
              </p>
            </Card>
          </Reveal>

          <Reveal className="cc-bento__c" delayMs={100}>
            <Card variant="surface" size="lg" style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "24px", background: "var(--surface-subtle)" }}>
              <Tag>// 03 RUBRIC</Tag>
              <div>
                <div className="cc-bento__big-num">
                  <CountUp value={PRODUCT_FACTS.scoredDimensions} />
                </div>
                <p className="cc-bento__lead" style={{ marginTop: "10px", fontSize: "18px", color: "var(--muted)" }}>
                  Scored dimensions
                </p>
              </div>
            </Card>
          </Reveal>

          <Reveal className="cc-bento__d" delayMs={140}>
            <Card variant="surface" size="lg" style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "20px" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", flexWrap: "wrap" }}>
                <Tag>{FINLEY_BENTO_QUOTE.tag}</Tag>
                <span className="cc-mono" style={{ color: "var(--muted)" }}>
                  FINLEY V1 DEMO
                </span>
              </div>
              <blockquote className="cc-bento__quote">
                {FINLEY_BENTO_QUOTE.quote}
              </blockquote>
              <div className="cc-bento__quote-meta">
                <span>
                  <strong style={{ color: "var(--ink)", fontWeight: 500 }}>
                    {FINLEY_BENTO_QUOTE.personaName}
                  </strong>{" "}
                  · {FINLEY_BENTO_QUOTE.personaMeta}
                </span>
                <span className="cc-mono">TRUST: LOW</span>
              </div>
            </Card>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
