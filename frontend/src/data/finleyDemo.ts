import type { CampaignInput } from "../types";

export interface ExampleReportCardData {
  id: "finley-v1" | "finley-v3";
  versionTag: string;
  categoryTag: string;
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
    text: "Automated index-fund rebalancing for salaried savers — 0.25% annual fee, SIPC-insured up to $500K, withdraw anytime with no lock-in. See how Finley allocates a $1,000 starter portfolio before you deposit a dollar.",
  },
  landing_page:
    "Finley — Transparent Automated Portfolios.\n\n0.25% flat annual advisory fee. $100 minimum to fund. Assets held at an SIPC-member custodian (up to $500,000). Preview your target ETF mix in 60 seconds before linking a bank account. Investing involves risk of loss.",
  target_audience:
    "Young professionals aged 24-35 who want to grow their savings without spending hours researching stocks",
  campaign_objective: "Get app installs and funded accounts",
};

export const FINLEY_EXAMPLE_REPORTS: ExampleReportCardData[] = [
  {
    id: "finley-v1",
    versionTag: "V1 · BEFORE",
    categoryTag: "FINTECH · EXAMPLE",
    headline: "Vague AI claims & unverified bonus",
    adPreview: {
      brand: "Finley",
      platformLabel: "Instagram Feed · Sponsored",
      copy: "Stop letting inflation eat your paycheck. Finley uses institutional-grade AI algorithms to auto-optimize your portfolio 24/7 with zero effort. Join 50,000+ smart investors…",
      cta: "Download now · $50 bonus",
    },
    stats: {
      stopRate: "40%",
      continueRate: "20%",
      trust: "Low (6/10)",
      topIssue: "Unverified $50 bonus & AI hype",
    },
    campaignInput: FINLEY_DEMO_V1,
  },
  {
    id: "finley-v3",
    versionTag: "V3 · AFTER FIXES",
    categoryTag: "FINTECH · EXAMPLE",
    headline: "Concrete fee, custody & preview flow",
    adPreview: {
      brand: "Finley",
      platformLabel: "Instagram Feed · Sponsored",
      copy: "Automated index-fund rebalancing for salaried savers — 0.25% annual fee, SIPC-insured up to $500K, withdraw anytime with no lock-in. Preview your $1,000 mix first.",
      cta: "Preview portfolio",
    },
    stats: {
      stopRate: "70%",
      continueRate: "60%",
      trust: "High (7/10)",
      topIssue: "None critical · Fee clarity",
    },
    campaignInput: FINLEY_DEMO_V3,
  },
];

export const FINLEY_BENTO_QUOTE = {
  personaName: "Claim skeptic",
  personaMeta: "Contrast persona · 42 · Desktop",
  quote:
    "\"'Institutional-grade AI algorithms' and 'zero effort' with a '$50 bonus' reads like every other fintech hype ad. Where are the fees, custody details, and bonus terms?\"",
  tag: "EXAMPLE OUTPUT · SIMULATED PERSONA",
};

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
