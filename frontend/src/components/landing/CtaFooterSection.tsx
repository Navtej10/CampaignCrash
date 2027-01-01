import { useEffect, useState } from "react";
import { GITHUB_REPO_URL } from "../../data/finleyDemo";
import { Logo } from "../ui";

export function CtaFooterSection() {
  const [privacyOpen, setPrivacyOpen] = useState(false);

  useEffect(() => {
    if (!privacyOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setPrivacyOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [privacyOpen]);

  return (
    <>
      <section className="cc-cta-section" aria-label="Get started">
        <div className="cc-container">
          <div className="cc-cta-box cc-dark-surface">
            <div className="cc-cta-box__copy">
              <span className="cc-mono cc-cta-box__eyebrow">READY TO TEST</span>
              <h2 className="cc-cta-box__title">
                Catch the blind spots before your budget goes live.
              </h2>
              <p className="cc-cta-box__sub">
                Paste an ad and landing page, review what 10 simulated readers flag, and re-test
                your fixes on the same panel.
              </p>
            </div>

            <div className="cc-cta-box__actions">
              <a href="#/app" className="cc-lime-btn cc-lime-btn--hero">
                <span>Run a test</span>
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
            </div>
          </div>
        </div>
      </section>

      <footer className="cc-footer" aria-label="Site footer">
        <div className="cc-container cc-footer__inner">
          <div className="cc-footer__brand">
            <Logo size="sm" showIcon />
            <p className="cc-footer__note">
              Pre-launch campaign crash testing with simulated buyer personas.
            </p>
          </div>

          <nav className="cc-footer__links" aria-label="Footer">
            <button
              type="button"
              className="cc-footer__link cc-footer__link-btn"
              onClick={() => setPrivacyOpen(true)}
            >
              Privacy
            </button>
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="cc-footer__link"
            >
              GitHub
            </a>
          </nav>
        </div>
      </footer>

      {privacyOpen && (
        <div
          className="cc-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="cc-privacy-title"
          onClick={(e) => {
            if (e.target === e.currentTarget) setPrivacyOpen(false);
          }}
        >
          <div className="cc-modal">
            <div className="cc-modal__head">
              <h2 id="cc-privacy-title" className="cc-modal__title">
                Privacy &amp; data handling
              </h2>
              <button
                type="button"
                className="cc-modal__close"
                onClick={() => setPrivacyOpen(false)}
                aria-label="Close privacy dialog"
              >
                ×
              </button>
            </div>
            <div className="cc-modal__body">
              <p>
                <strong>LLM processing:</strong> Campaign text, landing page copy, and uploaded
                media are sent to the configured model provider (Groq API) to simulate reactions and
                generate reports.
              </p>
              <p>
                <strong>Free model tier caveat:</strong> Free API tiers may retain or train on
                submitted prompts under the provider&rsquo;s terms. Do not paste confidential
                client briefs, unreleased product secrets, or personally identifiable information.
              </p>
              <p>
                <strong>Ephemeral server state:</strong> Completed runs are kept in server memory
                for up to 1 hour (so you can re-test edits against the same personas) and are not
                persisted to a permanent campaign database.
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
