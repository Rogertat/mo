"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { useNavigate } from "react-router-dom"
import { CalendarDays, Eye, Plus, StopCircle } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useToast } from "@/components/ui/use-toast"
import { ScanTypePicker } from "@/components/ui/scan-type-picker"
import { AuditWizardInteractionPicker } from "@/components/ui/audit-wizard-interaction-picker"
import { AuditApiService, type AuditSchedule } from "@/lib/audit-api"
import { ProjectsApi, type Project } from "@/lib/api/projects-api"
import { buildAuditResultsPageUrl } from "@/lib/audit-multi-platform"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import { getActiveFilterKeysSync } from "@/lib/audit-interaction-filter-taxonomy"
import {
  SCAN_TYPE_DEEP,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_TAG,
  auditDepthForScanType,
  scanTypeAutoSelectsInteractions,
  scanTypeLabel,
  type ScanType,
} from "@/lib/scan-types"
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"
import {
  inferAuditTypeFromProjectTool,
  resolveReAuditDialogTypesFromProject,
  scheduleAuditTypeSelectOptions,
} from "@/lib/audit-reaudit-dialog-types"

function withUrlScheme(value: string): string {
  const trimmed = String(value || "").trim()
  if (!trimmed) return ""
  return trimmed.startsWith("http://") || trimmed.startsWith("https://")
    ? trimmed
    : `https://${trimmed}`
}

function hostnameOf(url: string): string {
  try {
    return new URL(withUrlScheme(url)).hostname.replace(/^www\./i, "").toLowerCase()
  } catch {
    return ""
  }
}

function parseBackendDateTime(value?: string | null): Date | null {
  if (!value) return null
  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/.test(value)
  const normalized = hasTimezone ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return null
  return date
}

