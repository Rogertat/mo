"use client"

import { SidebarTrigger } from "@/components/ui/sidebar"
import { Separator } from "@/components/ui/separator"
import { Integrations } from "@/components/configuration/integrations"

export default function ConfigurationIntegrationsPage() {
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-border px-4">
        <SidebarTrigger className="-ml-1" />
        <Separator orientation="vertical" className="mr-2 h-4" />
        <div className="min-w-0">
          <div className="text-sm font-semibold text-foreground">Configuration</div>
          <div className="text-xs text-muted-foreground">App Integrations</div>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-auto p-6 md:p-8">
        <Integrations embedded hideHeader />
      </div>
    </div>
  )
}
