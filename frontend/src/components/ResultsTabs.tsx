import { useRef, type KeyboardEvent } from "react";

export type ResultsTabId = "overview" | "personas" | "issues" | "fixes" | "compare";

export interface ResultsTabItem {
  id: ResultsTabId;
  label: string;
  count?: number;
  isStreaming?: boolean;
}

interface Props {
  tabs: ResultsTabItem[];
  activeTab: ResultsTabId;
  onSelectTab: (tab: ResultsTabId) => void;
  onClear?: () => void;
  isClearDisabled?: boolean;
}

export default function ResultsTabs({
  tabs,
  activeTab,
  onSelectTab,
  onClear,
  isClearDisabled = false,
}: Props) {
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  function handleKeyDown(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number | null = null;
    if (e.key === "ArrowRight") {
      nextIndex = (index + 1) % tabs.length;
    } else if (e.key === "ArrowLeft") {
      nextIndex = (index - 1 + tabs.length) % tabs.length;
    } else if (e.key === "Home") {
      nextIndex = 0;
    } else if (e.key === "End") {
      nextIndex = tabs.length - 1;
    }

    if (nextIndex !== null) {
      e.preventDefault();
      const nextTab = tabs[nextIndex];
      onSelectTab(nextTab.id);
      tabRefs.current[nextTab.id]?.focus();
    }
  }

  return (
    <div className="results-tabs-wrap">
      <div className="results-tabs-bar">
        <div className="results-tabs" role="tablist" aria-label="Campaign crash test results">
          {tabs.map((tab, idx) => {
            const isSelected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[tab.id] = el;
                }}
                type="button"
                role="tab"
                id={`results-tab-${tab.id}`}
                aria-selected={isSelected}
                aria-controls={`results-panel-${tab.id}`}
                tabIndex={isSelected ? 0 : -1}
                className={`results-tab ${isSelected ? "results-tab--active" : ""}`}
                onClick={() => onSelectTab(tab.id)}
                onKeyDown={(e) => handleKeyDown(e, idx)}
              >
                <span className="results-tab__label">{tab.label}</span>
                {typeof tab.count === "number" && tab.count > 0 && (
                  <span className="results-tab__badge">{tab.count}</span>
                )}
                {tab.isStreaming && (
                  <span
                    className="results-tab__spinner"
                    aria-label={`${tab.label} loading`}
                  />
                )}
              </button>
            );
          })}
        </div>
        {onClear && (
          <button
            type="button"
            className="results-clear-btn"
            onClick={onClear}
            disabled={isClearDisabled}
            title="Clear results and campaign inputs to start a new test"
          >
            Clear
          </button>
        )}
      </div>
    </div>
  );
}
