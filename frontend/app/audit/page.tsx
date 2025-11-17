"use client"

import { useState, useEffect, useCallback, Suspense } from "react"
import { useSearchParams, useRouter } from "next/navigation"
import { dynamicWithRetry } from "@/utils/dynamic-import-with-retry"
import { auditWebSocket } from "@/services/audit-websocket"
import { AuditApiService } from "@/lib/audit-api"

// Dynamic imports with retry - these will be loaded only when needed
// This prevents chunk errors by splitting large components into separate chunks
const AuditDashboard = dynamicWithRetry(
  () => import("@/components/audit-dashboard").then(m => ({ default: m.AuditDashboard })),
  { 
    loading: () => (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    )
  }
)

const AuditLoading = dynamicWithRetry(
  () => import("@/components/audit-loading").then(m => ({ default: m.AuditLoading })),
  { 
    loading: () => (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    )
  }
)

const AuditResults = dynamicWithRetry(
  () => import("@/components/audit-results-real").then(m => ({ default: m.AuditResults })),
  { 
    loading: () => (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    )
  }
)

const AuditDepthDialog = dynamicWithRetry(
  () => import("@/components/audit-depth-dialog").then(m => ({ default: m.AuditDepthDialog })),
  { ssr: false }
)

const ProjectSelectionDialog = dynamicWithRetry(
  () => import("@/components/project-selection-dialog").then(m => ({ default: m.ProjectSelectionDialog })),
  { ssr: false }
)

