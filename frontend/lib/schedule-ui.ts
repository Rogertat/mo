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
  const label = scheduleStatusLabel(schedule)
  // Match Audit dashboard status chips (solid fill, white text).
  if (label === "Running") {
    return "rounded-full border-0 bg-[#1565C0] text-white hover:!bg-[#1565C0]"
  }
  if (label === "Completed") {
    return "rounded-full border-0 bg-[#198754] text-white hover:!bg-[#198754]"
  }
  if (label === "Failed") {
    return "rounded-full border-0 bg-[#C62828] text-white hover:!bg-[#C62828]"
  }
  if (label === "Cancelled") {
    return "rounded-full border-0 bg-[#EF6C00] text-white hover:!bg-[#EF6C00]"
  }
  // Scheduled / other
  return "rounded-full border-0 bg-[#4B5563] text-white hover:!bg-[#4B5563]"
}

/** Soft chip styles for Scan-column platform labels (GTM / AEP / Launch). */
export function schedulePlatformBadgeClass(auditType: string | null | undefined): string {
  const normalized = String(auditType ?? "")
    .trim()
    .toLowerCase()
  if (
    normalized === "gtm" ||
    normalized === "ga4" ||
    normalized === "google_tag_manager" ||
    normalized === "googletagmanager"
  ) {
    return "rounded-full border-0 bg-[#E3F2FD] text-[#1565C0] hover:!bg-[#E3F2FD]"
  }
  if (
    normalized === "aep_websdk" ||
    normalized === "aep" ||
    normalized.includes("websdk") ||
    normalized.includes("web_sdk")
  ) {
    return "rounded-full border-0 bg-[#E0F2F1] text-[#00695C] hover:!bg-[#E0F2F1]"
  }
  if (
    normalized === "adobe_launch" ||
    normalized === "launch" ||
    normalized === "adobe" ||
    normalized.includes("launch")
  ) {
    return "rounded-full border-0 bg-[#FFEBEE] text-[#C62828] hover:!bg-[#FFEBEE]"
  }
  return "rounded-full border-0 bg-[#F3F4F6] text-[#4B5563] hover:!bg-[#F3F4F6]"
}

export function scheduleStatusDetailText(schedule: AuditSchedule): string | null {
  const normalized = String(schedule.last_status ?? "").trim().toLowerCase()
  if (normalized === "error" || normalized === "failed") {
    const detail = asString(schedule.last_status_detail).trim()
    return detail || "Scheduler/engine crash — no usable audit result"
  }
  return null
}
