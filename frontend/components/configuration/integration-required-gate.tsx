"use client"

import { Link } from "react-router-dom"
import { AlertTriangle, ExternalLink } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"

export function IntegrationRequiredGate({
  platformLabel,
  connected,
  loading,
}: Readonly<{
  platformLabel: string
  connected: boolean
  loading?: boolean
}>) {
  if (loading) {
    return (
      <Alert className="mb-4">
        <AlertTitle>Checking App Integrations…</AlertTitle>
        <AlertDescription>
          Verifying whether {platformLabel} is connected under Configuration.
        </AlertDescription>
      </Alert>
    )
  }

  if (connected) {
    return (
      <Alert className="mb-4 border-emerald-200 bg-emerald-50 text-emerald-900">
        <AlertTitle>{platformLabel} connected</AlertTitle>
        <AlertDescription>
          Credentials are managed in{" "}
          <Link to="/configuration/integrations" className="font-medium underline">
            Configuration → App Integrations
          </Link>
          . This project will reuse that connection automatically — no login required here.
        </AlertDescription>
      </Alert>
    )
  }

  return (
    <Alert className="mb-4 border-amber-300 bg-amber-50 text-amber-950">
      <AlertTriangle className="h-4 w-4" />
      <AlertTitle>{platformLabel} is not connected</AlertTitle>
      <AlertDescription className="flex flex-col gap-3">
        <span>
          Connect {platformLabel} once under Configuration → App Integrations. Deploy and Auto
          Heal stay blocked until that connection is saved.
        </span>
        <Button asChild variant="outline" size="sm" className="w-fit gap-2">
          <Link to="/configuration/integrations">
            Open App Integrations
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        </Button>
      </AlertDescription>
    </Alert>
  )
}
