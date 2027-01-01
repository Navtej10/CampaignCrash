import { PRODUCT_FACTS } from "../../data/finleyDemo";

interface HeroSectionProps {
  imageSrc?: string;
}

export function HeroSection({ imageSrc = "/hero-illustration.jpg" }: HeroSectionProps) {
  function scrollToExamples() {
    document.getElementById("examples")?.scrollIntoView({ behavior: "smooth" });
  }

  return (
    <section className="cc-hero" aria-label="Introduction">
      <div className="cc-container cc-hero__inner">
        <div className="cc-hero__grid">
          <div className="cc-hero__copy">
            <h1 className="cc-hero__headline">
              <span className="cc-hero__headline-dark">Your ad has a flaw.</span>
              <span className="cc-hero__headline-green">
                Find it before you
                <br />
                pay for it.
              </span>
            </h1>

            <p className="cc-hero__sub">
              Paste your ad and landing page. A panel of simulated people reads it, tells you
              where it breaks, and shows you what to fix.
            </p>

            <div className="cc-hero__actions">
              <a href="#/app" className="cc-lime-btn cc-lime-btn--hero">
                <span>Run a free test</span>
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                  <path
                    d="M3.5 10.5L10.5 3.5M10.5 3.5H5M10.5 3.5V9"
                    stroke="currentColor"
                    strokeWidth="1.75"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </a>

              <a
                href="#examples"
                className="cc-hero__secondary-link"
                onClick={(e) => {
                  e.preventDefault();
                  scrollToExamples();
                }}
              >
                View example report
              </a>
            </div>

            <p className="cc-hero__facts">
              <span>{PRODUCT_FACTS.personasPerTest} Simulated Personas</span>
              <span className="cc-hero__facts-dot" aria-hidden="true">•</span>
              <span>{PRODUCT_FACTS.adFormats.length} Ad Formats</span>
              <span className="cc-hero__facts-dot" aria-hidden="true">•</span>
              <span>Uncovering Blind Spots</span>
            </p>
          </div>

          <div className="cc-hero__visual">
            <img
              src={imageSrc}
              alt="3D browser showing a mock ad under crash test surrounded by simulated personas and feedback bubbles"
              className="cc-hero__illustration"
            />
          </div>
        </div>
      </div>

      <div id="formats" className="cc-hero__formats-bar">
        <div className="cc-container">
          <ul className="cc-hero__formats-list" aria-label="Supported ad formats">
            {PRODUCT_FACTS.adFormats.map((fmt) => (
              <li key={fmt}>
                <span className="cc-format-chip">{fmt}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
