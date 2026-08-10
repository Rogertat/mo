import type { AuditSchedule } from "@/lib/audit-api"
import { asString } from "@/lib/as-string"

/** Max pages for scheduled Page Scan (matches Schedule page + audit wizard). */
export const SCHEDULE_PAGE_SCAN_MAX_URLS = 5

const RUNNING_STATUSES = new Set([
  "running",
  "triggered",
  "manual_triggered",
  "triggering",
])

export function isScheduleRunning(schedule: AuditSchedule): boolean {
  const normalized = String(schedule.last_status ?? "").trim().toLowerCase()
  return RUNNING_STATUSES.has(normalized)
}

export function scheduleStatusLabel(schedule: AuditSchedule): string {
  const normalized = String(schedule.last_status ?? "scheduled").trim().toLowerCase()
  if (!schedule.is_active && !schedule.last_run_at && normalized === "scheduled") {
    return "Cancelled"
  }
  if (isScheduleRunning(schedule)) return "Running"
  if (normalized === "completed" || normalized === "issues_found") return "Completed"
  if (normalized === "error" || normalized === "failed") return "Failed"
  if (normalized === "cancelled" || normalized === "canceled") return "Cancelled"
  if (!normalized) return "Scheduled"
  return normalized.charAt(0).toUpperCase() + normalized.slice(1)
}

export function scheduleStatusBadgeClass(schedule: AuditSchedule): string {
  const normalized = String(schedule.last_status ?? "scheduled").trim().toLowerCase()
  if (RUNNING_STATUSES.has(normalized)) {
    return "bg-sky-100 text-sky-800 border-sky-200"
  }
  if (normalized === "completed" || normalized === "issues_found") {
    return "bg-emerald-100 text-emerald-800 border-emerald-200"
  }
  if (normalized === "error" || normalized === "failed") {
    return "bg-red-100 text-red-800 border-red-200"
  }
  if (normalized === "cancelled" || normalized === "canceled") {
    return "bg-slate-100 text-slate-700 border-slate-200"
  }
  return ""
}

export function scheduleStatusDetailText(schedule: AuditSchedule): string | null {
  const normalized = String(schedule.last_status ?? "").trim().toLowerCase()
  if (normalized === "error" || normalized === "failed") {
    const detail = asString(schedule.last_status_detail).trim()
    return detail || "Scheduler/engine crash — no usable audit result"
  }
  return null
}
