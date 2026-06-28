"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { AlertTriangle, CheckCircle2, Download, RefreshCw, RotateCcw, XCircle } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { getStoredActor } from "@/lib/audit-heal-records"
import {
  approveDeployRequest,
  cancelDeployRequest,
  downloadDeployRequestBundle,
  listDeployRequests,
  recheckDeployRequest,
  rejectDeployRequest,
  submitDeployRequest,
} from "@/lib/api/deploy-requests-api"
import {
  deployRequestStatusLabel,
  deployRequestStatusVariant,
  visibleActions,
  type DeployRequest,
} from "@/lib/deploy-request-queue"

const APPROVER_ROLES = new Set(["admin", "reviewer"])

export default function DeployRequestsPage() {
  const [requests, setRequests] = useState<DeployRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // New-request form (lets you create a request to exercise the flow).
  const [projectId, setProjectId] = useState("")
  const [configId, setConfigId] = useState("")

  const actor = useMemo(() => getStoredActor(), [])
  const canApprove = APPROVER_ROLES.has(String(actor.role || "").toLowerCase())
  const myEmail = String(actor.email || "").toLowerCase()

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setRequests(await listDeployRequests())
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load deploy requests")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const run = async (id: number, label: string, fn: () => Promise<unknown>) => {
    setBusyId(id)
    setError(null)
    setNotice(null)
    try {
      await fn()
      setNotice(`${label} succeeded for request #${id}.`)
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : `${label} failed`)
    } finally {
      setBusyId(null)
    }
  }

  const onSubmit = async () => {
    const p = Number(projectId)
    const c = Number(configId)
    if (!p || !c) {
      setError("Enter a numeric Project ID and Config ID to submit a request.")
      return
    }
    setBusyId(-1)
    setError(null)
    setNotice(null)
    try {
      const created = await submitDeployRequest({ project_id: p, config_id: c })
      setNotice(`Submitted deploy request #${created.id} (pending).`)
      setProjectId("")
      setConfigId("")
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Submit failed")
    } finally {
      setBusyId(null)
    }
  }

  const onRecheck = async (id: number) => {
    setBusyId(id)
    setError(null)
    setNotice(null)
    try {
      const rc = await recheckDeployRequest(id)
      setNotice(`Re-check for #${id}: ${rc.status}${rc.summary ? ` — ${rc.summary}` : ""}`)
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-check failed")
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="mx-auto w-full max-w-6xl p-6">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Deploy Requests</h1>
          <p className="text-sm text-muted-foreground">
            Submit a deploy for approval, review pending requests, re-check after deploy, and download the record.
            {canApprove ? " You can approve/reject (reviewer)." : " You can submit and view your own requests."}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error ? (
        <Alert variant="error" className="mb-3">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      {notice ? (
        <Alert className="mb-3">
          <CheckCircle2 className="h-4 w-4" />
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      ) : null}

      <Card className="mb-4">
        <CardHeader>
          <CardTitle className="text-base">Submit a deploy request</CardTitle>
          <CardDescription>Creates a pending request a reviewer can then approve or reject.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">Project ID</label>
              <Input
                className="w-32"
                inputMode="numeric"
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                placeholder="e.g. 7"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">Config ID</label>
              <Input
                className="w-32"
                inputMode="numeric"
                value={configId}
                onChange={(e) => setConfigId(e.target.value)}
                placeholder="e.g. 1"
              />
            </div>
            <Button onClick={() => void onSubmit()} disabled={busyId === -1}>
              Submit request
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Requests</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="py-6 text-center text-sm text-muted-foreground">Loading…</p>
          ) : requests.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">No deploy requests yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>#</TableHead>
                  <TableHead>Project</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Requested by</TableHead>
                  <TableHead>Reviewed by</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {requests.map((r) => {
                  const isOwner = !!myEmail && String(r.requested_by_email || "").toLowerCase() === myEmail
                  const actions = visibleActions(r, { canApprove, isOwner })
                  const busy = busyId === r.id
                  return (
                    <TableRow key={r.id}>
                      <TableCell className="font-medium">{r.id}</TableCell>
                      <TableCell>{r.project_id}</TableCell>
                      <TableCell className="uppercase">{r.deployment_type}</TableCell>
                      <TableCell>
                        <Badge variant={deployRequestStatusVariant(r.status) as never}>
                          {deployRequestStatusLabel(r.status)}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-sm">{r.requested_by_email || "—"}</TableCell>
                      <TableCell className="text-sm">{r.reviewed_by_email || "—"}</TableCell>
                      <TableCell>
                        <div className="flex flex-wrap justify-end gap-2">
                          {actions.includes("approve") ? (
                            <Button
                              size="sm"
                              disabled={busy}
                              onClick={() =>
                                void run(r.id, "Approve", () =>
                                  approveDeployRequest(r.id, window.prompt("Approval note (optional):") || undefined)
                                )
                              }
                            >
                              <CheckCircle2 className="mr-1 h-4 w-4" /> Approve
                            </Button>
                          ) : null}
                          {actions.includes("reject") ? (
                            <Button
                              size="sm"
                              variant="destructive"
                              disabled={busy}
                              onClick={() =>
                                void run(r.id, "Reject", () =>
                                  rejectDeployRequest(r.id, window.prompt("Reason for rejection:") || undefined)
                                )
                              }
                            >
                              <XCircle className="mr-1 h-4 w-4" /> Reject
                            </Button>
                          ) : null}
                          {actions.includes("cancel") ? (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={busy}
                              onClick={() => void run(r.id, "Cancel", () => cancelDeployRequest(r.id))}
                            >
                              Cancel
                            </Button>
                          ) : null}
                          {r.status === "approved" ? (
                            <Button size="sm" variant="outline" disabled={busy} onClick={() => void onRecheck(r.id)}>
                              <RotateCcw className="mr-1 h-4 w-4" /> Re-check
                            </Button>
                          ) : null}
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busy}
                            onClick={() =>
                              void run(r.id, "Download", () => downloadDeployRequestBundle(r.id))
                            }
                          >
                            <Download className="mr-1 h-4 w-4" /> Bundle
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
