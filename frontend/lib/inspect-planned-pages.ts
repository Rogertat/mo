/**
 * Planned page count for Diagnosis in progress before crawl discovery finishes.
 * Mirrors backend resolve_planned_progress_url_total.
 */

import { asString } from "@/lib/as-string"
import {
  SCAN_TYPE_DEEP,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_TAG,
  auditDepthForScanType,
  isScanType,
} from "@/lib/scan-types"

export type InspectPlannedPagesAudit = {
  evidence_summary?: Record<string, unknown> | null
  technical_details?: Record<string, unknown> | null
}

export type InspectPlannedPagesInput = {
  depth?: string | null
  manualUrlCount?: number | null
  audit?: InspectPlannedPagesAudit | null
}

export type InspectPlannedPages = {
  totalUrls: number
  plannedTotalResolved: boolean
  depthKey: string
}

function objectRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function readPositiveInt(value: unknown): number | undefined {
  const n = typeof value === "number" ? value : Number(value)
  if (!Number.isFinite(n) || n <= 0) return undefined
  return Math.floor(n)
}

function requestedUrls(technical: Record<string, unknown> | null): unknown[] {
  const raw = technical?.requested_urls
  return Array.isArray(raw) ? raw : []
}

function normalizeDepth(raw: string): string {
  const depth = raw.trim().toLowerCase()
  if (depth === "entire") return "all"
  if (depth === "manual_entry") return "single"
  return depth
}

function resolveDepthKey(input: InspectPlannedPagesInput): string {
  const technical = objectRecord(input.audit?.technical_details)
  const scanType = asString(technical?.scan_type).toLowerCase()
  const fromAudit = asString(
    technical?.audit_depth_requested ?? technical?.audit_depth
  )
  if (fromAudit) return normalizeDepth(fromAudit)
  if (isScanType(scanType)) return auditDepthForScanType(scanType)
  const fromInput = asString(input.depth)
  if (fromInput) return normalizeDepth(fromInput)
  return "single"
}

export function resolveInspectPlannedPages(
  input: InspectPlannedPagesInput = {}
): InspectPlannedPages {
  const technical = objectRecord(input.audit?.technical_details)
  const evidence = objectRecord(input.audit?.evidence_summary)
  const depthKey = resolveDepthKey(input)
  const scanType = asString(technical?.scan_type).toLowerCase()
  const urls = requestedUrls(technical)
  const manualCount = readPositiveInt(input.manualUrlCount)

  const resolved = (totalUrls: number): InspectPlannedPages => ({
    totalUrls: Math.max(1, totalUrls),
    plannedTotalResolved: true,
    depthKey,
  })

  const unresolved = (totalUrls = 1): InspectPlannedPages => ({
    totalUrls: Math.max(1, totalUrls),
    plannedTotalResolved: false,
    depthKey,
  })

  const discovered = readPositiveInt(evidence?.total_urls)
  if (discovered !== undefined) return resolved(discovered)

  if (urls.length > 1) return resolved(urls.length)
  if (manualCount != null && manualCount > 1) return resolved(manualCount)

  if (scanType === SCAN_TYPE_TAG || depthKey === "single") return resolved(1)
  if (scanType === SCAN_TYPE_PAGE && urls.length > 0) return resolved(urls.length)
  if (manualCount != null) return resolved(manualCount)
  if (/^\d+$/.test(depthKey)) return resolved(Number.parseInt(depthKey, 10))

  if (urls.length === 1) {
    if (scanType === SCAN_TYPE_DEEP && depthKey === "all") return unresolved()
    return resolved(1)
  }

  return unresolved()
}
