/* eslint-disable react-refresh/only-export-components */
"use client"

import React from "react"
import { useNavigate, useParams } from "react-router-dom"
import { endOfDay, format, isValid, parseISO, startOfDay, subDays, subMonths } from "date-fns"
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts"
import { ArrowLeft, FileBarChart, ThumbsUp, AlertTriangle, EyeOff, Activity } from "lucide-react"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { AuditApiService, AnalyticsPresenceAudit } from "@/lib/audit-api"
import { ProjectsApi, Project } from "@/lib/api/projects-api"
import { cn } from "@/lib/utils"

type PresetRange = "7d" | "3m" | "6m" | "custom"

function normalizeDomainKey(raw: string): string {
  let s = String(raw ?? "").trim().toLowerCase()
  s = s.replace(/^https?:\/\//, "")
  s = s.replace(/\/+$/, "")
  return s
}

function projectCreatedTime(p: Project): number {
  const d = parseISO(String(p.created_date ?? ""))
  return isValid(d) ? d.getTime() : 0
}

/**
 * 1) Dedupe by project id (API can repeat rows).
 * 2) Collapse rows with same display name + same prod domain → one option (DB often has many IDs per site).
 *    Winner: latest created_date, then highest id.
 * 3) Same name but no domain: keep separate per id so unrelated projects are not merged.
 */
function uniqueProjectOptions(projects: Project[]): Array<{ id: number; label: string }> {
  const byId = new Map<number, Project>()
  for (const p of projects) {
    const id = Number(p.id)
    if (!Number.isFinite(id) || id <= 0) continue
    if (!byId.has(id)) byId.set(id, p)
  }
  const list = [...byId.values()]
  const baseName = (p: Project) => (p.title ?? p.project_name ?? `Project ${p.id}`).trim()
  const norm = (s: string) => s.toLowerCase()

  const groupKey = (p: Project) => {
    const name = norm(baseName(p))
    const dom = normalizeDomainKey(p.project_domain_url ?? "")
    if (dom) return `${name}||${dom}`
    return `${name}||__nodomain__||${p.id}`
  }

  const bestByGroup = new Map<string, Project>()
  for (const p of list) {
    const k = groupKey(p)
    const cur = bestByGroup.get(k)
    if (!cur) {
      bestByGroup.set(k, p)
      continue
    }
    const tNew = projectCreatedTime(p)
    const tOld = projectCreatedTime(cur)
    if (tNew > tOld || (tNew === tOld && Number(p.id) > Number(cur.id))) {
      bestByGroup.set(k, p)
    }
  }

  const merged = [...bestByGroup.values()]
  const rows = merged.map((p) => {
    const name = baseName(p)
    const raw = String(p.project_domain_url ?? "").trim()
    const displayDomain = raw
      ? raw.replace(/^https?:\/\//i, "").replace(/\/+$/, "")
      : ""
    const label = displayDomain ? `${name} · ${displayDomain}` : name
    return { id: Number(p.id), label }
  })
  const labelCount = new Map<string, number>()
  for (const r of rows) {
    labelCount.set(r.label, (labelCount.get(r.label) ?? 0) + 1)
  }
  return rows
    .map((r) =>
      (labelCount.get(r.label) ?? 0) > 1 ? { ...r, label: `${r.label} (#${r.id})` } : r
    )
    .sort((a, b) => a.label.localeCompare(b.label, undefined, { sensitivity: "base" }))
}

function toDate(value: string | undefined): Date | null {
  if (!value) return null
  const d = parseISO(value)
  return isValid(d) ? d : null
}

function safeNumber(v: unknown): number {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v))
}

function pctChange(current: number, previous: number): number | null {
  if (!Number.isFinite(current) || !Number.isFinite(previous)) return null
  if (previous === 0) return current === 0 ? 0 : null
  return ((current - previous) / previous) * 100
}

function withinRange(d: Date, start: Date, end: Date) {
  return d.getTime() >= start.getTime() && d.getTime() <= end.getTime()
}

