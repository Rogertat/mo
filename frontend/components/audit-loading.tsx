"use client"

import { useState, useEffect, useRef } from "react"
import { Card } from "@/components/ui/card"
import { CheckCircle, Loader2 } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"

interface AuditLoadingProps {
  depth?: string
  auditSessionId?: string
}

export function AuditLoading({ depth = "0-10", auditSessionId }: AuditLoadingProps) {
  console.log('AuditLoading rendered with sessionId:', auditSessionId)
  const [logs, setLogs] = useState<string[]>([])
  const [progress, setProgress] = useState<number>(0)
  const [activity, setActivity] = useState<string>("Initializing...")
  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const lastLogIndexRef = useRef(0)

  useEffect(() => {
    console.log('Setting initial logs for depth:', depth)
    setLogs([
      `[${new Date().toLocaleTimeString()}] Starting audit with depth: ${depth} pages`,
      `[${new Date().toLocaleTimeString()}] Session ID: ${auditSessionId || 'Not provided'}`
    ])
  }, [depth, auditSessionId])

  // Helper function to create delayed log update
  const createDelayedLogUpdate = (logLine: string, delay: number) => {
    setTimeout(() => {
      setLogs(prevLogs => [...prevLogs, logLine])
    }, delay)
  }

  // Helper function to add logs with streaming effect
  const addLogsWithDelay = (newLogs: string[]) => {
    if (newLogs.length === 0) return
    
    newLogs.forEach((logLine, index) => {
      createDelayedLogUpdate(logLine, index * 300)
    })
  }

  const fetchLogs = async () => {
    try {
      const logResponse = await fetch(`http://localhost:8000/api/analytics-presence-audit/${auditSessionId}/logs`)
      if (logResponse.ok) {
        const logData = await logResponse.json()
        const serverLogs = logData.logs || []
        
        if (serverLogs.length > lastLogIndexRef.current) {
          const delta = serverLogs.slice(lastLogIndexRef.current)
          const formatted = delta.map((log: any) => {
            const timestamp = log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : new Date().toLocaleTimeString()
            return `[${timestamp}] ${log.message}`
          })
          addLogsWithDelay(formatted)
          lastLogIndexRef.current = serverLogs.length
        }
      }
    } catch (error) {
      console.error('Error fetching logs:', error)
    }
  }

  const fetchStatus = async () => {
    try {
      const statusResponse = await fetch(`http://localhost:8000/api/analytics-presence-audit/${auditSessionId}/status`)
      if (statusResponse.ok) {
        const statusData = await statusResponse.json()
        if (statusData.progress_percentage !== undefined) {
          setProgress(statusData.progress_percentage)
        }
        if (statusData.current_activity) {
          setActivity(statusData.current_activity)
        }
      }
    } catch (error) {
      console.error('Error fetching status:', error)
    }
  }

  // Start polling when component mounts
  useEffect(() => {
    const startPolling = () => {
      pollingRef.current = setInterval(() => {
        if (auditSessionId) {
          fetchLogs()
          fetchStatus()
        } else {
          // Update waiting message
          setLogs(prev => {
            if (prev.length <= 2) {
              return [
                `[${new Date().toLocaleTimeString()}] Starting audit with depth: ${depth} pages`,
                `[${new Date().toLocaleTimeString()}] Waiting for session ID...`
              ]
            }
            return prev
          })
        }
      }, 2000)
      
      // Initial fetch if session ID is available
      if (auditSessionId) {
        fetchLogs()
        fetchStatus()
      }
    }

    startPolling()

    return () => {
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
      }
    }
  }, [auditSessionId, depth])

  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <Card className="w-full max-w-3xl p-8">
        <div className="mb-8 text-center">
          <h1 className="mb-2 text-3xl font-bold text-gray-900">Website Audit in Progress</h1>
          <p className="text-gray-600">Please wait while we analyze your website...</p>
          <p className="text-sm text-gray-500 mt-1">Audit Depth: {depth} pages</p>
          <p className="text-xs text-red-500 mt-2">Session ID: {auditSessionId}</p>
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
          <ScrollArea className="h-64 rounded-lg border bg-gray-50 p-4">
            <div className="space-y-1 font-mono text-xs">
              {logs.map((log, index) => (
                <div key={index} className="text-gray-700">
                  {log}
                </div>
              ))}
            </div>
          </ScrollArea>
        </div>

            {/* Completion chip shown when audit is actually completed */}
            {activity === "Completed" && (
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

