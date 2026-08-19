"use client"

import { useState, useEffect, useMemo, useRef } from "react"
import { useSearchParams } from "react-router-dom"
import { Badge } from "@/components/ui/badge"
import { ArrowLeft, Check, CheckCircle, Eye, Loader2, Square } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Button } from "@/components/ui/button"
import {
  AuditApiService,
  type AuditPageLedgerEntry,
  type AuditPageLedgerResponse,
} from "@/lib/audit-api"
import { API_CONFIG } from "@/lib/api-config"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { cn } from "@/lib/utils"
import {
  buildCustomerFacingAuditLogs,
  resolveAuditLogPlatformLabel,
  visibleCustomerLogCount,
} from "@/lib/static-audit-logs"
import {
  INSPECT_PROGRESS_COPY,
  formatInspectProgressPercent,
  formatInspectTargetUrl,
  inspectStatusLine,
  shortInspectPlatformLabel,
} from "@/lib/inspect-progress-copy"
import { resolveInspectPlannedPages } from "@/lib/inspect-planned-pages"
import { readActiveAuditSession } from "@/lib/active-audit-session"
import { getFilterKeyLabelSync } from "@/lib/audit-interaction-filter-taxonomy"
import { cancelPollDecisionFromStatus } from "@/lib/audit-cancel-status"
import {
  isPageLedgerUnavailableResponse,
  shouldPollAuditPageLedger,
} from "@/lib/audit-durable-pages"

const PAGE_LEDGER_PAGE_SIZE = 10

type PageLedgerFilter = "all" | "queued" | "leased" | "completed" | "failed"

type UrlStats = {
  totalUrls?: number
  completedUrls?: number
  currentUrlIndex?: number
}

function readFiniteInt(
  value: unknown,
  opts: { min?: number; exclusiveMin?: number } = {}
): number | undefined {
  if (value == null) return undefined
  const n = Number(value)
  if (!Number.isFinite(n)) return undefined
  if (opts.exclusiveMin != null && !(n > opts.exclusiveMin)) return undefined
  if (opts.min != null && n < opts.min) return undefined
  return Math.floor(n)
}

function applyUrlStatFromData(
  data: Record<string, unknown>,
  stats: UrlStats
): void {
  if (stats.completedUrls === undefined) {
    const v = readFiniteInt(data.completed_urls, { min: 0 })
    if (v !== undefined) stats.completedUrls = v
  }
  if (stats.totalUrls === undefined) {
    const v = readFiniteInt(data.total_urls, { exclusiveMin: 0 })
    if (v !== undefined) stats.totalUrls = v
  }
  if (stats.currentUrlIndex === undefined) {
    const v = readFiniteInt(data.current_url_index, { min: 1 })
    if (v !== undefined) stats.currentUrlIndex = v
  }
}

/** Latest URL counters from audit log rows (engine writes these in `data`). */
function extractLatestUrlStatsFromRawLogs(serverLogs: unknown[]): UrlStats {
  const stats: UrlStats = {}
  for (let i = serverLogs.length - 1; i >= 0; i--) {
    const row = serverLogs[i] as { data?: unknown }
    const d = row?.data
    if (!d || typeof d !== "object") continue
    applyUrlStatFromData(d as Record<string, unknown>, stats)
    if (
      stats.totalUrls !== undefined &&
      stats.completedUrls !== undefined &&
      stats.currentUrlIndex !== undefined
    ) {
      break
    }
  }
  return stats
}

function parseCompletedUrlRatio(
  line: string
): { completed: number; total: number } | null {
  const a = /completed\s+(\d+)\s*\/\s*(\d+)\s+urls/i.exec(line)
  if (a) {
    return { completed: Number(a[1]), total: Number(a[2]) }
  }
  const b = /successfully completed url\s+(\d+)\s*\/\s*(\d+)/i.exec(line)
  if (b) {
    return { completed: Number(b[1]), total: Number(b[2]) }
  }
  return null
}

function findLatestCurrentUrlIndex(logs: string[]): number | undefined {
  for (let i = logs.length - 1; i >= 0; i--) {
    const m = /\burl\s+(\d+)\s*\/\s*(\d+)\b/i.exec(logs[i])
    if (!m) continue
    const idx = readFiniteInt(m[1], { min: 1 })
    if (idx !== undefined) return idx
  }
  return undefined
}

function extractUrlStatsFromFormattedLogs(logs: string[]): UrlStats {
  let totalUrls: number | undefined
  let completedUrls = 0

  for (const line of logs) {
    const parsed = parseCompletedUrlRatio(line)
    if (!parsed) continue
    if (Number.isFinite(parsed.total) && parsed.total > 0) totalUrls = parsed.total
    if (Number.isFinite(parsed.completed) && parsed.completed >= 0) {
      completedUrls = Math.max(completedUrls, parsed.completed)
    }
  }

  return {
    totalUrls: totalUrls !== undefined ? Math.floor(totalUrls) : undefined,
    completedUrls: Math.max(0, Math.floor(completedUrls)),
    currentUrlIndex: findLatestCurrentUrlIndex(logs),
  }
}

type ParallelUrlMatch = {
  kind: "started" | "completed"
  idx: number
  total: number
}

const PARALLEL_URL_PATTERNS: Array<{
  kind: ParallelUrlMatch["kind"]
  re: RegExp
}> = [
  { kind: "started", re: /starting analysis for url\s+(\d+)\s*\/\s*(\d+)/i },
  { kind: "started", re: /processing url\s+(\d+)\s*\/\s*(\d+)/i },
  { kind: "completed", re: /successfully completed url\s+(\d+)\s*\/\s*(\d+)/i },
  { kind: "completed", re: /\bcompleted url\s+(\d+)\s*\/\s*(\d+)/i },
  {
    kind: "completed",
    re: /successfully completed analysis for url\s+(\d+)\s*\/\s*(\d+)/i,
  },
]

function matchParallelUrlProgress(line: string): ParallelUrlMatch | null {
  for (const { kind, re } of PARALLEL_URL_PATTERNS) {
    const m = re.exec(line)
    if (!m) continue
    return { kind, idx: Number(m[1]), total: Number(m[2]) }
  }
  return null
}

function extractParallelUrlProgressFromFormattedLogs(logs: string[]): {
  totalUrls?: number
  completedCount: number
  inProgressCount: number
} {
  let totalUrls: number | undefined
  const started = new Set<number>()
  const completed = new Set<number>()

  for (const line of logs) {
    const match = matchParallelUrlProgress(line)
    if (!match) continue
    if (Number.isFinite(match.total) && match.total > 0) {
      totalUrls = Math.floor(match.total)
    }
    if (!Number.isFinite(match.idx) || match.idx < 1) continue
    const idx = Math.floor(match.idx)
    if (match.kind === "started") started.add(idx)
    else completed.add(idx)
  }

  const completedCount = completed.size
  const totalSafe = totalUrls ?? Math.max(1, completedCount)
  const inProgressCount = Math.min(
    Math.max(0, started.size - completedCount),
    Math.max(0, totalSafe - completedCount)
  )

  return {
    totalUrls,
    completedCount,
    inProgressCount,
  }
}

function normalizeBackendProgressPercent(backendProgress: number): number | null {
  if (!Number.isFinite(backendProgress) || backendProgress < 0) return null
  if (backendProgress >= 100) return 100
  return Math.min(92, Math.round(backendProgress))
}

function maxProgressCandidate(
  candidates: Array<number | null | undefined>,
  fallback = 0
): number {
  const values = candidates.filter((value): value is number => value != null)
  return values.length > 0 ? Math.max(...values) : fallback
}

function clampRunningProgress(val: number): number {
  // Map 0..100 to 5..92 while running; completion handler sets 100 explicitly.
  return Math.min(92, Math.max(5, Math.round(5 + (val / 100) * 87)))
}

function stepProgressFromStatus(
  stepsPerUrl: number,
  completedStepsCurrentUrl: number
): number | null {
  const hasStepTracking =
    Number.isFinite(stepsPerUrl) &&
    stepsPerUrl > 0 &&
    Number.isFinite(completedStepsCurrentUrl) &&
    completedStepsCurrentUrl >= 0
  if (!hasStepTracking) return null
  return clampRunningProgress(
    Math.round(
      (Math.min(completedStepsCurrentUrl, stepsPerUrl) / stepsPerUrl) * 100
    )
  )
}

function resolveStageLabel(statusData: Record<string, unknown> | null | undefined): string {
  return String(
    statusData?.stage_label ||
      statusData?.current_stage ||
      statusData?.current_activity ||
      ""
  ).trim()
}

type SavedProgressSnapshot = {
  progress?: number
  activity?: string
  totalUrls?: number
  completedUrls?: number
  inProgressUrls?: number
  currentUrlIndex?: number
}

function parseSavedProgressSnapshot(raw: string): SavedProgressSnapshot | null {
  try {
    return JSON.parse(raw) as SavedProgressSnapshot
  } catch {
    return null
  }
}

