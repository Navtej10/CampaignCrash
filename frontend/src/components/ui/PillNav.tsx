import { useEffect, useState } from "react";
import { Logo } from "./Logo";

export interface NavLinkItem {
  label: string;
  sectionId: string;
}

const LANDING_NAV_LINKS: NavLinkItem[] = [
  { label: "How It Works", sectionId: "how-it-works" },
  { label: "Personas", sectionId: "personas" },
  { label: "Formats", sectionId: "formats" },
];

interface PillNavProps {
  onNavigateSection?: (sectionId: string) => void;
  tagline?: string;
}

export function PillNav({ onNavigateSection, tagline }: PillNavProps) {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 12);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  if (tagline) {
    return (
      <header className={`cc-nav-wrap ${scrolled ? "cc-nav-wrap--scrolled" : ""}`}>
        <nav
          className="cc-nav-inner cc-nav-inner--with-tagline"
          aria-label="Primary"
        >
          <div className="cc-nav-pill">
            <a href="#/" aria-label="CampaignCrash home">
              <Logo size="sm" showIcon />
            </a>
          </div>
          <p className="cc-nav-tagline">{tagline}</p>
        </nav>
      </header>
    );
  }

  return (
    <header className={`cc-topbar ${scrolled ? "cc-topbar--scrolled" : ""}`}>
      <div className="cc-topbar__bar">
        <nav className="cc-container cc-topbar__inner" aria-label="Primary">
          <a href="#/" className="cc-topbar__brand" aria-label="CampaignCrash home">
            <Logo size="sm" showIcon />
          </a>

          <div className="cc-topbar__links">
            {LANDING_NAV_LINKS.map((item) => (
              <a
                key={item.label}
                href={`#${item.sectionId}`}
                className="cc-topbar__link"
                onClick={(e) => {
                  if (onNavigateSection) {
                    e.preventDefault();
                    onNavigateSection(item.sectionId);
                  }
                }}
              >
                {item.label}
              </a>
            ))}
          </div>

          <a href="#/app" className="cc-lime-btn cc-lime-btn--nav">
            <span>Run a test</span>
            <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
              <path
                d="M3.5 10.5L10.5 3.5M10.5 3.5H5M10.5 3.5V9"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </a>
        </nav>
      </div>
    </header>
  );
}
