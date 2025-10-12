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
      // Ensure projectData is an array
      if (Array.isArray(projectData)) {
        setProjects(projectData)
      } else {
        console.error("Projects data is not an array:", projectData)
        setProjects([])
      }
    } catch (err) {
      console.error("Error loading projects:", err)
      setProjects([])
    }
  }

  const handleStartAudit = (projectName?: string) => {
    // If a specific project name is provided, find and select it directly
    if (projectName && Array.isArray(projects) && projects.length > 0) {
      const project = projects.find(p => p.title === projectName || p.project_name === projectName)
      if (project) {
        setSelectedProject(project)
        setShowDepthDialog(true)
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
    setView("loading")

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
      // view transition now handled by status polling useEffect below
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
  }

  // Transition to results view when status polling detects completion
  useAuditStatusPolling(view, currentAuditSessionId, () => setView("results"))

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
          // Check for completion - status can be COMPLETED or any final status (CRITICAL, POOR, FAIR, GOOD, EXCELLENT)
          if (status?.status === 'COMPLETED' || 
              (status?.status && ['CRITICAL', 'POOR', 'FAIR', 'GOOD', 'EXCELLENT'].includes(status.status))) {
            onCompleted()
            return
          }
        } else {
          // Status endpoint disabled; use audit-by-session polling to detect completion
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (!active) return
          if (audit?.overall_status && ["PASS","WARN","FAIL","CRITICAL","POOR","FAIR","GOOD","EXCELLENT"].includes(audit.overall_status)) {
            onCompleted()
            return
          }
        }
      } catch (e: any) {
        // Handle 404: status endpoint not found or not wired in current backend
        const isApiError = e && typeof e === 'object' && 'status' in e
        const statusCode = isApiError ? (e as any).status : 0
        if (statusCode === 404) {
          try {
            // Attempt to load audit by session ID; if present, we can show results
            const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
            if (audit && active) {
              onCompleted()
              return
            }
            // Disable status endpoint for subsequent polls
            disableStatusEndpoint = true
          } catch (_) {
            // ignore and continue polling
          }
        }
        // Keep polling even if a status call fails
        console.error('Error polling audit status:', e)
      }
      // Exponential backoff up to 10s
      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 2, 10000)
    }

    poll()

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, auditSessionId, onCompleted])
}
