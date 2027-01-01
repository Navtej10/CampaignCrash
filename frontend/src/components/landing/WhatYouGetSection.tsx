import { Reveal, Tag } from "../ui";

export function WhatYouGetSection() {
  return (
    <section id="what-you-get" className="cc-section" aria-label="What you get back">
      <div className="cc-container">
        <div className="cc-section-header">
          <span className="cc-section-badge">Output preview · Mock Finley run</span>
          <h2 className="cc-section-heading">What you get back</h2>
          <p className="cc-section-sub">
            Three views from every test: ranked confusion clusters, a minimal-diff rewrite, and an
            apples-to-apples re-test comparison.
          </p>
        </div>

        <div className="cc-shots-grid">
          {/* 1. Ranked issues */}
          <Reveal delayMs={0}>
            <article className="cc-shot-card">
              <div className="cc-shot-card__chrome" aria-hidden="true">
                <span className="cc-shot-card__dots">
                  <span />
                  <span />
                  <span />
                </span>
                <span className="cc-mono cc-shot-card__tab">01 · ISSUES TAB</span>
              </div>

              <div className="cc-shot-card__body">
                <div className="cc-shot-ui__header">
                  <h3 className="cc-shot-ui__title">Ranked issues</h3>
                  <Tag tone="bad">3 CLUSTERS</Tag>
                </div>

                <div className="cc-shot-issue cc-shot-issue--high">
                  <div className="cc-shot-issue__top">
                    <span className="cc-shot-issue__badge cc-shot-issue__badge--high">HIGH</span>
                    <span className="cc-mono cc-shot-issue__count">5 / 6 AUDIENCE</span>
                  </div>
                  <p className="cc-shot-issue__label">Missing fee &amp; minimum deposit details</p>
                  <p className="cc-shot-issue__quote">
                    &ldquo;No annual fee or starting balance is stated anywhere on the ad or landing page.&rdquo;
                  </p>
                </div>

                <div className="cc-shot-issue cc-shot-issue--high">
                  <div className="cc-shot-issue__top">
                    <span className="cc-shot-issue__badge cc-shot-issue__badge--high">HIGH</span>
                    <span className="cc-mono cc-shot-issue__count">3 / 6 AUDIENCE</span>
                  </div>
                  <p className="cc-shot-issue__label">Unexplained $50 bonus conditions</p>
                  <p className="cc-shot-issue__quote">
                    &ldquo;Ad promises a free $50 bonus; landing page defers to &lsquo;Terms apply&rsquo;.&rdquo;
                  </p>
                </div>

                <div className="cc-shot-issue cc-shot-issue--med">
                  <div className="cc-shot-issue__top">
                    <span className="cc-shot-issue__badge cc-shot-issue__badge--med">MEDIUM</span>
                    <span className="cc-mono cc-shot-issue__count">3 / 6 AUDIENCE</span>
                  </div>
                  <p className="cc-shot-issue__label">Vague AI hype &amp; unverified social proof</p>
                </div>
              </div>

              <div className="cc-shot-card__caption">
                <strong>1. Ranked issues</strong>
                <span>Severity-sorted clusters tied to exact phrases and persona quotes.</span>
              </div>
            </article>
          </Reveal>

          {/* 2. Rewrite diff */}
          <Reveal delayMs={70}>
            <article className="cc-shot-card">
              <div className="cc-shot-card__chrome" aria-hidden="true">
                <span className="cc-shot-card__dots">
                  <span />
                  <span />
                  <span />
                </span>
                <span className="cc-mono cc-shot-card__tab">02 · FIXES TAB</span>
              </div>

              <div className="cc-shot-card__body">
                <div className="cc-shot-ui__header">
                  <h3 className="cc-shot-ui__title">Rewrite diff</h3>
                  <Tag tone="good">MINIMAL DIFF</Tag>
                </div>

                <div className="cc-shot-diff">
                  <p className="cc-shot-diff__line">
                    <span className="cc-shot-diff__keep">Stop letting inflation eat your paycheck.</span>{" "}
                    <del className="cc-shot-diff__del">
                      Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort.
                    </del>{" "}
                    <ins className="cc-shot-diff__add">
                      Finley automatically rebalances index ETFs for{" "}
                      <mark className="cc-shot-diff__ph">[0.25% annual fee]</mark> —{" "}
                      <mark className="cc-shot-diff__ph">[$100 minimum]</mark>, withdraw anytime.
                    </ins>
                  </p>
                </div>

                <div className="cc-shot-changelog">
                  <div className="cc-shot-changelog__row">
                    <span className="cc-mono cc-shot-changelog__loc">AD COPY · MIDDLE</span>
                    <span className="cc-shot-changelog__why">
                      Replaces unverified AI claims with fee &amp; withdrawal specifics.
                    </span>
                  </div>
                  <div className="cc-shot-changelog__row">
                    <span className="cc-mono cc-shot-changelog__loc">LANDING · BODY</span>
                    <span className="cc-shot-changelog__why">
                      States minimum deposit and bonus holding period upfront.
                    </span>
                  </div>
                </div>
              </div>

              <div className="cc-shot-card__caption">
                <strong>2. Rewrite diff</strong>
                <span>Preserves winning hooks and flags placeholders needing real numbers.</span>
              </div>
            </article>
          </Reveal>

          {/* 3. Re-test comparison */}
          <Reveal delayMs={140}>
            <article className="cc-shot-card">
              <div className="cc-shot-card__chrome" aria-hidden="true">
                <span className="cc-shot-card__dots">
                  <span />
                  <span />
                  <span />
                </span>
                <span className="cc-mono cc-shot-card__tab">03 · COMPARE TAB</span>
              </div>

              <div className="cc-shot-card__body">
                <div className="cc-shot-ui__header">
                  <h3 className="cc-shot-ui__title">Re-test comparison</h3>
                  <Tag>SAME 6 AUDIENCE</Tag>
                </div>

                <div className="cc-shot-deltas">
                  <div className="cc-shot-delta-row">
                    <span className="cc-shot-delta-row__name">Stop rate</span>
                    <span className="cc-shot-delta-row__vals">
                      67% → 83% <strong className="cc-shot-delta--up">(+16%)</strong>
                    </span>
                  </div>
                  <div className="cc-shot-delta-row">
                    <span className="cc-shot-delta-row__name">Continue rate</span>
                    <span className="cc-shot-delta-row__vals">
                      33% → 67% <strong className="cc-shot-delta--up">(+34%)</strong>
                    </span>
                  </div>
                  <div className="cc-shot-delta-row">
                    <span className="cc-shot-delta-row__name">Trust score</span>
                    <span className="cc-shot-delta-row__vals">
                      4 → 8 <strong className="cc-shot-delta--up">(+4)</strong>
                    </span>
                  </div>
                  <div className="cc-shot-delta-row">
                    <span className="cc-shot-delta-row__name">Claim Evidence</span>
                    <span className="cc-shot-delta-row__vals">
                      3 → 7 <strong className="cc-shot-delta--up">(+4)</strong>
                    </span>
                  </div>
                </div>

                <div className="cc-shot-clusters">
                  <div className="cc-shot-cluster-badge cc-shot-cluster-badge--resolved">
                    <span className="cc-mono">RESOLVED</span>
                    <span>Missing fee &amp; minimum deposit details</span>
                  </div>
                  <div className="cc-shot-cluster-badge cc-shot-cluster-badge--resolved">
                    <span className="cc-mono">RESOLVED</span>
                    <span>Unexplained $50 bonus conditions</span>
                  </div>
                </div>
              </div>

              <div className="cc-shot-card__caption">
                <strong>3. Re-test comparison</strong>
                <span>Measures before-and-after deltas on the exact same persona panel.</span>
              </div>
            </article>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
