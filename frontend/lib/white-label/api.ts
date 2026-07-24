import { ApiClient, joinApiPath, resolveApiBaseUrl } from "@/lib/api-config"
import { getAuthToken } from "@/lib/auth"
import type { WhiteLabelAssetKey, WhiteLabelConfig } from "./defaults"

const AUTH_BASE = "/settings/white-labeling"
const PUBLIC_BASE = "/public/white-labeling"

type ConfigResponse = { config: WhiteLabelConfig; ok?: boolean }

export async function fetchPublicWhiteLabelConfig(): Promise<WhiteLabelConfig> {
  const res = await ApiClient.get<ConfigResponse>(PUBLIC_BASE)
  return res.config
}

export async function fetchWhiteLabelConfig(): Promise<WhiteLabelConfig> {
  const res = await ApiClient.get<ConfigResponse>(AUTH_BASE)
  return res.config
}

export async function updateWhiteLabelConfig(
  config: Partial<WhiteLabelConfig>,
  notes?: string,
): Promise<WhiteLabelConfig> {
  const res = await ApiClient.put<ConfigResponse>(AUTH_BASE, { config, notes })
  return res.config
}

export async function previewWhiteLabelConfig(
  config: Partial<WhiteLabelConfig>,
): Promise<WhiteLabelConfig> {
  const res = await ApiClient.post<ConfigResponse>(`${AUTH_BASE}/preview`, { config })
  return res.config
}

export async function resetWhiteLabelConfig(): Promise<WhiteLabelConfig> {
  const res = await ApiClient.post<ConfigResponse>(`${AUTH_BASE}/reset`)
  return res.config
}

export async function uploadWhiteLabelAsset(
  assetKey: WhiteLabelAssetKey,
  file: File,
): Promise<WhiteLabelConfig> {
  const form = new FormData()
  form.append("file", file)
  const url = joinApiPath(
    resolveApiBaseUrl(),
    `${AUTH_BASE}/assets/${encodeURIComponent(assetKey)}`,
  )
  const headers: Record<string, string> = {}
  const token = getAuthToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(url, { method: "POST", headers, body: form })
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    const detail =
      typeof errorData.detail === "string"
        ? errorData.detail
        : `Upload failed (${response.status})`
    throw new Error(detail)
  }
  const data = (await response.json()) as ConfigResponse
  return data.config
}

export async function clearWhiteLabelAsset(
  assetKey: WhiteLabelAssetKey,
): Promise<WhiteLabelConfig> {
  const res = await ApiClient.delete<ConfigResponse>(
    `${AUTH_BASE}/assets/${encodeURIComponent(assetKey)}`,
  )
  return res.config
}
