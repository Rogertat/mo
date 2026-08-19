"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { Loader2, CheckCircle2 } from "lucide-react"
import { AuditResults } from "@/components/audit-results-real"
import { Button } from "@/components/ui/button"
import { AuditApiService, type AuditType } from "@/lib/audit-api"
import {
  AUDIT_PLATFORM_LABELS,
  cancelAuditGroup,
  type AuditSessionMap,
} from "@/lib/audit-multi-platform"
import { canRunAudit, getStoredUserRole } from "@/lib/user-roles"
import { cn } from "@/lib/utils"

const FINISHED_STATUSES = new Set([
  "COMPLETED",
  "PASS",
  "WARN",
  "FAIL",
  "POOR",
  "EXCELLENT",
  "GOOD",
  "FAIR",
  "CRITICAL",
  "CANCELLED",
  "FAILED",
])

const ALL_PLATFORMS = "all" as const
type PlatformFilter = AuditType | typeof ALL_PLATFORMS

const CHIP_CLASS =
  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors"
const CHIP_IDLE_CLASS = "border-[#E5E7EB] bg-[#F9FAFB] text-[#202124] hover:bg-[#F3F4F6]"
const CHIP_ACTIVE_CLASS =
  "border-[#198754] bg-[#F7FBF9] text-[#198754] ring-1 ring-[#198754]/30"

type MultiPlatformAuditResultsProps = {
  readonly sessions: AuditSessionMap
  readonly platforms: AuditType[]
  readonly activePlatform: AuditType
  readonly onActivePlatformChange: (platform: AuditType) => void
  readonly projectId?: number
  readonly isLive?: boolean
  readonly onBack: () => void
  readonly onRunFinished?: (auditId?: number | null) => void
  readonly onGroupCancelled?: () => void
}

