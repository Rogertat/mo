"use client"

import { ScanSearch, CheckCircle2, Loader2, Square } from "lucide-react"
import { useState, useEffect, useRef, useCallback } from "react"
import { AuditApiService, QuickScanResponse } from "@/lib/audit-api"
import { ensureScanUrl } from "@/lib/audit-url-normalize"
import { useToast } from "@/components/ui/use-toast"
import { Button } from "@/components/ui/button"

interface SmartScanStepProps {
  readonly projectId: number
  readonly url: string
  readonly onComplete: (results: QuickScanResponse) => void
  /** Optional: notified when the user stops the scan before completion. */
  readonly onCancelled?: () => void
}

type TaskStatus = "pending" | "scanning" | "completed"
type Task = { id: number; name: string; status: TaskStatus }

const MAX_POLLING_DURATION = 5 * 60 * 1000 // 5 minutes
const POLLING_INTERVAL = 1500 // 1.5s to reduce API noise during scan status polling
const MAX_RETRY_ATTEMPTS = 3

// Explicit Wait Strategy - wait until session exists before polling
const SESSION_WAIT_TIMEOUT = 10000 // Wait up to 10 seconds for session to exist
const SESSION_WAIT_INTERVAL = 200 // Check every 200ms if session exists

export function SmartScanStep({ projectId, url, onComplete, onCancelled }: SmartScanStepProps) {
  const { toast } = useToast()

  const [scanProgress, setScanProgress] = useState(0)
  const [isScanning, setIsScanning] = useState(true)
  const [isStopping, setIsStopping] = useState(false)
  const [currentActivity, setCurrentActivity] = useState("Initializing...")
  const [tasks, setTasks] = useState<Task[]>([
    { id: 1, name: "Initializing browser...", status: "pending" },
    { id: 2, name: "Loading page and detecting analytics...", status: "pending" },
    { id: 3, name: "Analyzing JavaScript objects...", status: "pending" }, // Hidden from UI but runs automatically in background
  ])
  
  const pollingIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const scanSessionIdRef = useRef<string | null>(null)
  const currentProgressRef = useRef<number>(0) // Track current progress to prevent decreases
  const onCompleteRef = useRef(onComplete) // Store latest onComplete callback
  const onCancelledRef = useRef(onCancelled)
  const pollingStartTimeRef = useRef<number | null>(null) // Track when polling started
  const timeoutIdRef = useRef<NodeJS.Timeout | null>(null) // Track setTimeout for onComplete
  const retryCountRef = useRef<number>(0) // Track consecutive errors
  const isScanningRef = useRef<boolean>(false) // Track if scan is in progress
  const abortControllerRef = useRef<AbortController | null>(null) // Abort controller for cancellation

  // Update ref when onComplete changes
  useEffect(() => {
    onCompleteRef.current = onComplete
  }, [onComplete])

  useEffect(() => {
    onCancelledRef.current = onCancelled
  }, [onCancelled])

  // Reset state function
  const resetState = useCallback(() => {
    setScanProgress(0)
    setIsScanning(true)
    setCurrentActivity("Initializing...")
    setTasks([
      { id: 1, name: "Initializing browser...", status: "pending" },
      { id: 2, name: "Loading page and detecting analytics...", status: "pending" },
      { id: 3, name: "Analyzing JavaScript objects...", status: "pending" },
    ])
    currentProgressRef.current = 0
    retryCountRef.current = 0
    pollingStartTimeRef.current = null
  }, [])

  const stopProgressPolling = useCallback(() => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current)
      pollingIntervalRef.current = null
    }
    if (timeoutIdRef.current) {
      clearTimeout(timeoutIdRef.current)
      timeoutIdRef.current = null
    }
    pollingStartTimeRef.current = null
  }, [])

  const handleScanComplete = useCallback((results: QuickScanResponse) => {
    stopProgressPolling()
    setIsScanning(false)
    setTasks(prev => prev.map(task => ({ ...task, status: "completed" as TaskStatus })))
    currentProgressRef.current = 100
    setScanProgress(100)
    
    // Use timeout but store it for cleanup
    timeoutIdRef.current = setTimeout(() => {
      onCompleteRef.current(results)
      timeoutIdRef.current = null
    }, 1000)
  }, [stopProgressPolling])

  const handleScanFailure = useCallback((error: string) => {
    stopProgressPolling()
    setIsScanning(false)
    toast({
      title: "Scan Failed",
      description: error || "Scan failed unexpectedly",
      variant: "destructive",
    })
    onCompleteRef.current({
      success: false,
      url: url,
      adobe_beacons_detected: false,
      launch_container_detected: false,
      rsids_found: [],
      beacon_count: 0,
      websdk_detected: false,
      websdk_edge_requests: [],
      tealium_detected: false,
      tealium_requests: [],
      gtm_detected: false,
      gtm_requests: [],
      ga_detected: false,
      ga_requests: [],
      scan_duration_seconds: 0,
      scan_duration_formatted: "0s",
      js_objects: {
        hasS: false,
        hasSatellite: false,
        hasAppMeasurement: false,
        hasAlloy: false,
        hasUtag: false,
        hasDataLayer: false,
        hasGoogleTagManager: false,
        hasGtag: false
      },
      error: error || "Unknown error"
    })
  }, [url, toast, stopProgressPolling])

  const handleStopScan = useCallback(async () => {
    if (isStopping) return
    setIsStopping(true)
    stopProgressPolling()
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    const sessionId = scanSessionIdRef.current
    try {
      if (sessionId) {
        await AuditApiService.cancelQuickScan(sessionId)
      }
    } catch (error) {
      console.warn("Failed to cancel smart scan:", error)
    } finally {
      setIsScanning(false)
      setIsStopping(false)
      isScanningRef.current = false
      setCurrentActivity("Scan cancelled")
      toast({
        title: "Quick Scan stopped",
        description: "The scan was cancelled before it completed.",
      })
      onCancelledRef.current?.()
    }
  }, [isStopping, stopProgressPolling, toast])

  useEffect(() => {
    // Reset state when starting new scan
    resetState()
    
    // Stop any existing polling before starting new scan
    stopProgressPolling()
    
    // Abort any ongoing scan
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    
    // Create new abort controller for this scan
    abortControllerRef.current = new AbortController()
    const signal = abortControllerRef.current.signal

    const runScan = async () => {
      // Prevent concurrent scans
      if (isScanningRef.current) {
        console.warn("Scan already in progress, skipping")
        return
      }

      isScanningRef.current = true

      try {
        const scanUrl = ensureScanUrl(url)

        // Check if aborted
        if (signal.aborted) return

        // Start the scan (returns session ID immediately)
        const startResponse = await AuditApiService.quickAnalyticsScan({
          project_id: projectId,
          url: scanUrl
        })
        
        // Check if aborted
        if (signal.aborted) return
        
        scanSessionIdRef.current = startResponse.scan_session_id
        
        // Start polling for progress (with explicit wait for session)
        await startProgressPolling()

      } catch (error) {
        if (signal.aborted) return
        
        // Use console.warn for expected scan failures to avoid triggering chunk error handler
        console.warn("Scan failed:", error)
        handleScanFailure(error instanceof Error ? error.message : "Failed to start scan. Please try again.")
      } finally {
        isScanningRef.current = false
      }
    }

    // Extract pollStatus function to reduce nesting levels
    const pollStatus = async () => {
      // Check if aborted
      if (signal.aborted) {
        stopProgressPolling()
        return
      }

      try {
        // Check for timeout
        if (pollingStartTimeRef.current) {
          const elapsed = Date.now() - pollingStartTimeRef.current
          if (elapsed > MAX_POLLING_DURATION) {
            // Use console.warn to avoid triggering chunk error handler
            console.warn("Polling timeout reached, stopping poll")
            handleScanFailure("Scan took too long to complete. Please try again.")
            return
          }
        }

        const scanSessionId = scanSessionIdRef.current;
        if (!scanSessionId) {
          // Use console.warn to avoid triggering chunk error handler
          console.warn('Scan session ID is not available');
          return;
        }
        const status = await AuditApiService.getQuickScanStatus(scanSessionId)
        
        // Reset retry count on success
        retryCountRef.current = 0
        
        // Update progress - only increase, never decrease
        const newProgress = Math.max(currentProgressRef.current, status.progress_percentage)
        if (newProgress > currentProgressRef.current) {
          currentProgressRef.current = newProgress
          setScanProgress(newProgress)
        }
        setCurrentActivity(status.current_activity)
        
        // Update task statuses based on phase
        updateTasksFromPhase(status.current_phase, currentProgressRef.current)
        
        // Check if completed
        if (status.status === "COMPLETED") {
          // Get final results
          const scanSessionIdForResults = scanSessionIdRef.current;
          if (!scanSessionIdForResults) {
            // Use console.warn to avoid triggering chunk error handler
            console.warn('Scan session ID is not available');
            return;
          }
          const results = await AuditApiService.getQuickScanResults(scanSessionIdForResults)
          handleScanComplete(results)
        } else if (status.status === "CANCELLED") {
          stopProgressPolling()
          setIsScanning(false)
          setCurrentActivity("Scan cancelled")
          onCancelledRef.current?.()
        } else if (status.status === "FAILED") {
          handleScanFailure(status.error ?? "Scan failed unexpectedly")
        }
        // If status is still "RUNNING", continue polling
      } catch (error: any) {
        // Handle "Scan session not found" errors gracefully
        const isSessionNotFound = 
          error?.status === 404 || 
          error?.message?.toLowerCase().includes('scan session not found') ||
          error?.message?.toLowerCase().includes('not found')
        
        if (isSessionNotFound) {
          // Session might not be ready yet or was cleaned up
          // Silently retry without logging to console
          retryCountRef.current += 1
          
          // Only fail if we've retried many times (session likely doesn't exist)
          if (retryCountRef.current >= MAX_RETRY_ATTEMPTS * 2) {
            // Log only after many retries
            console.warn("Scan session not found after multiple retries, stopping poll")
            handleScanFailure("Scan session expired or was not found. Please try again.")
            return
          }
          
          // Continue polling silently - session might be initializing
          return
        }
        
        // For other errors, log them but continue retrying
        // Use console.warn instead of console.error to avoid triggering chunk error handler
        console.warn("Error polling scan status:", error)
        
        // Increment retry count
        retryCountRef.current += 1
        
        // Stop polling after max retries
        if (retryCountRef.current >= MAX_RETRY_ATTEMPTS) {
          // Use console.warn to avoid triggering chunk error handler for expected failures
          console.warn("Max retry attempts reached, stopping poll")
          handleScanFailure("Failed to get scan status after multiple attempts. Please try again.")
          return
        }
        
        // Continue polling on error (might be temporary)
      }
    }

    const startProgressPolling = async () => {
      // CRITICAL: Prevent multiple polling intervals
      if (pollingIntervalRef.current) {
        console.warn("Polling already in progress, skipping new interval")
        return
      }
      
      if (!scanSessionIdRef.current) {
        // Use console.warn to avoid triggering chunk error handler
        console.warn("No scan session ID available for polling")
        return
      }

      const sessionId = scanSessionIdRef.current
      
      // EXPLICIT WAIT: Wait until session actually exists before starting regular polling
      console.log(`Waiting for session ${sessionId} to be available...`)
      const waitStartTime = Date.now()
      let sessionExists = false
      
      while (!sessionExists && (Date.now() - waitStartTime) < SESSION_WAIT_TIMEOUT) {
        try {
          // Try to get status - if it succeeds, session exists
          await AuditApiService.getQuickScanStatus(sessionId)
          sessionExists = true
          console.log(`Session ${sessionId} confirmed to exist after ${Date.now() - waitStartTime}ms`)
          break
        } catch (error: any) {
          // Check if error is "Scan session not found" (404)
          const isSessionNotFound = 
            error?.status === 404 || 
            error?.message?.toLowerCase().includes('scan session not found') ||
            error?.message?.toLowerCase().includes('not found')
          
          if (isSessionNotFound) {
            // Session not ready yet, wait and retry silently
            await new Promise(resolve => setTimeout(resolve, SESSION_WAIT_INTERVAL))
            continue
          } else {
            // Different error - still wait and retry (might be temporary network issue)
            // Don't log these errors during wait phase - they're expected
            await new Promise(resolve => setTimeout(resolve, SESSION_WAIT_INTERVAL))
          }
        }
      }
      
      if (!sessionExists) {
        // Use console.warn to avoid triggering chunk error handler
        console.warn(`Session ${sessionId} not found after ${SESSION_WAIT_TIMEOUT}ms timeout`)
        handleScanFailure("Scan session could not be initialized. Please try again.")
        return
      }
      
      // Track when polling started
      pollingStartTimeRef.current = Date.now()
      retryCountRef.current = 0
      
      // Start regular polling now that session is confirmed to exist
      pollStatus()
      pollingIntervalRef.current = setInterval(pollStatus, POLLING_INTERVAL)
    }

    // Helper function to update task 1 status
    const updateTask1Status = (task: Task, phase: string, progress: number): Task => {
      if (task.status === "completed" || progress >= 15) {
        return { ...task, status: "completed" as TaskStatus }
      }
      if (phase === "initializing") {
        return { ...task, status: "scanning" as TaskStatus }
      }
      return task
    }

    // Helper function to update task 2 status
    const updateTask2Status = (task: Task, phase: string, progress: number): Task => {
      if (task.status === "completed" || progress >= 70) {
        return { ...task, status: "completed" as TaskStatus }
      }
      if (phase === "loading" && progress >= 15) {
        return { ...task, status: "scanning" as TaskStatus }
      }
      return task
    }

    // Helper function to update task 3 status
    const updateTask3Status = (task: Task, phase: string, progress: number): Task => {
      if (task.status === "completed" || progress >= 90) {
        return { ...task, status: "completed" as TaskStatus }
      }
      if (phase === "analyzing" && progress >= 70) {
        return { ...task, status: "scanning" as TaskStatus }
      }
      return task
    }

    const updateTasksFromPhase = (phase: string, progress: number) => {
      setTasks(prev => prev.map(task => {
        if (task.id === 1) {
          return updateTask1Status(task, phase, progress)
        }
        if (task.id === 2) {
          return updateTask2Status(task, phase, progress)
        }
        if (task.id === 3) {
          return updateTask3Status(task, phase, progress)
        }
        return task
      }))
    }

    runScan()

    // Cleanup on unmount or dependency change
    return () => {
      // Abort ongoing scan
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
      
      // Stop polling
      stopProgressPolling()
      
      // Clear timeout
      if (timeoutIdRef.current) {
        clearTimeout(timeoutIdRef.current)
        timeoutIdRef.current = null
      }
      
      // Reset scan flag
      isScanningRef.current = false
    }
  }, [projectId, url, resetState, stopProgressPolling, handleScanComplete, handleScanFailure])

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

          {isScanning ? (
            <Button
              type="button"
              variant="destructive"
              size="sm"
              className="mt-4 gap-1.5"
              disabled={isStopping}
              onClick={() => handleStopScan().catch(() => {})}
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              {isStopping ? "Stopping..." : "Stop Scan"}
            </Button>
          ) : null}
        </div>

        <div className="space-y-4">
          {tasks
            .filter(task => task.id !== 3) // Filter out task 3 (Analyzing JavaScript objects) from UI display
            .map((task) => (
            <div
              key={task.id}
              className="flex items-center gap-4 p-4 bg-gray-50 rounded-lg border border-gray-200"
            >
              {(() => {
                if (task.status === "completed") {
                  return <CheckCircle2 className="w-5 h-5 text-[#22c55e] flex-shrink-0" />;
                }
                if (task.status === "scanning") {
                  return <Loader2 className="w-5 h-5 text-[#22c55e] flex-shrink-0 animate-spin" />;
                }
                return <div className="w-5 h-5 rounded-full border-2 border-gray-300 flex-shrink-0" />;
              })()}
              <span
                className={(() => {
                  if (task.status === "completed") {
                    return "text-sm text-gray-600";
                  }
                  if (task.status === "scanning") {
                    return "text-sm text-gray-900 font-medium";
                  }
                  return "text-sm text-gray-400";
                })()}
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

