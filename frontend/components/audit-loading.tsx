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
  depth?: string
  auditSessionId?: string
  auditId?: number
}

export function AuditLoading({ depth = "10", auditSessionId, auditId }: AuditLoadingProps) {
  // Format a date/time in UTC consistently across browsers
  const fmtUtc = (d?: string | number | Date) =>
    new Date(d ?? Date.now()).toLocaleTimeString('en-US', { hour12: true, timeZone: 'UTC' })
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
      console.log('🛑 Attempting to cancel audit with session ID:', auditSessionId)
      console.log('🛑 Audit session ID type:', typeof auditSessionId)
      console.log('🛑 Audit session ID length:', auditSessionId.length)
      
      const cancelResponse = await AuditApiService.cancelAudit(auditSessionId)
      console.log('✅ Cancel audit response:', cancelResponse)
      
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
          }, '*')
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
    setLogs([
      `[${fmtUtc()}] Starting ${isMultiUrl ? `multi-URL` : `single-page`} audit${isMultiUrl ? ` (${depth} pages)` : ""}`,
      `[${fmtUtc()}] Initializing audit engine...`
    ])
    // Set initial progress to 0% and let logs determine progress
    setProgress(0)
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
        }
      }
    } catch (error) {
      console.error('Error fetching logs:', error)
    }
  }

  const calculateProgressFromLogs = (logs: string[]) => {
    let progress = 0
    
    // Check for URL-based progress (both single and multi-URL audits)
    for (const log of logs) {
      const logLower = log.toLowerCase()
      
      // Multi-URL progress: Look for "Completed X/Y URLs" pattern
      const urlProgressMatch = logLower.match(/completed (\d+)\/(\d+) urls/i)
      if (urlProgressMatch) {
        const completed = parseInt(urlProgressMatch[1])
        const total = parseInt(urlProgressMatch[2])
        if (total > 0 && completed >= 0 && completed <= total) {
          // Simple URL-based progress: (completed / total) * 100
          const calculatedProgress = Math.round((completed / total) * 100)
          progress = Math.max(progress, Math.min(100, Math.max(0, calculatedProgress)))
        }
      }
      
      // Single URL progress: Look for "Successfully completed URL X/Y" pattern
      // Note: "URL 5/11" means "5th URL out of 11 total has completed", so we need to track completed URLs
      const singleUrlProgressMatch = logLower.match(/successfully completed url (\d+)\/(\d+)/i)
      if (singleUrlProgressMatch) {
        const completedUrlIndex = parseInt(singleUrlProgressMatch[1])  // e.g., 5 for "URL 5/11"
        const total = parseInt(singleUrlProgressMatch[2])              // e.g., 11 for "URL 5/11"
        
        // We need to track which URLs have been completed to get accurate count
        // For now, let's use a simple approach: assume each log entry means 1 more URL completed
        // This is not perfect but will work for the current implementation
        if (total > 0) {
          // Count how many "Successfully completed URL" entries we have
          const completedUrls = logs.filter(log => 
            log.toLowerCase().includes('successfully completed url')
          ).length
          
          const calculatedProgress = Math.round((completedUrls / total) * 100)
          progress = Math.max(progress, Math.min(100, Math.max(0, calculatedProgress)))
        }
      }
      
      // Fallback: Look for completion indicators (only for actual audit completion)
      if ((logLower.includes('audit completed successfully') || 
           logLower.includes('all urls processed') ||
           logLower.includes('audit finished')) && progress < 100) {
        progress = 100
      }
    }
    
    return progress
  }

  const fetchStatus = async () => {
    try {
      const statusResponse = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/analytics-presence-audit/${auditSessionId}/status`)
      if (statusResponse.ok) {
        const statusData = await statusResponse.json()
        
        // Check for explicit completion status first
        if (statusData.status === 'COMPLETED') {
          setProgress(100)
          setActivity("Completed")
          currentProgressRef.current = 100
          
          // Trigger completion callback
          if (typeof window !== 'undefined') {
            if (window.parent) {
              window.parent.postMessage({ 
                type: 'audit_completed', 
                progress: 100, 
                auditId: auditId 
              }, '*')
            }
            window.dispatchEvent(new CustomEvent('auditCompleted', { 
              detail: { 
                progress: 100, 
                auditId: auditId 
              } 
            }))
          }
          return
        }
        
        // Calculate progress from logs for running audits
        const logProgress = calculateProgressFromLogs(logs)
        
        // Only update if progress actually increased
        if (logProgress > currentProgressRef.current) {
          currentProgressRef.current = logProgress
          setProgress(logProgress)
          
          // Update activity based on current progress - URL-based messages
          if (logProgress === 0) {
            setActivity("Starting audit...")
          } else if (logProgress < 100) {
            setActivity(`Processing URLs... ${logProgress}% complete`)
          } else if (logProgress === 100) {
            setActivity("Finalizing results...")
          }
        }
        
        // Also use backend activity if available
        if (statusData.current_activity && logProgress < 100) {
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
            <p className="text-sm text-gray-500">Audit Depth: {depth} pages</p>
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
                <div key={index} className="text-gray-700">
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

