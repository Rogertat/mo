"use client"

import { useState, useEffect } from "react"
import { AuditDashboard } from "@/components/audit-dashboard"
import { AuditLoading } from "@/components/audit-loading"
import { AuditResults } from "@/components/audit-results-real"
import { AuditDepthDialog } from "@/components/audit-depth-dialog"
import { ProjectSelectionDialog } from "@/components/project-selection-dialog"
import { auditWebSocket } from "@/services/audit-websocket"
import { AuditApiService } from "@/lib/audit-api"

export default function AuditPage() {
  const [view, setView] = useState<"dashboard" | "loading" | "results">("dashboard")
  const [selectedProject, setSelectedProject] = useState<any>(null)
  const [showProjectDialog, setShowProjectDialog] = useState(false)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [auditDepth, setAuditDepth] = useState<string>("10")
  const [currentAuditId, setCurrentAuditId] = useState<number | null>(null)
  const [currentAuditSessionId, setCurrentAuditSessionId] = useState<string | null>(null)
  const [projects, setProjects] = useState<any[]>([])

  // Load projects on component mount
  useEffect(() => {
    loadProjects()
  }, [])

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
          const latest = Array.isArray(projAudits?.audits) && projAudits.audits.length > 0 ? projAudits.audits[0] : null
          // Map database status to clean UI status
          const getCleanStatus = (dbStatus: string) => {
            if (!dbStatus) return 'Yet to start'
            const status = dbStatus.toUpperCase()
            if (status === 'COMPLETED') return 'Completed'
            if (status === 'CANCELLED') return 'Cancelled'
            // Business results (FAIL, FAILED, WARN, PASS, etc.) mean audit completed successfully
            if (status === 'FAIL' || status === 'FAILED' || status === 'WARN' || status === 'PASS' || 
                status === 'POOR' || status === 'EXCELLENT' || status === 'GOOD' || status === 'FAIR' || status === 'CRITICAL') {
              return 'Completed'
            }
            if (status === 'RUNNING') return 'Yet to start' // Only RUNNING means not started
            return 'Yet to start'
          }

          return { 
            ...p, 
            latest_health_score: latest?.health_score ?? p.xdr_status,
            latest_status: latest ? getCleanStatus(latest.overall_status) : 'Yet to start'
          }
        } catch {
          return { ...p }
        }
      }))

      setProjects(enriched)
    } catch (err) {
      console.error("Error loading projects:", err)
      setProjects([])
    }
  }

  const handleStartAudit = async (projectName?: string) => {
    // If a specific project name is provided, find project and show depth dialog
    if (projectName && Array.isArray(projects) && projects.length > 0) {
      const project = projects.find(p => p.title === projectName || p.project_name === projectName)
      if (project) {
        setSelectedProject(project)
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
      console.log('📊 Multi-URL audit:', depth !== 'single' ? `Yes (${depth} pages)` : 'No (single page)')
      
      // Run the actual audit
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedProject.id,
        url: selectedProject.project_domain_url || selectedProject.project_url || "https://example.com",
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: depth
      })
      
      console.log('✅ Audit started successfully with depth:', depth)

      if (result.audit_id) {
        setCurrentAuditId(result.audit_id)
      }
      if (result.audit_session_id) {
        setCurrentAuditSessionId(result.audit_session_id)
      }
      
      // Switch to loading view after starting the audit
      setView("loading")
    } catch (err) {
      console.error("Error running audit:", err)
      // If starting the audit failed, go to results to show error/no data state
      setView("results")
    }
  }

  const handleBackToDashboard = () => {
    setView("dashboard")
    setSelectedProject(null)
    setCurrentAuditId(null)
    setCurrentAuditSessionId(null)
    // Refresh projects so Tag Health shows the latest overall score
    try { loadProjects() } catch {}
  }

  // Transition to results view when status polling detects completion
  const handleAuditCompleted = async () => {
    // Try to get the audit ID from the session ID before switching to results
    if (currentAuditSessionId && !currentAuditId) {
      try {
        const audit = await AuditApiService.getAuditBySessionId(currentAuditSessionId)
        if (audit?.id) {
          setCurrentAuditId(audit.id)
        }
      } catch (error) {
        console.log('Could not fetch audit ID, proceeding to results anyway:', error)
      }
    }
    setView("results")
  }
  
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
    <div className="flex h-screen bg-gray-50">
      <main className="flex-1 overflow-auto">
               {view === "dashboard" && (
                 <AuditDashboard 
                   onStartAudit={handleStartAudit} 
                   projectId={selectedProject?.id}
                   projectName={selectedProject?.title}
                   projects={projects}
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
  useEffect(() => {
    if (view !== 'loading' || !auditSessionId) return

    let active = true
    let timer: any = null
    let backoffMs = 1500
    let disableStatusEndpoint = false

    const poll = async () => {
      try {
        const status = await AuditApiService.getAuditStatus(auditSessionId)
        if (!active) return
        
        console.log('Polling audit status:', status)
        
        // Check for completion - handle both COMPLETED status and completed audit states
        // FAILED with 100% progress is also considered completed (business result, not technical error)
        if (status?.status === 'COMPLETED' || 
            (status?.progress_percentage === 100 && status?.status !== 'RUNNING')) {
          console.log('Audit completed via status endpoint:', status)
          onCompleted()
          return
        }
        
        // Don't use progress percentage alone - wait for explicit completion status
        console.log('Audit still running:', status)
        
      } catch (e: any) {
        console.error('Error polling audit status:', e)
        
        // Fallback: try to get audit by session ID
        try {
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (audit && active) {
            // Check if audit is completed using the same logic as backend
            // Include all valid completion statuses (including FAILED as it can be a business result)
            const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]
            if (audit.overall_status && completedStatuses.includes(audit.overall_status)) {
              console.log('Audit completed via fallback check:', audit)
              onCompleted()
              return
            }
            // Also check if audit has a status field indicating completion
            // FAILED with 100% progress is considered completed (business result)
            if ((audit as any).status && (audit as any).status !== 'RUNNING') {
              console.log('Audit completed via status field:', audit)
              onCompleted()
              return
            }
          }
        } catch (auditError) {
          console.log('Audit not found yet, continuing to poll...', auditError)
        }
        
        // Slower backoff for errors
        backoffMs = Math.min(backoffMs * 1.5, 15000)
      }
      
      // Continue polling with exponential backoff
      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 1.2, 5000) // Slower growth, max 5s
    }

    // Wait 8 seconds before starting to poll to give audit time to create record
    timer = setTimeout(poll, 8000)

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, auditSessionId, onCompleted])
}
