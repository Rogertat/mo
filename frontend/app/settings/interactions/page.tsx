"use client"

import { useEffect, useState } from "react"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { Separator } from "@/components/ui/separator"
import { InteractionManagementPage } from "@/components/interaction-management/interaction-management-page"

export default function SettingsInteractionsPage() {
  const [role, setRole] = useState<string | null>(null)

  useEffect(() => {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user")
    if (!raw) {
      setRole("")
      return
    }
    try {
      const parsed = JSON.parse(raw)
      setRole(String(parsed?.role || "").toLowerCase())
    } catch {
      setRole("")
    }
  }, [])

  const isAdmin = role === "admin"

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-border px-4">
        <SidebarTrigger className="-ml-1" />
        <Separator orientation="vertical" className="mr-2 h-4" />
        <div className="min-w-0">
          <div className="text-sm font-semibold text-foreground">Interaction Management</div>
          <div className="text-xs text-muted-foreground">Profiles · Scan types · Platforms</div>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-6 md:p-8">
        {role === null ? null : isAdmin ? (
          <InteractionManagementPage />
        ) : (
          <div className="rounded-lg border bg-card p-8 text-sm text-muted-foreground">
            Interaction Management is available to administrators only.
          </div>
        )}
      </div>
    </div>
  )
}
