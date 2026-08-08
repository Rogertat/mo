/**
 * Customer-facing Audit Log lines for Diagnosis in Progress.
 *
 * These are intentionally high-level and static so customers see platform,
 * page, and interaction progress — not internal probe/engine details.
 */

export type CustomerAuditLogContext = {
  platformLabel: string
  totalPages: number
  interactionLabels: readonly string[]
}

const PLATFORM_DISPLAY: Record<string, string> = {
  adobe_launch: "Adobe Launch",
  launch: "Adobe Launch",
  adobe: "Adobe Launch",
  gtm: "Google Tag Manager (GTM)",
  aep_websdk: "Adobe Experience Platform Web SDK",
  aep: "Adobe Experience Platform Web SDK",
}

/** Friendly platform name for Audit Log copy. */
export function resolveAuditLogPlatformLabel(auditType?: string | null): string {
  const key = String(auditType ?? "")
    .trim()
    .toLowerCase()
    .replace(/^adobe_/, "")
  if (key === "launch" || key === "adobe_launch") return PLATFORM_DISPLAY.adobe_launch
  if (key === "gtm") return PLATFORM_DISPLAY.gtm
  if (key === "aep" || key === "aep_websdk" || key === "websdk") {
    return PLATFORM_DISPLAY.aep_websdk
  }
  return PLATFORM_DISPLAY[key] || (auditType ? String(auditType) : "selected analytics platform")
}

function normalizePageCount(totalPages: number): number {
  if (!Number.isFinite(totalPages) || totalPages <= 0) return 1
  return Math.min(50, Math.floor(totalPages))
}

function interactionSummary(labels: readonly string[]): string {
  const cleaned = labels.map((l) => String(l ?? "").trim()).filter(Boolean)
  if (cleaned.length === 0) return "Full interaction set"
  if (cleaned.length <= 6) return cleaned.join(", ")
  return `${cleaned.slice(0, 5).join(", ")}, and ${cleaned.length - 5} more`
}

/**
 * Build an ordered customer-safe audit log script for the loading panel.
 * Progress UI reveals these lines gradually — never raw engine/probe logs.
 */
export function buildCustomerFacingAuditLogs(ctx: CustomerAuditLogContext): string[] {
  const platform = String(ctx.platformLabel ?? "selected analytics platform").trim()
  const totalPages = normalizePageCount(ctx.totalPages)
  const labels = (ctx.interactionLabels ?? [])
    .map((l) => String(l ?? "").trim())
    .filter(Boolean)
  const summary = interactionSummary(labels)

  const lines: string[] = [
    `INFO Starting diagnosis for ${platform}`,
    `INFO Platform under review: ${platform}`,
    `INFO Audit scope: ${totalPages} page${totalPages === 1 ? "" : "s"}`,
    `INFO Interactions selected: ${summary}`,
    "INFO Preparing secure diagnosis session",
    "INFO Connecting to the site under review",
    "INFO Loading page inventory for this diagnosis",
  ]

  const reviewKinds =
    labels.length > 0
      ? labels.slice(0, 8)
      : ["Page Load", "Click interactions", "Form interactions", "Scroll"]

  for (let page = 1; page <= totalPages; page += 1) {
    lines.push(`INFO Checking page ${page} of ${totalPages}`)
    lines.push(`INFO Confirming page is reachable and ready for diagnosis`)
    for (const kind of reviewKinds) {
      lines.push(`INFO Reviewing ${kind} coverage on page ${page}`)
    }
    lines.push(`INFO Page ${page} of ${totalPages} completed`)
    lines.push(
      `INFO Progress: ${page} of ${totalPages} page${totalPages === 1 ? "" : "s"} completed`
    )
  }

  lines.push("INFO Aggregating diagnosis findings across pages")
  lines.push("INFO Preparing diagnostic score and issue summary")
  lines.push("INFO Finalizing customer-facing diagnosis report")
  lines.push("INFO Diagnosis completed successfully")

  return lines
}

/**
 * How many script lines to show for the current progress / page completion.
 * Keeps the panel moving while hiding internal engine detail.
 */
export function visibleCustomerLogCount(options: {
  totalLines: number
  progress: number
  completedPages: number
  totalPages: number
  isComplete?: boolean
  isCancelled?: boolean
}): number {
  const totalLines = Math.max(0, options.totalLines)
  if (totalLines === 0) return 0
  if (options.isComplete || options.isCancelled) return totalLines

  const progress = Math.max(0, Math.min(100, Number(options.progress) ?? 0))
  const totalPages = Math.max(1, Number(options.totalPages) || 1)
  const completedPages = Math.max(
    0,
    Math.min(totalPages, Number(options.completedPages) ?? 0)
  )

  // Always show the intro block (platform / scope / interactions).
  const introFloor = Math.min(7, totalLines)
  const byProgress = Math.ceil((progress / 100) * totalLines)
  // Unlock roughly one page block as pages complete.
  const byPages = introFloor + Math.ceil((completedPages / totalPages) * (totalLines - introFloor))

  return Math.max(introFloor, Math.min(totalLines, Math.max(byProgress, byPages)))
}

/** @deprecated Prefer buildCustomerFacingAuditLogs — kept for older imports. */
export const STATIC_AUDIT_LOGS: readonly string[] = buildCustomerFacingAuditLogs({
  platformLabel: "Adobe Launch",
  totalPages: 1,
  interactionLabels: ["Page Load", "Button click", "Scroll"],
})
