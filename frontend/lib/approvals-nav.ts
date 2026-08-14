import { normalizeRole } from "@/lib/user-roles"
import { isApprovalEnabled } from "@/lib/approval-mode"
import { asString } from "@/lib/as-string"

/** Who sees Approvals / My Requests — only when the approval gate is on. */
export function shouldShowApprovalsNav(role: unknown): boolean {
  if (!isApprovalEnabled()) return false
  const normalized = normalizeRole(role) || asString(role).toLowerCase()
  return normalized === "admin" || normalized === "editor"
}

export function approvalsNavTitle(role: unknown): "Approvals" | "My Requests" {
  const normalized = normalizeRole(role) || asString(role).toLowerCase()
  return normalized === "admin" ? "Approvals" : "My Requests"
}

export function approvalsNavForRole(
  role: unknown,
  pendingCount = 0
): { title: "Approvals" | "My Requests"; url: "/approvals"; badgeCount: number } | null {
  if (!shouldShowApprovalsNav(role)) return null
  const title = approvalsNavTitle(role)
  const normalized = normalizeRole(role)
  return {
    title,
    url: "/approvals",
    badgeCount: normalized === "admin" ? pendingCount : 0,
  }
}
