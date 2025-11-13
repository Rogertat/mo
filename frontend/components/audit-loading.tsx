"use client"

import { useState, useEffect, useRef } from "react"
import { Card } from "@/components/ui/card"
import { CheckCircle, Loader2, Square } from "lucide-react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Button } from "@/components/ui/button"
import { AuditApiService } from "@/lib/audit-api"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"

interface AuditLoadingProps {
  readonly depth?: string
  readonly auditSessionId?: string
  readonly auditId?: number
}

export function AuditLoading({ depth = "10", auditSessionId, auditId }: AuditLoadingProps) {
  // Format a date/time in UTC consistently across browsers
  const fmtUtc = (d?: string | number | Date) =>
    new Date(d ?? Date.now()).toLocaleTimeString(undefined, { hour12: true})
  const [logs, setLogs] = useState<string[]>([])
  const [progress, setProgress] = useState<number>(0)
  const [activity, setActivity] = useState<string>("Initializing...")
  const [totalUrls, setTotalUrls] = useState<number>(1)
  const [currentUrlIndex, setCurrentUrlIndex] = useState<number>(0)
  const [isCancelling, setIsCancelling] = useState<boolean>(false)
  const [isCancelled, setIsCancelled] = useState<boolean>(false)
  const [showCancelDialog, setShowCancelDialog] = useState<boolean>(false)
  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const lastLogIndexRef = useRef(0)
  const currentProgressRef = useRef(0)
  const scrollAreaRef = useRef<HTMLDivElement | null>(null)

  const handleCancelClick = () => {
    if (!auditSessionId || isCancelling || isCancelled) return
    setShowCancelDialog(true)
  }

  const handleCancelConfirm = async () => {
    if (!auditSessionId || isCancelling || isCancelled) {
      console.log('❌ Cannot cancel audit: missing session ID or already cancelling/cancelled')
      return
    }

    setShowCancelDialog(false)
    setIsCancelling(true)
    setActivity("Cancelling audit...")

    try {
      console.log(' Attempting to cancel audit with session ID:', auditSessionId)
      console.log(' Audit session ID type:', typeof auditSessionId)
      console.log(' Audit session ID length:', auditSessionId.length)
      
      const cancelResponse = await AuditApiService.cancelAudit(auditSessionId)
      console.log(' Cancel audit response:', cancelResponse)
      
      setIsCancelled(true)
      setActivity("Audit cancelled")
      setLogs(prev => [...prev, `[${fmtUtc()}] 🛑 Audit cancelled by user`])
      
      // Stop polling
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
        pollingRef.current = null
      }

      // Notify parent component
      if (typeof window !== 'undefined') {
        if (window.parent) {
          window.parent.postMessage({ 
            type: 'audit_cancelled', 
            auditSessionId: auditSessionId,
            auditId: auditId 
          }, window.location.origin)
        }
        window.dispatchEvent(new CustomEvent('auditCancelled', { 
          detail: { 
            auditSessionId: auditSessionId,
            auditId: auditId 
          } 
        }))
      }
    } catch (error) {
      console.error('❌ Error cancelling audit:', error)
      console.error('❌ Error details:', {
        message: error instanceof Error ? error.message : 'Unknown error',
        stack: error instanceof Error ? error.stack : undefined,
        auditSessionId
      })
      
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred'
      setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] ❌ Failed to cancel audit: ${errorMessage}`])
      setIsCancelling(false)
      
      // Show error to user
      alert(`Failed to cancel audit: ${errorMessage}`)
    }
  }

  const handleCancelDialogClose = () => {
    setShowCancelDialog(false)
  }

  useEffect(() => {
    const isMultiUrl = depth !== "single"
    const auditType = isMultiUrl ? 'multi-URL' : 'single-page'
    const pageCount = isMultiUrl ? ` (${depth} pages)` : ''
    const startingMessage = `[${fmtUtc()}] Starting ${auditType} audit${pageCount}`
    setLogs([
      startingMessage,
      `[${fmtUtc()}] Initializing audit engine...`
    ])
    // Start at 5% immediately; remaining progress will range 5–99 until finalization
    setProgress(5)
    setActivity("Starting...")
    console.log('🔍 Audit depth:', depth, '| Multi-URL:', isMultiUrl)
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
      const logResponse = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/analytics-presence-audit/${auditSessionId}/logs`)
      if (logResponse.ok) {
        const logData = await logResponse.json()
        const serverLogs = logData.logs || []
        
        if (serverLogs.length > lastLogIndexRef.current) {
          const delta = serverLogs.slice(lastLogIndexRef.current)
          const formatted = delta.map((log: any) => {
            const timestamp = log.timestamp ? fmtUtc(log.timestamp) : fmtUtc()
            return `[${timestamp}] ${log.message}`
          })
          addLogsWithDelay(formatted)
          lastLogIndexRef.current = serverLogs.length
          
              // Update progress based on new logs
              const allFormattedLogs = serverLogs.map((log: any) => {
                const timestamp = log.timestamp ? fmtUtc(log.timestamp) : fmtUtc()
                return `[${timestamp}] ${log.message}`
              })
              const newProgress = calculateProgressFromLogs(allFormattedLogs)
              
              // Only update if progress actually increased
              if (newProgress > currentProgressRef.current) {
                currentProgressRef.current = newProgress
                setProgress(newProgress)
              }
          
              // Update activity based on new progress - URL-based messages
              if (newProgress > currentProgressRef.current) {
            if (newProgress === 0) {
              setActivity("Starting audit...")
            } else if (newProgress < 100) {
              setActivity(`Processing URLs... ${newProgress}% complete`)
            } else if (newProgress === 100) {
              setActivity("Finalizing results...")
              // Don't trigger completion here - wait for explicit status from backend
            }
          }

              // If final log is printed, finish last 1% and emit completion
              if (hasCompletionKeywords(allFormattedLogs) && currentProgressRef.current < 100) {
                currentProgressRef.current = 100
                setProgress(100)
                setActivity("Completed")
                if (typeof window !== 'undefined') {
                  if (window.parent) {
                    window.parent.postMessage({
                      type: 'audit_completed',
                      progress: 100,
                      auditId: auditId 
                    }, window.location.origin)
                  }
                  window.dispatchEvent(new CustomEvent('auditCompleted', {
                    detail: {
                      progress: 100,
                      auditId: auditId
                    }
                  }))
                }
              }
        }
      }
    } catch (error) {
      console.error('Error fetching logs:', error)
    }
  }

  const clampToWorkRange = (val: number) => {
    // Map 0..100 to 5..99 linearly, and clamp to [5,99]
    return Math.min(99, Math.max(5, Math.round(5 + (val / 100) * 94)))
  }

  const hasCompletionKeywords = (allLogs: string[]) => {
    return allLogs.some(l => {
      const ll = l.toLowerCase()
      return ll.includes('audit completed successfully') || ll.includes('all urls processed') || ll.includes('audit finished')
    })
  }

  const calculateProgressFromLogs = (logs: string[]) => {
    // Define detectable per-URL steps (order doesn't matter for counting)
    const STEP_PATTERNS: RegExp[] = [
      /adobe(\s+)?(presence|check|sdk|launch)/i,
      /analytics(\s+)?(presence|check)/i,
      /button(\s+)?(tracking|clicks|listeners?)\s*(configured|done|initialized)?/i,
      /form(\s+)?(tracking|listeners?|submission)\s*(configured|done|initialized)?/i,
      /scroll(\s+)?(tracking|listeners?)\s*(configured|done|initialized)?/i,
    ]

    let totalUrlsDetected: number | null = null
    let completedUrlsDetected = 0

    // Prefer explicit "Completed X/Y URLs" lines
    const completedRegex = /completed (\d+)\/(\d+) urls/i;
    for (const line of logs) {
      const m = completedRegex.exec(line.toLowerCase());
      if (m) {
        const c = parseInt(m[1])
        const t = parseInt(m[2])
        if (!Number.isNaN(t) && t > 0) {
          totalUrlsDetected = t
          completedUrlsDetected = Math.max(completedUrlsDetected, Math.min(c, t))
        }
      }
    }

    // Also consider "Successfully completed URL k/N" entries (count occurrences)
    const singleUrlDoneMatches = logs.filter(l => /successfully completed url (\d+)\/(\d+)/i.test(l))
    if (singleUrlDoneMatches.length > 0) {
      const last = singleUrlDoneMatches[singleUrlDoneMatches.length - 1]
      const urlRegex = /successfully completed url (\d+)\/(\d+)/i;
      const mm = urlRegex.exec(last.toLowerCase())
      if (mm) {
        const t = parseInt(mm[2])
        if (!Number.isNaN(t) && t > 0) {
          totalUrlsDetected = totalUrlsDetected ?? t
          // completed urls equals number of occurrences, bound to total
          completedUrlsDetected = Math.max(completedUrlsDetected, Math.min(singleUrlDoneMatches.length, t))
        }
      }
    }

    // If we still don't know total URLs, try to infer from any "of N" patterns
    if (totalUrlsDetected === null) {
      const numberRegex = /\/(\d+)\b/;
      const anyOfN = logs.map(l => {
        const match = numberRegex.exec(l.toLowerCase());
        return match;
      }).filter(Boolean) as RegExpMatchArray[]
      const candidates = anyOfN.map(m => parseInt(m[1])).filter(n => !Number.isNaN(n) && n > 0)
      if (candidates.length > 0) totalUrlsDetected = Math.max(...candidates)
    }

    // Compute step-level progress approximation
    const stepsPerUrl = STEP_PATTERNS.length
    let totalStepHits = 0
    for (const line of logs) {
      for (const re of STEP_PATTERNS) {
        if (re.test(line)) {
          totalStepHits += 1
        }
      }
    }

    // If we don't know totals, keep visible but minimal; cap at 99 even if completion keywords present
    if (!totalUrlsDetected || totalUrlsDetected <= 0) {
      if (completedUrlsDetected > 0) {
        return 5
      }
      const completed = hasCompletionKeywords(logs)
      return completed ? 99 : 5
    }

    // Derive in-progress steps for the current URL by subtracting full-URL steps
    // Completed URLs should account for stepsPerUrl each; remaining hits belong to current URL
    const consumedByCompleted = completedUrlsDetected * stepsPerUrl
    const completedStepsCurrentUrl = Math.max(0, Math.min(stepsPerUrl, totalStepHits - consumedByCompleted))

    const perUrlShare = 100 / totalUrlsDetected
    const intraUrlShare = perUrlShare / stepsPerUrl

    const base = completedUrlsDetected * perUrlShare
    const intra = completedStepsCurrentUrl * intraUrlShare

    const raw = Math.round(base + intra)
    const scaled = clampToWorkRange(raw)
    // Never return 100 here; final 1% is handled when final log is printed
    return hasCompletionKeywords(logs) ? 99 : scaled
  }

  const fetchStatus = async () => {
    try {
      const statusResponse = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/analytics-presence-audit/${auditSessionId}/status`)
      if (statusResponse.ok) {
        const statusData = await statusResponse.json()
        
        // Check for explicit completion status first
        if (statusData.status === 'COMPLETED') {
          // Only finish to 100% after final logs are printed; otherwise hold at 99%
          if (hasCompletionKeywords(logs)) {
            if (100 > currentProgressRef.current) {
              currentProgressRef.current = 100
              setProgress(100)
              setActivity("Completed")
            }
            if (typeof window !== 'undefined') {
              if (window.parent) {
                window.parent.postMessage({ 
                  type: 'audit_completed', 
                  progress: 100, 
                  auditId: auditId 
                }, window.location.origin)
              }
              window.dispatchEvent(new CustomEvent('auditCompleted', { 
                detail: { 
                  progress: 100, 
                  auditId: auditId 
                } 
              }))
            }
          } else if (99 > currentProgressRef.current) {
            currentProgressRef.current = 99
            setProgress(99)
            setActivity("Finalizing results...")
          }
          return
        }
        
        // Calculate progress using backend hints if available; otherwise from logs
        let computedProgress = 0
        const tUrls = Number(statusData?.total_urls)
        const cUrls = Number(statusData?.completed_urls)
        const stepsPerUrl = Number(statusData?.steps_per_url)
        const completedStepsCurrentUrl = Number(statusData?.completed_steps_current_url)

        if (
          Number.isFinite(tUrls) && tUrls > 0 &&
          Number.isFinite(cUrls) && cUrls >= 0 &&
          Number.isFinite(stepsPerUrl) && stepsPerUrl > 0 &&
          Number.isFinite(completedStepsCurrentUrl) && completedStepsCurrentUrl >= 0
        ) {
          const perUrlShare = 100 / tUrls
          const intraUrlShare = perUrlShare / stepsPerUrl
          const base = Math.min(cUrls, tUrls) * perUrlShare
          const intra = Math.min(completedStepsCurrentUrl, stepsPerUrl) * intraUrlShare
          computedProgress = clampToWorkRange(Math.round(Math.min(100, Math.max(0, base + intra))))
        } else {
          computedProgress = calculateProgressFromLogs(logs)
        }
        
        // Only update if progress actually increased
        if (computedProgress > currentProgressRef.current) {
          currentProgressRef.current = computedProgress
          setProgress(computedProgress)
          
          // Update activity based on current progress - URL-based messages
          if (computedProgress === 0) {
            setActivity("Starting audit...")
          } else if (computedProgress < 100) {
            setActivity(`Processing URLs... ${computedProgress}% complete`)
          } else if (computedProgress === 100) {
            setActivity("Finalizing results...")
          }
        }
        
        // Also use backend activity if available
        if (statusData.current_activity && computedProgress < 100) {
          setActivity(statusData.current_activity)
        }
        
        // Handle multi-URL information from backend
        if (statusData.total_urls) {
          setTotalUrls(statusData.total_urls)
        }
        if (statusData.current_url_index) {
          setCurrentUrlIndex(statusData.current_url_index)
        }
      }
    } catch (error) {
      console.error('Error fetching status:', error)
    }
  }

  // Start polling when component mounts
  useEffect(() => {
    const handlePollingTick = () => {
      if (auditSessionId) {
        fetchLogs()
        fetchStatus()
      } else {
        // Update waiting message
        setLogs(prev => {
          if (prev.length <= 2) {
            const depthText = depth === "single" ? "1 page (single)" : `${depth} pages`
            const timeString = new Date().toLocaleTimeString()
            return [
              `[${timeString}] Starting audit with depth: ${depthText}`,
              `[${timeString}] Waiting for session ID...`
            ]
          }
          return prev
        })
      }
    }

    const startPolling = () => {
      pollingRef.current = setInterval(handlePollingTick, 2000)
      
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

  // Debug log before return
  console.log('Rendering AuditLoading. Current progress state:', progress, 'Activity:', activity)

  // Auto-scroll to bottom when logs update
  useEffect(() => {
    if (scrollAreaRef.current) {
      // Try to find the Radix ScrollArea viewport first
      const scrollContainer = scrollAreaRef.current.querySelector('[data-radix-scroll-area-viewport]')
      if (scrollContainer) {
        scrollContainer.scrollTop = scrollContainer.scrollHeight
      } else {
        // Fallback to direct scrolling on the ScrollArea element
        scrollAreaRef.current.scrollTop = scrollAreaRef.current.scrollHeight
      }
    }
  }, [logs])

  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <Card className="w-full max-w-3xl p-8">
        <div className="mb-8 text-center">
          <h1 className="mb-2 text-3xl font-bold text-gray-900">Website Audit in Progress</h1>
          <p className="text-gray-600">Please wait while we analyze your website...</p>
          <div className="mt-2 space-y-1">
            <p className="text-sm text-gray-500">
              Audit Depth: {depth === "single" ? "1 page (single)" : `${depth} pages`}
            </p>
            {totalUrls > 1 && (
              <p className="text-sm font-medium text-blue-600">
                🔄 Multi-URL audit: Processing page {currentUrlIndex} of {totalUrls}
              </p>
            )}
          </div>
        </div>

        <div className="space-y-2 mb-6">
          <div className="flex items-center gap-2 text-sm text-gray-600">
            <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
            <span>{activity}</span>
          </div>
          <div className="w-full h-3 bg-gray-100 rounded">
              <div className="h-3 rounded bg-blue-500 transition-all duration-500" style={{ width: `${Math.min(100, Math.max(0, progress))}%` }} />
          </div>
            <div className="text-right text-xs text-gray-500 font-medium">{Math.round(progress)}%</div>
          
          {/* Stop Audit Button */}
          {!isCancelled && auditSessionId && (
            <div className="flex justify-center mt-4">
              <Button
                onClick={handleCancelClick}
                disabled={isCancelling}
                variant="destructive"
                size="sm"
                className="flex items-center gap-2"
              >
                <Square className="h-4 w-4" />
                {isCancelling ? "Cancelling..." : "Stop Audit"}
              </Button>
            </div>
          )}
        </div>

        <div className="mt-6 border-t pt-6">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Audit Log</h3>
          <ScrollArea ref={scrollAreaRef} className="h-64 rounded-lg border bg-gray-50 p-4">
            <div className="space-y-1 font-mono text-xs">
              {logs.map((log, index) => (
                <div key={`log-${index}-${log.substring(0, 30)}`} className="text-gray-700">
                  {log}
                </div>
              ))}
            </div>
          </ScrollArea>
        </div>

            {/* Completion chip shown when audit is actually completed or cancelled */}
            {activity === "Completed" && (
          <div className="mt-8 text-center">
            <div className="inline-flex items-center gap-2 rounded-full bg-green-100 px-4 py-2 text-sm font-medium text-green-700">
              <CheckCircle className="h-4 w-4" />
              Audit Complete
            </div>
          </div>
        )}
        
        {/* Cancelled chip shown when audit is cancelled */}
        {isCancelled && (
          <div className="mt-8 text-center">
            <div className="inline-flex items-center gap-2 rounded-full bg-red-100 px-4 py-2 text-sm font-medium text-red-700">
              <Square className="h-4 w-4" />
              Audit Cancelled
            </div>
          </div>
        )}
      </Card>

      {/* Cancel Confirmation Dialog */}
      <AlertDialog open={showCancelDialog} onOpenChange={setShowCancelDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Stop Audit</AlertDialogTitle>
            <AlertDialogDescription>
              Are you sure you want to stop this audit? This action cannot be undone and any progress will be lost.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancelDialogClose}>
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction 
              onClick={handleCancelConfirm}
              className="bg-red-600 hover:bg-red-700"
            >
              Stop Audit
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

