"use client"

import { useMemo } from "react"
import { useQuery } from "@tanstack/react-query"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { fetchIntegrationCatalog, fetchIntegrationConnections } from "@/lib/api/configuration-api"
import { getStoredUser } from "@/lib/auth"
import { loadAccountDraft, loadSelectedIntegrationIds } from "@/lib/onboarding/state"

function statusLabel(status: string | undefined): { label: string; tone: "ok" | "pending" | "skip" } {
  if (status === "connected") return { label: "Connected", tone: "ok" }
  if (status === "pending") return { label: "Pending — complete in Configuration", tone: "pending" }
  return { label: "Skipped", tone: "skip" }
}

export function OnboardingReviewStep() {
  const user = getStoredUser()
  const account = loadAccountDraft()
  const selectedIds = loadSelectedIntegrationIds()

  const { data: catalogGroups = [] } = useQuery({
    queryKey: ["integrationCatalog"],
    queryFn: () => fetchIntegrationCatalog(),
    staleTime: 30_000,
  })

  const { data: connections = [] } = useQuery({
    queryKey: ["integrationConnections"],
    queryFn: fetchIntegrationConnections,
    staleTime: 15_000,
  })

  const connectedByIntegration = useMemo(() => {
    const next = new Map<string, string>()
    for (const r of connections) {
      next.set(String(r.integration || "").toLowerCase(), String(r.status || "").toLowerCase())
    }
    return next
  }, [connections])

  const selectedPlatforms = useMemo(() => {
    const all = catalogGroups.flatMap((g) => g.items)
    return selectedIds
      .map((id) => all.find((item) => item.id === id))
      .filter(Boolean)
  }, [catalogGroups, selectedIds])

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-foreground">Review your setup</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Confirm your account and platform settings before entering TrueMeasure.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Account</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableBody>
                <TableRow>
                  <TableHead className="w-[40%]">Organization</TableHead>
                  <TableCell>{account.organizationName || "—"}</TableCell>
                </TableRow>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableCell>{user?.name || account.name || "—"}</TableCell>
                </TableRow>
                <TableRow>
                  <TableHead>Work email</TableHead>
                  <TableCell>{user?.email || account.email || "—"}</TableCell>
                </TableRow>
                <TableRow>
                  <TableHead>Email verified</TableHead>
                  <TableCell>{account.otpSent || user ? "Yes (OTP)" : "Pending"}</TableCell>
                </TableRow>
                <TableRow>
                  <TableHead>Role</TableHead>
                  <TableCell className="capitalize">{user?.role || "viewer"}</TableCell>
                </TableRow>
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Platform connections</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Platform</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {selectedPlatforms.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={2} className="text-muted-foreground">
                      No platforms selected.
                    </TableCell>
                  </TableRow>
                ) : (
                  selectedPlatforms.map((platform) => {
                    if (!platform) return null
                    const status = statusLabel(connectedByIntegration.get(platform.id))
                    return (
                      <TableRow key={platform.id}>
                        <TableCell>{platform.name}</TableCell>
                        <TableCell>
                          <Badge
                            variant="secondary"
                            className={
                              status.tone === "ok"
                                ? "bg-emerald-50 text-emerald-700"
                                : status.tone === "pending"
                                  ? "bg-amber-50 text-amber-800"
                                  : "bg-slate-100 text-slate-600"
                            }
                          >
                            {status.label}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    )
                  })
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <Alert className="border-emerald-200 bg-emerald-50 text-emerald-900">
        <AlertDescription>
          Your account is ready. Connect platforms now or finish setup from Configuration after you reach the dashboard.
        </AlertDescription>
      </Alert>

      <Card>
        <CardContent className="flex items-center gap-4 p-4">
          <div className="h-10 w-10 shrink-0 rounded-lg bg-muted" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-foreground">What happens next</p>
            <p className="text-sm text-muted-foreground">
              Redirect to Dashboard → connect integrations → run your first audit
            </p>
          </div>
          <span className="text-sm font-semibold text-blue-600">→ /</span>
        </CardContent>
      </Card>
    </div>
  )
}
