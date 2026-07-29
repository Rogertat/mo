export const ONBOARDING_STEPS = [
  { id: 1, key: "intro", label: "Introduction" },
  { id: 2, key: "account", label: "Account Setup" },
  { id: 3, key: "platforms", label: "Platform Configuration" },
  { id: 4, key: "review", label: "Review & Redirect" },
] as const

export type OnboardingStepId = (typeof ONBOARDING_STEPS)[number]["id"]

export const ONBOARDING_FEATURE_CARDS = [
  {
    title: "Measurement Audit",
    description:
      "Scan pages and validate tags, data layer, and XDM mappings across your site.",
    tags: ["Multi-platform", "URL lists", "Depth controls"],
  },
  {
    title: "Auto Heal & Deploy",
    description: "Fix missing or broken implementations in Adobe Launch, GTM, or AEP.",
    tags: ["Adobe Launch", "GTM", "AEP"],
  },
  {
    title: "Integrations Hub",
    description: "Connect tag managers once and reuse credentials across all projects.",
    tags: ["API key", "OAuth", "IMS credentials"],
  },
  {
    title: "Scheduled Audits",
    description: "Run recurring checks and catch regressions before they reach production.",
    tags: ["Cron", "Alerts", "History"],
  },
  {
    title: "Approvals Workflow",
    description: "Route deploy and heal requests through review before changes go live.",
    tags: ["Requests", "Approvals", "Audit trail"],
  },
  {
    title: "Dashboard & Insights",
    description: "Track project health, recent runs, and measurement coverage at a glance.",
    tags: ["Projects", "Scores", "Trends"],
  },
] as const

export const DEFAULT_ONBOARDING_INTEGRATION_IDS = [
  "adobe_launch",
  "gtm",
  "adobe_experience_platform",
] as const
