import { asString } from "@/lib/as-string"
export type AppRole = "admin" | "editor" | "viewer"

export function normalizeRole(role: unknown): AppRole | "" {
  const value = asString(role).toLowerCase()
  if (value === "admin" || value === "editor" || value === "viewer") {
    return value
  }
  return ""
}

export function isAdminRole(role: string): boolean {
  return role === "admin"
}

export function isEditorRole(role: string): boolean {
  return role === "editor"
}

export function isViewerRole(role: string): boolean {
  return role === "viewer"
}

/** Viewer demo accounts are locked to their signup domain. */
export function isDomainRestrictedRole(role: string): boolean {
  return isViewerRole(role)
}

/** Admin and editor can run audits across any site/domain. */
export function canAuditAnySite(role: string): boolean {
  return isAdminRole(role) || isEditorRole(role)
}

/** Admins and editors may download audit reports; viewers are read-only. */
export function canDownloadAuditReport(role: string): boolean {
  return isAdminRole(role) || isEditorRole(role)
}

export function getStoredUserRole(): string {
  if (typeof window === "undefined") return ""
  try {
    const raw = sessionStorage.getItem("user") ?? localStorage.getItem("user")
    if (!raw) return ""
    const parsed = JSON.parse(raw) as { role?: string }
    return normalizeRole(parsed?.role) || asString(parsed?.role).toLowerCase()
  } catch {
    return ""
  }
}
