"use client"

import { useState, useEffect, useRef } from "react"
import { Card } from "@/components/ui/card"
import { CheckCircle, Loader2 } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { AuditApiService } from "@/lib/audit-api"

interface AuditLoadingProps {
  depth?: string
  auditSessionId?: string
}

export function AuditLoading({ depth = "0-10", auditSessionId }: AuditLoadingProps) {
  const [logs, setLogs] = useState<string[]>([])
  const [progress, setProgress] = useState<number>(0)
  const [activity, setActivity] = useState<string>("Initializing...")
  const logsPollingRef = useRef<NodeJS.Timeout | null>(null)
  const lastCountRef = useRef(0)
  const logsContainerRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    setLogs([
      `[${new Date().toLocaleTimeString()}] Starting audit with depth: ${depth} pages`
    ])
  }, [depth])

  useEffect(() => {
    if (!auditSessionId) return

    const createDelayedLogUpdate = (logLine: string, delay: number) => {
      setTimeout(() => {
        setLogs(prev => [...prev.slice(-500), logLine])
      }, delay)
    }

    const addLogsWithDelay = (newLogs: string[]) => {
      if (newLogs.length === 0) return
      newLogs.forEach((logLine, index) => {
        createDelayedLogUpdate(logLine, index * 300)
      })
    }

    const fetchLogs = async () => {
      try {
        const logData = await AuditApiService.getAuditLogs(auditSessionId)
        const rawLogs = Array.isArray(logData) ? logData : Array.isArray((logData as any)?.logs) ? (logData as any).logs : []
        const serverLogs: any[] = rawLogs
        const serverCount: number = typeof (logData as any)?.count === 'number' ? (logData as any).count : serverLogs.length
        if (serverCount > lastCountRef.current) {
          const newCount = serverCount - lastCountRef.current
          const take = Math.min(newCount, serverLogs.length)
          const delta = take > 0 ? serverLogs.slice(serverLogs.length - take) : []
          const formatted = delta.map((log: any) => {
            const ts = log.timestamp ?? log.time ?? log.ts ?? log.created_at ?? log.date
            const msg = log.message ?? log.msg ?? log.text ?? log.log ?? String(log)
            const d = ts ? new Date(ts) : new Date()
            return `[${d.toLocaleTimeString()}] ${msg}`
          })
          addLogsWithDelay(formatted)
          lastCountRef.current = serverCount
        }
      } catch {}
    }

    lastCountRef.current = 0
    fetchLogs()
    logsPollingRef.current = setInterval(fetchLogs, 2000)

    return () => {
      if (logsPollingRef.current) {
        clearInterval(logsPollingRef.current)
        logsPollingRef.current = null
      }
    }
  }, [auditSessionId])

  // Poll status for progress and activity
  useEffect(() => {
    if (!auditSessionId) return
    let active = true
    const poll = async () => {
      try {
        const status = await AuditApiService.getAuditStatus(auditSessionId)
        if (!active) return
        if (typeof status.progress_percentage === 'number') setProgress(status.progress_percentage)
        if (status.current_activity) setActivity(status.current_activity)
        const s = (status as any)?.status
        if (s && ['COMPLETED','CRITICAL','POOR','FAIR','GOOD','EXCELLENT','FAIL','PASS','WARN'].includes(String(s).toUpperCase())) {
          if (logsPollingRef.current) {
            clearInterval(logsPollingRef.current)
            logsPollingRef.current = null
          }
          setProgress(p => p < 100 ? 100 : p)
        }
      } catch (e) {
        // ignore
      }
    }
    const interval = setInterval(poll, 1500)
    poll()
    return () => { active = false; clearInterval(interval) }
  }, [auditSessionId])

  useEffect(() => {
    if (progress >= 100) {
      if (logsPollingRef.current) {
        clearInterval(logsPollingRef.current)
        logsPollingRef.current = null
      }
      if (activity !== 'Audit completed') {
        setActivity('Audit completed')
      }
    }
  }, [progress, activity])

  useEffect(() => {
    if (logsContainerRef.current) {
      logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight
    }
  }, [logs])

  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <Card className="w-full max-w-3xl p-8">
        <div className="mb-8 text-center">
          <h1 className="mb-2 text-3xl font-bold text-gray-900">Website Audit in Progress</h1>
          <p className="text-gray-600">Please wait while we analyze your website...</p>
          <p className="text-sm text-gray-500 mt-1">Audit Depth: {depth} pages</p>
        </div>

        <div className="space-y-2 mb-6">
          <div className="flex items-center gap-2 text-sm text-gray-600">
            <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
            <span>{activity}</span>
          </div>
          <div className="w-full h-3 bg-gray-100 rounded">
            <div className="h-3 rounded bg-blue-500 transition-all" style={{ width: `${Math.min(100, Math.max(0, progress))}%` }} />
          </div>
          <div className="text-right text-xs text-gray-500">{Math.round(progress)}%</div>
        </div>

        <div className="mt-6 border-t pt-6">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Audit Log</h3>
          <ScrollArea className="h-48 rounded-lg border bg-gray-50 p-4">
            <div ref={logsContainerRef} className="space-y-1 font-mono text-xs max-h-48 overflow-y-auto">
              {logs.map((log, index) => (
                <div key={index} className="text-gray-700">
                  {log}
                </div>
              ))}
            </div>
          </ScrollArea>
        </div>

        {/* Completion chip shown when progress is 100% */}
        {progress >= 100 && (
          <div className="mt-8 text-center">
            <div className="inline-flex items-center gap-2 rounded-full bg-green-100 px-4 py-2 text-sm font-medium text-green-700">
              <CheckCircle className="h-4 w-4" />
              Audit Complete
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}

