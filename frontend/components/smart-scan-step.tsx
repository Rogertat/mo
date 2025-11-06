"use client"

import { ScanSearch, CheckCircle2, Loader2 } from "lucide-react"
import { useState, useEffect } from "react"
import { AuditApiService, QuickScanResponse } from "@/lib/audit-api"
import { useToast } from "@/components/ui/use-toast"

interface SmartScanStepProps {
  projectId: number
  url: string
  onComplete: (results: QuickScanResponse) => void
}

export function SmartScanStep({ projectId, url, onComplete }: SmartScanStepProps) {
  const { toast } = useToast()
  const [scanProgress, setScanProgress] = useState(0)
  const [isScanning, setIsScanning] = useState(true)
  const [tasks, setTasks] = useState([
    { id: 1, name: "Initializing browser...", status: "pending" as const },
    { id: 2, name: "Loading page and detecting analytics...", status: "pending" as const },
    { id: 3, name: "Analyzing JavaScript objects...", status: "pending" as const },
  ])

  useEffect(() => {
    const runScan = async () => {
      try {
        // Update task 1 to scanning
        setTasks(prev => prev.map(task => 
          task.id === 1 ? { ...task, status: "scanning" } : task
        ))
        setScanProgress(10)

        // Ensure URL has protocol (scan service will normalize it further)
        let scanUrl = url.trim()
        if (!scanUrl.startsWith('http://') && !scanUrl.startsWith('https://')) {
          scanUrl = `https://${scanUrl}`
        }

        // Call the API
        const results = await AuditApiService.quickAnalyticsScan({
          project_id: projectId,
          url: scanUrl
        })

        // Update progress and tasks
        setTasks(prev => prev.map(task => {
          if (task.id === 1) return { ...task, status: "completed" }
          if (task.id === 2) return { ...task, status: "completed" }
          if (task.id === 3) return { ...task, status: "completed" }
          return task
        }))
        setScanProgress(100)
        setIsScanning(false)

        // Wait a moment then call onComplete with results
        setTimeout(() => {
          onComplete(results)
        }, 1000)

      } catch (error) {
        console.error("Scan failed:", error)
        setIsScanning(false)
        toast({
          title: "Scan Failed",
          description: "Failed to scan the website. Please try again.",
          variant: "destructive",
        })
        // Still call onComplete with error state
        onComplete({
          success: false,
          url: url,
          adobe_beacons_detected: false,
          launch_container_detected: false,
          rsids_found: [],
          beacon_count: 0,
          scan_duration_seconds: 0,
          scan_duration_formatted: "0s",
          js_objects: {
            hasS: false,
            hasSatellite: false,
            hasAppMeasurement: false
          },
          error: error instanceof Error ? error.message : "Unknown error"
        })
      }
    }

    runScan()
  }, [projectId, url, onComplete, toast])

  return (
    <div className="flex-1 bg-white p-8 overflow-y-auto">
      <div className="max-w-2xl mx-auto">
        <div className="flex flex-col items-center mb-8">
          <div className="w-20 h-20 bg-green-100 rounded-lg flex items-center justify-center mb-6">
            <ScanSearch className="w-10 h-10 text-[#166534]" />
          </div>
          
          <div className="w-full mb-2">
            <div className="flex justify-between items-center mb-2">
              <span className="text-sm font-medium text-gray-700">
                {isScanning ? `${scanProgress}% Scanning...` : "Scan Complete"}
              </span>
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2">
              <div
                className="bg-[#22c55e] h-2 rounded-full transition-all duration-300"
                style={{ width: `${scanProgress}%` }}
              />
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {tasks.map((task) => (
            <div
              key={task.id}
              className="flex items-center gap-4 p-4 bg-gray-50 rounded-lg border border-gray-200"
            >
              {task.status === "completed" ? (
                <CheckCircle2 className="w-5 h-5 text-[#22c55e] flex-shrink-0" />
              ) : task.status === "scanning" ? (
                <Loader2 className="w-5 h-5 text-[#22c55e] flex-shrink-0 animate-spin" />
              ) : (
                <div className="w-5 h-5 rounded-full border-2 border-gray-300 flex-shrink-0" />
              )}
              <span
                className={`text-sm ${
                  task.status === "completed"
                    ? "text-gray-600"
                    : task.status === "scanning"
                    ? "text-gray-900 font-medium"
                    : "text-gray-400"
                }`}
              >
                {task.name}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

