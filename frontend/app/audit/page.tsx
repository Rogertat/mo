"use client"

import { useState } from "react"
import { AuditDashboard } from "@/components/audit-dashboard"
import { AuditLoading } from "@/components/audit-loading"
import { AuditResults } from "@/components/audit-results"
import { AuditDepthDialog } from "@/components/audit-depth-dialog"

export default function AuditPage() {
  const [view, setView] = useState<"dashboard" | "loading" | "results">("dashboard")
  const [selectedProject, setSelectedProject] = useState<string | null>(null)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [auditDepth, setAuditDepth] = useState<string>("0-10")

  const handleStartAudit = (projectName?: string) => {
    setSelectedProject(projectName || null)
    setShowDepthDialog(true)
  }

  const handleDepthConfirm = (depth: string) => {
    setAuditDepth(depth)
    setView("loading")

    // Simulate audit process
    setTimeout(() => {
      setView("results")
    }, 6000)
  }

  const handleBackToDashboard = () => {
    setView("dashboard")
    setSelectedProject(null)
  }

  return (
    <div className="flex h-screen bg-gray-50">
      <main className="flex-1 overflow-auto">
        {view === "dashboard" && <AuditDashboard onStartAudit={handleStartAudit} />}
        {view === "loading" && <AuditLoading depth={auditDepth} />}
        {view === "results" && <AuditResults onBack={handleBackToDashboard} />}
      </main>

      <AuditDepthDialog
        open={showDepthDialog}
        onClose={() => setShowDepthDialog(false)}
        onConfirm={handleDepthConfirm}
        projectName={selectedProject || undefined}
      />
    </div>
  )
}