function buildChartRows(audits: AnalyticsPresenceAudit[]) {
  // Sort ascending by date for charting.
  const sorted = [...audits].sort((a, b) => {
    const da = toDate(a.created_date)?.getTime() ?? 0
    const db = toDate(b.created_date)?.getTime() ?? 0
    return da - db
  })

  return sorted.map((a) => {
    const d = toDate(a.created_date)
    return {
      dateLabel: d ? format(d, "dd MMM") : "—",
      iso: d ? d.toISOString() : "",
      ts: d ? d.getTime() : 0,
      health: safeNumber(a.health_score),
      pass: safeNumber(a.passed_scenarios),
      warn: safeNumber(a.warning_scenarios),
      fail: safeNumber(a.failed_scenarios),
      total: safeNumber(a.total_scenarios),
      overall_status: String(a.overall_status ?? ""),
      auditId: a.id,
    }
  })
}

function summarize(audits: AnalyticsPresenceAudit[]) {
  if (audits.length === 0) {
    return {
      latestHealth: 0,
      avgHealth: 0,
      latestPass: 0,
      latestWarn: 0,
      latestFail: 0,
      latestTotal: 0,
    }
  }

  const sorted = [...audits].sort((a, b) => {
    const da = toDate(a.created_date)?.getTime() ?? 0
    const db = toDate(b.created_date)?.getTime() ?? 0
    return db - da
  })
  const latest = sorted[0]
  const avgHealth =
    audits.reduce((acc, a) => acc + safeNumber(a.health_score), 0) / Math.max(1, audits.length)

  return {
    latestHealth: safeNumber(latest.health_score),
    avgHealth: Math.round(avgHealth),
    latestPass: safeNumber(latest.passed_scenarios),
    latestWarn: safeNumber(latest.warning_scenarios),
    latestFail: safeNumber(latest.failed_scenarios),
    latestTotal: safeNumber(latest.total_scenarios),
  }
}

