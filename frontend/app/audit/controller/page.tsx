"use client"

import { useEffect, useMemo, useState } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useToast } from "@/components/ui/use-toast"
import { AuditApiService, AuditSchedule } from "@/lib/audit-api"
import { asString } from "@/lib/as-string"
import {
  resolveReAuditDialogTypesFromProject,
  scheduleAuditTypeSelectOptions,
} from "@/lib/audit-reaudit-dialog-types"
import { CalendarDays, Clock, XCircle, CheckCircle, ArrowLeft } from "lucide-react"
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"

type ScheduleFilter = "all" | "active" | "inactive"

function inferAuditTypeFromTool(toolRaw: string): "launch" | "aep_websdk" | "gtm" {
  const tool = asString(toolRaw).toLowerCase()
  if (tool.includes("google tag manager") || tool === "gtm") return "gtm"
  if (tool.includes("web sdk") || tool.includes("aep")) return "aep_websdk"
  return "launch"
}

function isNoAnalyticsTool(toolRaw: string): boolean {
  return asString(toolRaw).toLowerCase().includes("no analytics")
}

function parseBackendDateTime(value?: string | null): Date | null {
  if (!value) return null
  // Backend may return timezone-naive ISO strings. Treat those as UTC
  // so dashboard-selected schedule times are displayed consistently.
  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/.test(value)
  const normalized = hasTimezone ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return null
  return date
}

function formatControllerDateTime(value?: string | null): string {
  if (!value) return "--"
  const date = parseBackendDateTime(value)
  if (!date) return "--"
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  })
}

function nowLocalDateTimeInput(): string {
  const now = new Date()
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 16)
}

function isPastDateTimeInput(value: string): boolean {
  if (!value) return false
  return new Date(value).getTime() < Date.now()
}

function getScheduleTimingLabel(schedule: AuditSchedule): string {
  if (schedule.schedule_type === "interval_days") {
    return `Next run: ${formatControllerDateTime(schedule.next_run_at ?? schedule.run_at)}`
  }
  if (schedule.last_run_at) {
    return `Ran at: ${formatControllerDateTime(schedule.last_run_at)}`
  }
  return `Scheduled at: ${formatControllerDateTime(schedule.run_at ?? schedule.next_run_at)}`
}

function formatStatusLabel(schedule: AuditSchedule): string {
  const normalized = (asString(schedule.last_status) || "scheduled").toLowerCase()

  // If user stops a schedule, backend currently marks it inactive while last_status
  // may still stay as "scheduled". Show a clearer status in UI.
  if (!schedule.is_active && !schedule.last_run_at && normalized === "scheduled") {
    return "Cancelled"
  }

  if (!normalized) return "Scheduled"
  if (["running", "triggered", "manual_triggered"].includes(normalized)) return "Running"
  return normalized.charAt(0).toUpperCase() + normalized.slice(1)
}

