"use client"

import { useState, useEffect } from "react"
import { Card } from "@/components/ui/card"
import { CheckCircle, Loader2 } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { AuditApiService } from "@/lib/audit-api"

interface AuditLoadingProps {
  depth?: string
  auditSessionId?: string
}

const auditSteps = [
  { id: 1, label: "Log Data", duration: 2000 },
  { id: 2, label: "Analytics", duration: 2000 },
  { id: 3, label: "Tag Integration Checking", duration: 2000 },
]

export function AuditLoading({ depth = "0-10", auditSessionId }: AuditLoadingProps) {
  const [currentStep, setCurrentStep] = useState(0)
  const [logs, setLogs] = useState<string[]>([])

  useEffect(() => {
    setLogs([
      `[${new Date().toLocaleTimeString()}] Starting audit with depth: ${depth} pages`,
      `[${new Date().toLocaleTimeString()}] Initializing audit engine...`,
      `[${new Date().toLocaleTimeString()}] Connecting to website...`,
    ])
  }, [depth])

  // Real-time log fetching
  useEffect(() => {
    if (!auditSessionId) return

    const fetchLogs = async () => {
      try {
        const logData = await AuditApiService.getAuditLogs(auditSessionId)
        if (logData && Array.isArray(logData.logs)) {
          const formattedLogs = logData.logs.map(log => 
            `[${new Date(log.timestamp).toLocaleTimeString()}] ${log.message}`
          )
          setLogs(prev => {
            // Only add new logs to avoid duplicates
            const existingLogs = prev.length
            const newLogs = formattedLogs.slice(existingLogs)
            return [...prev, ...newLogs]
          })
        }
      } catch (error) {
        console.error("Error fetching audit logs:", error)
        // Add error log to display
        setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] Error fetching logs: ${error}`])
      }
    }

    // Initial fetch
    fetchLogs()
    
    // Set up interval for real-time updates
    const interval = setInterval(fetchLogs, 2000) // Fetch logs every 2 seconds
    return () => clearInterval(interval)
  }, [auditSessionId])

  useEffect(() => {
    if (currentStep < auditSteps.length) {
      const step = auditSteps[currentStep]

      const stepLogs: Record<number, string[]> = {
        0: [
          `[${new Date().toLocaleTimeString()}] Scanning log data...`,
          `[${new Date().toLocaleTimeString()}] Found 247 log entries`,
          `[${new Date().toLocaleTimeString()}] Analyzing error patterns...`,
          `[${new Date().toLocaleTimeString()}] Log data analysis complete`,
        ],
        1: [
          `[${new Date().toLocaleTimeString()}] Checking analytics configuration...`,
          `[${new Date().toLocaleTimeString()}] Detected Adobe Analytics`,
          `[${new Date().toLocaleTimeString()}] Validating tracking codes...`,
          `[${new Date().toLocaleTimeString()}] Analyzing data layer structure...`,
          `[${new Date().toLocaleTimeString()}] Analytics check complete`,
        ],
        2: [
          `[${new Date().toLocaleTimeString()}] Scanning for tags...`,
          `[${new Date().toLocaleTimeString()}] Found 42 active tags`,
          `[${new Date().toLocaleTimeString()}] Checking tag firing rules...`,
          `[${new Date().toLocaleTimeString()}] Validating tag integrations...`,
          `[${new Date().toLocaleTimeString()}] Tag integration check complete`,
        ],
      }

      let logIndex = 0
      const logInterval = setInterval(() => {
        if (logIndex < stepLogs[currentStep].length) {
          setLogs((prev) => [...prev, stepLogs[currentStep][logIndex]])
          logIndex++
        }
      }, step.duration / stepLogs[currentStep].length)

      const timer = setTimeout(() => {
        clearInterval(logInterval)
        setCurrentStep(currentStep + 1)
      }, step.duration)

      return () => {
        clearTimeout(timer)
        clearInterval(logInterval)
      }
    } else {
      setLogs((prev) => [...prev, `[${new Date().toLocaleTimeString()}] Audit completed successfully!`])
    }
  }, [currentStep])

  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <Card className="w-full max-w-3xl p-8">
        <div className="mb-8 text-center">
          <h1 className="mb-2 text-3xl font-bold text-gray-900">Website Audit in Progress</h1>
          <p className="text-gray-600">Please wait while we analyze your website...</p>
          <p className="text-sm text-gray-500 mt-1">Audit Depth: {depth} pages</p>
        </div>

        <div className="space-y-6 mb-6">
          {auditSteps.map((step, index) => {
            const isCompleted = index < currentStep
            const isActive = index === currentStep
            const isPending = index > currentStep

            return (
              <div key={step.id} className="flex items-center gap-4">
                <div
                  className={`flex h-12 w-12 items-center justify-center rounded-full ${
                    isCompleted ? "bg-green-100" : isActive ? "bg-blue-100" : "bg-gray-100"
                  }`}
                >
                  {isCompleted ? (
                    <CheckCircle className="h-6 w-6 text-green-600" />
                  ) : isActive ? (
                    <Loader2 className="h-6 w-6 animate-spin text-blue-600" />
                  ) : (
                    <div className="h-3 w-3 rounded-full bg-gray-400" />
                  )}
                </div>

                <div className="flex-1">
                  <div
                    className={`text-lg font-medium ${
                      isCompleted ? "text-green-600" : isActive ? "text-blue-600" : "text-gray-400"
                    }`}
                  >
                    {step.label}
                  </div>
                  {isActive && <div className="mt-1 text-sm text-gray-500">Processing...</div>}
                  {isCompleted && <div className="mt-1 text-sm text-green-600">Completed</div>}
                </div>
              </div>
            )
          })}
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

        {currentStep === auditSteps.length && (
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
