import { PRODUCT_FACTS } from "../../data/finleyDemo";
import { Button, Marquee } from "../ui";
import { HeroScene } from "./HeroScene";

interface HeroSectionProps {
  imageSrc?: string;
}

export function HeroSection({ imageSrc }: HeroSectionProps) {
  function scrollToExamples() {
    document.getElementById("examples")?.scrollIntoView({ behavior: "smooth" });
  }

  return (
    <section className="cc-hero" aria-label="Introduction">
      <HeroScene imageSrc={imageSrc} />

      <div className="cc-container cc-hero__inner">
        <div className="cc-hero__top">
          <div>
            <h1 className="cc-headline-two-tone cc-hero__headline">
              <span className="cc-headline-two-tone__muted">Your ad has a flaw.</span>
              <span className="cc-headline-two-tone__ink">Find it before you pay for it.</span>
            </h1>

            <p className="cc-hero__sub">
              Paste your ad and landing page. A panel of simulated people reads it, tells you
              where it breaks, and shows you what to fix.
            </p>

            <div className="cc-hero__actions">
              <Button href="#/app" variant="dark">
                Run a test
              </Button>
              <a
                href="#examples"
                className="cc-hero__secondary-link"
                onClick={(e) => {
                  e.preventDefault();
                  scrollToExamples();
                }}
              >
                See an example report
              </a>
            </div>
          </div>
        </div>

        <div className="cc-hero__bottom">
          <p className="cc-hero__facts">
            {PRODUCT_FACTS.personasPerTest} simulated personas read every test.{" "}
            {PRODUCT_FACTS.scoredDimensions} scored dimensions.{" "}
            {PRODUCT_FACTS.adFormats.length} ad formats.
          </p>

          <Marquee durationSeconds={30} ariaLabel="Supported ad formats">
            {PRODUCT_FACTS.adFormats.map((fmt) => (
              <span key={fmt} className="cc-format-chip">
                {fmt}
              </span>
            ))}
          </Marquee>
        </div>
      </div>
    </section>
  );
}