export default function AuditControllerPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { toast } = useToast()

  const projectId = Number(searchParams.get("projectId") ?? "0")
  const projectName = searchParams.get("projectName") ?? "Project"
  const initialTargetUrl = searchParams.get("targetUrl") ?? ""
  const analyticsTool = searchParams.get("analyticsTool") ?? ""
  const noAnalytics = isNoAnalyticsTool(analyticsTool)

  const [targetUrl, setTargetUrl] = useState<string>(initialTargetUrl)
  const [scheduleType, setScheduleType] = useState<"once" | "interval_days">("once")
  const [runAt, setRunAt] = useState<string>("")
  const [intervalDays, setIntervalDays] = useState<number>(7)
  const [auditType, setAuditType] = useState<string>(inferAuditTypeFromTool(analyticsTool))
  const [targetUrlsText, setTargetUrlsText] = useState<string>("")
  const [hasEditedTargetUrls, setHasEditedTargetUrls] = useState<boolean>(false)
  const [runAtError, setRunAtError] = useState<string>("")
  const [scheduleFilter, setScheduleFilter] = useState<ScheduleFilter>("all")
  const [schedules, setSchedules] = useState<AuditSchedule[]>([])
  const [summarySchedules, setSummarySchedules] = useState<AuditSchedule[]>([])
  const [page, setPage] = useState<number>(1)
  const [pageSize] = useState<number>(10)
  const [totalPages, setTotalPages] = useState<number>(1)
  const [totalCount, setTotalCount] = useState<number>(0)
  const [isLoading, setIsLoading] = useState<boolean>(false)
  const [isSaving, setIsSaving] = useState<boolean>(false)
  const [detectedTypesRevision, setDetectedTypesRevision] = useState(0)

  const invalidProject = !Number.isFinite(projectId) || projectId <= 0

  const scheduleAuditTypeOptions = useMemo(() => {
    if (invalidProject) {
      return scheduleAuditTypeSelectOptions(["adobe_launch", "aep_websdk", "gtm"])
    }
    const { resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
      id: projectId,
      project_analytics_tool: analyticsTool,
    })
    return scheduleAuditTypeSelectOptions(resolvedAllowedTypes)
  }, [invalidProject, projectId, analyticsTool, detectedTypesRevision])

  useEffect(() => {
    const onDetectedUpdate = () => setDetectedTypesRevision((n) => n + 1)
    window.addEventListener("detected_audit_types_updated", onDetectedUpdate)
    return () => window.removeEventListener("detected_audit_types_updated", onDetectedUpdate)
  }, [])

  useEffect(() => {
    const allowedValues = scheduleAuditTypeOptions.map((o) => o.value)
    if (allowedValues.length === 0) return
    if (!allowedValues.includes(auditType)) {
      setAuditType(allowedValues[0])
    }
  }, [scheduleAuditTypeOptions, auditType])

  // Approval gate: schedules mutate audit behavior — read-only viewers can
  // look but never create/run/stop (the backend 403s anyway; this keeps the
  // UI honest instead of surfacing "try again" errors).
  const isViewerUser = isViewerRole(getStoredUserRole())
  const disableCreate = useMemo(
    () => isViewerUser || noAnalytics || invalidProject || isSaving,
    [isViewerUser, noAnalytics, invalidProject, isSaving]
  )

  const withUrlScheme = (value: string): string => {
    const trimmed = asString(value)
    if (!trimmed) return ""
    return trimmed.startsWith("http://") || trimmed.startsWith("https://") ? trimmed : `https://${trimmed}`
  }

  const parseTargetUrls = (): string[] => {
    const parsed = targetUrlsText
      .split(/[\n,]/)
      .map((u) => u.trim())
      .filter(Boolean)
      .map(withUrlScheme)
    return Array.from(new Set(parsed)).slice(0, 25)
  }

  const matchesTargetDomain = (urlValue: string): boolean => {
    try {
      const root = new URL(targetUrl.startsWith("http://") || targetUrl.startsWith("https://") ? targetUrl : `https://${targetUrl}`)
      const candidate = new URL(urlValue)
      return root.hostname.replace(/^www\./i, "") === candidate.hostname.replace(/^www\./i, "")
    } catch {
      return false
    }
  }

  const loadSchedules = async (nextPage: number = page, filter: ScheduleFilter = scheduleFilter) => {
    if (invalidProject) return
    const response = await AuditApiService.getProjectAuditSchedules(projectId, true, nextPage, pageSize, filter)
    setSchedules(response.schedules ?? [])
    setPage(response.page || nextPage)
    setTotalPages(response.total_pages || 1)
    setTotalCount(response.count ?? 0)
  }

  const loadScheduleSummary = async () => {
    if (invalidProject) return
    const response = await AuditApiService.getProjectAuditSchedules(projectId, true, 1, 200, "all")
    setSummarySchedules(response.schedules ?? [])
  }

  useEffect(() => {
    if (invalidProject) return
    setIsLoading(true)
    loadSchedules(1, "all")
      .then(() => loadScheduleSummary())
      .catch((error) => {
        console.error("Error loading audit controller schedules:", error)
        toast({
          title: "Failed to load schedules",
          description: "Unable to load audit controller schedule details.",
          variant: "destructive",
        })
      })
      .finally(() => setIsLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  useEffect(() => {
    // Reset text when switching projects so fresh auto-fill can apply.
    setTargetUrlsText("")
    setHasEditedTargetUrls(false)
  }, [projectId])

  useEffect(() => {
    if (hasEditedTargetUrls) return
    if (targetUrlsText.trim()) return

    let isCancelled = false

    const applyAutoFill = async () => {
      // Priority 1: Latest schedule with URL list.
      const latestScheduleWithUrlList = [...summarySchedules]
        .sort((a, b) => Number(b.id ?? 0) - Number(a.id ?? 0))
        .find((schedule) => Array.isArray(schedule.target_urls) && schedule.target_urls.length > 0)

      if (latestScheduleWithUrlList && Array.isArray(latestScheduleWithUrlList.target_urls)) {
        const normalized = Array.from(
          new Set(latestScheduleWithUrlList.target_urls.map((u) => withUrlScheme(asString(u))).filter(Boolean))
        ).slice(0, 25)
        if (!isCancelled && normalized.length > 0) {
          setTargetUrlsText(normalized.join("\n"))
          return
        }
      }

      // Priority 2: Latest audit's requested_urls.
      try {
        const projectAudits = await AuditApiService.getProjectAudits(projectId, { limit: 5, offset: 0 })
        const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
        const latestWithSession = audits.find((a: any) => !!a?.audit_session_id)
        const latestSessionId = latestWithSession?.audit_session_id
        if (latestSessionId) {
          const latestAudit = await AuditApiService.getAuditBySessionId(latestSessionId)
          const requestedUrlsRaw = Array.isArray((latestAudit as any)?.technical_details?.requested_urls)
            ? (latestAudit as any).technical_details.requested_urls
            : []
          const requestedUrls = Array.from(
            new Set(requestedUrlsRaw.map((u: unknown) => withUrlScheme(asString(u))).filter(Boolean))
          ).slice(0, 25)
          if (!isCancelled && requestedUrls.length > 0) {
            setTargetUrlsText(requestedUrls.join("\n"))
            return
          }
        }
      } catch {
        // Silent fallback: base project URL.
      }

      // Priority 3: Base project URL fallback.
      const fallbackUrl = withUrlScheme(targetUrl)
      if (!isCancelled && fallbackUrl) {
        setTargetUrlsText(fallbackUrl)
      }
    }

    void applyAutoFill()
    return () => {
      isCancelled = true
    }
  }, [summarySchedules, targetUrl, hasEditedTargetUrls, targetUrlsText, projectId])

  const handleCreateSchedule = async () => {
    if (invalidProject) {
      toast({ title: "Invalid project", description: "Missing project context.", variant: "destructive" })
      return
    }
    if (noAnalytics) {
      toast({ title: "Controller unavailable", description: "No analytics implementation detected for this site.", variant: "destructive" })
      return
    }
    if (!targetUrl.trim()) {
      toast({ title: "Target URL required", description: "Please provide a target URL.", variant: "destructive" })
      return
    }
    const parsedTargetUrls = parseTargetUrls()
    if (parsedTargetUrls.length === 0) {
      toast({ title: "URL list required", description: "Please provide at least one URL to audit.", variant: "destructive" })
      return
    }
    const invalidDomainUrl = parsedTargetUrls.find((u) => !matchesTargetDomain(u))
    if (invalidDomainUrl) {
      toast({
        title: "Invalid URL domain",
        description: "All URLs must belong to the same project domain.",
        variant: "destructive",
      })
      return
    }
    if (scheduleType === "once" && !runAt) {
      toast({ title: "Date and time required", description: "Please choose date and time for a one-time schedule.", variant: "destructive" })
      return
    }
    if (runAt && isPastDateTimeInput(runAt)) {
      setRunAtError("Past time is not allowed.")
      toast({ title: "Invalid date/time", description: "Schedule time cannot be in the past.", variant: "destructive" })
      return
    }
    if (scheduleType === "interval_days" && (!intervalDays || intervalDays < 1)) {
      toast({ title: "Invalid interval", description: "Interval days must be at least 1.", variant: "destructive" })
      return
    }

    try {
      setIsSaving(true)
      await AuditApiService.createAuditSchedule({
        project_id: projectId,
        target_url: targetUrl.trim(),
        target_urls: parsedTargetUrls,
        audit_type: auditType,
        audit_depth: "single",
        schedule_type: scheduleType,
        run_at: runAt ? new Date(runAt).toISOString() : undefined,
        interval_days: scheduleType === "interval_days" ? intervalDays : undefined,
      })
      await loadSchedules(1, scheduleFilter)
      await loadScheduleSummary()
      toast({ title: "Schedule created", description: "Audit controller schedule created successfully." })
    } catch (error) {
      console.error("Error creating audit schedule:", error)
      toast({ title: "Failed to create schedule", description: "Please check the form and try again.", variant: "destructive" })
    } finally {
      setIsSaving(false)
    }
  }

  const handleRunScheduleNow = async (schedule: AuditSchedule) => {
    try {
      await AuditApiService.runAuditScheduleNow(schedule.id)
      await loadSchedules(page, scheduleFilter)
      await loadScheduleSummary()
      toast({ title: "Audit started", description: "Scheduled audit triggered successfully." })
    } catch (error) {
      console.error("Error triggering scheduled audit:", error)
      toast({ title: "Failed to trigger scheduled audit", description: "Please try again.", variant: "destructive" })
    }
  }

  const handleStopSchedule = async (schedule: AuditSchedule) => {
    try {
      await AuditApiService.updateAuditSchedule(schedule.id, { is_active: false })
      await loadSchedules(page, scheduleFilter)
      await loadScheduleSummary()
      toast({ title: "Schedule stopped", description: "Audit controller schedule has been stopped." })
    } catch (error) {
      console.error("Error stopping schedule:", error)
      toast({ title: "Failed to stop schedule", description: "Please try again.", variant: "destructive" })
    }
  }

  const handleFilterChange = async (value: ScheduleFilter) => {
    setScheduleFilter(value)
    setIsLoading(true)
    try {
      await loadSchedules(1, value)
    } finally {
      setIsLoading(false)
    }
  }

  const handlePageChange = async (nextPage: number) => {
    if (nextPage < 1 || nextPage > totalPages) return
    setIsLoading(true)
    try {
      await loadSchedules(nextPage, scheduleFilter)
    } finally {
      setIsLoading(false)
    }
  }

  const totalScheduleCount = summarySchedules.length
  const upcomingScheduleCount = summarySchedules.filter((schedule) => {
    if (!schedule.is_active) return false
    const nextRun = schedule.next_run_at || schedule.run_at
    if (!nextRun) return false
    const timestamp = parseBackendDateTime(nextRun)?.getTime() ?? Number.NaN
    return Number.isFinite(timestamp) && timestamp >= Date.now()
  }).length
  const completedScheduleCount = summarySchedules.filter((schedule) => {
    if (schedule.last_run_at) return true
    const lastStatus = asString(schedule.last_status).toLowerCase()
    return ["triggered", "manual_triggered", "completed"].includes(lastStatus)
  }).length
  const cancelledScheduleCount = summarySchedules.filter((schedule) => {
    const lastStatus = asString(schedule.last_status).toLowerCase()
    return (
      lastStatus === "cancelled" ||
      lastStatus === "stopped" ||
      (!schedule.is_active && !schedule.last_run_at && (lastStatus === "scheduled" || !lastStatus))
    )
  }).length

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="space-y-1">
        <Button variant="ghost" onClick={() => navigate("/audit")} className="mb-2 px-0">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Audit Dashboard
        </Button>
        <h2 className="text-xl md:text-2xl font-bold tracking-tight">Audit Scheduler</h2>
        <p className="text-sm text-muted-foreground">
          Schedule one-time or recurring audits for {projectName}.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-2">
        <Card className="cursor-pointer transition-all hover:shadow-md hover:border-t-4 hover:border-t-[#18a558] min-h-[118px]">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1">
            <CardTitle className="text-sm font-medium">Total Schedules</CardTitle>
            <CalendarDays className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{totalScheduleCount}</p>
          </CardContent>
        </Card>

        <Card className="cursor-pointer transition-all hover:shadow-md hover:border-t-4 hover:border-t-[#18a558] min-h-[118px]">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1">
            <CardTitle className="text-sm font-medium">Upcoming Schedules</CardTitle>
            <Clock className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{upcomingScheduleCount}</p>
          </CardContent>
        </Card>

        <Card className="cursor-pointer transition-all hover:shadow-md hover:border-t-4 hover:border-t-[#18a558] min-h-[118px]">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1">
            <CardTitle className="text-sm font-medium">Cancelled Schedules</CardTitle>
            <XCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{cancelledScheduleCount}</p>
          </CardContent>
        </Card>

        <Card className="cursor-pointer transition-all hover:shadow-md hover:border-t-4 hover:border-t-[#18a558] min-h-[118px]">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1">
            <CardTitle className="text-sm font-medium">Completed Schedules</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{completedScheduleCount}</p>
          </CardContent>
        </Card>
      </div>

      <div className="space-y-4">
        <div className="rounded-md border border-gray-200 bg-background overflow-hidden">
          <div className="border-b border-gray-200 px-4 py-3">
            <p className="text-sm font-semibold text-gray-900">Schedule Management</p>
            <p className="text-xs text-muted-foreground">
              Fill this form to create and manage your audit schedule.
            </p>
          </div>
          <div className="p-4 space-y-4">
            <p className="text-sm font-semibold text-gray-900">Create Schedule</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-sm font-medium">Target URL</label>
              <Input
                value={targetUrl}
                readOnly
                disabled
                placeholder="https://example.com"
                className="bg-muted text-muted-foreground cursor-not-allowed"
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Schedule Type</label>
              <select className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm" value={scheduleType} onChange={(e) => setScheduleType(e.target.value as "once" | "interval_days")}>
                <option value="once">One-time</option>
                <option value="interval_days">Recurring (days)</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Date & Time</label>
              <Input
                type="datetime-local"
                value={runAt}
                onChange={(e) => {
                  const next = e.target.value
                  if (next && isPastDateTimeInput(next)) {
                    setRunAtError("Past time is not allowed.")
                    return
                  }
                  setRunAtError("")
                  setRunAt(next)
                }}
                min={nowLocalDateTimeInput()}
                className={runAtError ? "border-red-500 focus-visible:ring-red-500" : ""}
              />
              {runAtError ? (
                <p className="text-xs text-red-600">{runAtError}</p>
              ) : (
                <p className="text-xs text-muted-foreground">Only current/future date-time can be selected.</p>
              )}
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Interval (days)</label>
              <Input type="number" min={1} value={intervalDays} onChange={(e) => setIntervalDays(Number(e.target.value))} disabled={scheduleType !== "interval_days"} />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Audit Type</label>
              <select
                className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                value={auditType}
                onChange={(e) => setAuditType(e.target.value)}
              >
                {scheduleAuditTypeOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1 md:col-span-2">
              <label className="text-sm font-medium">URL Audit List (max 25)</label>
              <textarea
                className="w-full min-h-[90px] rounded-md border border-input bg-muted px-3 py-2 text-sm text-muted-foreground cursor-not-allowed"
                value={targetUrlsText}
                readOnly
                placeholder={`https://example.com/page-1\nhttps://example.com/page-2`}
              />
              <p className="text-xs text-muted-foreground">
                Auto-filled from latest audited/scheduled URLs. Current count: {parseTargetUrls().length}/25
              </p>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => navigate("/audit")}>
              Close
            </Button>
            <Button onClick={handleCreateSchedule} disabled={disableCreate}>
              {isSaving ? "Saving..." : "Create Schedule"}
            </Button>
          </div>
          </div>
        </div>

        <div className="rounded-md border border-gray-200 p-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">Existing Schedules</p>
            <div className="flex items-center gap-2">
              <select className="h-8 rounded-md border border-input bg-background px-2 text-xs" value={scheduleFilter} onChange={(e) => handleFilterChange(e.target.value as ScheduleFilter)}>
                <option value="all">All</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
              <p className="text-xs text-muted-foreground">{totalCount} total</p>
            </div>
          </div>
          <div className="rounded-md border border-gray-200 overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Schedule Type</TableHead>
                  <TableHead>Timing</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {isLoading && (
                  <TableRow>
                    <TableCell colSpan={4} className="text-sm text-muted-foreground">
                      Loading schedules...
                    </TableCell>
                  </TableRow>
                )}
                {!isLoading && schedules.length > 0 &&
                  schedules.map((schedule) => (
                    (() => {
                      const normalizedStatus = asString(schedule.last_status).toLowerCase()
                      const isScheduleRunning = ["running", "triggered", "manual_triggered"].includes(normalizedStatus)
                      let scheduleStatusLabel = "Inactive"
                      if (isScheduleRunning) scheduleStatusLabel = "Running"
                      else if (schedule.is_active) scheduleStatusLabel = "Active"
                      return (
                    <TableRow key={schedule.id}>
                      <TableCell className="font-medium text-xs">
                        {schedule.schedule_type === "interval_days" ? `Every ${schedule.interval_days} day(s)` : "One-time schedule"}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        <div>{getScheduleTimingLabel(schedule)}</div>
                        {Array.isArray(schedule.target_urls) && schedule.target_urls.length > 0 && (
                          <div className="mt-1 space-y-0.5">
                            {schedule.target_urls.slice(0, 3).map((url, index) => (
                              <div key={`${schedule.id}-${index}`} className="truncate max-w-[420px]" title={url}>
                                - {url}
                              </div>
                            ))}
                            {schedule.target_urls.length > 3 && (
                              <div className="text-[11px] text-muted-foreground">
                                +{schedule.target_urls.length - 3} more URL(s)
                              </div>
                            )}
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="text-xs">{formatStatusLabel(schedule)}</TableCell>
                      <TableCell>
                        <div className="flex justify-end gap-1">
                          {isViewerUser && (
                            <span
                              className="text-xs text-muted-foreground"
                              title="Viewers have read-only access"
                            >
                              {scheduleStatusLabel}
                            </span>
                          )}
                          {!isViewerUser && isScheduleRunning && (
                            <>
                              <Button size="sm" variant="outline" disabled>
                                Running
                              </Button>
                              <Button size="sm" variant="destructive" onClick={() => handleStopSchedule(schedule)}>
                                Stop
                              </Button>
                            </>
                          )}
                          {!isViewerUser && !isScheduleRunning && schedule.is_active && (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleRunScheduleNow(schedule)}
                              >
                                Run now
                              </Button>
                              <Button size="sm" variant="destructive" onClick={() => handleStopSchedule(schedule)}>
                                Stop
                              </Button>
                            </>
                          )}
                          {!isViewerUser && !isScheduleRunning && !schedule.is_active && (
                            <Badge variant="secondary">Inactive</Badge>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                      )
                    })()
                  ))}
                {!isLoading && schedules.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={4} className="text-sm text-muted-foreground">
                      No schedules configured.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>

          <div className="flex items-center justify-between pt-1">
            <p className="text-xs text-muted-foreground">Page {page} of {totalPages}</p>
            <div className="flex gap-1">
              <Button size="sm" variant="outline" onClick={() => handlePageChange(page - 1)} disabled={isLoading || page <= 1}>
                Previous
              </Button>
              <Button size="sm" variant="outline" onClick={() => handlePageChange(page + 1)} disabled={isLoading || page >= totalPages}>
                Next
              </Button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

