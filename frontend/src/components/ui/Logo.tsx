import type { HTMLAttributes } from "react";

interface LogoProps extends HTMLAttributes<HTMLSpanElement> {
  size?: "sm" | "lg";
  showIcon?: boolean;
}

export function Logo({ size = "sm", showIcon = true, className = "", ...rest }: LogoProps) {
  const iconSize = size === "lg" ? 36 : 22;
  return (
    <span className={`cc-logo ${size === "lg" ? "cc-logo--lg" : ""} ${className}`.trim()} {...rest}>
      {showIcon && (
        <svg
          width={iconSize}
          height={iconSize}
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <circle
            cx="12"
            cy="12"
            r="7.5"
            stroke="currentColor"
            strokeWidth="1.9"
          />
          <path
            d="M12 1.8V6.2M12 17.8V22.2M1.8 12H6.2M17.8 12H22.2"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
          />
          <circle cx="12" cy="12" r="2.6" fill="currentColor" />
        </svg>
      )}
      <span>CampaignCrash</span>
    </span>
  );
}
