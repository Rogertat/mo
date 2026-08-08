"use client"

import { useEffect, useState } from "react"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { InteractionManagementPage } from "@/components/interaction-management/interaction-management-page"

export default function SettingsInteractionsPage() {
  const [role, setRole] = useState<string | null>(null)

  useEffect(() => {
    const raw = sessionStorage.getItem("user") ?? localStorage.getItem("user")
    if (!raw) {
      setRole("")
      return
    }
    try {
      const parsed = JSON.parse(raw)
      setRole(String(parsed?.role ?? "").toLowerCase())
    } catch {
      setRole("")
    }
  }, [])

  const isAdmin = role === "admin"

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center gap-2">
        <SidebarTrigger />
        <div className="min-w-0">
          <h2 className="text-3xl font-bold tracking-tight">Interaction Management</h2>
          <p className="text-sm text-muted-foreground">
            Profiles · Scan types · Platforms
          </p>
        </div>
      </div>

      {role !== null && isAdmin && (
        <InteractionManagementPage />
      )}
      {role !== null && !isAdmin && (
        <div className="rounded-lg border bg-card p-8 text-sm text-muted-foreground">
          Interaction Management is available to administrators only.
        </div>
      )}
    </div>
  )
}
