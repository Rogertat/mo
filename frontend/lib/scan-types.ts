/** Explicit product scan types (additive to legacy audit_depth). */

export const SCAN_TYPE_TAG = "tag_scan"
export const SCAN_TYPE_PAGE = "page_scan"
export const SCAN_TYPE_DEEP = "deep_scan"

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
  learnHint: string
  nextHint: string
}

export const SCAN_TYPE_OPTIONS: ScanTypeOption[] = [
  {
    value: SCAN_TYPE_TAG,
    title: "Tag Scan",
    description:
      "Use this to check whether the live container is set up correctly — tags, rules, and metadata.",
    duration: "~1–5 mins",
    learnHint: "You'll learn: if the setup looks right.",
    nextHint: "Next: you can start from here. No interaction pick.",
  },
  {
    value: SCAN_TYPE_PAGE,
    title: "Page Scan",
    description:
      "Use this to prove tracking on a few pages you care about. We'll open those URLs and check what actually fires.",
    duration: "~2–8 mins",
    learnHint: "You'll learn: what's missing, wrong, or unused on 1–5 pages.",
    nextHint: "Next: choose those pages below, then which interactions to check.",
  },
  {
    value: SCAN_TYPE_DEEP,
    title: "Deep Scan",
    description:
      "Use this for a full-site picture. We'll walk the known pages and check tracking, including clicks, forms, and journeys.",
    duration: "~30–60+ mins",
    learnHint: "You'll learn: site-wide gaps, not just one URL.",
    nextHint: "Allow extra time. Interactions are included by default.",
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

export type PageScanMode = "single" | "manual_entry"

/** Legacy audit_depth value paired with each scan type for backend compatibility. */
export function auditDepthForScanType(
  scanType: ScanType,
  pageMode: PageScanMode = "single"
): string {
  if (scanType === SCAN_TYPE_TAG) return "single"
  if (scanType === SCAN_TYPE_PAGE) {
    if (pageMode === "manual_entry") return "manual_entry"
    return "single"
  }
  return "all"
}

export function scanTypeLabel(scanType: ScanType | string): string {
  const match = SCAN_TYPE_OPTIONS.find((opt) => opt.value === scanType)
  return match?.title ?? String(scanType)
}
