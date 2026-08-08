/**
 * Runtime manager-approval gate (mirrors ``APPROVAL_ENABLED`` / ``VITE_APPROVAL_ENABLED``).
 *
 * Sources (first match wins for the sync bootstrap; backend fetch refreshes cache):
 * 1. Cached value from ``GET /api/public/features`` (backend ``.env``)
 * 2. ``VITE_APPROVAL_ENABLED`` from frontend ``.env`` (via Vite)
 * 3. ``window.__ENV__`` from container ``env.js`` (populated from the same .env)
 * 4. Default OFF
 */

import { ApiClient } from "@/lib/api-config"
import { getViteApprovalEnabledRaw } from "@/lib/approval-mode-vite-env"
import { asString } from "@/lib/as-string"
import {
  getStoredUserRole,
  isAdminRole,
  isEditorRole,
  isViewerRole,
} from "@/lib/user-roles"

const DEFAULT_APPROVAL_ENABLED = false

let cachedApprovalEnabled: boolean | null = null
let loadPromise: Promise<boolean> | null = null

function parseBoolFlag(raw: unknown): boolean | null {
  if (raw == null) return null
  const value = asString(raw).toLowerCase()
  if (!value) return null
  if (value === "1" || value === "true" || value === "yes" || value === "on") return true
  if (value === "0" || value === "false" || value === "no" || value === "off") return false
  return null
}

function readViteEnvFlag(): boolean | null {
  return parseBoolFlag(getViteApprovalEnabledRaw())
}

function readRuntimeEnvFlag(): boolean | null {
  if (typeof window === "undefined") return null
  const runtime = (window as { __ENV__?: Record<string, string | undefined> }).__ENV__
  if (!runtime) return null
  return (
    parseBoolFlag(runtime.APPROVAL_ENABLED) ??
    parseBoolFlag(runtime.VITE_APPROVAL_ENABLED)
  )
}

/** Sync bootstrap from frontend .env / env.js; overridden once the API responds. */
export function isApprovalEnabled(): boolean {
  if (cachedApprovalEnabled != null) return cachedApprovalEnabled
  return readViteEnvFlag() ?? readRuntimeEnvFlag() ?? DEFAULT_APPROVAL_ENABLED
}

export function setApprovalEnabledForTests(value: boolean | null): void {
  cachedApprovalEnabled = value
  loadPromise = null
}

async function fetchApprovalEnabled(): Promise<boolean> {
  const localFallback =
    readViteEnvFlag() ?? readRuntimeEnvFlag() ?? DEFAULT_APPROVAL_ENABLED
  try {
    const data = await ApiClient.get<{ approval_enabled?: unknown }>("/public/features")
    const parsed = parseBoolFlag(data.approval_enabled)
    if (parsed != null) return parsed
    if (typeof data.approval_enabled === "boolean") return data.approval_enabled
    return localFallback
  } catch {
    return localFallback
  }
}

/** Load/refresh the flag from the backend (idempotent; concurrent callers share one fetch). */
export function loadApprovalMode(): Promise<boolean> {
  if (!loadPromise) {
    loadPromise = fetchApprovalEnabled().then((enabled) => {
      cachedApprovalEnabled = enabled
      return enabled
    })
  }
  return loadPromise
}

/**
 * True when this user may call heal/rollback triggers immediately (no queue).
 * Admins always; editors only when approval is disabled.
 */
export function isDirectDeployAllowed(): boolean {
  const role = getStoredUserRole()
  if (isViewerRole(role)) return false
  if (isAdminRole(role)) return true
  if (!isApprovalEnabled() && isEditorRole(role)) return true
  return false
}

/** Editor path that files a deploy request instead of running (gate must be on). */
export function shouldQueueDeployRequests(role?: string | null): boolean {
  if (!isApprovalEnabled()) return false
  return isEditorRole(role ?? getStoredUserRole())
}