export function MultiPlatformAuditResults({
  sessions,
  platforms,
  activePlatform,
  onActivePlatformChange,
  projectId,
  isLive = false,
  onBack,
  onRunFinished,
  onGroupCancelled,
}: MultiPlatformAuditResultsProps) {
  const [platformStatuses, setPlatformStatuses] = useState<Partial<Record<AuditType, string>>>({})
  const [isCancellingGroup, setIsCancellingGroup] = useState(false)

  const orderedPlatforms = useMemo(
    () => platforms.filter((platform) => Boolean(sessions[platform]?.sessionId)),
    [platforms, sessions]
  )

  const fallbackPlatform = orderedPlatforms[0] ?? activePlatform
  const [platformFilter, setPlatformFilter] = useState<PlatformFilter>(() =>
    orderedPlatforms.includes(activePlatform) ? activePlatform : fallbackPlatform
  )

  useEffect(() => {
    if (platformFilter === ALL_PLATFORMS) return
    if (orderedPlatforms.includes(platformFilter)) return
    const next = orderedPlatforms.includes(activePlatform)
      ? activePlatform
      : fallbackPlatform
    if (next) setPlatformFilter(next)
  }, [activePlatform, fallbackPlatform, orderedPlatforms, platformFilter])

  const filteredSessions = useMemo((): AuditSessionMap => {
    if (platformFilter === ALL_PLATFORMS) return sessions
    const session = sessions[platformFilter]
    return session ? { [platformFilter]: session } : {}
  }, [platformFilter, sessions])

  const visiblePlatform =
    platformFilter === ALL_PLATFORMS ? fallbackPlatform : platformFilter
  const visibleSession = filteredSessions[visiblePlatform] ?? sessions[visiblePlatform]

  const handleSelectPlatform = useCallback(
    (next: PlatformFilter) => {
      setPlatformFilter(next)
      if (next !== ALL_PLATFORMS) onActivePlatformChange(next)
    },
    [onActivePlatformChange]
  )

  useEffect(() => {
    let active = true
    const poll = async () => {
      const next: Partial<Record<AuditType, string>> = {}
      for (const platform of orderedPlatforms) {
        const sessionId = sessions[platform]?.sessionId
        if (!sessionId) continue
        try {
          const status = await AuditApiService.getAuditStatus(sessionId)
          next[platform] = String(status?.status ?? "").toUpperCase()
        } catch {
          try {
            const audit = await AuditApiService.getAuditBySessionId(sessionId)
            next[platform] = String(audit?.overall_status ?? audit?.status ?? "").toUpperCase()
          } catch {
            next[platform] = "RUNNING"
          }
        }
      }
      if (active) setPlatformStatuses(next)
    }

    void poll()
    const timer = window.setInterval(() => void poll(), 2500)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [orderedPlatforms, sessions])

  const handleCancelGroup = useCallback(async () => {
    if (isCancellingGroup) return
    setIsCancellingGroup(true)
    try {
      await cancelAuditGroup(sessions)
      onGroupCancelled?.()
    } catch (error) {
      console.error("Failed to cancel multi-platform audit group:", error)
      alert("Failed to cancel all platform audits. Please try again.")
    } finally {
      setIsCancellingGroup(false)
    }
  }, [isCancellingGroup, onGroupCancelled, sessions])

  const anyRunning = orderedPlatforms.some((platform) => {
    const status = platformStatuses[platform]
    return !status || !FINISHED_STATUSES.has(status)
  })

  const showAllChip = orderedPlatforms.length > 1

  if (!visibleSession?.sessionId) {
    return (
      <div className="flex min-h-full items-center justify-center bg-white p-8">
        <p className="text-sm text-[#5F6368]">No audit sessions available.</p>
      </div>
    )
  }

  return (
    <div className="flex min-h-full flex-col bg-white">
      <div className="sticky top-0 z-20 border-b border-[#E5E7EB] bg-white px-4 py-3 md:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            role="tablist"
            aria-label="Platforms"
            className="flex flex-wrap items-center gap-2"
          >
            <span className="text-sm font-medium text-[#202124]">Platforms</span>
            {showAllChip ? (
              <button
                type="button"
                role="tab"
                aria-selected={platformFilter === ALL_PLATFORMS}
                aria-label="All"
                onClick={() => handleSelectPlatform(ALL_PLATFORMS)}
                className={cn(
                  CHIP_CLASS,
                  platformFilter === ALL_PLATFORMS ? CHIP_ACTIVE_CLASS : CHIP_IDLE_CLASS
                )}
              >
                All
              </button>
            ) : null}
            {orderedPlatforms.map((platform) => {
              const status = platformStatuses[platform]
              const isDone = status && FINISHED_STATUSES.has(status)
              const isRunning = !isDone && status !== "CANCELLED" && status !== "FAILED"
              const isSelected = platformFilter === platform
              const label = AUDIT_PLATFORM_LABELS[platform]
              return (
                <button
                  key={platform}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  aria-label={label}
                  title={`Show ${label} results only`}
                  onClick={() => handleSelectPlatform(platform)}
                  className={cn(CHIP_CLASS, isSelected ? CHIP_ACTIVE_CLASS : CHIP_IDLE_CLASS)}
                >
                  {label}
                  {isRunning ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-[#198754]" />
                  ) : null}
                  {isDone && status !== "CANCELLED" && status !== "FAILED" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#198754]" />
                  ) : null}
                </button>
              )
            })}
          </div>
          {anyRunning && canRunAudit(getStoredUserRole()) ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isCancellingGroup}
              onClick={() => handleCancelGroup().catch(() => {})}
              className="rounded-md border-[#E5E7EB] text-[#C62828] shadow-none hover:bg-[#FFEBEE] hover:text-[#C62828]"
            >
              {isCancellingGroup ? "Cancelling…" : "Cancel all"}
            </Button>
          ) : null}
        </div>
      </div>

      <div className="flex-1">
        <div className="block">
          <AuditResults
            key={platformFilter}
            onBack={onBack}
            auditId={visibleSession.auditId ?? undefined}
            auditSessionId={visibleSession.sessionId}
            projectId={projectId}
            preferredAuditType={visiblePlatform}
            isLive={isLive}
            onRunFinished={onRunFinished}
            platformSessions={filteredSessions}
          />
        </div>
      </div>
    </div>
  )
}
