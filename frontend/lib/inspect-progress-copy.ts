/**
 * Customer-facing copy for Diagnosis in Progress (inspect of tracking).
 * The spinner line is the story; the log is supporting detail.
 */

export const INSPECT_PROGRESS_COPY = {
  title: "Diagnosis in progress",
  stayHere: "This can take a few minutes. Stop only if this is the wrong scan.",
  firstSecondsPrefix: "You started an inspect — opening the site and preparing",
  connecting: "Site's open. Loading the page so we can check tracking.",
  wrappingUp: "Pages checked. Building your tracking findings.",
  done: "Inspect complete. Open the findings.",
  stopped: "Inspect stopped. Nothing new was saved.",
  pagesMetric: "Pages in this inspect",
  countingPages: "Counting pages…",
  checkingNow: "Checking now",
  doneMetric: "Done",
  stopInspect: "Stop inspect",
  seeLiveFindings: "See live findings",
  seeLiveFindingsPending: "Findings appear after the first page completes",
  stopping: "Stopping…",
  stopTitle: "Stop this inspect?",
  stopBody:
    "We'll stop checking pages. Progress so far is discarded, and you can start again from the site URL.",
  keepRunning: "Keep running",
  logTitle: "What's happening",
  logEmpty: "Starting the inspect log…",
  completeChip: "Inspect complete",
  stoppedChip: "Inspect stopped",
} as const

const FIRST_SECONDS_MS = 8_000

const BANNED_STATUS = /^(?:initializing|auditing|processing)(?:[.…]+)?$/i

export function shortInspectPlatformLabel(auditType?: string | null): string {
  const key = String(auditType ?? "")
    .trim()
    .toLowerCase()
    .replace(/^adobe_/, "")
  if (key === "gtm") return "GTM"
  if (key === "aep" || key === "websdk" || key === "aep_websdk") return "AEP"
  if (key === "launch" || key === "adobe_launch") return "Adobe Launch"
  if (key) return String(auditType)
  return "the site"
}

export function pageCountPhrase(count: number): string {
  const n = Math.max(0, Math.floor(Number(count) || 0))
  return n === 1 ? "1 page" : `${n} pages`
}

export function formatInspectProgressPercent(progress: number): string {
  const pct = Math.max(0, Math.min(100, Math.round(Number(progress) || 0)))
  return `${pct}%`
}

/** Host + path for the Diagnosis in progress subtitle (no scheme, no trailing slash). */
export function formatInspectTargetUrl(raw?: string | null): string {
  const value = String(raw ?? "").trim()
  if (!value) return ""
  try {
    const withScheme = /^https?:\/\//i.test(value) ? value : `https://${value}`
    const parsed = new URL(withScheme)
    const host = parsed.host.replace(/^www\./i, "")
    const path = `${parsed.pathname}${parsed.search}${parsed.hash}`.replace(/\/$/, "")
    return `${host}${path === "/" ? "" : path}`
  } catch {
    return value.replace(/^https?:\/\//i, "").replace(/^www\./i, "").replace(/\/$/, "")
  }
}

function stageLooksLike(stage: string, ...needles: string[]): boolean {
  const s = stage.toLowerCase()
  return needles.some((n) => s.includes(n))
}

export function inspectStatusLine(input: {
  readonly isCancelled?: boolean
  readonly isCancelling?: boolean
  readonly isComplete?: boolean
  readonly progress?: number
  readonly completedPages?: number
  readonly totalPages?: number
  readonly inProgressPages?: number
  readonly currentPage?: number
  readonly elapsedMs?: number
  readonly stage?: string
  readonly platformShort?: string
  readonly pageCountKnown?: boolean
}): string {
  if (input.isCancelled || input.isCancelling) {
    return INSPECT_PROGRESS_COPY.stopped
  }
  if (input.isComplete) {
    return INSPECT_PROGRESS_COPY.done
  }

  const progress = Number(input.progress ?? 0)
  const total = Math.max(1, Math.floor(Number(input.totalPages) || 1))
  const completed = Math.max(0, Math.min(total, Math.floor(Number(input.completedPages) || 0)))
  const inProgress = Math.max(0, Math.floor(Number(input.inProgressPages) || 0))
  const stage = String(input.stage ?? "")
  const elapsedMs = Number(input.elapsedMs ?? 0)
  const platform = input.platformShort || "the site"

  const currentPage = (() => {
    const raw = Number(input.currentPage ?? 0)
    if (Number.isFinite(raw) && raw >= 1) return Math.min(total, Math.floor(raw))
    return Math.min(total, Math.max(1, completed + (inProgress > 0 ? 1 : 0)))
  })()

  const wrapping =
    stageLooksLike(stage, "aggregat", "verif", "finaliz", "preparing report", "building") ||
    progress >= 90 ||
    (Boolean(input.pageCountKnown) && completed >= total && (completed > 0 || progress >= 85))

  if (wrapping && (completed > 0 || progress >= 85 || inProgress === 0)) {
    if (completed >= total || progress >= 88) {
      return INSPECT_PROGRESS_COPY.wrappingUp
    }
  }

  if (completed > 0 && completed < total && inProgress === 0) {
    return `Page ${completed} done. Moving to the next URL.`
  }

  const checkingPage =
    inProgress > 0 ||
    stageLooksLike(stage, "checking page", "checking pages", "scanning") ||
    (completed < total && progress >= 18 && elapsedMs >= FIRST_SECONDS_MS)

  if (checkingPage && !wrapping) {
    return `Checking page ${currentPage} of ${total} — clicks, forms, and page load`
  }

  if (
    elapsedMs < FIRST_SECONDS_MS &&
    completed === 0 &&
    progress < 18
  ) {
    return `${INSPECT_PROGRESS_COPY.firstSecondsPrefix} ${platform}.`
  }

  if (
    completed === 0 &&
    (stageLooksLike(stage, "discover", "connect", "load", "open", "prepar") ||
      progress < 25)
  ) {
    return INSPECT_PROGRESS_COPY.connecting
  }

  if (checkingPage) {
    return `Checking page ${currentPage} of ${total} — clicks, forms, and page load`
  }

  const fallback = `${INSPECT_PROGRESS_COPY.firstSecondsPrefix} ${platform}.`
  if (BANNED_STATUS.test(fallback)) return INSPECT_PROGRESS_COPY.connecting
  return fallback
}

export function trackingKindLogLine(kind: string): string {
  const k = String(kind ?? "").toLowerCase()
  if (k.includes("page load") || k.includes("pageload") || k === "pageview" || k === "page view") {
    return "Checking page-load tracking"
  }
  if (k.includes("click")) return "Checking click tracking"
  if (k.includes("form")) return "Checking form tracking"
  if (k.includes("scroll")) return "Checking scroll tracking"
  const cleaned = String(kind ?? "").trim() || "tracking"
  return `Checking ${cleaned} tracking`
}