export default function AuditTrendsPage() {
  const navigate = useNavigate()
  const { projectId } = useParams()
  const [projects, setProjects] = React.useState<Project[]>([])
  const selectedProjectId = React.useMemo(() => {
    if (projectId == null || projectId === "") return null
    const n = Number(projectId)
    return Number.isFinite(n) && n > 0 ? n : null
  }, [projectId])

  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState<string | null>(null)
  const [projectName, setProjectName] = React.useState<string>("")
  const [projectWebsite, setProjectWebsite] = React.useState<string>("")
  const [allAudits, setAllAudits] = React.useState<AnalyticsPresenceAudit[]>([])

  const [preset, setPreset] = React.useState<PresetRange>("3m")
  const [customStart, setCustomStart] = React.useState<string>("")
  const [customEnd, setCustomEnd] = React.useState<string>("")

  React.useEffect(() => {
    let cancelled = false
    const loadProjects = async () => {
      try {
        const list = await ProjectsApi.getProjects()
        if (cancelled) return
        setProjects(Array.isArray(list) ? list : [])
      } catch {
        if (!cancelled) setProjects([])
      }
    }
    loadProjects()
    return () => {
      cancelled = true
    }
  }, [])

  React.useEffect(() => {
    let cancelled = false
    const loadAudits = async () => {
      if (selectedProjectId == null) {
        setProjectName("")
        setProjectWebsite("")
        setAllAudits([])
        setLoading(false)
        setError(null)
        return
      }
      try {
        setLoading(true)
        setError(null)
        // Fetch project website (prod URL) for header display
        try {
          const proj = await ProjectsApi.getProjectById(selectedProjectId)
          if (!cancelled) {
            const raw = String((proj as any)?.project_domain_url ?? "").trim()
            let website = ""
            if (raw) {
              website = raw.startsWith("http") ? raw : `https://${raw}`
            }
            setProjectWebsite(website)
          }
        } catch {
          if (!cancelled) setProjectWebsite("")
        }
        // Backend default is 50; trends need full history (API max 500).
        const res = await AuditApiService.getProjectAudits(selectedProjectId, { limit: 500 })
        if (cancelled) return
        setProjectName(res.project_name ?? `Project ${selectedProjectId}`)
        setAllAudits(Array.isArray(res.audits) ? res.audits : [])
      } catch (e: any) {
        if (cancelled) return
        setError(e?.message ?? "Failed to load periodic report.")
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    loadAudits()
    return () => {
      cancelled = true
    }
  }, [selectedProjectId])

  const handleProjectSelect = React.useCallback(
    (v: string) => {
      if (v === "__none__") {
        navigate("/audit-trends", { replace: true })
        return
      }
      const n = Number(v)
      if (Number.isFinite(n) && n > 0) navigate(`/audit-trends/${n}`, { replace: true })
    },
    [navigate]
  )

  const { start, end } = React.useMemo(() => {
    const now = new Date()
    if (preset === "7d") return { start: subDays(now, 7), end: now }
    if (preset === "3m") return { start: subMonths(now, 3), end: now }
    if (preset === "6m") return { start: subMonths(now, 6), end: now }
    const sRaw = toDate(customStart) ?? subMonths(now, 3)
    const eRaw = toDate(customEnd) ?? now
    // Include the full days the user selected (otherwise end date excludes audits later that same day).
    let s = startOfDay(sRaw)
    let e = endOfDay(eRaw)
    // Inverted custom window → swap so charts never use a nonsense range.
    if (s.getTime() > e.getTime()) {
      s = startOfDay(eRaw)
      e = endOfDay(sRaw)
    }
    return { start: s, end: e }
  }, [preset, customStart, customEnd])

  const { currentAudits, previousAudits } = React.useMemo(() => {
    const current = allAudits.filter((a) => {
      const d = toDate(a.created_date)
      return d ? withinRange(d, start, end) : false
    })
    return { currentAudits: current, previousAudits: [] as AnalyticsPresenceAudit[] }
  }, [allAudits, start, end])

  const currentSummary = React.useMemo(() => summarize(currentAudits), [currentAudits])
  const previousSummary = React.useMemo(() => summarize(previousAudits), [previousAudits])

  const chartRows = React.useMemo(() => buildChartRows(currentAudits), [currentAudits])
  const johariVariance = React.useMemo(() => {
    if (chartRows.length < 2) {
      return {
        hasEnoughInRange: false,
        healthyPct: null as number | null,
        inconsistentPct: null as number | null,
        blindSpotPct: null as number | null,
        first: { healthy: null as number | null, inconsistent: null as number | null, blindSpot: null as number | null },
        last: { healthy: null as number | null, inconsistent: null as number | null, blindSpot: null as number | null },
      }
    }
    const first = chartRows[0] as any
    const last = chartRows[chartRows.length - 1] as any
    const firstHealthy = Number(first?.pass ?? 0)
    const firstInconsistent = Number(first?.warn ?? 0)
    const firstBlindSpot = Number(first?.fail ?? 0)
    const lastHealthy = Number(last?.pass ?? 0)
    const lastInconsistent = Number(last?.warn ?? 0)
    const lastBlindSpot = Number(last?.fail ?? 0)
    return {
      hasEnoughInRange: true,
      healthyPct: pctChange(lastHealthy, firstHealthy),
      inconsistentPct: pctChange(lastInconsistent, firstInconsistent),
      blindSpotPct: pctChange(lastBlindSpot, firstBlindSpot),
      first: { healthy: firstHealthy, inconsistent: firstInconsistent, blindSpot: firstBlindSpot },
      last: { healthy: lastHealthy, inconsistent: lastInconsistent, blindSpot: lastBlindSpot },
    }
  }, [chartRows])

  const formatVariance = React.useCallback(
    (args: {
      pct: number | null
      first: number | null
      last: number | null
      /** If true, lower is better (WARN/FAIL). */
      lowerIsBetter?: boolean
    }) => {
      const { pct, first, last } = args
      if (first == null || last == null) return "—"

      // If starting point is 0 and we moved away from 0, % is not meaningful.
      if (first === 0 && last !== 0) {
        const diff = last - first
        return `${diff >= 0 ? "+" : ""}${diff} (from 0)`
      }

      if (pct == null || !Number.isFinite(pct)) return "—"
      const r = Math.round(pct)
      if (r === 0) return "No change"
      const abs = Math.abs(r)
      const lib = Boolean(args.lowerIsBetter)
      // For lower-is-better metrics, decreasing is an improvement.
      if (lib) {
        return r < 0 ? `Improved ${abs}%` : `Worse ${abs}%`
      }
      // For higher-is-better metrics, increasing is an improvement.
      return r > 0 ? `Improved ${abs}%` : `Dropped ${abs}%`
    },
    []
  )
  const johariTrendRows = React.useMemo(() => {
    if (chartRows.length === 0) return []
    return chartRows.map((r: any) => ({
      ...r,
      // Johari counts per audit
      healthy: Number(r.pass ?? 0),
      inconsistent: Number(r.warn ?? 0),
      blindSpot: Number(r.fail ?? 0),
    }))
  }, [chartRows])
  const johariYAxis = React.useMemo(() => {
    if (johariTrendRows.length === 0) return { domainMin: 0, domainTop: 100, ticks: [0, 25, 50, 75, 100] }

    const maxV = (johariTrendRows as any[]).reduce((m, r) => {
      return Math.max(m, Number(r.healthy ?? 0), Number(r.inconsistent ?? 0), Number(r.blindSpot ?? 0))
    }, 0)

    // Dynamic axis so close counts remain visually separable.
    // Keep a nice, predictable step based on scale.
    let step = 25
    if (maxV <= 10) step = 1
    else if (maxV <= 25) step = 5
    else if (maxV <= 60) step = 10
    const top = Math.max(step * 4, Math.ceil(maxV / step) * step)
    const ticks: number[] = []
    for (let t = 0; t <= top; t += step) ticks.push(t)
    return { domainMin: 0, domainTop: top, ticks }
  }, [johariTrendRows])

  const hasProject = selectedProjectId != null
  const projectOptions = React.useMemo(() => {
    const opts = uniqueProjectOptions(projects)
    if (selectedProjectId == null) return opts
    if (opts.some((o) => o.id === selectedProjectId)) return opts
    // Deep-linked id may have been collapsed by name+domain dedupe — keep it selectable.
    const fromList = projects.find((p) => Number(p.id) === selectedProjectId)
    const label =
      (fromList && (fromList.title || fromList.project_name)) ||
      projectName ||
      `Project ${selectedProjectId}`
    return [{ id: selectedProjectId, label: String(label) }, ...opts]
  }, [projects, selectedProjectId, projectName])

  const metricCardClass =
    "h-[106px] w-[213px] shrink-0 overflow-hidden rounded-lg border border-gray-200 bg-white p-0 shadow-md hover:translate-y-0 hover:border-gray-200 hover:shadow-md"

  return (
    <div className="flex min-h-0 flex-col p-4 md:p-8">
      <div className="shrink-0 space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => navigate(-1)}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back
          </Button>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl md:text-2xl font-bold tracking-tight flex items-center gap-2">
                <FileBarChart className="h-6 w-6 shrink-0 text-muted-foreground" aria-hidden />
                Periodic Analysis
              </h2>
            </div>
            <p className="text-sm text-gray-600">
              {(() => {
                if (!hasProject) {
                  return "Select a project to view trends, or open Periodic Analysis from Audit Results."
                }
                if (loading) return "Loading periodic analysis…"
                if (projectWebsite) {
                  return (
                        <a
                          href={projectWebsite}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="font-mono text-blue-600 hover:text-blue-800 hover:underline break-all"
                          title={projectWebsite}
                        >
                          {projectWebsite}
                        </a>
                  )
                }
                return projectName ?? "—"
              })()}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label htmlFor="audit-trends-project" className="sr-only">
              Project
            </label>
            <select
              id="audit-trends-project"
              className="h-9 max-w-[min(100vw-2rem,22rem)] rounded-md border border-gray-200 bg-white px-3 text-sm"
              value={selectedProjectId != null ? String(selectedProjectId) : "__none__"}
              onChange={(e) => handleProjectSelect(e.target.value)}
            >
              <option value="__none__">Select a project…</option>
              {projectOptions.map((o) => (
                <option key={o.id} value={String(o.id)}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {hasProject ? (
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-gray-200 bg-white p-2">
            <div className="flex items-center gap-2 rounded-lg border bg-white p-1">
              {(
                [
                  { id: "7d", label: "7 days" },
                  { id: "3m", label: "3 months" },
                  { id: "6m", label: "6 months" },
                  { id: "custom", label: "Custom" },
                ] as const
              ).map((o) => (
                <Button
                  key={o.id}
                  size="sm"
                  variant={preset === o.id ? "default" : "ghost"}
                  onClick={() => setPreset(o.id)}
                >
                  {o.label}
                </Button>
              ))}
            </div>

            {preset === "custom" && (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="date"
                  className="h-9 rounded-md border border-gray-200 bg-white px-3 text-sm"
                  value={customStart}
                  onChange={(e) => setCustomStart(e.target.value)}
                />
                <span className="text-sm text-gray-500">to</span>
                <input
                  type="date"
                  className="h-9 rounded-md border border-gray-200 bg-white px-3 text-sm"
                  value={customEnd}
                  onChange={(e) => setCustomEnd(e.target.value)}
                />
              </div>
            )}

          </div>
        ) : null}
      </div>

      <div className="mt-6 min-h-[12rem] max-h-[calc(100dvh-13rem)] flex-1 overflow-y-auto overscroll-y-contain space-y-4 pr-1 pb-8">
        {!hasProject ? (
          <div className="flex min-h-[12rem] items-center justify-center rounded-lg border border-dashed border-gray-200 bg-muted/20 px-4 py-10">
            <p className="text-center text-sm text-gray-500">
              Choose a project above, or open a project’s Audit Results and click “Periodic Analysis”.
            </p>
          </div>
        ) : null}

        {hasProject && loading ? (
          <div className="flex items-center justify-center py-16 text-sm text-gray-600">Loading periodic report…</div>
        ) : null}

        {hasProject && !loading && error ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Could not load report</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-red-600">{error}</CardContent>
          </Card>
        ) : null}

        {hasProject && !loading && !error ? (
          <>
      <div className="flex flex-wrap gap-3">
        <Card className={metricCardClass}>
          <CardContent className="flex h-full flex-col justify-between p-2.5 pt-2">
            <div className="flex items-start justify-between gap-2">
              <CardTitle className="text-[13px] font-bold leading-tight text-black">Latest health score</CardTitle>
              <div
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 border-purple-500 bg-white"
                aria-hidden
              >
                <Activity className="h-3.5 w-3.5 text-purple-600" strokeWidth={2.25} />
              </div>
            </div>
            <div className="text-[22px] font-bold leading-none tabular-nums text-black">{currentSummary.latestHealth}%</div>
            <div className="min-h-0 space-y-0.5 text-[10px] leading-tight text-gray-500">
              <div>
                Range: {format(start, "dd MMM yyyy")} – {format(end, "dd MMM yyyy")}
              </div>
              <div>Audits in range: {currentAudits.length}</div>
              {currentAudits.length === 0 ? <div className="text-amber-700">No audits in this range.</div> : null}
            </div>
          </CardContent>
        </Card>

        <Card className={metricCardClass}>
          <CardContent className="flex h-full flex-col justify-between p-2.5 pt-2">
            <div className="flex items-start justify-between gap-2">
              <CardTitle className="text-[13px] font-bold leading-tight text-black">Accurate</CardTitle>
              <div
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 bg-white",
                  !johariVariance.hasEnoughInRange ? "border-gray-300" : "border-[#1a9b4b]"
                )}
                aria-hidden
              >
                <ThumbsUp
                  className={cn(
                    "h-3.5 w-3.5",
                    !johariVariance.hasEnoughInRange ? "text-gray-400" : "text-[#1a9b4b]"
                  )}
                  strokeWidth={2.25}
                />
              </div>
            </div>
            <div
              className={cn(
                "line-clamp-2 min-h-[2.25rem] text-[15px] font-bold leading-tight tabular-nums",
                (() => {
                  if (!johariVariance.hasEnoughInRange) return "text-gray-500"
                  const healthyUp =
                    (johariVariance.healthyPct ?? 0) >= 0 ||
                    (johariVariance.first.healthy === 0 &&
                      (johariVariance.last.healthy ?? 0) > 0)
                  return healthyUp ? "text-[#16a34a]" : "text-[#dc2626]"
                })()
              )}
              title={
                johariVariance.hasEnoughInRange
                  ? "Change from first audit in range to last audit in range"
                  : "Need 2+ audits inside the selected range"
              }
            >
              {johariVariance.hasEnoughInRange
                ? formatVariance({
                    pct: johariVariance.healthyPct,
                    first: johariVariance.first.healthy,
                    last: johariVariance.last.healthy,
                  })
                : "Need 2+ audits"}
            </div>
            <div className="text-[10px] leading-tight text-gray-500">
              {johariVariance.hasEnoughInRange && johariVariance.first.healthy != null && johariVariance.last.healthy != null
                ? `PASS ${johariVariance.first.healthy} → ${johariVariance.last.healthy} (first → last)`
                : "Based on the selected date range"}
            </div>
          </CardContent>
        </Card>

        <Card className={metricCardClass}>
          <CardContent className="flex h-full flex-col justify-between p-2.5 pt-2">
            <div className="flex items-start justify-between gap-2">
              <CardTitle className="text-[13px] font-bold leading-tight text-black">Mistracked</CardTitle>
              <div
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 bg-white",
                  !johariVariance.hasEnoughInRange ? "border-gray-300" : "border-[#f39c12]"
                )}
                aria-hidden
              >
                <AlertTriangle
                  className={cn(
                    "h-3.5 w-3.5",
                    !johariVariance.hasEnoughInRange ? "text-gray-400" : "text-[#f39c12]"
                  )}
                  strokeWidth={2.25}
                />
              </div>
            </div>
            <div
              className={cn(
                "line-clamp-2 min-h-[2.25rem] text-[15px] font-bold leading-tight tabular-nums",
                (() => {
                  if (!johariVariance.hasEnoughInRange) return "text-gray-500"
                  return (johariVariance.inconsistentPct ?? 0) <= 0
                    ? "text-[#16a34a]"
                    : "text-[#dc2626]"
                })()
              )}
              title={
                johariVariance.hasEnoughInRange
                  ? "Change from first audit in range to last audit in range (lower is better)"
                  : "Need 2+ audits inside the selected range"
              }
            >
              {johariVariance.hasEnoughInRange
                ? formatVariance({
                    pct: johariVariance.inconsistentPct,
                    first: johariVariance.first.inconsistent,
                    last: johariVariance.last.inconsistent,
                    lowerIsBetter: true,
                  })
                : "Need 2+ audits"}
            </div>
            <div className="text-[10px] leading-tight text-gray-500">
              {johariVariance.hasEnoughInRange &&
              johariVariance.first.inconsistent != null &&
              johariVariance.last.inconsistent != null
                ? `WARN ${johariVariance.first.inconsistent} → ${johariVariance.last.inconsistent} (lower is better)`
                : "Based on the selected date range"}
            </div>
          </CardContent>
        </Card>

        <Card className={metricCardClass}>
          <CardContent className="flex h-full flex-col justify-between p-2.5 pt-2">
            <div className="flex items-start justify-between gap-2">
              <CardTitle className="text-[13px] font-bold leading-tight text-black">Dark Data</CardTitle>
              <div
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 bg-white",
                  !johariVariance.hasEnoughInRange ? "border-gray-300" : "border-[#d93025]"
                )}
                aria-hidden
              >
                <EyeOff
                  className={cn(
                    "h-3.5 w-3.5",
                    !johariVariance.hasEnoughInRange ? "text-gray-400" : "text-[#d93025]"
                  )}
                  strokeWidth={2.25}
                />
              </div>
            </div>
            <div
              className={cn(
                "line-clamp-2 min-h-[2.25rem] text-[15px] font-bold leading-tight tabular-nums",
                (() => {
                  if (!johariVariance.hasEnoughInRange) return "text-gray-500"
                  return (johariVariance.blindSpotPct ?? 0) <= 0
                    ? "text-[#16a34a]"
                    : "text-amber-600"
                })()
              )}
              title={
                johariVariance.hasEnoughInRange
                  ? "Change from first audit in range to last audit in range (lower is better)"
                  : "Need 2+ audits inside the selected range"
              }
            >
              {johariVariance.hasEnoughInRange
                ? formatVariance({
                    pct: johariVariance.blindSpotPct,
                    first: johariVariance.first.blindSpot,
                    last: johariVariance.last.blindSpot,
                    lowerIsBetter: true,
                  })
                : "Need 2+ audits"}
            </div>
            <div className="text-[10px] leading-tight text-gray-500">
              {johariVariance.hasEnoughInRange && johariVariance.first.blindSpot != null && johariVariance.last.blindSpot != null
                ? `FAIL ${johariVariance.first.blindSpot} → ${johariVariance.last.blindSpot} (lower is better)`
                : "Based on the selected date range"}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Health score trend</CardTitle>
          </CardHeader>
          <CardContent className="h-[320px]">
            {chartRows.length === 0 ? (
              <div className="h-full flex items-center justify-center text-sm text-gray-500">
                No data for selected range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartRows}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    dataKey="ts"
                    type="number"
                    scale="time"
                    domain={["dataMin", "dataMax"]}
                    tickMargin={8}
                    tickFormatter={(v: any) => {
                      const n = Number(v)
                      return Number.isFinite(n) ? format(new Date(n), "dd MMM") : "—"
                    }}
                  />
                  <YAxis domain={[0, 100]} tickMargin={8} />
                  <Tooltip
                    formatter={(v: any) => [`${v}%`, "Health score"]}
                    labelFormatter={(_, payload) => {
                      const p = payload?.[0]?.payload
                      if (p?.iso) return format(new Date(p.iso), "dd MMM yyyy, HH:mm")
                      const n = Number(p?.ts)
                      return Number.isFinite(n) ? format(new Date(n), "dd MMM yyyy, HH:mm") : "—"
                    }}
                  />
                  <Line type="monotone" dataKey="health" stroke="#2563eb" strokeWidth={2} dot />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Trend (counts)</CardTitle>
          </CardHeader>
          <CardContent className="h-[320px]">
            {johariTrendRows.length === 0 ? (
              <div className="h-full flex items-center justify-center text-sm text-gray-500">
                No data for selected range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={johariTrendRows}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    dataKey="ts"
                    type="number"
                    scale="time"
                    domain={["dataMin", "dataMax"]}
                    tickMargin={8}
                    tickFormatter={(v: any) => {
                      const n = Number(v)
                      return Number.isFinite(n) ? format(new Date(n), "dd MMM") : "—"
                    }}
                  />
                  <YAxis
                    tickMargin={8}
                    domain={[johariYAxis.domainMin, johariYAxis.domainTop]}
                    ticks={johariYAxis.ticks}
                    allowDecimals={false}
                  />
                  <Tooltip
                    cursor={false}
                    formatter={(v: any, name: any) => [Number(v), String(name ?? "")]}
                    labelFormatter={(_, payload) => {
                      const p = payload?.[0]?.payload
                      if (p?.iso) return format(new Date(p.iso), "dd MMM yyyy, HH:mm")
                      const n = Number(p?.ts)
                      return Number.isFinite(n) ? format(new Date(n), "dd MMM yyyy, HH:mm") : "—"
                    }}
                  />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="healthy"
                    stroke="#16a34a"
                    strokeWidth={2}
                    dot
                    name="Accurate"
                  />
                  <Line
                    type="monotone"
                    dataKey="inconsistent"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    dot
                    name="Mistracked"
                  />
                  <Line
                    type="monotone"
                    dataKey="blindSpot"
                    stroke="#dc2626"
                    strokeWidth={2}
                    dot
                    name="Dark Data"
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

          </>
        ) : null}
      </div>
    </div>
  )
}

