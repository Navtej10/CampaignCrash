import type { CSSProperties, ReactNode } from "react";

interface MarqueeProps {
  children: ReactNode;
  durationSeconds?: number;
  paused?: boolean;
  className?: string;
  ariaLabel?: string;
}

export function Marquee({
  children,
  durationSeconds = 28,
  paused = false,
  className = "",
  ariaLabel,
}: MarqueeProps) {
  const style = {
    "--marquee-duration": `${durationSeconds}s`,
  } as CSSProperties;

  return (
    <div
      className={`cc-marquee ${paused ? "cc-marquee--paused" : ""} ${className}`.trim()}
      style={style}
      aria-label={ariaLabel}
    >
      <div className="cc-marquee__track">
        {children}
        <span aria-hidden="true" style={{ display: "contents" }}>
          {children}
        </span>
      </div>
    </div>
  );
}
