import type { CrashTestResult } from "../types";
import CampaignBriefCard from "./CampaignBriefCard";
import ConfusionClusters from "./ConfusionClusters";
import CreativeReadingCard from "./CreativeReadingCard";
import DisagreementPanel from "./DisagreementPanel";
import StrengthsPanel from "./StrengthsPanel";

interface Props {
  result: CrashTestResult;
  isRunning: boolean;
  focusedClusterLabel: string | null;
}

export default function IssuesTab({ result, isRunning, focusedClusterLabel }: Props) {
  const hasContent =
    result.confusion_clusters.length > 0 ||
    result.strengths.length > 0 ||
    result.disagreements.length > 0 ||
    Boolean(result.brief) ||
    Boolean(result.creative_reading);

  if (!hasContent) {
    return (
      <div className="tab-empty-state">
        {isRunning ? (
          <>
            <span className="spinner" aria-hidden="true" />
            <p>Analyzing confusion points, strengths, and disagreements…</p>
          </>
        ) : (
          <p>Issues and insights will appear here after the analysis completes.</p>
        )}
      </div>
    );
  }

  return (
    <div className="tab-panel-stack">
      {result.confusion_clusters.length > 0 ? (
        <section className="report__section">
          <h2>Confusion points</h2>
          <ConfusionClusters
            clusters={result.confusion_clusters}
            reactions={result.reactions}
            personas={result.personas}
            focusedClusterLabel={focusedClusterLabel}
          />
        </section>
      ) : (
        isRunning && (
          <div className="tab-loading-card">
            <span className="spinner" aria-hidden="true" />
            <span>Grouping confusion points…</span>
          </div>
        )
      )}

      {result.strengths.length > 0 && (
        <section className="report__section">
          <h2>What's working, keep this</h2>
          <StrengthsPanel
            strengths={result.strengths}
            reactions={result.reactions}
            personas={result.personas}
          />
        </section>
      )}

      {result.disagreements.length > 0 && (
        <section className="report__section">
          <h2>Where personas disagree</h2>
          <DisagreementPanel
            disagreements={result.disagreements}
            reactions={result.reactions}
            personas={result.personas}
          />
        </section>
      )}

      {result.brief && (
        <section className="report__section">
          <CampaignBriefCard brief={result.brief} />
        </section>
      )}

      {result.creative_reading && (
        <section className="report__section">
          <CreativeReadingCard reading={result.creative_reading} />
        </section>
      )}
    </div>
  );
}