function pageLedgerStatusLabel(status: string): string {
  switch (String(status ?? "").toLowerCase()) {
    case "queued":
      return "Queued"
    case "leased":
      return "Running"
    case "completed":
      return "Completed"
    case "failed":
      return "Failed"
    default:
      return String(status ?? "Unknown")
  }
}

function pageLedgerStatusBadgeClass(status: string): string {
  switch (String(status ?? "").toLowerCase()) {
    case "queued":
      return "border-slate-200 bg-slate-50 text-slate-700"
    case "leased":
      return "border-blue-200 bg-blue-50 text-blue-700"
    case "completed":
      return "border-green-200 bg-green-50 text-green-700"
    case "failed":
      return "border-red-200 bg-red-50 text-red-700"
    default:
      return "border-gray-200 bg-gray-50 text-gray-700"
  }
}

import { formatRegionalTime } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"

function pageUnit(count: number): string {
  return Math.max(0, Math.floor(Number(count) || 0)) === 1 ? "page" : "pages"
}

function parseStatusNote(note: string): { time: string; message: string } {
  const match = /^\[([^\]]+)\]\s*(.*)$/.exec(note)
  if (match) return { time: match[1], message: match[2] }
  return { time: "", message: note }
}

function AuditPageProgressGrid({
  totalPlannedPages,
  plannedTotalResolved,
  completedPages,
  inProgressPages,
  isCancelled,
}: Readonly<{
  totalPlannedPages: number
  plannedTotalResolved: boolean
  completedPages: number
  inProgressPages: number
  pagesCrawled: number
  isCancelled: boolean
}>) {
  const totalDisplay = plannedTotalResolved ? Math.max(1, totalPlannedPages) : null
  return (
    <div
      className={cn(
        "grid grid-cols-1 overflow-hidden rounded-xl border border-[#E5E7EB] bg-white sm:grid-cols-3",
        isCancelled && "opacity-60"
      )}
      aria-label="Audit page progress"
    >
      <div className="px-6 py-5 sm:border-r sm:border-[#E5E7EB]">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-[#9CA3AF]">
          {INSPECT_PROGRESS_COPY.pagesMetric}
        </p>
        {totalDisplay != null ? (
          <p className="mt-2.5 text-[32px] font-semibold leading-none tracking-tight text-[#111827]">
            {totalDisplay}{" "}
            <span className="text-base font-normal text-[#9CA3AF]">{pageUnit(totalDisplay)}</span>
          </p>
        ) : isCancelled ? (
          <p className="mt-3 text-sm text-[#6B7280]">{INSPECT_PROGRESS_COPY.countingPages}</p>
        ) : (
          <p className="mt-3 flex items-center gap-1.5 text-sm text-[#6B7280]">
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-gray-400" aria-hidden />
            <span>{INSPECT_PROGRESS_COPY.countingPages}</span>
          </p>
        )}
      </div>
      <div className="px-6 py-5 sm:border-r sm:border-[#E5E7EB]">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-[#9CA3AF]">
          {INSPECT_PROGRESS_COPY.checkingNow}
        </p>
        <p className="mt-2.5 text-[32px] font-semibold leading-none tracking-tight text-primary">
          {inProgressPages}{" "}
          <span className="text-base font-normal text-[#9CA3AF]">{pageUnit(inProgressPages)}</span>
        </p>
      </div>
      <div className="px-6 py-5">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-[#9CA3AF]">
          {INSPECT_PROGRESS_COPY.doneMetric}
        </p>
        <p className="mt-2.5 text-[32px] font-semibold leading-none tracking-tight text-primary">
          {completedPages}{" "}
          <span className="text-base font-normal text-[#9CA3AF]">{pageUnit(completedPages)}</span>
        </p>
      </div>
    </div>
  )
}

type AuditLoadingProps = Readonly<{
  depth?: string
  auditSessionId?: string
  auditId?: number
  /** Platform being diagnosed (Adobe Launch / GTM / AEP). */
  auditType?: string
  /** Site URL shown under the Diagnosis in progress heading. */
  targetUrl?: string
  /** Interaction filter keys selected for this diagnosis. */
  interactionScope?: readonly string[]
  /** Navigate to the Diagnostic Score / Results page to watch results stream in live. */
  onViewLiveResults?: () => void
  /** Return to the audit module dashboard (/audit). */
  onBack?: () => void
}>

/** Linear progress from completed page count; optional in-flight page credit avoids a flat 0% stall. */
function progressFromPageCounters(
  completed: number,
  total: number,
  inProgressPages = 0
): number {
  if (!Number.isFinite(total) || total <= 0) return 0
  const safeCompleted = Math.max(0, Math.min(completed, total))
  // Page crawl may finish before probes/scoring; reserve tail progress for result wait.
  if (safeCompleted >= total) return 88

  const remaining = Math.max(0, total - safeCompleted)
  let fallbackActive = 0
  if (inProgressPages > 0) {
    fallbackActive = inProgressPages
  } else if (remaining > 0) {
    fallbackActive = 1
  }
  const activePages = Math.max(
    0,
    Math.min(fallbackActive, remaining)
  )
  // Count in-flight pages as half-done so the bar keeps moving during long crawls.
  const effectiveCompleted = safeCompleted + activePages * 0.5
  return Math.min(85, Math.round((effectiveCompleted / total) * 100))
}

/** Rough expected audit duration used only for display progress (not backend timing). */
function getExpectedAuditDurationMs(totalUrls: number, isSinglePage: boolean): number {
  const pages = Math.max(1, totalUrls)
  if (isSinglePage) return 6 * 60 * 1000
  return Math.max(3 * 60 * 1000, pages * 90 * 1000)
}

/**
 * Time-based ceiling for running audits: rises slowly with elapsed wait so the bar
 * does not pin at 99% while results are still being finalized.
 */
function getTimeBasedProgressCeiling(startedAt: number, expectedMs: number): number {
  const elapsed = Math.max(0, Date.now() - startedAt)
  const ratio = Math.min(2.5, elapsed / Math.max(60_000, expectedMs))
  const ceiling = 72 + 24 * (1 - Math.exp(-ratio * 1.15))
  return Math.min(97, Math.round(ceiling))
}

function formatEpochSeconds(value?: number, ianaTimeZone?: string): string {
  if (!Number.isFinite(value) || !value) return "-"
  try {
    return formatRegionalTime(Number(value) * 1000, ianaTimeZone)
  } catch {
    return "-"
  }
}

export function AuditLoading({
  depth = "10",
  auditSessionId,
  auditId,
  auditType,
  targetUrl,
  interactionScope,
  onViewLiveResults,
  onBack,
}: AuditLoadingProps) {
  const [searchParams] = useSearchParams()
  const { formatTime, ianaTimeZone } = useRegionalTime()
  const fmtUtc = (d?: string | number | Date) => formatTime(d ?? Date.now()) || "—"
  const depthKey = depth ?? "10"
  const isSinglePageScope = depthKey === "single"
  const manualUrlCount = useMemo(() => {
    const raw = searchParams.get("manualUrlCount")
    if (!raw) return null
    const parsed = Number(raw)
    if (!Number.isFinite(parsed) || parsed <= 0) return null
    return Math.floor(parsed)
  }, [searchParams])
  const hasManualMultiUrlInput = (manualUrlCount ?? 0) > 1
  const initialPlanned = useMemo(
    () =>
      resolveInspectPlannedPages({
        depth: depthKey,
        manualUrlCount,
      }),
    [depthKey, manualUrlCount]
  )
  // Customer-facing status notes only (cancel / retry). Engine logs stay hidden.
  const [statusNotes, setStatusNotes] = useState<string[]>([])
  const [progress, setProgress] = useState<number>(0)
  const [activity, setActivity] = useState<string>("Auditing")
  const [progressStage, setProgressStage] = useState<string>("")
  const [pagesNeedingRetry, setPagesNeedingRetry] = useState<number>(0)
  const [pageLedger, setPageLedger] = useState<AuditPageLedgerResponse | null>(null)
  const [pageLedgerUnavailable, setPageLedgerUnavailable] = useState(false)
  const [pageLedgerFilter, setPageLedgerFilter] = useState<PageLedgerFilter>("all")
  const [pageLedgerPage, setPageLedgerPage] = useState<number>(1)
  const [totalUrls, setTotalUrls] = useState<number>(() => initialPlanned.totalUrls)
  const [plannedTotalResolved, setPlannedTotalResolved] = useState<boolean>(
    () => initialPlanned.plannedTotalResolved
  )
  const [completedUrls, setCompletedUrls] = useState<number>(0)
  const [inProgressUrls, setInProgressUrls] = useState<number>(0)
  const [currentUrlIndex, setCurrentUrlIndex] = useState<number>(0)
  const [isCancelling, setIsCancelling] = useState<boolean>(false)
  const [isCancelled, setIsCancelled] = useState<boolean>(false)
  const [showCancelDialog, setShowCancelDialog] = useState<boolean>(false)
  const [isRetryingPages, setIsRetryingPages] = useState<boolean>(false)
  const [staticReveal, setStaticReveal] = useState(7)
  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const lastLogIndexRef = useRef(0)
  const currentProgressRef = useRef(0)
  const backendProgressStateRef = useRef<{ valid: boolean; ts: number }>({
    valid: false,
    ts: 0,
  })
  const totalUrlsRef = useRef(1)
  const completedUrlsRef = useRef(0)
  const scrollAreaRef = useRef<HTMLDivElement | null>(null)
  const revealedAtRef = useRef<string[]>([])
  const completionHandledRef = useRef(false)
  const analysisCompleteRef = useRef(false)
  const auditStartedAtRef = useRef(Date.now())
  const lastProgressBumpTsRef = useRef(Date.now())
  const lastPageLedgerFetchRef = useRef(0)
  const creepIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const CREEP_INTERVAL_MS = 2000
  const CREEP_IDLE_MS = 4000
  const progressStorageKey = auditSessionId
    ? `xelera:audit-loading-progress:${auditSessionId}`
    : null

  const resolvedAuditType = useMemo(() => {
    const fromProp = String(auditType ?? "").trim()
    if (fromProp) return fromProp
    const fromUrl = String(searchParams.get("auditType") ?? "").trim()
    if (fromUrl) return fromUrl
    return String(readActiveAuditSession()?.auditType ?? "adobe_launch").trim()
  }, [auditType, searchParams])

  const resolvedInteractionScope = useMemo(() => {
    if (interactionScope && interactionScope.length > 0) {
      return interactionScope.map((v) => String(v ?? "").trim()).filter(Boolean)
    }
    const fromUrl = String(searchParams.get("interactionScope") ?? "")
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean)
    if (fromUrl.length > 0) return fromUrl
    return readActiveAuditSession()?.interactionScope ?? []
  }, [interactionScope, searchParams])

  const interactionLabels = useMemo(
    () =>
      resolvedInteractionScope.map((key) => {
        const label = getFilterKeyLabelSync(key)
        if (label && label !== key) return label
        return key
          .split("_")
          .filter(Boolean)
          .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
          .join(" ")
      }),
    [resolvedInteractionScope]
  )

  const platformLabel = useMemo(
    () => resolveAuditLogPlatformLabel(resolvedAuditType),
    [resolvedAuditType]
  )

  const platformShort = useMemo(
    () => shortInspectPlatformLabel(resolvedAuditType),
    [resolvedAuditType]
  )

  const customerLogScript = useMemo(
    () =>
      buildCustomerFacingAuditLogs({
        platformLabel,
        platformShort,
        totalPages: (() => {
          if (plannedTotalResolved) return Math.max(1, totalUrls)
          if (hasManualMultiUrlInput) return Math.max(1, manualUrlCount ?? 1)
          return Math.max(1, initialPlanned.totalUrls)
        })(),
        interactionLabels,
      }),
    [
      platformLabel,
      platformShort,
      plannedTotalResolved,
      totalUrls,
      hasManualMultiUrlInput,
      manualUrlCount,
      depthKey,
      interactionLabels,
    ]
  )

  const isAuditCompleteView =
    activity === "Completed" || (progress >= 100 && !isCancelled)

  const visibleCount = visibleCustomerLogCount({
    totalLines: customerLogScript.length,
    progress,
    completedPages: completedUrls,
    totalPages: Math.max(1, totalUrls),
    isComplete: isAuditCompleteView,
    isCancelled,
  })

  const effectiveVisibleCount = Math.min(
    customerLogScript.length,
    Math.max(visibleCount, staticReveal)
  )

  useEffect(() => {
    if (revealedAtRef.current.length >= effectiveVisibleCount) return
    const next = revealedAtRef.current.slice()
    while (next.length < effectiveVisibleCount) {
      next.push(fmtUtc())
    }
    revealedAtRef.current = next
  }, [effectiveVisibleCount])

  const displayLogs = [
    ...customerLogScript
      .slice(0, effectiveVisibleCount)
      .map((line, index) => ({
        time: revealedAtRef.current[index] || fmtUtc(),
        message: line,
      })),
    ...statusNotes.map(parseStatusNote),
  ]

  const inspectUrlLabel = formatInspectTargetUrl(
    targetUrl || searchParams.get("url") || searchParams.get("targetUrl")
  )

  const shouldClampToSinglePage = (resolvedTotal?: number) => {
    if (!isSinglePageScope) return false
    if (hasManualMultiUrlInput) return false
    if (resolvedTotal != null && Number.isFinite(resolvedTotal) && resolvedTotal > 1) return false
    return true
  }

  const getSmoothedProgress = (targetProgress: number) => {
    const current = currentProgressRef.current
    if (targetProgress <= current) return current
    if (targetProgress >= 100) return 100

    const remainingGap = targetProgress - current
    let maxStep = 5
    if (current >= 85) maxStep = 12
    else if (current >= 60) maxStep = 8
    else if (current < 20) maxStep = 4
    else if (current < 50) maxStep = 6

    return Math.min(targetProgress, current + Math.min(maxStep, Math.max(2, remainingGap)))
  }

  const resolveRunningDisplayProgress = (signalProgress: number, allowComplete = false) => {
    if (allowComplete || signalProgress >= 100) {
      return 100
    }

    const expectedMs = getExpectedAuditDurationMs(
      totalUrlsRef.current,
      isSinglePageScope && !hasManualMultiUrlInput
    )
    const timeCeiling = getTimeBasedProgressCeiling(auditStartedAtRef.current, expectedMs)
    return Math.min(timeCeiling, Math.max(0, Math.round(signalProgress)))
  }

  const bumpProgress = (next: number, allowComplete = false) => {
    const capped = resolveRunningDisplayProgress(next, allowComplete)
    if (capped > currentProgressRef.current) {
      currentProgressRef.current = capped
      setProgress(capped)
      lastProgressBumpTsRef.current = Date.now()
      return capped
    }
    return currentProgressRef.current
  }

  const applyRunningProgressCreep = () => {
    if (isCancelled || completionHandledRef.current) return

    const expectedMs = getExpectedAuditDurationMs(
      totalUrlsRef.current,
      isSinglePageScope && !hasManualMultiUrlInput
    )
    const timeCeiling = getTimeBasedProgressCeiling(auditStartedAtRef.current, expectedMs)
    const current = currentProgressRef.current
    if (current >= timeCeiling) return

    const idleMs = Date.now() - lastProgressBumpTsRef.current
    if (idleMs < CREEP_IDLE_MS) return

    const step = analysisCompleteRef.current ? 2 : 1
    bumpProgress(current + step)
  }

  const handleCancelClick = () => {
    if (!auditSessionId || isCancelling || isCancelled) return
    setShowCancelDialog(true)
  }

  const handleRetryFailedPages = async () => {
    if (!auditSessionId || isRetryingPages || isCancelled || isCancelling) return
    setIsRetryingPages(true)
    setActivity("Retrying failed pages...")
    try {
      const response = await AuditApiService.retryFailedPages(auditSessionId)
      const count = Number(response.count ?? response.requeued?.length ?? 0)
      if (response.status === "unavailable") {
        setStatusNotes((prev) => [
          ...prev,
          `[${fmtUtc()}] Retry unavailable — durable Deep Scan orchestration is not enabled`,
        ])
        setActivity("Retry unavailable")
      } else if (count > 0) {
        setPagesNeedingRetry(0)
        setStatusNotes((prev) => [
          ...prev,
          `[${fmtUtc()}] Requeued ${count} failed page(s) for retry`,
        ])
        setActivity("Checking pages")
      } else {
        setStatusNotes((prev) => [
          ...prev,
          `[${fmtUtc()}] No failed pages were available to retry`,
        ])
        setActivity(progressStage ?? "Auditing")
      }
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : "Unknown error occurred"
      setStatusNotes((prev) => [
        ...prev,
        `[${fmtUtc()}] Failed to retry pages: ${errorMessage}`,
      ])
      setActivity(progressStage ?? "Auditing")
    } finally {
      setIsRetryingPages(false)
    }
  }

  const handleCancelConfirm = async () => {
    if (!auditSessionId || isCancelling || isCancelled) {
      console.log('❌ Cannot cancel audit: missing session ID or already cancelling/cancelled')
      return
    }

    setShowCancelDialog(false)
    setIsCancelling(true)
    setActivity("Cancelling audit...")

    try {
      console.log(' Attempting to cancel audit with session ID:', auditSessionId)
      console.log(' Audit session ID type:', typeof auditSessionId)
      console.log(' Audit session ID length:', auditSessionId.length)
      
      const cancelResponse = await AuditApiService.cancelAudit(auditSessionId)
      console.log(' Cancel audit response:', cancelResponse)
      
      setIsCancelled(true)
      setActivity("Audit cancelled")
      setStatusNotes(prev => [...prev, `[${fmtUtc()}] Audit cancelled by user`])
      
      // Stop polling
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
        pollingRef.current = null
      }

      // Notify parent component
      if (typeof window !== 'undefined') {
        if (window.parent) {
          window.parent.postMessage({ 
            type: 'audit_cancelled', 
            auditSessionId: auditSessionId,
            auditId: auditId 
          }, window.location.origin)
        }
        window.dispatchEvent(new CustomEvent('auditCancelled', { 
          detail: { 
            auditSessionId: auditSessionId,
            auditId: auditId 
          } 
        }))
      }
    } catch (error) {
      console.error('❌ Error cancelling audit:', error)
      console.error('❌ Error details:', {
        message: error instanceof Error ? error.message : 'Unknown error',
        stack: error instanceof Error ? error.stack : undefined,
        auditSessionId
      })
      
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred'
      setStatusNotes(prev => [...prev, `[${formatTime(new Date())}] Failed to cancel audit: ${errorMessage}`])
      setIsCancelling(false)
      
      // Show error to user
      alert(`Failed to cancel audit: ${errorMessage}`)
    }
  }

  const handleCancelDialogClose = () => {
    setShowCancelDialog(false)
  }

  useEffect(() => {
    const isMultiUrl = depth !== "single" || hasManualMultiUrlInput

    const restoreFromStorage = () => {
      if (!progressStorageKey || typeof window === "undefined") return false
      const raw = window.sessionStorage.getItem(progressStorageKey)
      if (!raw) return false
      const saved = parseSavedProgressSnapshot(raw)
      if (!saved) return false
      const savedProgress = Number(saved.progress)
      if (!Number.isFinite(savedProgress)) return false
      const normalizedProgress = Math.max(0, Math.min(100, Math.round(savedProgress)))
      currentProgressRef.current = normalizedProgress
      lastProgressBumpTsRef.current = Date.now()
      setProgress(normalizedProgress)
      setActivity(
        typeof saved.activity === "string" && saved.activity.trim()
          ? saved.activity
          : "Auditing"
      )
      const restoredTotal = readFiniteInt(saved.totalUrls, { exclusiveMin: 0 })
      if (restoredTotal !== undefined) {
        setTotalUrls(shouldClampToSinglePage(restoredTotal) ? 1 : restoredTotal)
      }
      const restoredCompleted = readFiniteInt(saved.completedUrls, { min: 0 })
      if (restoredCompleted !== undefined) {
        setCompletedUrls(
          shouldClampToSinglePage()
            ? Math.min(1, Math.max(0, restoredCompleted))
            : restoredCompleted
        )
      }
      const restoredInProgress = readFiniteInt(saved.inProgressUrls, { min: 0 })
      if (restoredInProgress !== undefined) {
        setInProgressUrls(
          shouldClampToSinglePage()
            ? Math.min(1, Math.max(0, restoredInProgress))
            : restoredInProgress
        )
      }
      const restoredIdx = readFiniteInt(saved.currentUrlIndex, { min: 0 })
      if (restoredIdx !== undefined) setCurrentUrlIndex(restoredIdx)
      return true
    }

    const restored = restoreFromStorage()
    auditStartedAtRef.current = Date.now()
    if (!restored) {
      const initialProgress = isMultiUrl ? 0 : 5
      currentProgressRef.current = initialProgress
      setProgress(initialProgress)
      setActivity("Auditing")
    }
    let plannedPages: number
    if (hasManualMultiUrlInput) {
      plannedPages = Math.max(1, manualUrlCount ?? 1)
    } else if (isSinglePageScope) {
      plannedPages = 1
    } else {
      plannedPages = Math.max(1, Number.parseInt(String(depth), 10) || 10)
    }
    if (!restored) {
      setTotalUrls(plannedPages)
      setCompletedUrls(0)
      setInProgressUrls(0)
    }
    if (!restored) {
      setCurrentUrlIndex(0)
    }
    console.log('🔍 Audit depth:', depth, '| Multi-URL:', isMultiUrl)
  }, [depth, auditSessionId, progressStorageKey, isSinglePageScope, hasManualMultiUrlInput, manualUrlCount])

  // Persist progress so navigation/remount can resume from real state.
  useEffect(() => {
    if (!progressStorageKey || typeof window === "undefined") return
    try {
      let existingProgress = 0
      try {
        const rawExisting = window.sessionStorage.getItem(progressStorageKey)
        if (rawExisting) {
          const parsedExisting = JSON.parse(rawExisting) as { progress?: number }
          const value = Number(parsedExisting.progress)
          if (Number.isFinite(value) && value > 0) existingProgress = Math.floor(value)
        }
      } catch {
        // Ignore malformed previous payloads.
      }
      const progressToPersist = Math.max(existingProgress, Math.floor(progress))
      window.sessionStorage.setItem(
        progressStorageKey,
        JSON.stringify({
          progress: progressToPersist,
          activity,
          totalUrls,
          completedUrls,
          inProgressUrls,
          currentUrlIndex,
        })
      )
    } catch {
      // Ignore private mode/quota errors.
    }
  }, [
    progressStorageKey,
    progress,
    activity,
    totalUrls,
    completedUrls,
    inProgressUrls,
    currentUrlIndex,
  ])

  useEffect(() => {
    totalUrlsRef.current = totalUrls
  }, [totalUrls])

  useEffect(() => {
    completedUrlsRef.current = completedUrls
  }, [completedUrls])

  // Engine logs are kept only for progress math — never shown in the Audit Log panel.
  const engineLogsRef = useRef<string[]>([])

  // Helper: Format logs with timestamps (used for progress parsing only)
    const formatLogs = (logs: any[]): string[] => {
      return logs.map((log: any) => {
        const timestamp = log.timestamp ? fmtUtc(log.timestamp) : fmtUtc()
        const level = (log.level ?? '').toString().toUpperCase()
        const lvl = level ? `${level} ` : ''
        const url = log.url ? ` (${log.url})` : ''
        return `[${timestamp}] ${lvl}${log.message}${url}`
      })
    }

    // Helper: Update progress from formatted logs
    const updateProgressFromLogs = (allFormattedLogs: string[]): number => {
      const newProgress = calculateProgressFromLogs(allFormattedLogs)
      
      if (newProgress > currentProgressRef.current) {
        const smoothedProgress = getSmoothedProgress(newProgress)
        bumpProgress(smoothedProgress)
        return smoothedProgress
      }
      
      return currentProgressRef.current
    }

    // Helper: Update activity based on progress
    const updateActivityFromProgress = (progress: number) => {
      if (progress >= 100) {
        setActivity("Finalizing results...")
      } else {
        setActivity("Auditing")
      }
    }

    const fetchLogs = async () => {
      try {
        const logResponse = await fetch(`${API_CONFIG.BASE_URL}/analytics-presence-audit/${auditSessionId}/logs`)
        if (!logResponse.ok) return
        
        const logData = await logResponse.json()
        const serverLogs = logData.logs ?? []

        const allFormattedLogs = formatLogs(serverLogs)
        engineLogsRef.current = allFormattedLogs

        analysisCompleteRef.current = serverLogs.some((log: { message?: string }) =>
          String(log?.message ?? "").toLowerCase().includes("all analysis complete")
        )

        if (analysisCompleteRef.current && !completionHandledRef.current) {
          completionHandledRef.current = true
          handleCompletionStatus()
          return
        }

        // Prefer structured counters if present, else fall back to parsing "x/y" log messages.
        const fromData = extractLatestUrlStatsFromRawLogs(serverLogs)
        const fromText = extractUrlStatsFromFormattedLogs(allFormattedLogs)
        const fromParallel = extractParallelUrlProgressFromFormattedLogs(allFormattedLogs)

        const totalNext = fromData.totalUrls ?? fromText.totalUrls ?? fromParallel.totalUrls
        const completedNext =
          fromData.completedUrls ??
          fromParallel.completedCount ??
          fromText.completedUrls
        const currentIdxNext = fromData.currentUrlIndex ?? fromText.currentUrlIndex

        if (totalNext !== undefined) {
          setTotalUrls(shouldClampToSinglePage(totalNext) ? 1 : totalNext)
          setPlannedTotalResolved(true)
        }
        if (completedNext !== undefined) {
          const clampSingle = shouldClampToSinglePage(totalNext)
          setCompletedUrls(
            clampSingle
              ? Math.min(1, Math.max(0, completedNext))
              : completedNext
          )
        }
        if (currentIdxNext !== undefined) setCurrentUrlIndex(currentIdxNext)
        const clampSingle = shouldClampToSinglePage(totalNext)
        setInProgressUrls(
          clampSingle
            ? Math.min(1, Math.max(0, fromParallel.inProgressCount))
            : fromParallel.inProgressCount
        )

        // Backend status progress is the source of truth when fresh/available.
        // Use log-derived progress only as fallback when status is stale/unavailable.
        const backendFresh =
          backendProgressStateRef.current.valid &&
          Date.now() - backendProgressStateRef.current.ts < 7000
        const hasResolvedPageCounters =
          (fromData.totalUrls ?? fromText.totalUrls) != null &&
          Number(fromData.totalUrls ?? fromText.totalUrls) > 1
        if (!backendFresh && !hasResolvedPageCounters) {
          const prevProgress = currentProgressRef.current
          const newProgress = updateProgressFromLogs(allFormattedLogs)
          if (newProgress > prevProgress) {
            updateActivityFromProgress(newProgress)
          }
        }

        // Advance customer log reveal with server activity, but never show engine lines.
        if (serverLogs.length > lastLogIndexRef.current) {
          const delta = serverLogs.length - lastLogIndexRef.current
          setStaticReveal((prev) => prev + Math.max(1, Math.min(3, delta)))
          lastLogIndexRef.current = serverLogs.length
        }
      } catch (error) {
        console.error('Error fetching logs:', error)
      }
    }

  const clampToWorkRange = (val: number) => {
    // Map 0..100 to 5..92 while running; completion handler sets 100 explicitly.
    return Math.min(92, Math.max(5, Math.round(5 + (val / 100) * 87)))
  }


  // Helper: Extract completed URLs from explicit "Completed X/Y URLs" pattern
  const extractCompletedUrlsFromExplicit = (logs: string[]): { total: number | null; completed: number } => {
    const completedRegex = /completed (\d+)\/(\d+) urls/i
    let totalUrlsDetected: number | null = null
    let completedUrlsDetected = 0
    
    for (const line of logs) {
      const m = completedRegex.exec(line.toLowerCase())
      if (m) {
        const c = parseInt(m[1])
        const t = parseInt(m[2])
        if (!Number.isNaN(t) && t > 0) {
          totalUrlsDetected = t
          completedUrlsDetected = Math.max(completedUrlsDetected, Math.min(c, t))
        }
      }
    }
    
    return { total: totalUrlsDetected, completed: completedUrlsDetected }
  }

  // Helper: Extract completed URLs from "Successfully completed URL k/N" pattern
  const extractCompletedUrlsFromSingle = (logs: string[]): { total: number | null; completed: number } => {
    const singleUrlDoneMatches = logs.filter(l => /successfully completed url (\d+)\/(\d+)/i.test(l))
    if (singleUrlDoneMatches.length === 0) {
      return { total: null, completed: 0 }
    }
    
    const last = singleUrlDoneMatches[singleUrlDoneMatches.length - 1]
    const urlRegex = /successfully completed url (\d+)\/(\d+)/i
    const mm = urlRegex.exec(last.toLowerCase())
    
    if (!mm) {
      return { total: null, completed: 0 }
    }
    
    const t = parseInt(mm[2])
    if (Number.isNaN(t) || t <= 0) {
      return { total: null, completed: 0 }
    }
    
    const completed = Math.min(singleUrlDoneMatches.length, t)
    return { total: t, completed }
  }

  // Helper: Infer total URLs from "of N" patterns
  const inferTotalUrls = (logs: string[]): number | null => {
    const numberRegex = /\/(\d+)\b/
    const anyOfN = logs.map(l => {
      const match = numberRegex.exec(l.toLowerCase())
      return match
    }).filter(Boolean) as RegExpMatchArray[]
    
    const candidates = anyOfN.map(m => parseInt(m[1])).filter(n => !Number.isNaN(n) && n > 0)
    return candidates.length > 0 ? Math.max(...candidates) : null
  }

  // Helper: Count step hits from patterns
  const countStepHits = (logs: string[], stepPatterns: RegExp[]): number => {
    let totalStepHits = 0
    for (const line of logs) {
      for (const re of stepPatterns) {
        if (re.test(line)) {
          totalStepHits += 1
        }
      }
    }
    return totalStepHits
  }

  // Helper: Calculate progress when total URLs unknown
  const calculateProgressWithoutTotal = (completedUrls: number, logs: string[]): number => {
    // For single-page audits (no URL counts), use log growth itself to drive
    // a smooth progress curve instead of sitting at 5%.
    const safeLogCount = Math.max(0, logs.length)
    // Start at 5 and grow with log volume; cap below running max so wait-time ceiling can advance the bar.
    const dynamicProgress = 5 + safeLogCount * 1.8

    return clampToWorkRange(Math.min(dynamicProgress, 88))
  }

  // Helper: Calculate progress when total URLs known
  const calculateProgressWithTotal = (
    totalUrls: number,
    completedUrls: number,
    totalStepHits: number,
    stepsPerUrl: number,
    logs: string[]
  ): number => {
    const consumedByCompleted = completedUrls * stepsPerUrl
    const completedStepsCurrentUrl = Math.max(0, Math.min(stepsPerUrl, totalStepHits - consumedByCompleted))
    
    const perUrlShare = 100 / totalUrls
    const intraUrlShare = perUrlShare / stepsPerUrl
    
    const base = completedUrls * perUrlShare
    const intra = completedStepsCurrentUrl * intraUrlShare
    
    const raw = Math.round(base + intra)
    return clampToWorkRange(raw)
  }

  const calculateProgressFromLogs = (logs: string[]): number => {
    // Define detectable per-URL steps (order doesn't matter for counting)
    const STEP_PATTERNS: RegExp[] = [
      // Adobe detection / beacon / overall engine phases
      /(adobe(\s+)?analytics)(\s+)?(detection|audit|presence|check|beacons|javascript|launch|rsids|pagenames)/i,
      // AEP Web SDK phases
      /(aep|websdk|web\s*sdk|alloy|xdm|datastream)/i,
      // CTA/button interaction phases
      /(cta|button)(\s+)?(tracking|clicks|listeners?|merge)(\s+)?(analysis)?/i,
      // Form tracking phases
      /form(\s+)?(tracking|listeners?|submission)(\s+)?(analysis)?/i,
      // Scroll depth phases
      /scroll(\s+)?(tracking|listeners?|depth|interaction)(\s+)?(analysis)?/i,
      // Interaction crawl / probe phases (AEP, GTM, Adobe)
      /(interaction|probe)(_|\s)?(crawl|run|merge|scope)/i,
      /(starting|processing|running)\s+(analysis|audit|engine|scenario)/i,
      /skipping\s+engine/i,
      // 404 error page tagging phases
      /404(\s+)?(tracking|tagging|error)(\s+)?(analysis)?/i,
      // GTM tag presence scenario phases
      /(gtm|tag)(\s+)?(presence|snippet|manager)(\s+)?(audit|analysis|check|validation)?/i,
      // GTM/analytics library validation scenario phases
      /(library|datalayer|ga4|gtm)(\s+)?(validation|validate|health|integrity|check)/i,
      // Error detection scenario phases
      /(error)(\s+)?(detection|console|javascript|tagging|analysis)/i,
      // Generic scenario/engine progress lines
      /(scenario|engine|beacon|presence)(\s+)?(audit|check|run|complete|result)/i,
    ]

    // Extract URL counts from various patterns
    const explicit = extractCompletedUrlsFromExplicit(logs)
    const single = extractCompletedUrlsFromSingle(logs)
    
    let totalUrlsDetected = explicit.total ?? single.total
    let completedUrlsDetected = Math.max(explicit.completed, single.completed)
    
    // Infer total if still unknown
    if (totalUrlsDetected === null) {
      totalUrlsDetected = inferTotalUrls(logs)
    }

    // Count step hits
    const stepsPerUrl = STEP_PATTERNS.length
    const totalStepHits = countStepHits(logs, STEP_PATTERNS)

    // If we can infer URL totals but detect no recognizable step signals yet,
    // avoid pinning at 5% and let log growth drive interim progress.
    if (totalUrlsDetected && completedUrlsDetected === 0 && totalStepHits === 0) {
      return calculateProgressWithoutTotal(completedUrlsDetected, logs)
    }

    // Calculate progress
    if (!totalUrlsDetected || totalUrlsDetected <= 0) {
      return calculateProgressWithoutTotal(completedUrlsDetected, logs)
    }

    return calculateProgressWithTotal(
      totalUrlsDetected,
      completedUrlsDetected,
      totalStepHits,
      stepsPerUrl,
      logs
    )
  }

  const emitCompletionEvents = (auditId: number | undefined) => {
    if (typeof window === 'undefined') return

    if (window.parent) {
      window.parent.postMessage({
        type: 'audit_completed',
        progress: 100,
        auditId: auditId
      }, window.location.origin)
    }

    window.dispatchEvent(new CustomEvent('auditCompleted', {
      detail: {
        progress: 100,
        auditId: auditId
      }
    }))
  }

  // Helper: Handle completion status with events (driven by backend status, not log keywords)
  const handleCompletionStatus = () => {
    if (100 > currentProgressRef.current) {
      bumpProgress(100, true)
      setActivity("Completed")
    }
    setPlannedTotalResolved(true)
    setCompletedUrls(totalUrlsRef.current)
    emitCompletionEvents(auditId)
  }

  // Helper: Calculate progress from backend status data
  const calculateProgressFromStatus = (statusData: any): number => {
    const backendProgress = Number(statusData?.progress_percentage)
    const statusTotalUrls = Number(
      statusData?.total_urls ?? statusData?.pages_found
    )
    const statusCompletedUrls = Number(
      statusData?.completed_urls ?? statusData?.pages_checked
    )
    const tUrls = Number.isFinite(statusTotalUrls) && statusTotalUrls > 0
      ? statusTotalUrls
      : totalUrlsRef.current
    const cUrls = Number.isFinite(statusCompletedUrls) && statusCompletedUrls >= 0
      ? statusCompletedUrls
      : completedUrlsRef.current
    const hasUrlCounters =
      Number.isFinite(tUrls) &&
      tUrls > 0 &&
      Number.isFinite(cUrls) &&
      cUrls >= 0
    const inProgressPages =
      hasUrlCounters && cUrls < tUrls ? Math.max(1, tUrls - cUrls) : 0

    const normalizedBackend = normalizeBackendProgressPercent(backendProgress)
    const logProgress = calculateProgressFromLogs(engineLogsRef.current)
    const interactionTotal = Number(statusData?.current_page_total_interactions)
    const hasInteractionProgress =
      Number.isFinite(interactionTotal) && interactionTotal > 0

    // Prefer the API's page + interaction progress when it is actively updating.
    if (hasInteractionProgress && normalizedBackend != null) {
      return maxProgressCandidate([normalizedBackend, logProgress])
    }

    // Multi-page audits: blend page counters with log/backend signals so intra-page work still moves the bar.
    if (hasUrlCounters && tUrls > 1) {
      const counterProgress = progressFromPageCounters(cUrls, tUrls, inProgressPages)
      return maxProgressCandidate([counterProgress, logProgress, normalizedBackend])
    }

    // Single-page audits should follow audit-step tracking, not completed URL ratio.
    const isSinglePageAudit = hasUrlCounters && tUrls === 1
    const stepsPerUrl = Number(statusData?.steps_per_url)
    const completedStepsCurrentUrl = Number(statusData?.completed_steps_current_url)
    if (isSinglePageAudit) {
      const stepProgress = stepProgressFromStatus(stepsPerUrl, completedStepsCurrentUrl)
      const counterProgress = progressFromPageCounters(cUrls, tUrls, inProgressPages)
      return maxProgressCandidate(
        [normalizedBackend, stepProgress, logProgress, counterProgress],
        5
      )
    }

    const counterProgress = hasUrlCounters
      ? progressFromPageCounters(cUrls, tUrls, inProgressPages)
      : null

    if (counterProgress != null) {
      return Math.max(counterProgress, logProgress, normalizedBackend ?? 0)
    }
    if (normalizedBackend != null) return Math.max(normalizedBackend, logProgress)

    const isValid = (
      Number.isFinite(tUrls) && tUrls > 0 &&
      Number.isFinite(cUrls) && cUrls >= 0 &&
      Number.isFinite(stepsPerUrl) && stepsPerUrl > 0 &&
      Number.isFinite(completedStepsCurrentUrl) && completedStepsCurrentUrl >= 0
    )

    const expectingMultiPage =
      hasManualMultiUrlInput || (!isSinglePageScope && depthKey !== "single")
    if (expectingMultiPage && !hasUrlCounters) {
      return Math.max(logProgress, 0)
    }

    if (!isValid) {
      return logProgress
    }

    const perUrlShare = 100 / tUrls
    const intraUrlShare = perUrlShare / stepsPerUrl
    const base = Math.min(cUrls, tUrls) * perUrlShare
    const intra = Math.min(completedStepsCurrentUrl, stepsPerUrl) * intraUrlShare
    return Math.max(
      clampToWorkRange(Math.round(Math.min(100, Math.max(0, base + intra)))),
      logProgress
    )
  }

  // Helper: Update activity and progress
  const updateProgressAndActivity = (
    computedProgress: number,
    statusData: any,
    options?: { usePageCounterDirect?: boolean }
  ) => {
    const statusTotalUrls = Number(statusData?.total_urls)
    const stepsPerUrl = Number(statusData?.steps_per_url)
    const completedStepsCurrentUrl = Number(statusData?.completed_steps_current_url)
    const hasStepTracking =
      Number.isFinite(stepsPerUrl) &&
      stepsPerUrl > 0 &&
      Number.isFinite(completedStepsCurrentUrl) &&
      completedStepsCurrentUrl >= 0
    const isSinglePageAudit =
      Number.isFinite(statusTotalUrls) && statusTotalUrls === 1
    const useDirect =
      options?.usePageCounterDirect ||
      (isSinglePageAudit && hasStepTracking)

    if (computedProgress <= currentProgressRef.current && computedProgress < 100) {
      return
    }

    const smoothedProgress = useDirect
      ? computedProgress
      : getSmoothedProgress(computedProgress)
    bumpProgress(smoothedProgress)

    const stageLabel = resolveStageLabel(statusData)

    if (stageLabel) {
      setProgressStage(stageLabel)
      setActivity(stageLabel)
    } else if (smoothedProgress >= 100) {
      setActivity("Finalizing results...")
    } else {
      setActivity("Auditing")
    }
  }

  // Helper: Update URL information from status
  const updateUrlInformation = (statusData: any) => {
    // Combine legacy URL counters with durable Deep Scan ledger fields.
    const totalUrlsValue =
      statusData.total_urls ?? statusData.pages_found ?? statusData.urls_discovered
    const totalInt = readFiniteInt(totalUrlsValue, { exclusiveMin: 0 })
    if (totalInt !== undefined) {
      setTotalUrls(shouldClampToSinglePage(totalInt) ? 1 : totalInt)
      setPlannedTotalResolved(true)
    }
    const currentIdx = readFiniteInt(statusData.current_url_index, { min: 0 })
    if (currentIdx !== undefined) setCurrentUrlIndex(currentIdx)

    const completedUrlsValue =
      statusData.completed_urls ?? statusData.pages_checked ?? statusData.urls_completed
    const completedInt = readFiniteInt(completedUrlsValue, { min: 0 })
    if (completedInt !== undefined) {
      setCompletedUrls(
        shouldClampToSinglePage(Number(totalUrlsValue))
          ? Math.min(1, Math.max(0, completedInt))
          : completedInt
      )
    }
    const retryCount = readFiniteInt(
      statusData.pages_needing_retry ?? statusData.urls_failed,
      { min: 0 }
    )
    if (retryCount !== undefined) {
      setPagesNeedingRetry(retryCount)
      const total = Number(totalUrlsValue)
      const completed = Number(completedUrlsValue)
      const inProgress =
        Number.isFinite(total) && Number.isFinite(completed)
          ? Math.max(0, Math.floor(total) - Math.floor(completed) - retryCount)
          : inProgressUrls
      setInProgressUrls(inProgress)
    }
    const stage = resolveStageLabel(statusData)
    if (stage) {
      setProgressStage(stage)
      if (!isCancelled) {
        setActivity(stage)
      }
    }
  }

  const fetchStatus = async () => {
    try {
      const statusResponse = await fetch(`${API_CONFIG.BASE_URL}/analytics-presence-audit/${auditSessionId}/status`)
      if (!statusResponse.ok) return

      const statusData = await statusResponse.json()
      const backendProgress = Number(statusData?.progress_percentage)
      backendProgressStateRef.current = {
        valid: Number.isFinite(backendProgress) && backendProgress >= 0,
        ts: Date.now(),
      }

      // Terminal cancel from another tab / API — stop polling (do not treat as COMPLETED)
      const cancelDecision = cancelPollDecisionFromStatus(statusData.status)
      if (cancelDecision.stopPolling) {
        setIsCancelled(true)
        setIsCancelling(false)
        setActivity(cancelDecision.activity)
        if (pollingRef.current) {
          clearInterval(pollingRef.current)
          pollingRef.current = null
        }
        return
      }

      // Check for explicit completion status first
      if (statusData.status === 'COMPLETED') {
        await fetchLogs()
        handleCompletionStatus()
        return
      }

      const analysisCompleteInLogs = analysisCompleteRef.current
      if (analysisCompleteInLogs && !completionHandledRef.current) {
        completionHandledRef.current = true
        await fetchLogs()
        handleCompletionStatus()
        return
      }

      const statusTotalUrls = Number(statusData?.total_urls)
      const statusCompletedUrls = Number(statusData?.completed_urls)
      const hasPageCounters =
        Number.isFinite(statusTotalUrls) &&
        statusTotalUrls > 1 &&
        Number.isFinite(statusCompletedUrls) &&
        statusCompletedUrls >= 0

      // Calculate progress
      const computedProgress = calculateProgressFromStatus(statusData)

      // Update progress and activity
      updateProgressAndActivity(computedProgress, statusData, {
        usePageCounterDirect: hasPageCounters,
      })

      // Update URL information
      updateUrlInformation(statusData)
    } catch (error) {
      console.error('Error fetching status:', error)
    }
  }

  const fetchPageLedger = async (force = false) => {
    if (!auditSessionId) return
    if (
      !shouldPollAuditPageLedger({
        ledgerUnavailable: pageLedgerUnavailable,
        isCancelled,
      })
    ) {
      return
    }
    const now = Date.now()
    if (!force && now - lastPageLedgerFetchRef.current < 6000) return
    lastPageLedgerFetchRef.current = now
    try {
      const ledger = await AuditApiService.getAuditPages(auditSessionId)
      if (isPageLedgerUnavailableResponse(ledger)) {
        setPageLedgerUnavailable(true)
        setPageLedger(null)
        return
      }
      if (ledger?.status === "ok") {
        setPageLedger(ledger)
        setPageLedgerUnavailable(false)
      }
    } catch (error) {
      console.error("Error fetching audit page ledger:", error)
    }
  }

  // Start polling when component mounts
  useEffect(() => {
    if (!auditId || !Number.isFinite(Number(auditId))) return

    let cancelled = false
    void AuditApiService.getAuditById(Number(auditId))
      .then((audit) => {
        if (cancelled) return
        const planned = resolveInspectPlannedPages({
          depth: depthKey,
          manualUrlCount,
          audit,
        })
        if (planned.plannedTotalResolved) {
          setTotalUrls(planned.totalUrls)
          setPlannedTotalResolved(true)
        }
      })
      .catch((error) => {
        console.warn("Could not hydrate planned page count from audit record:", error)
      })

    return () => {
      cancelled = true
    }
  }, [auditId, depthKey, manualUrlCount])

  useEffect(() => {
    const handlePollingTick = () => {
      if (auditSessionId) {
        fetchLogs()
        fetchStatus()
        fetchPageLedger()
      }
    }

    const startPolling = () => {
      pollingRef.current = setInterval(handlePollingTick, 2000)

      if (auditSessionId) {
        fetchLogs()
        fetchStatus()
        fetchPageLedger(true)
      }
    }

    startPolling()

    return () => {
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
      }
    }
  }, [auditSessionId, depth])

  useEffect(() => {
    setPageLedgerPage(1)
  }, [auditSessionId, pageLedgerFilter])

  useEffect(() => {
    setPageLedgerUnavailable(false)
    setPageLedger(null)
  }, [auditSessionId])

  // While the audit is still running, gently advance the bar if signals stall (interaction crawl, etc.).
  useEffect(() => {
    if (!auditSessionId || isCancelled) return

    creepIntervalRef.current = setInterval(() => {
      applyRunningProgressCreep()
    }, CREEP_INTERVAL_MS)

    return () => {
      if (creepIntervalRef.current) {
        clearInterval(creepIntervalRef.current)
        creepIntervalRef.current = null
      }
    }
  }, [auditSessionId, isCancelled])

  // Debug log before return
  console.log('Rendering AuditLoading. Current progress state:', progress, 'Activity:', activity)

  // Auto-scroll to bottom when customer-facing logs update
  useEffect(() => {
    if (scrollAreaRef.current) {
      // Try to find the Radix ScrollArea viewport first
      const scrollContainer = scrollAreaRef.current.querySelector('[data-radix-scroll-area-viewport]')
      if (scrollContainer) {
        scrollContainer.scrollTop = scrollContainer.scrollHeight
      } else {
        // Fallback to direct scrolling on the ScrollArea element
        scrollAreaRef.current.scrollTop = scrollAreaRef.current.scrollHeight
      }
    }
  }, [displayLogs.length])

  // Keep revealing customer-safe log lines while the audit runs (even if engine logs are empty).
  useEffect(() => {
    if (!auditSessionId || isCancelled || isAuditCompleteView) return
    const timer = setInterval(() => {
      setStaticReveal((prev) => prev + 1)
    }, 1600)
    return () => clearInterval(timer)
  }, [auditSessionId, isCancelled, isAuditCompleteView])

  const enforceSinglePageCounters =
    isSinglePageScope &&
    !hasManualMultiUrlInput &&
    Math.max(1, totalUrls) <= 1 &&
    Math.max(0, completedUrls) <= 1 &&
    Math.max(0, inProgressUrls) <= 1
  let totalPagesSafe: number
  if (enforceSinglePageCounters) {
    totalPagesSafe = 1
  } else if (plannedTotalResolved) {
    totalPagesSafe = Math.max(1, totalUrls)
  } else {
    totalPagesSafe = Math.max(1, completedUrls + inProgressUrls)
  }
  const completedSafe = Math.min(Math.max(0, completedUrls), totalPagesSafe)
  const inProgressSafe = Math.min(
    Math.max(0, inProgressUrls),
    Math.max(0, totalPagesSafe - completedSafe)
  )
  const pagesCrawled = Math.min(totalPagesSafe, completedSafe + inProgressSafe)
  const statusLine = inspectStatusLine({
    isCancelled,
    isCancelling,
    isComplete: isAuditCompleteView,
    progress,
    completedPages: completedSafe,
    totalPages: totalPagesSafe,
    inProgressPages: inProgressSafe,
    currentPage: currentUrlIndex,
    elapsedMs: Date.now() - (auditStartedAtRef.current || Date.now()),
    stage: progressStage || activity,
    platformShort,
    pageCountKnown: plannedTotalResolved || isSinglePageScope,
  })
  const pageLedgerCounts = {
    all: pageLedger?.page_count ?? 0,
    queued: pageLedger?.queued ?? 0,
    leased: pageLedger?.leased ?? 0,
    completed: pageLedger?.completed ?? 0,
    failed: pageLedger?.failed ?? 0,
  }
  const filteredLedgerPages = useMemo(() => {
    const pages = pageLedger?.pages ?? []
    if (pageLedgerFilter === "all") return pages
    return pages.filter(
      (page) => String(page.status ?? "").toLowerCase() === pageLedgerFilter
    )
  }, [pageLedger, pageLedgerFilter])
  const totalLedgerPages = filteredLedgerPages.length
  const ledgerTotalPages = Math.max(
    1,
    Math.ceil(totalLedgerPages / PAGE_LEDGER_PAGE_SIZE)
  )
  const clampedLedgerPage = Math.min(pageLedgerPage, ledgerTotalPages)
  const pagedLedgerRows = filteredLedgerPages.slice(
    (clampedLedgerPage - 1) * PAGE_LEDGER_PAGE_SIZE,
    clampedLedgerPage * PAGE_LEDGER_PAGE_SIZE
  )

  return (
    <div className="min-h-full w-full max-w-full overflow-x-hidden bg-[#F7F8FA] p-4 pt-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex items-start gap-3">
          {onBack ? (
            <Button
              variant="ghost"
              onClick={onBack}
              aria-label="Back to Dashboard"
              className="mt-0.5 h-9 w-9 shrink-0 rounded-md border border-[#E5E7EB] bg-white p-0 text-[#6B7280] hover:bg-white hover:text-[#111827]"
            >
              <ArrowLeft className="h-4 w-4" />
            </Button>
          ) : null}
          <div className="min-w-0">
            <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[#111827]">
              {INSPECT_PROGRESS_COPY.title}
            </h1>
            {inspectUrlLabel ? (
              <p className="mt-0.5 truncate text-sm text-[#9CA3AF]" title={inspectUrlLabel}>
                {inspectUrlLabel}
              </p>
            ) : null}
          </div>
        </div>

        <AuditPageProgressGrid
          totalPlannedPages={Math.max(1, totalUrls)}
          plannedTotalResolved={
            plannedTotalResolved || isSinglePageScope || (manualUrlCount != null && manualUrlCount > 0)
          }
          completedPages={completedSafe}
          inProgressPages={inProgressSafe}
          pagesCrawled={pagesCrawled}
          isCancelled={isCancelled}
        />

        <div className="rounded-xl border border-[#E5E7EB] bg-white px-5 py-5">
          <div className="flex items-start gap-2.5">
            {!isCancelled && !isAuditCompleteView ? (
              <span
                className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-primary"
                aria-hidden
              />
            ) : isAuditCompleteView ? (
              <CheckCircle className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden />
            ) : (
              <Square className="mt-0.5 h-4 w-4 shrink-0 text-[#EF4444]" aria-hidden />
            )}
            <p className="text-[15px] font-semibold leading-snug text-[#111827]">{statusLine}</p>
          </div>
          <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-primary-50">
            <div
              className="h-2.5 rounded-full bg-primary transition-all duration-500"
              style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
            />
          </div>
          <div className="mt-2 flex items-start justify-between gap-4">
            <p className="text-[13px] leading-relaxed text-[#9CA3AF]">
              {INSPECT_PROGRESS_COPY.stayHere}
            </p>
            <span className="shrink-0 text-[13px] tabular-nums text-[#9CA3AF]">
              {formatInspectProgressPercent(progress)}
            </span>
          </div>
          
          {/* Stop inspect + See live findings */}
          {!isCancelled && auditSessionId && (
            <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
              <Button
                onClick={handleCancelClick}
                disabled={isCancelling || isRetryingPages}
                variant="ghost"
                size="sm"
                className="h-9 gap-1.5 rounded-md bg-[#FDECEC] px-3.5 font-medium text-[#E11D48] hover:bg-[#FAD4D4] hover:text-[#DC2626]"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                {isCancelling ? INSPECT_PROGRESS_COPY.stopping : INSPECT_PROGRESS_COPY.stopInspect}
              </Button>
              {pagesNeedingRetry > 0 && !pageLedgerUnavailable ? (
                <Button
                  onClick={handleRetryFailedPages}
                  disabled={isRetryingPages || isCancelling}
                  variant="outline"
                  size="sm"
                  className="h-9 gap-1.5 rounded-md border-amber-300 text-amber-900 hover:bg-amber-50"
                >
                  {isRetryingPages ? "Retrying..." : `Retry failed pages (${pagesNeedingRetry})`}
                </Button>
              ) : null}
              {onViewLiveResults && (
                <Button
                  onClick={onViewLiveResults}
                  disabled={completedUrls <= 0}
                  variant="ghost"
                  size="sm"
                  title={
                    completedUrls > 0
                      ? INSPECT_PROGRESS_COPY.seeLiveFindings
                      : INSPECT_PROGRESS_COPY.seeLiveFindingsPending
                  }
                  className={cn(
                    "h-9 gap-1.5 rounded-md border px-3.5 font-medium",
                    completedUrls > 0
                      ? "border-[#E5E7EB] bg-white text-[#4B5563] hover:bg-gray-50 hover:text-[#111827]"
                      : "cursor-not-allowed border-[#E5E7EB] bg-[#F3F4F6] text-[#9CA3AF] opacity-60 grayscale"
                  )}
                >
                  <Eye className="h-4 w-4" />
                  {INSPECT_PROGRESS_COPY.seeLiveFindings}
                </Button>
              )}
            </div>
          )}
        </div>

        <div>
          <div className="mb-3 flex items-center gap-3">
            <h3 className="shrink-0 text-[11px] font-medium uppercase tracking-[0.08em] text-[#9CA3AF]">
              {INSPECT_PROGRESS_COPY.logTitle}
            </h3>
            <div className="h-px min-w-0 flex-1 bg-[#E5E7EB]" />
          </div>
          <ScrollArea
            ref={scrollAreaRef}
            className="h-64 rounded-xl border border-[#E5E7EB] bg-white md:h-80"
          >
            <div className="border-l-[3px] border-primary py-3">
              {displayLogs.length === 0 ? (
                <div className="px-5 py-2 font-mono text-[13px] text-[#9CA3AF]">
                  {INSPECT_PROGRESS_COPY.logEmpty}
                </div>
              ) : (
                displayLogs.map((log, index) => (
                  <div
                    key={`log-${index}-${log.message.substring(0, 40)}`}
                    className="flex items-start gap-3 px-5 py-[5px] font-mono text-[13px] leading-6"
                  >
                    <span className="w-[108px] shrink-0 tabular-nums text-[#9CA3AF]">
                      {String(log.time ?? "")
                        .replace(/\s*AM\s*$/i, " am")
                        .replace(/\s*PM\s*$/i, " pm")}
                    </span>
                    <Check
                      className="mt-1 h-3.5 w-3.5 shrink-0 text-primary"
                      strokeWidth={3}
                      aria-hidden
                    />
                    <span className="min-w-0 text-[#374151]">{log.message}</span>
                  </div>
                ))
              )}
            </div>
          </ScrollArea>
        </div>

        {pageLedger && pageLedger.page_count > 0 ? (
          <div className="rounded-xl border border-[#E5E7EB] bg-white px-5 py-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-sm font-semibold text-gray-700">
                  Page Queue Details
                </h3>
                <p className="text-xs text-gray-500">
                  Inspect which pages are queued, running, completed, or failed.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline" className="bg-gray-50 text-gray-800">
                  {pageLedger.page_count} total
                </Badge>
                <Badge variant="outline" className="border-slate-200 bg-slate-50 text-slate-700">
                  {pageLedger.queued} queued
                </Badge>
                <Badge variant="outline" className="border-blue-200 bg-blue-50 text-blue-700">
                  {pageLedger.leased} running
                </Badge>
                <Badge variant="outline" className="border-green-200 bg-green-50 text-green-700">
                  {pageLedger.completed} completed
                </Badge>
                <Badge variant="outline" className="border-red-200 bg-red-50 text-red-700">
                  {pageLedger.failed} failed
                </Badge>
              </div>
            </div>

            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {(["all", "queued", "leased", "completed", "failed"] as PageLedgerFilter[]).map(
                (filterKey) => (
                  <Button
                    key={filterKey}
                    type="button"
                    size="sm"
                    variant={pageLedgerFilter === filterKey ? "default" : "outline"}
                    onClick={() => setPageLedgerFilter(filterKey)}
                    className="h-7 capitalize"
                  >
                    {filterKey === "all" ? "All" : pageLedgerStatusLabel(filterKey)}
                    <span className="ml-1.5 text-xs opacity-80">
                      {pageLedgerCounts[filterKey]}
                    </span>
                  </Button>
                )
              )}
            </div>

            <div className="mt-2.5 overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="h-9 py-2">URL</TableHead>
                    <TableHead className="h-9 py-2">Status</TableHead>
                    <TableHead className="h-9 w-[84px] py-2">Attempt</TableHead>
                    <TableHead className="h-9 py-2">Reason</TableHead>
                    <TableHead className="h-9 w-[110px] py-2">Last Dispatch</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {pagedLedgerRows.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={5} className="h-14 text-center text-sm text-gray-500">
                        No pages in this state yet.
                      </TableCell>
                    </TableRow>
                  ) : (
                    pagedLedgerRows.map((page: AuditPageLedgerEntry) => (
                      <TableRow key={page.page_id}>
                        <TableCell className="max-w-[420px] py-1.5">
                          <div className="truncate text-sm font-medium text-gray-900" title={page.url}>
                            {page.url}
                          </div>
                        </TableCell>
                        <TableCell className="py-1.5">
                          <Badge
                            variant="outline"
                            className={pageLedgerStatusBadgeClass(page.status)}
                          >
                            {pageLedgerStatusLabel(page.status)}
                          </Badge>
                        </TableCell>
                        <TableCell className="py-1.5">{page.attempt ?? 0}</TableCell>
                        <TableCell className="max-w-[280px] py-1.5">
                          <div className="truncate text-sm text-gray-600" title={page.reason ?? ""}>
                            {page.reason ?? "-"}
                          </div>
                        </TableCell>
                        <TableCell className="py-1.5 text-sm text-gray-600">
                          {formatEpochSeconds(page.last_dispatch_at, ianaTimeZone)}
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </div>

            {totalLedgerPages > PAGE_LEDGER_PAGE_SIZE ? (
              <div className="mt-2 flex items-center justify-between text-xs text-gray-500">
                <span>
                  Showing {(clampedLedgerPage - 1) * PAGE_LEDGER_PAGE_SIZE + 1}-
                  {Math.min(clampedLedgerPage * PAGE_LEDGER_PAGE_SIZE, totalLedgerPages)} of{" "}
                  {totalLedgerPages}
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7"
                    disabled={clampedLedgerPage <= 1}
                    onClick={() => setPageLedgerPage((prev) => Math.max(1, prev - 1))}
                  >
                    Previous
                  </Button>
                  <span>
                    Page {clampedLedgerPage} / {ledgerTotalPages}
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7"
                    disabled={clampedLedgerPage >= ledgerTotalPages}
                    onClick={() =>
                      setPageLedgerPage((prev) =>
                        Math.min(ledgerTotalPages, prev + 1)
                      )
                    }
                  >
                    Next
                  </Button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Completion chip shown when audit is actually completed or cancelled */}
        {activity === "Completed" && (
          <div className="pt-1">
            <div className="inline-flex items-center gap-2 rounded-full bg-green-100 px-3 py-1.5 text-sm font-medium text-green-700">
              <CheckCircle className="h-4 w-4" />
              {INSPECT_PROGRESS_COPY.completeChip}
            </div>
          </div>
        )}

        {/* Cancelled chip shown when audit is cancelled */}
        {isCancelled && (
          <div className="pt-1">
            <div className="inline-flex items-center gap-2 rounded-full bg-red-100 px-3 py-1.5 text-sm font-medium text-red-700">
              <Square className="h-4 w-4" />
              {INSPECT_PROGRESS_COPY.stoppedChip}
            </div>
          </div>
        )}
      </div>

      {/* Cancel Confirmation Dialog */}
      <AlertDialog open={showCancelDialog} onOpenChange={setShowCancelDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{INSPECT_PROGRESS_COPY.stopTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {INSPECT_PROGRESS_COPY.stopBody}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancelDialogClose}>
              {INSPECT_PROGRESS_COPY.keepRunning}
            </AlertDialogCancel>
            <AlertDialogAction 
              onClick={handleCancelConfirm}
              className="bg-red-600 hover:bg-red-700"
            >
              {INSPECT_PROGRESS_COPY.stopInspect}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