// Inner component that uses searchParams - must be wrapped in Suspense
function AuditPageContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const isOpenedInNewTab = searchParams.get('fromNewTab') === 'true'
  const initialAuditId = searchParams.get('auditId')
  const initialAuditSessionId = searchParams.get('auditSessionId')
  const initialProjectId = searchParams.get('projectId')
  const initialDepth = searchParams.get('auditDepth') // Get depth from URL
  const skipLoading = searchParams.get('skipLoading') === 'true' // Skip loading view for completed audits
  
  const [view, setView] = useState<"dashboard" | "loading" | "results">(
    isOpenedInNewTab && initialAuditSessionId 
      ? (skipLoading ? "results" : "loading") 
      : "dashboard"
  )
  const [isCheckingAuditStatus, setIsCheckingAuditStatus] = useState(false)
  const [selectedProject, setSelectedProject] = useState<any>(null)
  const [showProjectDialog, setShowProjectDialog] = useState(false)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [auditDepth, setAuditDepth] = useState<string>(initialDepth || "10") // Use depth from URL if available
  const [currentAuditId, setCurrentAuditId] = useState<number | null>(
    initialAuditId ? parseInt(initialAuditId) : null
  )
  const [currentAuditSessionId, setCurrentAuditSessionId] = useState<string | null>(
    initialAuditSessionId || null
  )
  const [projects, setProjects] = useState<any[]>([])

  // Load projects on component mount
  useEffect(() => {
    loadProjects()
    
    // If opened in new tab with project ID, load the project
    if (isOpenedInNewTab && initialProjectId) {
      const projectId = parseInt(initialProjectId)
      const project = projects.find(p => p.id === projectId)
      if (project) {
        setSelectedProject(project)
      }
    }
  }, [])
  
  // Load project if projectId is provided in URL
  useEffect(() => {
    if (initialProjectId && projects.length > 0) {
      const projectId = parseInt(initialProjectId)
      const project = projects.find(p => p.id === projectId)
      if (project) {
        setSelectedProject(project)
      }
    }
    
    // If depth is provided in URL (from new tab), use it
    if (initialDepth) {
      setAuditDepth(initialDepth)
      console.log('📊 Depth loaded from URL:', initialDepth)
    }
  }, [projects, initialProjectId, initialDepth])

  // Check audit status when opened from new tab (e.g., via eye icon) to skip loading if already completed
  useEffect(() => {
    if (isOpenedInNewTab && initialAuditSessionId && !isCheckingAuditStatus) {
      // If skipLoading is true, we already know it's completed, just set the IDs and go to results
      if (skipLoading) {
        if (initialAuditId) {
          setCurrentAuditId(parseInt(initialAuditId))
        }
        setCurrentAuditSessionId(initialAuditSessionId)
        setView("results")
        return
      }
      
      // Otherwise, check audit status
      setIsCheckingAuditStatus(true)
      
      // Check if audit is already completed
      const checkAuditStatus = async () => {
        try {
          // Define completed statuses
          const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]
          
          let audit: any = null
          let isCompleted = false
          
          // If we have auditId, try to get audit by ID first (faster)
          if (initialAuditId) {
            try {
              audit = await AuditApiService.getAuditById(parseInt(initialAuditId))
              if (audit) {
                isCompleted = audit.overall_status && completedStatuses.includes(audit.overall_status.toUpperCase())
              }
            } catch (err) {
              // Fallback to session ID if ID lookup fails
              console.log('Could not fetch audit by ID, trying session ID...')
            }
          }
          
          // If we don't have audit yet, fetch by session ID
          if (!audit) {
            audit = await AuditApiService.getAuditBySessionId(initialAuditSessionId)
            if (audit) {
              isCompleted = audit.overall_status && completedStatuses.includes(audit.overall_status.toUpperCase())
            }
          }
          
          if (isCompleted) {
            // Audit is completed, go directly to results view
            if (audit.id) {
              setCurrentAuditId(audit.id)
            }
            setCurrentAuditSessionId(initialAuditSessionId)
            setView("results")
          } else {
            // Audit is still in progress, show loading view
            if (audit?.id) {
              setCurrentAuditId(audit.id)
            }
            setCurrentAuditSessionId(initialAuditSessionId)
            // View is already set to "loading" by default
          }
        } catch (error) {
          console.error('Error checking audit status:', error)
          // On error, default to loading view
          setCurrentAuditSessionId(initialAuditSessionId)
          if (initialAuditId) {
            setCurrentAuditId(parseInt(initialAuditId))
          }
        } finally {
          setIsCheckingAuditStatus(false)
        }
      }
      
      checkAuditStatus()
    }
  }, [isOpenedInNewTab, initialAuditSessionId, initialAuditId, isCheckingAuditStatus, skipLoading])

  // Auto-show results if auditId or auditSessionId is in URL (for saved audit results)
  useEffect(() => {
    if ((initialAuditId || initialAuditSessionId) && !isOpenedInNewTab && view === "dashboard") {
      // If we have auditId or auditSessionId in URL and we're not in a new tab, show results
      if (initialAuditId) {
        setCurrentAuditId(parseInt(initialAuditId))
      }
      if (initialAuditSessionId) {
        setCurrentAuditSessionId(initialAuditSessionId)
      }
      // Switch to results view after a brief delay to ensure state is set
      setTimeout(() => {
        setView("results")
      }, 100)
    }
  }, [initialAuditId, initialAuditSessionId, isOpenedInNewTab, view])

  // Helper: Map database status to clean UI status
  const getCleanStatus = (dbStatus: string): string => {
    if (!dbStatus) return 'Yet to start'
    const status = dbStatus.toUpperCase()
    if (status === 'COMPLETED') return 'Completed'
    if (status === 'CANCELLED') return 'Cancelled'
    if (status === 'FAILED') return 'Failed'
    // Business results (FAIL, WARN, PASS, etc.) mean audit completed successfully
    if (status === 'FAIL' || status === 'WARN' || status === 'PASS' || 
        status === 'POOR' || status === 'EXCELLENT' || status === 'GOOD' || status === 'FAIR' || status === 'CRITICAL') {
      return 'Completed'
    }
    if (status === 'RUNNING') return 'In Progress'
    return 'Yet to start'
  }

  // Helper: Determine health score based on audit status
  const determineHealthScore = (
    cleanStatus: string,
    latest: any,
    audits: any[],
    projectXdrStatus: number | undefined
  ): number | undefined => {
    let healthScore: number | undefined = undefined
    
    if (cleanStatus === 'Completed') {
      healthScore = latest?.health_score
    } else if (cleanStatus === 'In Progress') {
      const completedAudit = audits.find(audit => {
        const auditStatus = getCleanStatus(audit.overall_status)
        return auditStatus === 'Completed'
      })
      if (completedAudit) {
        healthScore = completedAudit.health_score
      }
    }
    
    // Fallback to xdr_status for edge cases
    if (healthScore === undefined && cleanStatus !== 'Yet to start' && cleanStatus !== 'In Progress' && cleanStatus !== 'Cancelled') {
      healthScore = projectXdrStatus
    }
    
    return healthScore
  }

  // Helper: Get audit session ID for project
  const getAuditSessionId = (cleanStatus: string, latest: any, audits: any[], projectId: number): string | undefined => {
    let auditSessionId: string | undefined = undefined
    
    if (cleanStatus === 'In Progress') {
      if (latest?.audit_session_id) {
        auditSessionId = latest.audit_session_id
      } else {
        const runningAudit = audits.find(audit => {
          const status = audit.overall_status?.toUpperCase()
          return (status === 'RUNNING' || status === 'IN PROGRESS') && audit.audit_session_id
        })
        if (runningAudit?.audit_session_id) {
          auditSessionId = runningAudit.audit_session_id
        }
      }
      
      if (!auditSessionId) {
        console.warn(`⚠️ No audit_session_id found for project ${projectId} with status "In Progress"`, {
          projectId: projectId,
          latestAudit: latest,
          allAudits: audits.map(a => ({ id: a.id, status: a.overall_status, sessionId: a.audit_session_id }))
        })
      }
    } else if (cleanStatus === 'Completed' && latest?.audit_session_id) {
      auditSessionId = latest.audit_session_id
    }
    
    return auditSessionId
  }

  const loadProjects = async () => {
    try {
      const projectData = await AuditApiService.getProjects()
      console.log("Loaded projects:", projectData)
      const list = Array.isArray(projectData) ? projectData : []

      // Enrich with latest audit health score for Tag Health display
      const enriched = await Promise.all(list.map(async (p) => {
        try {
          if (!p?.id) return p
          const projAudits = await AuditApiService.getProjectAudits(p.id)
          const audits = Array.isArray(projAudits?.audits) ? projAudits.audits : []
          const latest = audits.length > 0 ? audits[0] : null
          
          const cleanStatus = latest ? getCleanStatus(latest.overall_status) : 'Yet to start'
          const healthScore = determineHealthScore(cleanStatus, latest, audits, p.xdr_status)
          const auditSessionId = getAuditSessionId(cleanStatus, latest, audits, p.id)

          return { 
            ...p, 
            latest_health_score: healthScore,
            latest_status: cleanStatus,
            latest_audit_session_id: auditSessionId
          }
        } catch {
          return { ...p }
        }
      }))

      setProjects(enriched)
      
      // Set up polling if there are audits in progress
      const hasInProgressAudits = enriched.some((p: any) => 
        p.latest_status === 'In Progress'
      )
      
      if (hasInProgressAudits) {
        // Schedule next refresh in 5 seconds
        setTimeout(() => {
          loadProjects()
        }, 5000)
      }
    } catch (err) {
      console.error("Error loading projects:", err)
      setProjects([])
    }
  }
  
  // Set up polling when projects have in-progress audits
  useEffect(() => {
    const hasInProgressAudits = projects.some(p => 
      p.latest_status === 'In Progress'
    )
    
    if (hasInProgressAudits) {
      const interval = setInterval(() => {
        loadProjects()
      }, 5000)
      
      return () => clearInterval(interval)
    }
  }, [projects])

  const handleStartAudit = async (projectName?: string, url?: string) => {
    // If a specific project name is provided, find project and show depth dialog
    if (projectName && Array.isArray(projects) && projects.length > 0) {
      const project = projects.find(p => p.title === projectName || p.project_name === projectName)
      if (project) {
        // If a URL is provided (for Dev/Test URLs), use it instead of production URL
        if (url) {
          setSelectedProject({ ...project, project_domain_url: url })
        } else {
          setSelectedProject(project)
        }
        setShowDepthDialog(true) // Show depth dialog instead of running directly
        return
      }
    }
    
    // Otherwise, show project selection dialog
    if (!Array.isArray(projects) || projects.length === 0) {
      console.error("No projects available for audit")
      return
    }
    
    setShowProjectDialog(true)
  }

  const handleProjectSelected = (project: any) => {
    setSelectedProject(project)
    setShowProjectDialog(false)
    setShowDepthDialog(true)
  }

  const handleDepthConfirm = async (depth: string) => {
    if (!selectedProject) return
    
    setAuditDepth(depth)
    setShowDepthDialog(false) // Close the depth dialog

    try {
      console.log('🔍 Starting audit with depth:', depth)
      console.log('📊 Depth type:', typeof depth)
      console.log('📊 Depth value (stringified):', String(depth))
      console.log('📊 Multi-URL audit:', depth !== 'single' ? `Yes (${depth} pages)` : 'No (single page)')
      
      // Ensure depth is a string and trim whitespace
      const cleanDepth = String(depth).trim()
      console.log('📊 Cleaned depth:', cleanDepth)
      
      // Run the actual audit
      // Use the URL from selectedProject (which may be overridden for Dev/Test URLs)
      const auditUrl = selectedProject.project_domain_url || selectedProject.project_url || "https://example.com"
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedProject.id,
        url: auditUrl,
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: cleanDepth  // Use cleaned depth
      })
      
      console.log('✅ Audit request sent with audit_depth:', cleanDepth)
      
      console.log(' Audit started successfully with depth:', depth)

      if (result.audit_id) {
        setCurrentAuditId(result.audit_id)
      }
      if (result.audit_session_id) {
        setCurrentAuditSessionId(result.audit_session_id)
      }
      
      // Refresh projects list to show "In Progress" status
      // The backend creates the audit record immediately with "RUNNING" status
      // Refresh immediately and then again after a short delay to ensure we catch it
      loadProjects()
      setTimeout(() => {
        loadProjects()
      }, 1000)
      
      // Open new tab with audit loading view
      const newTabUrl = `/audit?fromNewTab=true&projectId=${selectedProject.id}&auditId=${result.audit_id ?? ''}&auditSessionId=${result.audit_session_id ?? ''}&auditDepth=${encodeURIComponent(cleanDepth)}`
      window.open(newTabUrl, '_blank')
      
      // Close dialog in current tab but don't switch view (stay on dashboard)
    } catch (err) {
      console.error("Error running audit:", err)
      alert("Failed to start audit. Please try again.")
    }
  }

  const handleBackToDashboard = () => {
    // If opened in new tab, close the tab and return to parent
    if (isOpenedInNewTab) {
      // Try to close the tab (works if opened via window.open)
      try {
        window.close()
        // If window is still open after close() call, it means browser blocked it
        // In that case, check if we can navigate back or notify parent window
        setTimeout(() => {
          if (!document.hidden) {
            // Browser prevented closing, try to navigate back
            if (window.opener) {
              // Notify parent window that we're done (if needed)
              try {
                window.opener.postMessage({ type: 'auditTabClosed' }, window.location.origin)
              } catch (e) {
                console.log('Could not communicate with parent window')
              }
            }
            // Try browser back or navigate to parent URL
            if (window.history.length > 1) {
              window.history.back()
            } else {
              // Fallback: navigate to dashboard
              window.location.href = '/audit'
            }
          }
        }, 100)
      } catch (e) {
        console.error('Error closing window:', e)
        // Fallback navigation
        if (window.opener) {
          window.opener.focus()
        }
        window.history.back()
      }
      return
    }
    
    // Normal behavior for same-tab navigation - redirect to audit dashboard
    router.push('/audit')
  }

  // Transition to results view when status polling detects completion
  const handleAuditCompleted = useCallback(async () => {
    let finalAuditId = currentAuditId
    
    // Try to get the audit ID from the session ID before switching to results
    if (currentAuditSessionId && !currentAuditId) {
      try {
        const audit = await AuditApiService.getAuditBySessionId(currentAuditSessionId)
        if (audit?.id) {
          console.log('Fetched audit ID from session:', audit.id)
          finalAuditId = audit.id
          setCurrentAuditId(audit.id)
        } else {
          console.warn('Audit completed but no audit ID found, using session ID only')
        }
      } catch (error) {
        console.log('Could not fetch audit ID, proceeding to results with session ID:', error)
      }
    }
    
    // Switch to results view - ensure we have either auditId or auditSessionId
    if (finalAuditId || currentAuditSessionId) {
      console.log('Switching to results view. AuditId:', finalAuditId, 'SessionId:', currentAuditSessionId)
      setView("results")
    } else {
      console.error('Cannot switch to results: missing both auditId and auditSessionId')
    }
  }, [currentAuditId, currentAuditSessionId])
  
  useAuditStatusPolling(view, currentAuditSessionId, handleAuditCompleted)
  
  // WebSocket completion handling for loading view
  useEffect(() => {
    if (view !== 'loading' || !currentAuditSessionId) return

    const handleWebSocketComplete = (finalResults: any) => {
      console.log('WebSocket audit completed in AuditPage:', finalResults)
      // Update auditId if provided in WebSocket message
      if (finalResults?.audit_id && finalResults.audit_id !== currentAuditId) {
        setCurrentAuditId(finalResults.audit_id)
      }
      setView("results")
    }

    auditWebSocket.onComplete(handleWebSocketComplete)
    auditWebSocket.connect(currentAuditSessionId)

    return () => {
      auditWebSocket.disconnect()
    }
  }, [view, currentAuditSessionId, currentAuditId])
  
  // Listen for completion and cancellation messages from audit loading component
  useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (event.data?.type === 'audit_completed' && event.data?.progress === 100) {
        console.log('Received audit completion message, transitioning to results')
        // Update auditId if provided in the message
        if (event.data?.auditId && event.data.auditId !== currentAuditId) {
          setCurrentAuditId(event.data.auditId)
        }
        setView("results")
      } else if (event.data?.type === 'audit_cancelled') {
        console.log('Received audit cancellation message, returning to dashboard')
        setView("dashboard")
        setSelectedProject(null)
        setCurrentAuditId(null)
        setCurrentAuditSessionId(null)
        // Refresh projects to show updated status
        loadProjects()
      }
    }
    
    const handleCustomEvent = (event: CustomEvent) => {
      if (event.detail?.progress === 100) {
        console.log('Received audit completion custom event, transitioning to results')
        // Update auditId if provided in the event
        if (event.detail?.auditId && event.detail.auditId !== currentAuditId) {
          setCurrentAuditId(event.detail.auditId)
        }
        setView("results")
      }
    }
    
    const handleCancellationEvent = (event: CustomEvent) => {
      if (event.detail?.auditSessionId) {
        console.log('Received audit cancellation custom event, returning to dashboard')
        setView("dashboard")
        setSelectedProject(null)
        setCurrentAuditId(null)
        setCurrentAuditSessionId(null)
        // Refresh projects to show updated status
        loadProjects()
      }
    }
    
    window.addEventListener('message', handleMessage)
    window.addEventListener('auditCompleted', handleCustomEvent as EventListener)
    window.addEventListener('auditCancelled', handleCancellationEvent as EventListener)
    
    return () => {
      window.removeEventListener('message', handleMessage)
      window.removeEventListener('auditCompleted', handleCustomEvent as EventListener)
      window.removeEventListener('auditCancelled', handleCancellationEvent as EventListener)
    }
  }, [currentAuditId])

  return (
    <div className="flex h-screen bg-gray-50 overflow-hidden">
      <main className="flex-1 overflow-x-hidden overflow-y-auto h-full">
               {view === "dashboard" && (
                 <AuditDashboard 
                   onStartAudit={handleStartAudit} 
                   projectId={selectedProject?.id}
                   projectName={selectedProject?.title}
                   projects={projects}
                   onProjectRefresh={loadProjects}
                 />
               )}
        {view === "loading" && <AuditLoading depth={auditDepth} auditSessionId={currentAuditSessionId || undefined} auditId={currentAuditId || undefined} />}
        {view === "results" && (
          <AuditResults 
            onBack={handleBackToDashboard} 
            auditId={currentAuditId || undefined}
            auditSessionId={currentAuditSessionId || undefined}
            projectId={selectedProject?.id}
          />
        )}
      </main>

      <AuditDepthDialog
        open={showDepthDialog}
        onClose={() => setShowDepthDialog(false)}
        onConfirm={handleDepthConfirm}
        projectName={selectedProject?.title || selectedProject?.project_name}
      />
      
      <ProjectSelectionDialog
        open={showProjectDialog}
        onClose={() => setShowProjectDialog(false)}
        onConfirm={handleProjectSelected}
        projects={projects}
      />
    </div>
  )
}

