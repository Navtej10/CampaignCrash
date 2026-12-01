import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from "react";

export type ButtonVariant = "dark" | "light" | "ghost";

interface IconChipProps {
  tone?: "dark" | "light";
  children?: ReactNode;
}

export function IconChip({ tone = "light", children }: IconChipProps) {
  return (
    <span className={`cc-icon-chip cc-icon-chip--${tone}`} aria-hidden="true">
      {children ?? (
        <svg width="13" height="13" viewBox="0 0 14 14" fill="none">
          <path
            d="M3.5 10.5L10.5 3.5M10.5 3.5H5M10.5 3.5V9"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )}
    </span>
  );
}

interface BaseProps {
  variant?: ButtonVariant;
  size?: "md" | "sm";
  withChip?: boolean;
  loading?: boolean;
  children: ReactNode;
  className?: string;
}

type ButtonAsButton = BaseProps &
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, keyof BaseProps> & {
    href?: undefined;
  };

type ButtonAsLink = BaseProps &
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, keyof BaseProps> & {
    href: string;
  };

export type ButtonProps = ButtonAsButton | ButtonAsLink;

export function Button(props: ButtonProps) {
  const {
    variant = "dark",
    size = "md",
    withChip = true,
    loading = false,
    children,
    className = "",
    ...rest
  } = props;

  const chipTone = variant === "dark" ? "light" : "dark";
  const classes = [
    "cc-btn",
    `cc-btn--${variant}`,
    size === "sm" ? "cc-btn--sm" : "",
    !withChip ? "cc-btn--no-chip" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const content = (
    <>
      {loading ? (
        <span className="cc-icon-chip cc-icon-chip--light" aria-hidden="true">
          <span className="cc-spinner" />
        </span>
      ) : (
        withChip && <IconChip tone={chipTone} />
      )}
      <span>{children}</span>
    </>
  );

  if ("href" in props && props.href !== undefined) {
    const { href, ...linkRest } = rest as Omit<ButtonAsLink, keyof BaseProps>;
    return (
      <a href={href} className={classes} {...linkRest}>
        {content}
      </a>
    );
  }

  const buttonRest = rest as Omit<ButtonAsButton, keyof BaseProps>;
  return (
    <button
      type={buttonRest.type ?? "button"}
      className={classes}
      disabled={buttonRest.disabled || loading}
      {...buttonRest}
    >
      {content}
    </button>
  );
}
