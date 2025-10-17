"use client"

import { useState, useEffect } from "react"
import { AuditDashboard } from "@/components/audit-dashboard"
import { AuditLoading } from "@/components/audit-loading"
import { AuditResults } from "@/components/audit-results-real"
import { AuditDepthDialog } from "@/components/audit-depth-dialog"
import { ProjectSelectionDialog } from "@/components/project-selection-dialog"
import { AuditApiService } from "@/lib/audit-api"

export default function AuditPage() {
  const [view, setView] = useState<"dashboard" | "loading" | "results">("dashboard")
  const [selectedProject, setSelectedProject] = useState<any>(null)
  const [showProjectDialog, setShowProjectDialog] = useState(false)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [auditDepth, setAuditDepth] = useState<string>("0-10")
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
          return { 
            ...p, 
            latest_health_score: latest?.health_score ?? p.xdr_status,
            latest_status: latest ? 'Completed' : 'Yet to start'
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
      // Run the actual audit
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedProject.id,
        url: selectedProject.project_domain_url || selectedProject.project_url || "https://example.com",
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: depth
      })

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
  useAuditStatusPolling(view, currentAuditSessionId, () => setView("results"))
  
  // Listen for completion messages from audit loading component
  useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (event.data?.type === 'audit_completed' && event.data?.progress === 100) {
        console.log('Received audit completion message, transitioning to results')
        setView("results")
      }
    }
    
    const handleCustomEvent = (event: CustomEvent) => {
      if (event.detail?.progress === 100) {
        console.log('Received audit completion custom event, transitioning to results')
        setView("results")
      }
    }
    
    window.addEventListener('message', handleMessage)
    window.addEventListener('auditCompleted', handleCustomEvent as EventListener)
    
    return () => {
      window.removeEventListener('message', handleMessage)
      window.removeEventListener('auditCompleted', handleCustomEvent as EventListener)
    }
  }, [])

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
        {view === "loading" && <AuditLoading depth={auditDepth} auditSessionId={currentAuditSessionId || undefined} />}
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
        if (!disableStatusEndpoint) {
          const status = await AuditApiService.getAuditStatus(auditSessionId)
          if (!active) return
          
          // Check for completion - handle various completion statuses
          if (status?.status === 'COMPLETED') {
            console.log('Audit completed via status endpoint:', status)
            onCompleted()
            return
          }
          
          // Check if status indicates completion in other ways
          if (status?.progress_percentage >= 100 && status?.current_activity?.includes('completed')) {
            console.log('Audit completed via progress check:', status)
            onCompleted()
            return
          }
          
          // Additional completion check for 100% progress
          if (status?.progress_percentage >= 100 && status?.status === 'COMPLETED') {
            console.log('Audit completed via 100% progress and COMPLETED status:', status)
            onCompleted()
            return
          }
        } else {
          // Status endpoint disabled; use audit-by-session polling to detect completion
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (!active) return
          
          // Check for completion with broader status matching
          if (audit?.overall_status && ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"].includes(audit.overall_status)) {
            console.log('Audit completed via session ID check:', audit)
            onCompleted()
            return
          }
        }
      } catch (e: any) {
        // Handle 404: status endpoint not found or not wired in current backend
        const isApiError = e && typeof e === 'object' && 'status' in e
        const statusCode = isApiError ? (e as any).status : 0
        
        if (statusCode === 404 || statusCode === 500) {
          try {
            // Attempt to load audit by session ID; if present, we can show results
            const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
            if (audit && active) {
              // Check if audit is completed
              if (audit.overall_status && ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"].includes(audit.overall_status)) {
                console.log('Audit completed via fallback check:', audit)
                onCompleted()
                return
              }
            }
            // Disable status endpoint for subsequent polls if we get consistent errors
            if (statusCode === 500) {
              disableStatusEndpoint = true
            }
          } catch (auditError) {
            // If audit not found, continue polling - it might still be running
            console.log('Audit not found yet, continuing to poll...', auditError)
          }
        }
        // Keep polling even if a status call fails, but with longer intervals for errors
        console.error('Error polling audit status:', e)
        backoffMs = Math.min(backoffMs * 1.5, 15000) // Slower backoff for errors
      }
      // Exponential backoff up to 15s (increased from 10s)
      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 2, 15000)
    }

    // Wait 8 seconds before starting to poll to give audit time to create record
    timer = setTimeout(poll, 8000)

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, auditSessionId, onCompleted])
}