// Poll real-time audit status while in loading view and switch to results when completed
// Placed after component to keep the main render clean
function useAuditStatusPolling(
  view: string,
  auditSessionId: string | null,
  onCompleted: () => void
): void {
  // Helper: Check if audit is completed
  const checkAuditCompletion = (audit: any, completedStatuses: string[]): boolean => {
    if (!audit) return false
    
    if (audit.overall_status && completedStatuses.includes(audit.overall_status)) {
      console.log('Audit completed - detected via audit record:', audit.overall_status)
      return true
    }
    
    if ((audit as any).status && completedStatuses.includes((audit as any).status)) {
      console.log('Audit completed - detected via status field:', (audit as any).status)
      return true
    }
    
    return false
  }

  // Helper: Check status endpoint for completion
  const checkStatusCompletion = (status: any, completedStatuses: string[]): boolean => {
    if (!status) return false
    
    const isCompleted = status?.status === 'COMPLETED' || 
                       completedStatuses.includes(status?.status) ||
                       (status?.progress_percentage === 100 && status?.status !== 'RUNNING')
    
    if (isCompleted) {
      console.log('Audit completed via status endpoint:', status)
      return true
    }
    
    return false
  }

  // Helper: Handle polling error with fallback
  const handlePollError = async (
    error: any,
    auditSessionId: string,
    completedStatuses: string[],
    active: boolean,
    onCompleted: () => void,
    backoffMs: number
  ): Promise<number> => {
    console.error('Error polling audit status:', error)
    
    // Fallback: try to get audit by session ID one more time
    try {
      const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
      if (audit && active) {
        if (checkAuditCompletion(audit, completedStatuses)) {
          console.log('Audit completed via fallback check:', audit)
          onCompleted()
          return 0 // Signal to stop polling
        }
      }
    } catch (auditError) {
      console.log('Audit not found yet, continuing to poll...', auditError)
    }
    
    // Slower backoff for errors
    return Math.min(backoffMs * 1.5, 15000)
  }

  useEffect(() => {
    if (view !== 'loading' || !auditSessionId) return

    let active = true
    let timer: any = null
    let backoffMs = 1500
    let disableStatusEndpoint = false

    // Define completed statuses that indicate audit is finished
    const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]
    
    const poll = async () => {
      try {
        // First, try to get the audit directly to check overall_status
        try {
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (audit && active) {
            if (checkAuditCompletion(audit, completedStatuses)) {
              onCompleted()
              return
            }
          }
        } catch (auditError) {
          console.log('Audit record not found yet, checking status endpoint...')
        }
        
        // Also check the status endpoint as a fallback
        const status = await AuditApiService.getAuditStatus(auditSessionId)
        if (!active) return
        
        console.log('Polling audit status:', status)
        
        if (checkStatusCompletion(status, completedStatuses)) {
          onCompleted()
          return
        }
        
        console.log('Audit still running:', status)
        
      } catch (e: any) {
        const newBackoff = await handlePollError(e, auditSessionId, completedStatuses, active, onCompleted, backoffMs)
        if (newBackoff === 0) return // Stop polling if completed
        backoffMs = newBackoff
      }
      
      // Continue polling with exponential backoff
      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 1.2, 5000) // Slower growth, max 5s
    }

    // Start polling immediately (reduced from 8 seconds to give faster feedback)
    timer = setTimeout(poll, 2000)

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, auditSessionId, onCompleted])
}

// Export default with Suspense boundary for Next.js 15
export default function AuditPage() {
  return (
    <Suspense fallback={
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    }>
      <AuditPageContent />
    </Suspense>
  )
}
