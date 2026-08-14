export const ONBOARDING_STEPS = [
  { id: 1, key: "welcome", label: "Welcome" },
  { id: 2, key: "platforms", label: "Platforms" },
  { id: 3, key: "configure", label: "Configure" },
  { id: 4, key: "review", label: "Review" },
] as const

export type OnboardingStepId = (typeof ONBOARDING_STEPS)[number]["id"]

export type OnboardingFeatureCard = {
  title: string
  description: string
  tags: string[]
  /** Tailwind color tokens for icon + pills */
  tone: {
    iconBg: string
    iconText: string
    pillBg: string
    pillText: string
  }
}

/** Welcome-step feature grid — TrueMeasure capabilities (Media Optimizer–style layout). */
export const ONBOARDING_FEATURE_CARDS: OnboardingFeatureCard[] = [
  {
    title: "Measurement Audit",
    description: "Scan pages and validate tags, data layer, and XDM mappings across your site.",
    tags: ["Multi-platform", "URL lists", "Depth controls"],
    tone: {
      iconBg: "bg-emerald-50",
      iconText: "text-emerald-600",
      pillBg: "bg-emerald-50",
      pillText: "text-emerald-700",
    },
  },
  {
    title: "Auto Heal & Deploy",
    description: "Fix missing or broken implementations in Adobe Launch, GTM, or AEP.",
    tags: ["Adobe Launch", "GTM", "AEP"],
    tone: {
      iconBg: "bg-sky-50",
      iconText: "text-sky-600",
      pillBg: "bg-sky-50",
      pillText: "text-sky-700",
    },
  },
  {
    title: "Tag Management",
    description: "Govern containers and libraries so the right tags ship to the right environments.",
    tags: ["Adobe Launch", "GTM", "Tealium iQ"],
    tone: {
      iconBg: "bg-green-50",
      iconText: "text-green-600",
      pillBg: "bg-green-50",
      pillText: "text-green-700",
    },
  },
  {
    title: "Integrations Hub",
    description: "Connect tag managers once and reuse credentials across every project.",
    tags: ["API key auth", "Google OAuth", "IMS credentials"],
    tone: {
      iconBg: "bg-violet-50",
      iconText: "text-violet-600",
      pillBg: "bg-violet-50",
      pillText: "text-violet-700",
    },
  },
  {
    title: "Approvals Workflow",
    description: "Route deploy and heal requests through review before changes go live.",
    tags: ["Requests", "Approvals", "Deployment"],
    tone: {
      iconBg: "bg-rose-50",
      iconText: "text-rose-600",
      pillBg: "bg-rose-50",
      pillText: "text-rose-700",
    },
  },
  {
    title: "Measurement Health",
    description: "Catch regressions with validation, audits, and consistency checks over time.",
    tags: ["Validation", "Audits", "Consistency checks"],
    tone: {
      iconBg: "bg-teal-50",
      iconText: "text-teal-600",
      pillBg: "bg-teal-50",
      pillText: "text-teal-700",
    },
  },
  {
    title: "Scheduled Audits",
    description: "Run recurring checks and surface issues before they reach production.",
    tags: ["Cron", "Alerts", "History"],
    tone: {
      iconBg: "bg-indigo-50",
      iconText: "text-indigo-600",
      pillBg: "bg-indigo-50",
      pillText: "text-indigo-700",
    },
  },
  {
    title: "Connection Status",
    description: "See auth health, refresh tokens, and reconnect platforms without guesswork.",
    tags: ["Auth status", "Tokens", "Reconnect"],
    tone: {
      iconBg: "bg-cyan-50",
      iconText: "text-cyan-600",
      pillBg: "bg-cyan-50",
      pillText: "text-cyan-700",
    },
  },
  {
    title: "Dashboard & Insights",
    description: "Track project health, recent runs, and measurement coverage at a glance.",
    tags: ["Projects", "Scores", "Trends"],
    tone: {
      iconBg: "bg-amber-50",
      iconText: "text-amber-700",
      pillBg: "bg-amber-50",
      pillText: "text-amber-800",
    },
  },
]

export const DEFAULT_ONBOARDING_INTEGRATION_IDS = [
  "adobe_launch",
  "gtm",
  "adobe_experience_platform",
] as const
