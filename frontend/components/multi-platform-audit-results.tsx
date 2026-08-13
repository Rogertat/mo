"use client"

import { useCallback, useEffect, useState } from "react"
import { Loader2, CheckCircle2 } from "lucide-react"
import { AuditResults } from "@/components/audit-results-real"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Button } from "@/components/ui/button"
import { AuditApiService, type AuditType } from "@/lib/audit-api"
import {
  AUDIT_PLATFORM_LABELS,
  cancelAuditGroup,
  type AuditSessionMap,
} from "@/lib/audit-multi-platform"
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"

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

  useEffect(() => {
    let active = true
    const poll = async () => {
      const next: Partial<Record<AuditType, string>> = {}
      for (const platform of platforms) {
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
  }, [platforms, sessions])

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

  const activeSession = sessions[activePlatform]
  const anyRunning = platforms.some((platform) => {
    const status = platformStatuses[platform]
    return !status || !FINISHED_STATUSES.has(status)
  })

  return (
    <div className="flex min-h-full flex-col bg-white">
      <div className="sticky top-0 z-20 border-b border-[#E5E7EB] bg-white px-4 py-3 md:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs
            value={activePlatform}
            onValueChange={(value) => onActivePlatformChange(value as AuditType)}
          >
            <TabsList className="h-auto flex-wrap justify-start bg-transparent p-0">
              {platforms.map((platform) => {
                const status = platformStatuses[platform]
                const isDone = status && FINISHED_STATUSES.has(status)
                const isRunning = !isDone && status !== "CANCELLED" && status !== "FAILED"
                return (
                  <TabsTrigger key={platform} value={platform} className="gap-1.5">
                    {AUDIT_PLATFORM_LABELS[platform]}
                    {isRunning ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#198754]" />
                    ) : null}
                    {isDone && status !== "CANCELLED" && status !== "FAILED" ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#198754]" />
                    ) : null}
                  </TabsTrigger>
                )
              })}
            </TabsList>
          </Tabs>
          {anyRunning && !isViewerRole(getStoredUserRole()) ? (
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
        {platforms.map((platform) => {
          const session = sessions[platform]
          if (!session?.sessionId) return null
          const isActive = platform === activePlatform
          return (
            <div key={platform} className={isActive ? "block" : "hidden"}>
              <AuditResults
                onBack={onBack}
                auditId={session.auditId ?? undefined}
                auditSessionId={session.sessionId}
                projectId={projectId}
                isLive={isLive}
                onRunFinished={onRunFinished}
              />
            </div>
          )
        })}
      </div>
    </div>
  )
}
