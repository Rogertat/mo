/**
 * User-facing Quick Scan / Diagnose copy.
 * Progress lines are keyed off phase + percentage, not raw engine activity.
 */

export const QUICK_SCAN_COPY = {
  scanStart: "You started detection — opening your site now.",
  pageLoaded: "Site's open. Looking for the analytics stack on this page.",
  cookieTags: "Cookie prompt's in the way — clearing it so tags can load.",
  platformCheck:
    "Checking GTM, Adobe Launch, and AEP. This tells us what we can inspect.",
  done: "Stack found. Next you'll choose how deep to inspect tracking.",
  noSupportedPlatform:
    "No supported platform on this URL yet. Add analytics, then run this again.",
  userStopped:
    "Detection stopped. Nothing was audited — you can start again anytime.",
  dnsInvalidDomain: "We couldn't find that domain. Check the URL and try again.",
  failure: "Detection didn't finish. Try again in a moment.",
} as const

export type QuickScanProgressStepId = 1 | 2 | 3 | 4 | 5
export type QuickScanTaskStatus = "pending" | "scanning" | "completed"

export type QuickScanProgressStep = {
  readonly id: QuickScanProgressStepId
  readonly text: string
  readonly startAt: number
  readonly completeAt: number
}

export const QUICK_SCAN_PROGRESS_STEPS: readonly QuickScanProgressStep[] = [
  { id: 1, text: QUICK_SCAN_COPY.scanStart, startAt: 0, completeAt: 30 },
  { id: 2, text: QUICK_SCAN_COPY.pageLoaded, startAt: 30, completeAt: 40 },
  { id: 3, text: QUICK_SCAN_COPY.cookieTags, startAt: 40, completeAt: 60 },
  { id: 4, text: QUICK_SCAN_COPY.platformCheck, startAt: 60, completeAt: 90 },
  { id: 5, text: QUICK_SCAN_COPY.done, startAt: 90, completeAt: 100 },
]

export function isQuickScanDnsError(errorMessage: string): boolean {
  const lower = String(errorMessage ?? "").toLowerCase()
  return (
    lower.includes("name not resolved") ||
    lower.includes("err_name_not_resolved") ||
    (lower.includes("domain") && lower.includes("could not be found")) ||
    lower.includes("dns")
  )
}

export function quickScanActivityMessage(input: {
  readonly status?: string
  readonly progress?: number
  readonly phase?: string
  readonly error?: string | null
  readonly hasSupportedPlatform?: boolean
}): string {
  const status = String(input.status ?? "").toUpperCase()
  const progress = Number(input.progress ?? 0)
  const phase = String(input.phase ?? "").toLowerCase()

  if (status === "CANCELLED") {
    return QUICK_SCAN_COPY.userStopped
  }
  if (status === "FAILED") {
    return isQuickScanDnsError(String(input.error ?? ""))
      ? QUICK_SCAN_COPY.dnsInvalidDomain
      : QUICK_SCAN_COPY.failure
  }
  if (status === "COMPLETED") {
    if (input.hasSupportedPlatform === false) {
      return QUICK_SCAN_COPY.noSupportedPlatform
    }
    if (input.hasSupportedPlatform === true) {
      return QUICK_SCAN_COPY.done
    }
  }

  if (progress >= 90 || phase === "finalizing" || phase === "completed") {
    return QUICK_SCAN_COPY.platformCheck
  }
  if (progress >= 60 || phase === "analyzing") {
    return QUICK_SCAN_COPY.platformCheck
  }
  if (progress >= 40) {
    return QUICK_SCAN_COPY.cookieTags
  }
  if (progress >= 30 || (phase === "loading" && progress >= 30)) {
    return QUICK_SCAN_COPY.pageLoaded
  }
  return QUICK_SCAN_COPY.scanStart
}

export function quickScanProgressTasks(input: {
  readonly progress: number
  readonly isComplete?: boolean
  readonly hasSupportedPlatform?: boolean
}): Array<{
  id: QuickScanProgressStepId
  name: string
  status: QuickScanTaskStatus
}> {
  const progress = Number(input.progress ?? 0)
  const isComplete = Boolean(input.isComplete)

  return QUICK_SCAN_PROGRESS_STEPS.map((step) => {
    let status: QuickScanTaskStatus = "pending"
    if (isComplete || progress >= step.completeAt) {
      status = "completed"
    } else if (progress >= step.startAt) {
      status = "scanning"
    }

    let name = step.text
    if (
      step.id === 5 &&
      isComplete &&
      input.hasSupportedPlatform === false
    ) {
      name = QUICK_SCAN_COPY.noSupportedPlatform
    }

    return { id: step.id, name, status }
  })
}

export function quickScanFailureToast(errorMessage: string): {
  title: string
  description: string
} {
  if (isQuickScanDnsError(errorMessage)) {
    return {
      title: "Domain not found",
      description: QUICK_SCAN_COPY.dnsInvalidDomain,
    }
  }
  return {
    title: "Detection didn't finish",
    description: QUICK_SCAN_COPY.failure,
  }
}
