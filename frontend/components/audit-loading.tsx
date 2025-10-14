"use client"

import { useState, useEffect } from "react"
import { Card } from "@/components/ui/card"
import { CheckCircle, Loader2 } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { AuditApiService } from "@/lib/audit-api"
import { auditWebSocket } from "@/services/audit-websocket"

interface AuditLoadingProps {
  depth?: string
  auditSessionId?: string
}

export function AuditLoading({ depth = "0-10", auditSessionId }: AuditLoadingProps) {
  const [logs, setLogs] = useState<string[]>([])
  const [progress, setProgress] = useState<number>(0)
  const [activity, setActivity] = useState<string>("Initializing...")

  useEffect(() => {
    setLogs([
      `[${new Date().toLocaleTimeString()}] Starting audit with depth: ${depth} pages`
    ])
  }, [depth])

  // Real-time progress and logs via WebSocket with HTTP fallback
  useEffect(() => {
    if (!auditSessionId) return

    let disconnected = false

    // Wire WebSocket listeners
    auditWebSocket.onStatusUpdate((status) => {
      if (disconnected) return
      if (typeof status.progress_percentage === 'number') setProgress(status.progress_percentage)
      if (status.current_activity) setActivity(status.current_activity)
    })

    auditWebSocket.onScenarioUpdate((scenario) => {
      if (disconnected) return
      // Append concise scenario update to logs
      const ts = new Date().toLocaleTimeString()
      const line = `[${ts}] ${scenario.scenario_id || 'SCENARIO'}: ${scenario.status || ''}`
      setLogs(prev => [...prev.slice(-500), line])
    })

    auditWebSocket.onComplete(() => {
      if (disconnected) return
      setProgress(100)
      setActivity('Audit completed')
    })

    auditWebSocket.onError(async () => {
      // Fallback: poll logs and status periodically
      try {
        const status = await AuditApiService.getAuditStatus(auditSessionId)
        if (typeof status.progress_percentage === 'number') setProgress(status.progress_percentage)
        if (status.current_activity) setActivity(status.current_activity)
      } catch {}
    })

    // Connect WS
    auditWebSocket.connect(auditSessionId)

    // Also poll logs periodically as a supplemental source
    const fetchLogs = async () => {
      try {
        const logData = await AuditApiService.getAuditLogs(auditSessionId)
        if (logData && Array.isArray(logData.logs)) {
          const formattedLogs = logData.logs.map((log: any) =>
            `[${new Date(log.timestamp).toLocaleTimeString()}] ${log.message}`
          )
          setLogs(formattedLogs)
        }
      } catch (error) {
        // keep silent; WS should cover most
      }
    }
    fetchLogs()
    const interval = setInterval(fetchLogs, 3000)

    return () => {
      disconnected = true
      clearInterval(interval)
      auditWebSocket.disconnect()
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
      } catch (e) {
        // ignore
      }
    }
    const interval = setInterval(poll, 1500)
    poll()
    return () => { active = false; clearInterval(interval) }
  }, [auditSessionId])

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
            <div className="space-y-1 font-mono text-xs">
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
