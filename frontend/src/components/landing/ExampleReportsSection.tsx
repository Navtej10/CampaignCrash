import { FINLEY_EXAMPLE_REPORTS } from "../../data/finleyDemo";
import type { CampaignInput } from "../../types";
import { Card, Marquee, Reveal, Tag } from "../ui";

interface ExampleReportsSectionProps {
  onLoadExample: (input: CampaignInput) => void;
}

export function ExampleReportsSection({ onLoadExample }: ExampleReportsSectionProps) {
  return (
    <section id="examples" className="cc-examples-section" aria-label="Example reports">
      <div className="cc-examples-marquee">
        <Marquee durationSeconds={24} ariaLabel="Example reports">
          <span className="cc-examples-marquee__heading">
            Example reports
            <span className="cc-examples-marquee__asterisk" aria-hidden="true">✳</span>
            Example reports
            <span className="cc-examples-marquee__asterisk" aria-hidden="true">✳</span>
          </span>
        </Marquee>
      </div>

      <div className="cc-container">
        <div className="cc-examples-row">
          {FINLEY_EXAMPLE_REPORTS.map((item, idx) => (
            <Reveal key={item.id} delayMs={idx * 80}>
              <Card variant="surface" size="lg" interactive className="cc-example-card" style={{ height: "100%" }}>
                <div>
                  <div className="cc-example-card__head">
                    <Tag>{item.categoryTag}</Tag>
                    <Tag tone={item.id === "finley-v3" ? "good" : "warn"}>
                      {item.versionTag}
                    </Tag>
                  </div>
                  <h2 className="cc-example-card__title">{item.headline}</h2>
                </div>

                <div className="cc-mini-ad" aria-label={`Miniature ad preview for ${item.versionTag}`}>
                  <div className="cc-mini-ad__top">
                    <span className="cc-mini-ad__brand">{item.adPreview.brand}</span>
                    <span className="cc-mini-ad__platform">{item.adPreview.platformLabel}</span>
                  </div>
                  <p className="cc-mini-ad__copy">{item.adPreview.copy}</p>
                  <span className="cc-mini-ad__cta">{item.adPreview.cta}</span>
                </div>

                <div className="cc-example-stats">
                  <div className="cc-example-stat">
                    <span className="cc-example-stat__label">Stop rate</span>
                    <span className="cc-example-stat__val">{item.stats.stopRate}</span>
                  </div>
                  <div className="cc-example-stat">
                    <span className="cc-example-stat__label">Continue rate</span>
                    <span className="cc-example-stat__val">{item.stats.continueRate}</span>
                  </div>
                  <div className="cc-example-stat">
                    <span className="cc-example-stat__label">Trust</span>
                    <span className="cc-example-stat__val">{item.stats.trust}</span>
                  </div>
                  <div className="cc-example-stat">
                    <span className="cc-example-stat__label">Top issue</span>
                    <span className="cc-example-stat__val">{item.stats.topIssue}</span>
                  </div>
                </div>

                <button
                  type="button"
                  className="cc-example-card__action"
                  onClick={() => onLoadExample(item.campaignInput)}
                >
                  <span>Open this campaign in the tool</span>
                  <span aria-hidden="true">→</span>
                </button>
              </Card>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
