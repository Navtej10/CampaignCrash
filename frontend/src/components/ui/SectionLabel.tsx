import type { HTMLAttributes, ReactNode } from "react";

interface SectionLabelProps extends HTMLAttributes<HTMLDivElement> {
  label: string;
  dark?: boolean;
  icon?: ReactNode;
}

export function SectionLabel({
  label,
  dark = false,
  icon,
  className = "",
  ...rest
}: SectionLabelProps) {
  return (
    <div
      className={`cc-section-label ${dark ? "cc-section-label--dark" : ""} ${className}`.trim()}
      {...rest}
    >
      <span className="cc-section-label__icon" aria-hidden="true">
        {icon ?? (
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
            <rect x="2" y="2" width="10" height="10" rx="2.5" stroke="currentColor" strokeWidth="1.4" />
            <circle cx="7" cy="7" r="1.5" fill="currentColor" />
          </svg>
        )}
      </span>
      <span className="cc-section-label__line" aria-hidden="true" />
      <span className="cc-section-label__text">{label}</span>
    </div>
  );
}
