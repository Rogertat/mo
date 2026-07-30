/** Explicit product scan types (additive to legacy audit_depth). */

export const SCAN_TYPE_TAG = "tag_scan" as const
export const SCAN_TYPE_PAGE = "page_scan" as const
export const SCAN_TYPE_DEEP = "deep_scan" as const

export type ScanType = typeof SCAN_TYPE_TAG | typeof SCAN_TYPE_PAGE | typeof SCAN_TYPE_DEEP

export const VALID_SCAN_TYPES = new Set<string>([
  SCAN_TYPE_TAG,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_DEEP,
])

export type ScanTypeOption = {
  value: ScanType
  title: string
  description: string
  duration: string
  evidenceHint: string
}

export const SCAN_TYPE_OPTIONS: ScanTypeOption[] = [
  {
    value: SCAN_TYPE_TAG,
    title: "Tag Scan",
    description:
      "Inspect deployed tag configuration and metadata — no interaction selection required.",
    duration: "~1 – 3 mins",
    evidenceHint: "Configuration assessment only (not runtime firing proof)",
  },
  {
    value: SCAN_TYPE_PAGE,
    title: "Page Scan",
    description:
      "Runtime audit of selected page(s) or the full site. You choose which interactions to validate.",
    duration: "~2 – 60+ mins",
    evidenceHint: "Current / up to 5 / full site · browser interaction evidence",
  },
  {
    value: SCAN_TYPE_DEEP,
    title: "Deep Scan",
    description:
      "Comprehensive site audit. All supported interactions are included automatically.",
    duration: "~30 – 60+ mins",
    evidenceHint: "Full inventory · all interactions selected by default",
  },
]

export function isScanType(value: string | null | undefined): value is ScanType {
  return Boolean(value && VALID_SCAN_TYPES.has(value))
}

/** Whether the Interactions wizard step is shown for this scan type. */
export function scanTypeRequiresInteractionStep(scanType: ScanType): boolean {
  return scanType === SCAN_TYPE_PAGE
}

/** Whether interactions are auto-selected (Deep Scan). */
export function scanTypeAutoSelectsInteractions(scanType: ScanType): boolean {
  return scanType === SCAN_TYPE_DEEP
}

export type PageScanMode = "single" | "manual_entry" | "all"

/** Legacy audit_depth value paired with each scan type for backend compatibility. */
export function auditDepthForScanType(
  scanType: ScanType,
  pageMode: PageScanMode = "single"
): string {
  if (scanType === SCAN_TYPE_TAG) return "single"
  if (scanType === SCAN_TYPE_PAGE) {
    if (pageMode === "manual_entry") return "manual_entry"
    if (pageMode === "all") return "all"
    return "single"
  }
  return "all"
}

export function scanTypeLabel(scanType: ScanType | string): string {
  const match = SCAN_TYPE_OPTIONS.find((opt) => opt.value === scanType)
  return match?.title ?? String(scanType)
}
