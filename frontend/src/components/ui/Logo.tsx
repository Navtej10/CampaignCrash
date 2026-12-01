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
          <rect
            x="2"
            y="2"
            width="20"
            height="20"
            rx="5"
            stroke="currentColor"
            strokeWidth="2"
          />
          <path
            d="M6.5 18L11.2 12.6L9.2 10.6L17.5 6"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )}
      <span>CampaignCrash</span>
    </span>
  );
}
