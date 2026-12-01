import { useEffect, useState } from "react";
import { Logo } from "./Logo";

export interface NavLinkItem {
  label: string;
  sectionId: string;
}

interface PillNavProps {
  onNavigateSection?: (sectionId: string) => void;
  tagline?: string;
}

export function PillNav({ tagline }: PillNavProps) {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 16);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={`cc-nav-wrap ${scrolled ? "cc-nav-wrap--scrolled" : ""}`}>
      <nav
        className={`cc-nav-inner ${tagline ? "cc-nav-inner--with-tagline" : ""}`}
        aria-label="Primary"
      >
        <div className="cc-nav-pill">
          <a href="#/" aria-label="CampaignCrash home">
            <Logo size="sm" showIcon={false} />
          </a>
        </div>
        {tagline && <p className="cc-nav-tagline">{tagline}</p>}
      </nav>
    </header>
  );
}
