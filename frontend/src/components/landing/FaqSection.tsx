import { Accordion, type AccordionItem } from "../ui";

const FAQ_ITEMS: AccordionItem[] = [
  {
    id: "data-handling",
    question: "How is my campaign copy handled, and is it kept private?",
    answer:
      "Your ad copy, landing page text, and uploaded media are sent to the configured LLM provider (Groq API) to generate persona reactions, clusters, scores, and rewrites. Free model tiers may log or train on submitted prompts depending on the provider's terms, so avoid pasting unreleased secrets, confidential financials, or personal data. On the CampaignCrash server, runs are held only in short-lived memory (1-hour TTL so you can re-test on the same panel) and are not written to a permanent campaign database.",
  },
  {
    id: "run-limits",
    question: "Are there run limits or pricing?",
    answer:
      "There is no paid plan right now. Runs share the active LLM provider's per-minute and daily token limits. A full 10-persona run (plus any re-test) uses multiple model calls; if a rate limit is hit midway, CampaignCrash saves partial persona reactions so you can retry the analysis step once the window resets.",
  },
  {
    id: "supported-formats",
    question: "Which ad formats and platforms are supported?",
    answer:
      "You can test 8 formats: Text / Copy, CTA Banner, Single Image, Carousel, Video, Search Ad, Email, and Audio Script—each paired with platform context (Instagram Feed or Story, Facebook Feed, LinkedIn Feed, Google Search, YouTube, Email Inbox, or Other). You can also include landing page copy or a screenshot to check ad-to-landing alignment.",
  },
  {
    id: "languages",
    question: "What languages does CampaignCrash support?",
    answer:
      "You can paste ad copy in major non-English languages and include a target region or market in your audience description—the panel includes a language and local-trust lens persona that adapts to currency and regional cues. However, the scoring rubrics, confusion cluster summaries, and rewrite notes are currently generated in English.",
  },
];

export function FaqSection() {
  return (
    <section id="faq" className="cc-section" aria-label="Frequently asked questions">
      <div className="cc-container cc-faq-container">
        <div className="cc-section-header">
          <span className="cc-section-badge">FAQ</span>
          <h2 className="cc-section-heading">Common questions</h2>
        </div>

        <Accordion items={FAQ_ITEMS} defaultOpenId="data-handling" />
      </div>
    </section>
  );
}
