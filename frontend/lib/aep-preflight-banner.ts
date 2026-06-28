import type { ImplementationStep } from "@/lib/api/autotag-api"
import { isStepMocked } from "@/lib/deploy-step-view"

/**
 * Deploy preflight banner state (WBS 1.6).
 *
 * Shows "AEP not connected — cloud steps simulated" when the preflight (WBS 0.1)
 * reports AEP is not entitled, and hides automatically once entitled. When no
 * preflight is available, it infers the simulated state from the deploy steps
 * that ran against the mock (their `result.mock` flag).
 */

/** Mirrors the relevant fields of the backend PreflightResult.to_dict(). */
export interface AepPreflight {
  platform?: boolean
  sandbox?: boolean
  aep_ready?: boolean
}

export interface DeployBanner {
  show: boolean
  variant: "warning" | "success"
  title: string
  message: string
}

export const AEP_NOT_CONNECTED_TITLE = "AEP not connected — cloud steps simulated"
const AEP_NOT_CONNECTED_MESSAGE =
  "Adobe Experience Platform isn't connected yet, so the cloud setup steps are " +
  "simulated. They'll run for real automatically once your Adobe key is entitled for AEP."

/**
 * Resolve AEP connectivity from a preflight result.
 * Returns undefined when there is no preflight signal to decide from.
 */
export function isAepConnected(preflight?: AepPreflight | null): boolean | undefined {
  if (!preflight) return undefined
  if (typeof preflight.aep_ready === "boolean") return preflight.aep_ready
  if (typeof preflight.platform === "boolean") {
    return preflight.platform && preflight.sandbox !== false
  }
  return undefined
}

export function deployBannerState(
  preflight?: AepPreflight | null,
  steps?: ImplementationStep[] | null
): DeployBanner {
  const connected = isAepConnected(preflight)

  if (connected === true) {
    return { show: false, variant: "success", title: "AEP connected", message: "" }
  }
  if (connected === false) {
    return {
      show: true,
      variant: "warning",
      title: AEP_NOT_CONNECTED_TITLE,
      message: AEP_NOT_CONNECTED_MESSAGE,
    }
  }

  // No preflight signal: infer from deploy steps that ran against the mock.
  const simulated = (steps ?? []).some((step) => isStepMocked(step))
  if (simulated) {
    return {
      show: true,
      variant: "warning",
      title: AEP_NOT_CONNECTED_TITLE,
      message: AEP_NOT_CONNECTED_MESSAGE,
    }
  }
  return { show: false, variant: "success", title: "", message: "" }
}
