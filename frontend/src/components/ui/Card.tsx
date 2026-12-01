import type { HTMLAttributes, ReactNode } from "react";

export type CardVariant = "surface" | "dark" | "dashed";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: CardVariant;
  size?: "md" | "lg";
  interactive?: boolean;
  children: ReactNode;
}

export function Card({
  variant = "surface",
  size = "md",
  interactive = false,
  children,
  className = "",
  ...rest
}: CardProps) {
  const classes = [
    "cc-card",
    `cc-card--${variant}`,
    size === "lg" ? "cc-card--lg" : "",
    interactive ? "cc-card--interactive" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} {...rest}>
      {children}
    </div>
  );
}
