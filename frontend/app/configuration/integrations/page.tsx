"use client"

import { Integrations } from "@/components/configuration/integrations"

export default function ConfigurationIntegrationsPage() {
  return (
    <div className="flex min-h-full min-w-0 flex-1 flex-col bg-white">
      <div className="min-h-0 max-w-full flex-1 overflow-auto bg-white">
        <Integrations embedded />
      </div>
    </div>
  )
}
