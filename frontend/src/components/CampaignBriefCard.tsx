import { useState } from "react";
import type { CampaignBrief } from "../types";

interface Props {
  brief: CampaignBrief;
}

export default function CampaignBriefCard({ brief }: Props) {
  const [expanded, setExpanded] = useState(false);

  const unverifiableCount = brief.claims.filter((c) => !c.verifiable_in_text).length;

  return (
    <div className="brief-card">
      <button
        type="button"
        className="brief-card__toggle"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
      >
        <div className="brief-card__title-group">
          <span className="brief-card__title">What the tool understood</span>
          <span className="brief-card__meta">
            {brief.claims.length} claim{brief.claims.length === 1 ? "" : "s"}
            {unverifiableCount > 0 ? ` (${unverifiableCount} unverifiable)` : ""}
            {" · "}
            {brief.missing_elements.length} missing
            {brief.ad_vs_landing_conflicts.length > 0
              ? ` · ${brief.ad_vs_landing_conflicts.length} conflict${brief.ad_vs_landing_conflicts.length === 1 ? "" : "s"}`
              : ""}
          </span>
        </div>
        <span className="brief-card__chevron" aria-hidden="true">
          {expanded ? "Hide ▲" : "Show ▼"}
        </span>
      </button>

      {expanded && (
        <div className="brief-card__body">
          <div className="brief-card__grid">
            <div className="brief-card__field">
              <span className="brief-card__label">Offer</span>
              <p className="brief-card__value">{brief.offer}</p>
            </div>
            <div className="brief-card__field">
              <span className="brief-card__label">CTA</span>
              <p className="brief-card__value">
                {brief.cta.present ? (
                  <>
                    <span className="brief-chip brief-chip--present">Present</span>{" "}
                    {brief.cta.text || "Detected"}
                  </>
                ) : (
                  <span className="brief-chip brief-chip--missing">Missing</span>
                )}
              </p>
            </div>
            <div className="brief-card__field">
              <span className="brief-card__label">Tone</span>
              <p className="brief-card__value">{brief.tone}</p>
            </div>
            <div className="brief-card__field">
              <span className="brief-card__label">Length</span>
              <p className="brief-card__value">
                {brief.format_constraints.word_count} words · {brief.format_constraints.char_count} chars
              </p>
            </div>
          </div>

          {brief.claims.length > 0 && (
            <div className="brief-card__block">
              <span className="brief-card__label">Claims detected</span>
              <ul className="brief-claims-list">
                {brief.claims.map((claim) => (
                  <li key={claim.id} className="brief-claim">
                    <span className="brief-claim__id">{claim.id}</span>
                    <span className="brief-claim__type">{claim.type}</span>
                    {!claim.verifiable_in_text && (
                      <span className="brief-claim__unverified">unverifiable</span>
                    )}
                    <span className="brief-claim__text">"{claim.text}"</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {brief.missing_elements.length > 0 && (
            <div className="brief-card__block">
              <span className="brief-card__label">Missing elements</span>
              <div className="brief-chips">
                {brief.missing_elements.map((el) => (
                  <span key={el} className="brief-chip brief-chip--missing">
                    {el}
                  </span>
                ))}
              </div>
            </div>
          )}

          {brief.ad_vs_landing_conflicts.length > 0 && (
            <div className="brief-card__block">
              <span className="brief-card__label">Ad vs. landing page conflicts</span>
              <ul className="brief-conflicts-list">
                {brief.ad_vs_landing_conflicts.map((conf, idx) => (
                  <li key={idx} className="brief-conflict">
                    <p className="brief-conflict__issue">{conf.issue}</p>
                    <p className="brief-conflict__quotes">
                      Ad: "{conf.ad_quote}" → Page: "{conf.landing_quote}"
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
