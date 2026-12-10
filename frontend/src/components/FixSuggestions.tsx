import { useEffect, useMemo, useRef, useState } from "react";
import type {
  AdFormat,
  CampaignInput,
  ChangelogEntry,
  DiagnosedIssue,
  FixSuggestion,
  RewriteResult,
} from "../types";

interface Props {
  fixes: FixSuggestion[];
  rewrite?: RewriteResult | null;
  issues?: DiagnosedIssue[];
  form?: CampaignInput;
  originalInput?: CampaignInput | null;
  adFormat: AdFormat;
  onApplyFix: (fix: FixSuggestion) => "patched" | "copied";
  onApplyAllRewrite?: (revisedAd: string, revisedLanding?: string | null) => void;
  onApplyChange?: (entry: ChangelogEntry) => boolean;
  onRetest?: () => void;
  canRetest?: boolean;
  includeStressTests?: boolean;
  onIncludeStressTestsChange?: (checked: boolean) => void;
  isRetesting?: boolean;
  focusedChangelogIndex?: number | null;
}

interface DiffToken {
  type: "equal" | "add" | "remove";
  text: string;
}

function renderWithPlaceholders(text: string) {
  const parts = text.split(/(\[[^\]]+\])/g);
  return parts.map((part, idx) => {
    if (part.startsWith("[") && part.endsWith("]")) {
      return (
        <mark key={idx} className="fix-placeholder">
          {part}
        </mark>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function computeWordDiff(originalText: string, revisedText: string): DiffToken[] {
  const a = originalText.trim() ? originalText.trim().split(/\s+/) : [];
  const b = revisedText.trim() ? revisedText.trim().split(/\s+/) : [];
  const m = a.length;
  const n = b.length;

  const dp: number[][] = Array.from({ length: m + 1 }, () => new Array<number>(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      if (a[i] === b[j]) {
        dp[i][j] = dp[i + 1][j + 1] + 1;
      } else {
        dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
  }

  const tokens: DiffToken[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      tokens.push({ type: "equal", text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      tokens.push({ type: "remove", text: a[i] });
      i++;
    } else {
      tokens.push({ type: "add", text: b[j] });
      j++;
    }
  }
  while (i < m) {
    tokens.push({ type: "remove", text: a[i++] });
  }
  while (j < n) {
    tokens.push({ type: "add", text: b[j++] });
  }
  return tokens;
}

export function extractOriginalAdText(form?: CampaignInput): string {
  if (!form) return "";
  const c = form.advertisement_content as Record<string, unknown> | undefined;
  if (!c) return "";
  if (typeof c.text === "string") return c.text;
  if (typeof c.script === "string") return c.script;
  if (form.ad_format === "cta_banner") {
    return [c.headline, c.subtext, c.button_text].filter((v): v is string => typeof v === "string" && Boolean(v)).join("\n");
  }
  if (form.ad_format === "email") {
    return [c.subject, c.preview_text, c.body].filter((v): v is string => typeof v === "string" && Boolean(v)).join("\n");
  }
  if (form.ad_format === "search_ad") {
    const hs = Array.isArray(c.headlines) ? c.headlines.filter((v): v is string => typeof v === "string") : [];
    const ds = Array.isArray(c.descriptions) ? c.descriptions.filter((v): v is string => typeof v === "string") : [];
    return [...hs, ...ds].join("\n");
  }
  return "";
}

function countOccurrences(haystack: string, needle: string): number {
  if (!needle.trim()) return 0;
  let count = 0;
  let pos = 0;
  while ((pos = haystack.indexOf(needle, pos)) !== -1) {
    count++;
    pos += needle.length;
  }
  return count;
}

export default function FixSuggestions({
  fixes,
  rewrite,
  issues,
  form,
  originalInput,
  adFormat,
  onApplyFix,
  onApplyAllRewrite,
  onApplyChange,
  onRetest,
  canRetest,
  includeStressTests = false,
  onIncludeStressTestsChange,
  isRetesting,
  focusedChangelogIndex,
}: Props) {
  const [appliedKeys, setAppliedKeys] = useState<Record<string, string>>({});
  const [appliedAll, setAppliedAll] = useState(false);
  const [appliedEntries, setAppliedEntries] = useState<Record<number, boolean>>({});
  const [expandedWhy, setExpandedWhy] = useState<Record<number, boolean>>({});
  const changelogRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (focusedChangelogIndex === null || focusedChangelogIndex === undefined) return;
    setExpandedWhy((prev) => ({ ...prev, [focusedChangelogIndex]: true }));
    const el = changelogRefs.current[focusedChangelogIndex];
    if (el) {
      requestAnimationFrame(() => {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
  }, [focusedChangelogIndex]);

  const snapshotAdText = useMemo(
    () => extractOriginalAdText(originalInput ?? form),
    [originalInput, form]
  );
  const currentAdText = useMemo(() => extractOriginalAdText(form), [form]);
  const currentLandingText = form?.landing_page ?? "";
  const combinedFormText = `${currentAdText}\n${currentLandingText}`;

  const diffTokens = useMemo(() => {
    if (!rewrite || rewrite.mode !== "text_rewrite" || !rewrite.revised_ad_copy) return [];
    return computeWordDiff(snapshotAdText, rewrite.revised_ad_copy);
  }, [rewrite, snapshotAdText]);

  const hasRewriteText = Boolean(
    rewrite && rewrite.mode === "text_rewrite" && rewrite.revised_ad_copy?.trim()
  );
  const hasRewriteContent = Boolean(
    rewrite &&
      (hasRewriteText ||
        rewrite.changelog.length > 0 ||
        rewrite.needs_real_data.length > 0 ||
        rewrite.warnings.length > 0 ||
        rewrite.over_budget)
  );

  if (!rewrite && fixes.length === 0) return null;

  // Legacy fallback when rewrite is missing or empty while fixes exist
  if (!rewrite || (!hasRewriteContent && fixes.length > 0)) {
    const isAssetFormat = adFormat === "single_image" || adFormat === "carousel" || adFormat === "video";
    function handleApply(fix: FixSuggestion) {
      const key = fix.target + fix.issue;
      const outcome = onApplyFix(fix);
      setAppliedKeys((prev) => ({
        ...prev,
        [key]: outcome === "copied" ? "Copied — upload revised asset on the left" : "Applied to form ✓",
      }));
    }

    return (
      <div className="fix-list">
        {fixes.map((fix) => {
          const key = fix.target + fix.issue;
          const statusMsg = appliedKeys[key];
          const hasPlaceholders =
            (fix.needs_real_data && fix.needs_real_data.length > 0) ||
            /\[[^\]]+\]/.test(fix.suggestion);
          return (
            <div key={key} className="fix-card">
              <div className="fix-card__head">
                <span className="fix-card__target">{fix.target}</span>
                <button type="button" className="fix-card__apply" onClick={() => handleApply(fix)}>
                  {isAssetFormat ? "Copy & Prompt Asset Update" : "Apply"}
                </button>
              </div>
              <p className="fix-card__suggestion">{renderWithPlaceholders(fix.suggestion)}</p>
              {hasPlaceholders && (
                <p className="fix-real-data-note">Replace with your real facts before using</p>
              )}
              <p className="fix-card__rationale">{fix.rationale}</p>
              {statusMsg && <p className="fix-card__status">{statusMsg}</p>}
            </div>
          );
        })}
        {canRetest && onRetest && (
          <div className="retest-bar retest-bar--prominent">
            <button type="button" className="run-button" onClick={onRetest} disabled={isRetesting}>
              {isRetesting ? "Re-testing with same personas…" : "Re-test revised campaign"}
            </button>
            {onIncludeStressTestsChange && (
              <label className="retest-stress-toggle">
                <input
                  type="checkbox"
                  checked={includeStressTests}
                  onChange={(e) => onIncludeStressTestsChange(e.target.checked)}
                  disabled={isRetesting}
                />
                Include stress tests
              </label>
            )}
          </div>
        )}
      </div>
    );
  }

  const issueLabelById: Record<string, string> = {};
  for (const iss of issues ?? []) {
    issueLabelById[iss.issue_id] = iss.label;
  }

  const topChanges = rewrite.changelog.slice(0, 3);
  const hasPlaceholdersInForm = /\[[^\]]+\]/.test(combinedFormText);
  const hasPlaceholdersInRewrite =
    rewrite.needs_real_data.length > 0 ||
    /\[[^\]]+\]/.test(rewrite.revised_ad_copy ?? "") ||
    hasPlaceholdersInForm;

  return (
    <div className="rewrite-panel">
      {topChanges.length > 0 && (
        <div className="top-changes-row">
          <span className="top-changes-row__label">Top changes</span>
          <div className="top-changes-row__chips">
            {topChanges.map((entry, idx) => (
              <button
                key={idx}
                type="button"
                className="top-change-chip top-change-chip--link"
                onClick={() => {
                  setExpandedWhy((prev) => ({ ...prev, [idx]: true }));
                  changelogRefs.current[idx]?.scrollIntoView({ behavior: "smooth", block: "center" });
                }}
              >
                <span>{issueLabelById[entry.issue_id] || entry.location}</span>
                <span className={`effort-tag effort-tag--${entry.effort}`}>{entry.effort}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {(rewrite.over_budget || rewrite.warnings.length > 0) && (
        <div className="rewrite-warnings">
          {rewrite.over_budget && (
            <span className="warning-chip">
              Over word budget ({rewrite.budget.revised_words} vs {rewrite.budget.original_words} original words)
            </span>
          )}
          {rewrite.warnings.map((w, idx) => (
            <p key={idx} className="rewrite-warning-text">
              {w}
            </p>
          ))}
        </div>
      )}

      {hasPlaceholdersInRewrite && (
        <div className="placeholder-banner" role="status">
          Replace [bracketed] placeholders with your real facts before using.
        </div>
      )}

      {rewrite.mode === "text_rewrite" && rewrite.revised_ad_copy && (
        <div className="diff-panes-wrap">
          <div className="diff-panes-head">
            <span className="diff-panes-head__meta">
              {rewrite.budget.original_words} → {rewrite.budget.revised_words} words
            </span>
            {onApplyAllRewrite && (
              <button
                type="button"
                className="fix-card__apply"
                onClick={() => {
                  onApplyAllRewrite(rewrite.revised_ad_copy ?? "", rewrite.revised_landing_copy);
                  setAppliedAll(true);
                }}
              >
                {appliedAll ? "Applied all changes ✓" : "Apply all changes"}
              </button>
            )}
          </div>

          <div className="diff-panes">
            <div className="diff-pane">
              <span className="diff-pane__label">Original</span>
              <p className="diff-pane__text">
                {diffTokens
                  .filter((t) => t.type !== "add")
                  .map((t, idx) =>
                    t.type === "remove" ? (
                      <del key={idx} className="diff-del">
                        {t.text}{" "}
                      </del>
                    ) : (
                      <span key={idx}>{t.text} </span>
                    )
                  )}
              </p>
            </div>
            <div className="diff-pane">
              <span className="diff-pane__label">Revised</span>
              <p className="diff-pane__text">
                {diffTokens
                  .filter((t) => t.type !== "remove")
                  .map((t, idx) =>
                    t.type === "add" ? (
                      <ins key={idx} className="diff-add">
                        {renderWithPlaceholders(t.text)}{" "}
                      </ins>
                    ) : (
                      <span key={idx}>{t.text} </span>
                    )
                  )}
              </p>
            </div>
          </div>

          {rewrite.revised_landing_copy && (
            <div className="diff-landing-box">
              <span className="diff-pane__label">Revised landing page</span>
              <p className="diff-pane__text">{renderWithPlaceholders(rewrite.revised_landing_copy)}</p>
            </div>
          )}
        </div>
      )}

      <div className="changelog-list">
        {rewrite.changelog.map((entry, idx) => {
          const isDirection = rewrite.mode === "direction_notes";
          const matchCount = isDirection ? 0 : countOccurrences(combinedFormText, entry.before);
          const canApplySingle = !isDirection && matchCount === 1 && Boolean(onApplyChange);
          const isExpanded = Boolean(expandedWhy[idx]);
          const isFocused = focusedChangelogIndex === idx;

          return (
            <div
              key={idx}
              ref={(el) => {
                changelogRefs.current[idx] = el;
              }}
              className={`changelog-item ${isFocused ? "changelog-item--focused" : ""}`}
            >
              <div className="changelog-item__main">
                <div className="changelog-item__meta">
                  <span className="fix-card__target">{entry.location}</span>
                  <span className="changelog-item__issue">
                    {issueLabelById[entry.issue_id] || entry.issue_id}
                  </span>
                  <span className={`effort-tag effort-tag--${entry.effort}`}>{entry.effort}</span>
                  {entry.unverified && <span className="warning-chip">unverified quote</span>}
                </div>

                {isDirection ? (
                  <p className="changelog-item__direction">{renderWithPlaceholders(entry.after)}</p>
                ) : (
                  <p className="changelog-item__diff">
                    <span className="changelog-item__before">"{entry.before}"</span>
                    <span className="changelog-item__arrow" aria-hidden="true"> → </span>
                    <span className="changelog-item__after">{renderWithPlaceholders(entry.after)}</span>
                  </p>
                )}
              </div>

              <div className="changelog-item__actions">
                <button
                  type="button"
                  className="changelog-item__why-btn"
                  onClick={() => setExpandedWhy((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                  aria-expanded={isExpanded}
                >
                  {isExpanded ? "Hide why" : "Why"}
                </button>
                {!isDirection && onApplyChange && (
                  <button
                    type="button"
                    className="fix-card__apply"
                    disabled={!canApplySingle}
                    title={
                      canApplySingle
                        ? "Replace this exact quote in the form"
                        : matchCount === 0
                        ? "Original quote not found in current form text"
                        : "Quote appears multiple times; edit manually or use Apply all"
                    }
                    onClick={() => {
                      const ok = onApplyChange(entry);
                      if (ok) {
                        setAppliedEntries((prev) => ({ ...prev, [idx]: true }));
                      }
                    }}
                  >
                    {appliedEntries[idx] ? "Applied ✓" : "Apply"}
                  </button>
                )}
              </div>

              {isExpanded && (
                <div className="changelog-item__details">
                  <p>
                    <strong>Why:</strong> {entry.why}
                  </p>
                  <p>
                    <strong>Expected effect:</strong> {entry.expected_effect}
                  </p>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {!hasRewriteContent && (
        <p className="rewrite-warning-text">No rewrite details were generated for this run.</p>
      )}

      {rewrite.needs_real_data.length > 0 && (
        <div className="not-fixed-card">
          <h3 className="not-fixed-card__title">Not fully fixed — needs your real data</h3>
          <ul className="not-fixed-card__list">
            {rewrite.needs_real_data.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {canRetest && onRetest && (
        <div className="retest-bar retest-bar--prominent">
          <button type="button" className="run-button" onClick={onRetest} disabled={isRetesting}>
            {isRetesting ? "Re-testing with same personas…" : "Re-test revised campaign"}
          </button>
          {onIncludeStressTestsChange && (
            <label className="retest-stress-toggle">
              <input
                type="checkbox"
                checked={includeStressTests}
                onChange={(e) => onIncludeStressTestsChange(e.target.checked)}
                disabled={isRetesting}
              />
              Include stress tests
            </label>
          )}
        </div>
      )}
    </div>
  );
}
