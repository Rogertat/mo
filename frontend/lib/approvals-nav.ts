import type { AppRole } from "@/lib/user-roles"
import { normalizeRole } from "@/lib/user-roles"
import { isApprovalEnabled } from "@/lib/approval-mode"

/** Who sees Approvals / My Requests — only when the approval gate is on. */
export function shouldShowApprovalsNav(role: unknown): boolean {
  if (!isApprovalEnabled()) return false
  const normalized = normalizeRole(role) || String(role || "").trim().toLowerCase()
  return normalized === "admin" || normalized === "editor"
}

export function approvalsNavTitle(role: unknown): "Approvals" | "My Requests" {
  const normalized = normalizeRole(role) || String(role || "").trim().toLowerCase()
  return normalized === "admin" ? "Approvals" : "My Requests"
}

export function approvalsNavForRole(
  role: unknown,
  pendingCount = 0
): { title: "Approvals" | "My Requests"; url: "/approvals"; badgeCount: number } | null {
  if (!shouldShowApprovalsNav(role)) return null
  const title = approvalsNavTitle(role)
  const normalized = normalizeRole(role) as AppRole | ""
  return {
    title,
    url: "/approvals",
    badgeCount: normalized === "admin" ? pendingCount : 0,
  }
}
