export type OpsJobGroup =
  | "failed"
  | "approvals"
  | "gaps"
  | "schedules"
  | "running"
  | "never"

export type OpsJobBand = "now" | "watch" | "later"
export type OpsJobTone = "error" | "warn" | "info" | "neutral"

export type OpsDashboardJob = {
  id: string
  band: OpsJobBand
  group: OpsJobGroup
  tone: OpsJobTone
  status: string
  title: string
  meta: string
  progress: number | null
  action: string
  action_href: string
  secondary: string | null
  secondary_href: string | null
  created_at: string | null
  blocking: boolean
  requester: string
}

export type OpsPlatformCard = {
  key: string
  short: string
  state: string
  tone: "ok" | "bad"
  action: string
  href: string
}

export type OpsDashboardPayload = {
  window_days: number
  sla_hours: number
  refreshed_at: string
  hero: {
    tracking_verified: {
      percent: number
      delta_pts: number
      proven: number
      required: number
    }
    sites_healthy: {
      healthy: number
      total: number
      not_recent: number
    }
    jobs_open: {
      total: number
      urgent: number
      typical_age_hours: number
      added_today: number
    }
    longest_waiting: {
      hours: number
      minutes: number
      label: string
      sla_hours: number
      title: string
      requester: string
    }
    fixes_that_worked: {
      percent: number
      applied: number
      verified: number
      undone: number
    }
  }
  scan_success: {
    days: Array<{ ok: number; fail: number }>
    total_runs: number
    failed_runs: number
    typical_duration_label: string
  }
  key_interactions: {
    required: number
    accurate: number
    untracked: number
    mistracked: number
    unused: number
    percent_correct: number
  }
  platforms: OpsPlatformCard[]
  platforms_healthy: number
  jobs: OpsDashboardJob[]
  job_counts: Record<"all" | OpsJobGroup, number>
  next_scheduled: { title: string; href: string; at: string } | null
}

export const OPS_JOB_CHIPS: Array<{ key: "all" | OpsJobGroup; label: string }> = [
  { key: "all", label: "All" },
  { key: "failed", label: "Retries" },
  { key: "approvals", label: "Approvals" },
  { key: "gaps", label: "Tracking gaps" },
  { key: "schedules", label: "Schedules" },
  { key: "running", label: "Running" },
  { key: "never", label: "Never inspected" },
]

export const OPS_BANDS: Array<{
  key: OpsJobBand
  title: string
  note: string
  accent: string
  headBg: string
}> = [
  { key: "now", title: "Act now", note: "blocking assurance or against SLA", accent: "#DC3545", headBg: "#FEF7F8" },
  { key: "watch", title: "In flight and drifting", note: "running inspects, gaps, schedules", accent: "#B26A00", headBg: "#FFFBF3" },
  { key: "later", title: "Backlog", note: "no baseline yet, or cleanup", accent: "#6C757D", headBg: "#FAFBFB" },
]

export const OPS_TONES: Record<OpsJobTone, { accent: string; iconBg: string; solid: boolean }> = {
  error: { accent: "#DC3545", iconBg: "#FDECEE", solid: true },
  warn: { accent: "#B26A00", iconBg: "#FEF4E5", solid: false },
  info: { accent: "#2A3289", iconBg: "#EDEEF8", solid: false },
  neutral: { accent: "#6C757D", iconBg: "#F1F3F4", solid: false },
}

export function filterOpsJobs(
  jobs: OpsDashboardJob[],
  group: "all" | OpsJobGroup
): OpsDashboardJob[] {
  if (group === "all") return jobs
  return jobs.filter((job) => job.group === group)
}

export function refreshedAgoLabel(refreshedAt: string, nowMs = Date.now()): string {
  const then = Date.parse(refreshedAt)
  if (!Number.isFinite(then)) return "just now"
  const seconds = Math.max(0, Math.round((nowMs - then) / 1000))
  if (seconds < 10) return "just now"
  if (seconds < 60) return `${seconds}s ago`
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} min ago`
  return `${Math.round(minutes / 60)}h ago`
}

export function deltaLabel(deltaPts: number): { text: string; color: string } {
  if (deltaPts > 0) return { text: `▲ ${deltaPts} pts`, color: "#6FD79C" }
  if (deltaPts < 0) return { text: `▼ ${Math.abs(deltaPts)} pts`, color: "#F8A0A8" }
  return { text: "no change", color: "#A9C7B7" }
}
