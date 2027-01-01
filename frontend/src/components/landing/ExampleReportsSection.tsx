import { FINLEY_EXAMPLE_REPORTS } from "../../data/finleyDemo";
import type { CampaignInput } from "../../types";
import { Marquee, Reveal, Tag } from "../ui";

interface ExampleReportsSectionProps {
  onLoadExample: (input: CampaignInput) => void;
}

function LimeStarburst() {
  return (
    <svg
      className="cc-examples-marquee__starburst"
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M24 3V45M3 24H45M9.15 9.15L38.85 38.85M38.85 9.15L9.15 38.85"
        stroke="#C6FA29"
        strokeWidth="3.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function ExampleReportsSection({ onLoadExample }: ExampleReportsSectionProps) {
  return (
    <section id="examples" className="cc-examples-section" aria-label="Example reports">
      <div className="cc-examples-marquee">
        <Marquee durationSeconds={24} ariaLabel="Example reports">
          <span className="cc-examples-marquee__heading">
            <span>Example reports</span>
            <LimeStarburst />
            <span>Example reports</span>
            <LimeStarburst />
          </span>
        </Marquee>
      </div>

      <div className="cc-container">
        <div className="cc-examples-row">
          {FINLEY_EXAMPLE_REPORTS.map((item, idx) => {
            const isAfter = item.id === "finley-v3";
            return (
              <Reveal key={item.id} delayMs={idx * 80}>
                <div
                  className={`cc-example-card ${
                    isAfter ? "cc-example-card--after" : "cc-example-card--before"
                  }`}
                >
                  <div>
                    <div className="cc-example-card__head">
                      <Tag className="cc-example-tag">{item.categoryTag}</Tag>
                      <Tag tone={isAfter ? "good" : "warn"}>{item.versionTag}</Tag>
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
                      <span
                        className={`cc-example-stat__val ${
                          isAfter ? "cc-example-stat__val--good" : ""
                        }`}
                      >
                        {item.stats.stopRate}
                      </span>
                    </div>
                    <div className="cc-example-stat">
                      <span className="cc-example-stat__label">Continue rate</span>
                      <span
                        className={`cc-example-stat__val ${
                          isAfter ? "cc-example-stat__val--good" : ""
                        }`}
                      >
                        {item.stats.continueRate}
                      </span>
                    </div>
                    <div className="cc-example-stat">
                      <span className="cc-example-stat__label">Trust</span>
                      <span className="cc-example-stat__val cc-example-stat__val--icon">
                        <span>{item.stats.trust}</span>
                        {isAfter ? (
                          <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                            <path
                              d="M3.2 8.4L6.4 11.6L12.8 4.8"
                              stroke="#2CA836"
                              strokeWidth="1.9"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        ) : (
                          <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                            <path
                              d="M8 2.2L14.3 13.2H1.7L8 2.2Z"
                              stroke="#D98E04"
                              strokeWidth="1.5"
                              strokeLinejoin="round"
                            />
                            <path d="M8 6.4V9.4" stroke="#D98E04" strokeWidth="1.5" strokeLinecap="round" />
                            <circle cx="8" cy="11.3" r="0.8" fill="#D98E04" />
                          </svg>
                        )}
                      </span>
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
                </div>
              </Reveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}
