// API client for the deploy request queue (Phase 3 backend: /api/deploy-requests).
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"
import type { DeployRequest } from "@/lib/deploy-request-queue"

function base(): string {
  return API_CONFIG.BASE_URL
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (body?.detail) detail = String(body.detail)
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export interface DeployRequestListFilters {
  project_id?: number
  status?: string
}

export async function listDeployRequests(
  filters: DeployRequestListFilters = {}
): Promise<DeployRequest[]> {
  const qs = new URLSearchParams()
  if (filters.project_id != null) qs.set("project_id", String(filters.project_id))
  if (filters.status) qs.set("status", filters.status)
  const query = qs.toString() ? `?${qs.toString()}` : ""
  const res = await fetch(`${base()}/api/deploy-requests${query}`, {
    method: "GET",
    headers: getAuthRequestHeaders(),
  })
  return handle<DeployRequest[]>(res)
}

export interface SubmitDeployRequestPayload {
  project_id: number
  config_id: number
  deployment_type?: string
}

export async function submitDeployRequest(
  payload: SubmitDeployRequestPayload
): Promise<DeployRequest> {
  const res = await fetch(`${base()}/api/deploy-requests`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({ deployment_type: "adobe", ...payload }),
  })
  return handle<DeployRequest>(res)
}

async function decide(
  id: number,
  action: "approve" | "reject" | "cancel",
  comment?: string
): Promise<DeployRequest> {
  const res = await fetch(`${base()}/api/deploy-requests/${id}/${action}`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({ comment: comment ?? null }),
  })
  return handle<DeployRequest>(res)
}

export const approveDeployRequest = (id: number, comment?: string) => decide(id, "approve", comment)
export const rejectDeployRequest = (id: number, comment?: string) => decide(id, "reject", comment)
export const cancelDeployRequest = (id: number, comment?: string) => decide(id, "cancel", comment)

export interface DeployRecheck {
  id: number
  deploy_request_id: number
  status: string
  expected_signal: string | null
  summary: string | null
  url: string | null
  created_at: string | null
}

export async function recheckDeployRequest(id: number): Promise<DeployRecheck> {
  const res = await fetch(`${base()}/api/deploy-requests/${id}/recheck`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
  })
  return handle<DeployRecheck>(res)
}

export async function listDeployRequestRechecks(id: number): Promise<DeployRecheck[]> {
  const res = await fetch(`${base()}/api/deploy-requests/${id}/rechecks`, {
    method: "GET",
    headers: getAuthRequestHeaders(),
  })
  return handle<DeployRecheck[]>(res)
}

// Streams the zip bundle to a browser download.
export async function downloadDeployRequestBundle(id: number): Promise<void> {
  const res = await fetch(`${base()}/api/deploy-requests/${id}/bundle`, {
    method: "GET",
    headers: getAuthRequestHeaders(),
  })
  if (!res.ok) throw new Error(`Download failed (${res.status})`)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `deploy-request-${id}-bundle.zip`
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
