"use client"

import { ScanSearch, CheckCircle2, Loader2 } from "lucide-react"
import { useState, useEffect, useRef } from "react"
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
  const [currentActivity, setCurrentActivity] = useState("Initializing...")
  const [tasks, setTasks] = useState([
    { id: 1, name: "Initializing browser...", status: "pending" as const },
    { id: 2, name: "Loading page and detecting analytics...", status: "pending" as const },
    { id: 3, name: "Analyzing JavaScript objects...", status: "pending" as const }, // Hidden from UI but runs automatically in background
  ])
  
  const pollingIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const scanSessionIdRef = useRef<string | null>(null)
  const currentProgressRef = useRef<number>(0) // Track current progress to prevent decreases

  useEffect(() => {
    const runScan = async () => {
      try {
        // Ensure URL has protocol
        let scanUrl = url.trim()
        if (!scanUrl.startsWith('http://') && !scanUrl.startsWith('https://')) {
          scanUrl = `https://${scanUrl}`
        }

        // Start the scan (returns session ID immediately)
        const startResponse = await AuditApiService.quickAnalyticsScan({
          project_id: projectId,
          url: scanUrl
        })
        
        scanSessionIdRef.current = startResponse.scan_session_id
        
        // Start polling for progress
        startProgressPolling()

      } catch (error) {
        console.error("Scan failed:", error)
        setIsScanning(false)
        toast({
          title: "Scan Failed",
          description: "Failed to start scan. Please try again.",
          variant: "destructive",
        })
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

    const startProgressPolling = () => {
      if (!scanSessionIdRef.current) return
      
      const pollStatus = async () => {
        try {
          const status = await AuditApiService.getQuickScanStatus(scanSessionIdRef.current!)
          
          // Update progress - only increase, never decrease
          const newProgress = Math.max(currentProgressRef.current, status.progress_percentage)
          if (newProgress > currentProgressRef.current) {
            currentProgressRef.current = newProgress
            setScanProgress(newProgress)
          }
          setCurrentActivity(status.current_activity)
          
          // Update task statuses based on phase (use the non-decreasing progress)
          updateTasksFromPhase(status.current_phase, currentProgressRef.current)
          
          // Check if completed
          if (status.status === "COMPLETED") {
            stopProgressPolling()
            
            // Get final results
            const results = await AuditApiService.getQuickScanResults(scanSessionIdRef.current!)
            
            // Complete all tasks
            setTasks(prev => prev.map(task => ({ ...task, status: "completed" as const })))
            currentProgressRef.current = 100
            setScanProgress(100)
            setIsScanning(false)
            
            // Wait a moment then call onComplete
            setTimeout(() => {
              onComplete(results)
            }, 1000)
          } else if (status.status === "FAILED") {
            stopProgressPolling()
            setIsScanning(false)
            toast({
              title: "Scan Failed",
              description: status.error || "Scan failed unexpectedly",
              variant: "destructive",
            })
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
              error: status.error || "Unknown error"
            })
          }
        } catch (error) {
          console.error("Error polling scan status:", error)
          // Continue polling on error (might be temporary)
        }
      }
      
      // Poll immediately, then every 500ms
      pollStatus()
      pollingIntervalRef.current = setInterval(pollStatus, 500)
    }

    const updateTasksFromPhase = (phase: string, progress: number) => {
      setTasks(prev => prev.map(task => {
        // Task 1: Initializing browser
        if (task.id === 1) {
          // Check completion first (based on progress) - once completed, stay completed
          if (task.status === "completed" || progress >= 15) {
            return { ...task, status: "completed" as const }
          }
          // Then check if currently scanning (based on phase)
          if (phase === "initializing") {
            return { ...task, status: "scanning" as const }
          }
          // Otherwise keep current state
          return task
        }
        
        // Task 2: Loading page and detecting analytics
        if (task.id === 2) {
          // Check completion first (based on progress) - once completed, stay completed
          if (task.status === "completed" || progress >= 70) {
            return { ...task, status: "completed" as const }
          }
          // Then check if currently scanning (based on phase and previous task completion)
          if (phase === "loading" && progress >= 15) {
            return { ...task, status: "scanning" as const }
          }
          // Otherwise keep current state
          return task
        }
        
        // Task 3: Analyzing JavaScript objects - Hidden from UI but logic still runs automatically
        if (task.id === 3) {
          // Check completion first (based on progress) - once completed, stay completed
          if (task.status === "completed" || progress >= 90) {
            return { ...task, status: "completed" as const }
          }
          // Then check if currently scanning (based on phase and previous task completion)
          if (phase === "analyzing" && progress >= 70) {
            return { ...task, status: "scanning" as const }
          }
          // Otherwise keep current state
          return task
        }
        
        return task
      }))
    }

    const stopProgressPolling = () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current)
        pollingIntervalRef.current = null
      }
    }

    runScan()

    // Cleanup on unmount
    return () => {
      stopProgressPolling()
    }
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
            {currentActivity && (
              <p className="text-xs text-gray-500 mt-1">{currentActivity}</p>
            )}
          </div>
        </div>

        <div className="space-y-4">
          {tasks
            .filter(task => task.id !== 3) // Filter out task 3 (Analyzing JavaScript objects) from UI display
            .map((task) => (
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

