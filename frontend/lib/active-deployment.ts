import { asString, firstString } from "@/lib/as-string"
export type ActiveDeployment = {
  implementationId: string
  platformLabel: string
  projectId?: number
  originPath: string
  startedAt: string
  /** Heal storage keys (`url::rowKey`) for in-table progress on the audit results page. */
  rowKeys?: string[]
}

const STORAGE_KEY = "xdr.active-auto-heal-deployment"
export const ACTIVE_DEPLOYMENT_EVENT = "xdr:active-deployment-changed"

function notify(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(ACTIVE_DEPLOYMENT_EVENT))
  }
}

export function readActiveDeployment(): ActiveDeployment | null {
  if (typeof window === "undefined") return null
  try {
    const value = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? "null")
    if (!value || typeof value !== "object") return null
    const implementationId = asString(value.implementationId)
    if (!implementationId) return null
    const rowKeys = Array.isArray(value.rowKeys)
      ? value.rowKeys.map((key: unknown) => asString(key)).filter(Boolean)
      : undefined
    return {
      implementationId,
      platformLabel: asString(value.platformLabel) || "Auto Heal",
      projectId:
        typeof value.projectId === "number" ? value.projectId : undefined,
      originPath: asString(value.originPath) || "/",
      startedAt: firstString(value.startedAt, new Date().toISOString()),
      rowKeys: rowKeys && rowKeys.length > 0 ? rowKeys : undefined,
    }
  } catch {
    return null
  }
}

export function trackActiveDeployment(
  deployment: Omit<ActiveDeployment, "startedAt"> & { startedAt?: string }
): void {
  if (typeof window === "undefined") return
  const value: ActiveDeployment = {
    ...deployment,
    startedAt: deployment.startedAt ?? new Date().toISOString(),
  }
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
  notify()
}

export function clearActiveDeployment(implementationId?: string): void {
  if (typeof window === "undefined") return
  const current = readActiveDeployment()
  if (
    implementationId &&
    current &&
    current.implementationId !== implementationId
  ) {
    return
  }
  window.localStorage.removeItem(STORAGE_KEY)
  notify()
}
