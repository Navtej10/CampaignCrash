import type { CampaignInput } from "../types";

export interface ExampleReportCardData {
  id: "finley-v1" | "finley-v3";
  versionTag: string;
  categoryTag: string;
  fictionalNote: string;
  headline: string;
  adPreview: {
    brand: string;
    platformLabel: string;
    copy: string;
    cta: string;
  };
  stats: {
    stopRate: string;
    continueRate: string;
    trust: string;
    topIssue: string;
  };
  campaignInput: CampaignInput;
}

export const FINLEY_DEMO_V1: CampaignInput = {
  ad_format: "text_copy",
  platform: "instagram_feed",
  advertisement_content: {
    text: "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Join 50,000+ smart investors building generational wealth today. Download now and get a free $50 bonus!",
  },
  landing_page:
    "Welcome to Finley — Wealth on Autopilot.\n\nSign up in 60 seconds and let our proprietary smart engine do the rest. No finance degree required. Terms apply to promotional bonus. Investing involves risk.",
  target_audience:
    "Young professionals aged 24-35 who want to grow their savings without spending hours researching stocks",
  campaign_objective: "Get app installs and funded accounts",
};

export const FINLEY_DEMO_V3: CampaignInput = {
  ad_format: "text_copy",
  platform: "instagram_feed",
  advertisement_content: {
    text: "Automated index-fund rebalancing for salaried savers — 0.25% flat annual fee, $100 minimum, withdraw anytime with no lock-in. Preview your $1,000 starter portfolio in 60 seconds before linking a bank.",
  },
  landing_page:
    "Finley — Transparent Automated Portfolios.\n\n0.25% flat annual advisory fee. $100 minimum to fund. Withdraw anytime with no lock-in. Preview your target ETF mix in 60 seconds before linking a bank account. Investing involves risk of loss.",
  target_audience:
    "Young professionals aged 24-35 who want to grow their savings without spending hours researching stocks",
  campaign_objective: "Get app installs and funded accounts",
};

export const FINLEY_EXAMPLE_REPORTS: ExampleReportCardData[] = [
  {
    id: "finley-v1",
    versionTag: "V1 · BEFORE",
    categoryTag: "FINTECH · FICTIONAL BRAND",
    fictionalNote: "Finley is a fictional brand · Illustrative mock output (6 audience personas)",
    headline: "Vague AI claims & unverified bonus",
    adPreview: {
      brand: "Finley (Fictional)",
      platformLabel: "Instagram Feed · Mock Ad",
      copy: "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Join 50,000+ smart investors…",
      cta: "Download now · $50 bonus",
    },
    stats: {
      stopRate: "67% (4/6)",
      continueRate: "33% (2/6)",
      trust: "Low (4/10)",
      topIssue: "Unverified $50 bonus & AI hype",
    },
    campaignInput: FINLEY_DEMO_V1,
  },
  {
    id: "finley-v3",
    versionTag: "V3 · AFTER FIXES",
    categoryTag: "FINTECH · FICTIONAL BRAND",
    fictionalNote: "Finley is a fictional brand · Illustrative mock output (6 audience personas)",
    headline: "Concrete fee, minimum & preview flow",
    adPreview: {
      brand: "Finley (Fictional)",
      platformLabel: "Instagram Feed · Mock Ad",
      copy: "Automated index-fund rebalancing for salaried savers — 0.25% flat annual fee, $100 minimum, withdraw anytime with no lock-in. Preview your $1,000 starter mix before linking a bank.",
      cta: "Preview portfolio",
    },
    stats: {
      stopRate: "83% (5/6)",
      continueRate: "67% (4/6)",
      trust: "High (8/10)",
      topIssue: "None critical · Fee clarity",
    },
    campaignInput: FINLEY_DEMO_V3,
  },
];

export const FINLEY_BENTO_QUOTE = {
  personaName: "Claim skeptic",
  personaMeta: "Contrast persona · 42 · Desktop",
  quote:
    "\"'Institutional-grade AI algorithms' and 'zero effort' with a '$50 bonus' reads like every other fintech hype ad. Where are the fees, minimums, and bonus terms?\"",
  tag: "EXAMPLE OUTPUT · SIMULATED PERSONA",
};

export const SCORED_DIMENSIONS = [
  "Message Clarity",
  "Value Proposition",
  "Freedom from confusion",
  "Accessibility",
  "Claim Evidence",
  "Attention",
  "Objective Fit",
  "Trust",
] as const;

export const PRODUCT_FACTS = {
  personasPerTest: 10,
  audiencePersonas: 6,
  contrastPersonas: 3,
  offTargetPersonas: 1,
  scoredDimensions: 8,
  adFormats: [
    "Text / Copy",
    "CTA Banner",
    "Single Image",
    "Carousel",
    "Video",
    "Search Ad",
    "Email",
    "Audio Script",
  ],
} as const;

export interface HowItWorksStep {
  step: string;
  title: string;
  description: string;
  detail: string;
}

export const HOW_IT_WORKS_STEPS: HowItWorksStep[] = [
  {
    step: "01",
    title: "Paste your campaign",
    description:
      "Add your ad in any of 8 supported formats alongside an optional landing page, target audience, and campaign goal.",
    detail: "Text copy, CTA banner, single image, carousel, video, search ad, email, or audio script.",
  },
  {
    step: "02",
    title: "Personas read it",
    description:
      "A 10-persona panel reads the ad and landing page independently inside the platform context you picked.",
    detail: "6 target-audience buyers, 3 contrast readers (skeptic, loyalist, regional lens), and 1 off-target reader.",
  },
  {
    step: "03",
    title: "See ranked issues",
    description:
      "Confusion points, ad-to-landing mismatches, and disagreements are clustered and scored across 8 dimensions.",
    detail: "Every issue links back to exact quotes and which personas flagged it.",
  },
  {
    step: "04",
    title: "Fix and re-test",
    description:
      "Review a minimal-diff rewrite or apply your own edits, then re-test against the exact same 10 personas.",
    detail: "Compare stop rate, continue rate, dimension scores, and resolved clusters side-by-side.",
  },
];

export const LIMITATIONS_ITEMS = [
  {
    label: "Directional signal only",
    title: "It doesn't predict clicks, CPA, or sales",
    body: "Simulated readers catch confusing phrasing, missing proof, and ad-to-landing mismatches. They cannot forecast real click-through rates, conversion volume, or ROAS.",
  },
  {
    label: "No platform dynamics",
    title: "It doesn't model ad auctions or fatigue",
    body: "CampaignCrash evaluates message comprehension in isolation—not bidding, audience delivery algorithms, competitor density, or frequency fatigue over weeks.",
  },
  {
    label: "Pre-flight check",
    title: "It doesn't replace testing with real people",
    body: "Use simulated feedback to fix obvious blind spots before spending media budget, then validate creative performance with real customer interviews and live A/B tests.",
  },
] as const;

export const GITHUB_REPO_URL = "https://github.com/Navtej10/CampaignCrash";