function formatDateTime(value?: string | null): string {
  const date = parseBackendDateTime(value)
  if (!date) return "—"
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

function statusLabel(schedule: AuditSchedule): string {
  const normalized = String(schedule.last_status || "scheduled").trim().toLowerCase()
  if (!schedule.is_active && !schedule.last_run_at && normalized === "scheduled") {
    return "Cancelled"
  }
  if (["running", "triggered", "manual_triggered"].includes(normalized)) return "Running"
  if (normalized === "completed") return "Completed"
  if (normalized === "failed") return "Failed"
  if (normalized === "cancelled" || normalized === "canceled") return "Cancelled"
  if (!normalized) return "Scheduled"
  return normalized.charAt(0).toUpperCase() + normalized.slice(1)
}

function resolveAllInteractionKeys(): string[] {
  return getActiveFilterKeysSync().map((item) => item.key)
}

function showsInteractionPicker(scanType: ScanType): boolean {
  return scanType === SCAN_TYPE_PAGE || scanType === SCAN_TYPE_DEEP
}

export default function SchedulePage() {
  const navigate = useNavigate()
  const { toast } = useToast()
  const isViewerUser = isViewerRole(getStoredUserRole())

  const [schedules, setSchedules] = useState<AuditSchedule[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [showCreate, setShowCreate] = useState(false)

  const [targetUrl, setTargetUrl] = useState("")
  const [scanType, setScanType] = useState<ScanType>(SCAN_TYPE_PAGE)
  const [auditType, setAuditType] = useState("aep_websdk")
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [scheduleType, setScheduleType] = useState<"once" | "interval_days">("once")
  const [runAt, setRunAt] = useState("")
  const [intervalDays, setIntervalDays] = useState(7)

  const matchedProjects = useMemo(() => {
    const host = hostnameOf(targetUrl)
    if (!host) return []
    return projects.filter((p) => hostnameOf(p.project_domain_url || "") === host)
  }, [projects, targetUrl])

  const resolvedProject = useMemo(() => {
    if (matchedProjects.length === 0) return null
    if (matchedProjects.length === 1) return matchedProjects[0]
    const byTool = matchedProjects.find((p) => inferAuditTypeFromProjectTool(p) === auditType)
    return byTool || matchedProjects[0]
  }, [matchedProjects, auditType])

  const auditTypeOptions = useMemo(() => {
    if (matchedProjects.length === 0) {
      return scheduleAuditTypeSelectOptions(["adobe_launch", "aep_websdk", "gtm"])
    }
    const allowed = new Set<string>()
    for (const project of matchedProjects) {
      const { resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
        id: project.id,
        project_analytics_tool: project.project_analytics_tool,
      })
      resolvedAllowedTypes.forEach((t) => allowed.add(t))
    }
    return scheduleAuditTypeSelectOptions(
      Array.from(allowed) as ("adobe_launch" | "aep_websdk" | "gtm")[]
    )
  }, [matchedProjects])

  useEffect(() => {
    const allowed = auditTypeOptions.map((o) => o.value)
    if (allowed.length && !allowed.includes(auditType)) {
      setAuditType(allowed[0])
    }
  }, [auditTypeOptions, auditType])

  const handleInteractionScopeChange = useCallback((scope: string[]) => {
    setInteractionScope(scope)
  }, [])

  const applyScanTypeChange = (next: ScanType) => {
    setScanType(next)
    if (next === SCAN_TYPE_TAG) {
      setInteractionScope([])
      return
    }
    if (scanTypeAutoSelectsInteractions(next)) {
      void ensureAuditInteractionFiltersLoaded().then(() => {
        setInteractionScope(resolveAllInteractionKeys())
      })
      return
    }
    setInteractionScope([])
  }

  useEffect(() => {
    if (!showCreate || !scanTypeAutoSelectsInteractions(scanType)) return
    let cancelled = false
    void ensureAuditInteractionFiltersLoaded().then(() => {
      if (cancelled) return
      setInteractionScope((prev) => (prev.length > 0 ? prev : resolveAllInteractionKeys()))
    })
    return () => {
      cancelled = true
    }
  }, [showCreate, scanType])

  const loadData = async () => {
    setIsLoading(true)
    try {
      const [scheduleResp, projectList] = await Promise.all([
        AuditApiService.getAllAuditSchedules(true, 1, 100, "all"),
        ProjectsApi.getProjects(),
      ])
      setSchedules(scheduleResp.schedules || [])
      setProjects(Array.isArray(projectList) ? projectList : [])
    } catch (error) {
      console.error("Failed to load schedules:", error)
      toast({
        title: "Failed to load schedules",
        description: "Unable to load scheduled audits.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void loadData()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const hasRunning = schedules.some((s) => {
      const st = String(s.last_status || "").toLowerCase()
      return ["running", "triggered", "manual_triggered"].includes(st)
    })
    if (!hasRunning) return
    const timer = window.setInterval(() => {
      void loadData()
    }, 15000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schedules])

  const resetCreateForm = () => {
    setTargetUrl("")
    setRunAt("")
    setScheduleType("once")
    setScanType(SCAN_TYPE_PAGE)
    setInteractionScope([])
    setIntervalDays(7)
  }

  const handleCreate = async () => {
    const url = withUrlScheme(targetUrl)
    if (!url) {
      toast({ title: "URL required", description: "Enter the site URL to schedule.", variant: "destructive" })
      return
    }
    if (!resolvedProject) {
      toast({
        title: "No matching project",
        description: "This URL must belong to an existing Audit project. Add the site under Audit first.",
        variant: "destructive",
      })
      return
    }
    if (showsInteractionPicker(scanType) && interactionScope.length === 0) {
      toast({
        title: "Interactions required",
        description:
          scanType === SCAN_TYPE_DEEP
            ? "Deep Scan needs at least one interaction. Keep all selected or choose a subset."
            : "Select at least one interaction for Page Scan.",
        variant: "destructive",
      })
      return
    }
    if (scheduleType === "once" && !runAt) {
      toast({
        title: "Date and time required",
        description: "Choose when the one-time schedule should run.",
        variant: "destructive",
      })
      return
    }
    if (runAt && isPastDateTimeInput(runAt)) {
      toast({ title: "Invalid date/time", description: "Schedule time cannot be in the past.", variant: "destructive" })
      return
    }
    if (scheduleType === "interval_days" && (!intervalDays || intervalDays < 1)) {
      toast({ title: "Invalid interval", description: "Interval days must be at least 1.", variant: "destructive" })
      return
    }

    try {
      setIsSaving(true)
      let scopeToSend: string[] | undefined
      if (scanType === SCAN_TYPE_TAG) {
        scopeToSend = undefined
      } else if (scanTypeAutoSelectsInteractions(scanType) && interactionScope.length === 0) {
        await ensureAuditInteractionFiltersLoaded()
        scopeToSend = resolveAllInteractionKeys()
      } else {
        scopeToSend = interactionScope
      }

      await AuditApiService.createAuditSchedule({
        project_id: Number(resolvedProject.id),
        target_url: url,
        target_urls: [url],
        audit_type: auditType,
        audit_depth: auditDepthForScanType(scanType, "single"),
        scan_type: scanType,
        interaction_scope: scopeToSend?.length ? scopeToSend : undefined,
        schedule_type: scheduleType,
        run_at:
          scheduleType === "once"
            ? new Date(runAt).toISOString()
            : runAt
              ? new Date(runAt).toISOString()
              : undefined,
        interval_days: scheduleType === "interval_days" ? intervalDays : undefined,
      })
      toast({ title: "Schedule created", description: "The audit will run at the scheduled time." })
      setShowCreate(false)
      resetCreateForm()
      await loadData()
    } catch (error) {
      console.error("Failed to create schedule:", error)
      toast({
        title: "Failed to create schedule",
        description: "Please check the form and try again.",
        variant: "destructive",
      })
    } finally {
      setIsSaving(false)
    }
  }

  const handleStop = async (schedule: AuditSchedule) => {
    try {
      await AuditApiService.updateAuditSchedule(schedule.id, { is_active: false })
      toast({ title: "Schedule stopped" })
      await loadData()
    } catch (error) {
      console.error("Failed to stop schedule:", error)
      toast({ title: "Failed to stop schedule", variant: "destructive" })
    }
  }

  const handleViewResult = (schedule: AuditSchedule) => {
    const sessionId = String(schedule.last_audit_session_id || "").trim()
    if (!sessionId) {
      toast({
        title: "No result yet",
        description: "This schedule has not produced an audit result yet.",
      })
      return
    }
    navigate(
      buildAuditResultsPageUrl({
        projectId: schedule.project_id,
        auditSessionId: sessionId,
        auditType: schedule.audit_type,
        skipLoading: true,
      })
    )
  }

  return (
    <div className="flex-1 space-y-6 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl md:text-2xl font-bold tracking-tight">Schedule</h2>
          <p className="text-sm text-muted-foreground">
            View scheduled audits and create one-time or recurring runs.
          </p>
        </div>
        {!isViewerUser && (
          <Button onClick={() => setShowCreate((v) => !v)}>
            <Plus className="mr-2 h-4 w-4" />
            {showCreate ? "Hide Create" : "Create Schedule"}
          </Button>
        )}
      </div>

      {showCreate && !isViewerUser && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Create Schedule</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="space-y-1">
              <label className="text-sm font-medium">
                Website URL <span className="text-red-500">*</span>
              </label>
              <Input
                value={targetUrl}
                onChange={(e) => setTargetUrl(e.target.value)}
                placeholder="https://example.com"
              />
              <p className="text-xs text-muted-foreground">
                {resolvedProject
                  ? `Matched project: ${resolvedProject.title || resolvedProject.project_name}`
                  : targetUrl.trim()
                    ? "No Audit project found for this URL. Add the site under Audit first."
                    : "The URL must belong to an existing Audit project."}
              </p>
            </div>

            <ScanTypePicker value={scanType} onChange={applyScanTypeChange} required />

            {showsInteractionPicker(scanType) && (
              <div className="space-y-2">
                <div>
                  <label className="text-sm font-medium">
                    Interactions <span className="text-red-500">*</span>
                  </label>
                  <p className="text-xs text-muted-foreground">
                    {scanType === SCAN_TYPE_DEEP
                      ? "All interactions are selected by default. You can deselect any you don’t need."
                      : "Choose which interactions to validate on the scheduled run."}
                  </p>
                </div>
                <AuditWizardInteractionPicker
                  value={interactionScope}
                  onChange={handleInteractionScopeChange}
                  auditType={auditType}
                />
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-sm font-medium">
                  Selected tool <span className="text-red-500">*</span>
                </label>
                <select
                  className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                  value={auditType}
                  onChange={(e) => setAuditType(e.target.value)}
                >
                  {auditTypeOptions.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-sm font-medium">
                  Schedule type <span className="text-red-500">*</span>
                </label>
                <select
                  className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                  value={scheduleType}
                  onChange={(e) => setScheduleType(e.target.value as "once" | "interval_days")}
                >
                  <option value="once">One-time schedule</option>
                  <option value="interval_days">Recurring schedule</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-sm font-medium">
                  {scheduleType === "once" ? (
                    <>
                      Date & time <span className="text-red-500">*</span>
                    </>
                  ) : (
                    "First run (optional)"
                  )}
                </label>
                <Input
                  type="datetime-local"
                  value={runAt}
                  min={nowLocalDateTimeInput()}
                  onChange={(e) => setRunAt(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <label className="text-sm font-medium">
                  Interval (days)
                  {scheduleType === "interval_days" ? (
                    <span className="text-red-500"> *</span>
                  ) : null}
                </label>
                <Input
                  type="number"
                  min={1}
                  value={intervalDays}
                  disabled={scheduleType !== "interval_days"}
                  onChange={(e) => setIntervalDays(Number(e.target.value))}
                />
              </div>
            </div>

            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                onClick={() => {
                  setShowCreate(false)
                  resetCreateForm()
                }}
              >
                Cancel
              </Button>
              <Button onClick={handleCreate} disabled={isSaving}>
                {isSaving ? "Saving..." : "Create Schedule"}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base flex items-center gap-2">
            <CalendarDays className="h-4 w-4" />
            Scheduled audits
          </CardTitle>
          <Badge variant="outline">{schedules.length} total</Badge>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-sm text-muted-foreground py-8 text-center">Loading schedules...</p>
          ) : schedules.length === 0 ? (
            <p className="text-sm text-muted-foreground py-8 text-center">
              No schedules yet. Create one to run audits automatically.
            </p>
          ) : (
            <div className="rounded-md border overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Website / Project</TableHead>
                    <TableHead>Scan</TableHead>
                    <TableHead>Timing</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {schedules.map((schedule) => (
                    <TableRow key={schedule.id}>
                      <TableCell>
                        <div className="font-medium truncate max-w-[280px]">
                          {schedule.project_name || `Project ${schedule.project_id}`}
                        </div>
                        <div className="text-xs text-muted-foreground truncate max-w-[280px]">
                          {schedule.target_url}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="text-sm">
                          {scanTypeLabel(schedule.scan_type || "page_scan")}
                        </div>
                        <div className="text-xs text-muted-foreground uppercase">
                          {schedule.audit_type}
                        </div>
                      </TableCell>
                      <TableCell>
                        {schedule.schedule_type === "interval_days" ? (
                          <div className="text-sm">
                            Every {schedule.interval_days || "—"} day(s)
                            <div className="text-xs text-muted-foreground">
                              Next: {formatDateTime(schedule.next_run_at || schedule.run_at)}
                            </div>
                          </div>
                        ) : (
                          <div className="text-sm">
                            One-time
                            <div className="text-xs text-muted-foreground">
                              {formatDateTime(schedule.run_at || schedule.next_run_at)}
                            </div>
                          </div>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary">{statusLabel(schedule)}</Badge>
                        {schedule.last_run_at && (
                          <div className="text-[11px] text-muted-foreground mt-1">
                            Last run: {formatDateTime(schedule.last_run_at)}
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="inline-flex items-center gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={!schedule.last_audit_session_id}
                            onClick={() => handleViewResult(schedule)}
                            title={
                              schedule.last_audit_session_id
                                ? "View audit result"
                                : "Result available after the schedule runs"
                            }
                          >
                            <Eye className="h-4 w-4 mr-1" />
                            Result
                          </Button>
                          {!isViewerUser && schedule.is_active && (
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() => handleStop(schedule)}
                            >
                              <StopCircle className="h-4 w-4 mr-1" />
                              Stop
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
