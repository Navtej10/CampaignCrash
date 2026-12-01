import type { HTMLAttributes, ReactNode } from "react";

export type TagTone = "light" | "dark" | "good" | "warn" | "bad";

interface TagProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: TagTone;
  children: ReactNode;
}

export function Tag({ tone = "light", children, className = "", ...rest }: TagProps) {
  return (
    <span className={`cc-tag cc-tag--${tone} ${className}`.trim()} {...rest}>
      {children}
    </span>
  );
}
