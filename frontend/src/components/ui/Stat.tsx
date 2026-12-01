import type { HTMLAttributes, ReactNode } from "react";

interface StatProps extends HTMLAttributes<HTMLDivElement> {
  value: ReactNode;
  label: string;
}

export function Stat({ value, label, className = "", ...rest }: StatProps) {
  return (
    <div className={`cc-stat ${className}`.trim()} {...rest}>
      <span className="cc-stat__value">{value}</span>
      <span className="cc-stat__label">{label}</span>
    </div>
  );
}
