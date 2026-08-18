import type {
  WebsiteMenuBoxes,
  WebsiteMenuLabelNode,
  WebsiteMenuLabelUrls,
  WebsiteMenuPageResult,
  WebsiteMenuResults,
  WebsiteMenuUrlScenario,
} from "@/lib/audit-api"
import type { AuditType } from "@/lib/audit-api"
import { normalizeAuditUrl } from "@/lib/audit-url-normalize"
import { AUDIT_PLATFORM_LABELS } from "@/lib/audit-multi-platform"

export type PlatformAuditSource = {
  platform: AuditType
  auditId: number
  label: string
}

function sumOptional(...values: Array<number | undefined>): number {
  return values.reduce<number>((acc, value) => acc + (Number(value) || 0), 0)
}

/** Stable row identity from backend payloads (`AnalyticsPresenceScenarioDB.id`). */
export function scenarioDedupeKey(
  scenario: WebsiteMenuUrlScenario,
  pageUrl?: string
): string {
  const rawId = scenario.id
  if (rawId != null) {
    const parsed = Number(rawId)
    if (Number.isFinite(parsed)) return `id:${parsed}`
  }

  const auditId = scenarioSourceAuditId(scenario)
  const page = normalizeAuditUrl(
    pageUrl ||
      String(scenario.source_url ?? "") ||
      String(
        scenario.element_metadata && typeof scenario.element_metadata === "object"
          ? scenario.element_metadata.page_url ?? ""
          : ""
      )
  )
  const filterKey = String(
    scenario.interaction_filter_key ??
      (scenario.element_metadata && typeof scenario.element_metadata === "object"
        ? scenario.element_metadata.interaction_filter_key ??
          scenario.element_metadata.filter_key ??
          ""
        : "")
  ).trim()
  const scenarioId = String(scenario.scenario_id ?? "").trim()
  return `fallback:${auditId ?? "na"}::${page}::${filterKey}::${scenarioId}`
}

export function dedupeWebsiteMenuScenarios(
  scenarios: WebsiteMenuUrlScenario[],
  pageUrl?: string
): WebsiteMenuUrlScenario[] {
  const seen = new Set<string>()
  const out: WebsiteMenuUrlScenario[] = []
  for (const row of scenarios) {
    const key = scenarioDedupeKey(row, pageUrl)
    if (seen.has(key)) continue
    seen.add(key)
    out.push(row)
  }
  return out
}

function countScenarioMetrics(scenarios: WebsiteMenuUrlScenario[]) {
  let accurate = 0
  let mistracked = 0
  let dark_data = 0
  let unutilized = 0
  let not_present = 0
  let unknown = 0

  for (const scenario of scenarios) {
    const issue = String(scenario.issue_type ?? "").trim().toLowerCase()
    if (issue.includes("accurate")) accurate += 1
    else if (issue.includes("mistrack")) mistracked += 1
    else if (issue.includes("dark")) dark_data += 1
    else if (issue.includes("unutil")) unutilized += 1
    else if (issue.includes("not present")) not_present += 1
    else unknown += 1
  }

  return {
    scenario_count: scenarios.length,
    interactions: scenarios.length,
    accurate,
    mistracked,
    dark_data,
    unutilized,
    not_present,
    unknown,
  }
}

function mergePageUrlKey(page: WebsiteMenuPageResult): string {
  const direct = String(page.url ?? "").trim()
  if (direct) return normalizeAuditUrl(direct)
  const fromScenario = page.scenarios?.[0]?.source_url
  if (fromScenario) return normalizeAuditUrl(String(fromScenario))
  return normalizeAuditUrl(direct)
}

function resolveMergedUrlCount(
  primary: number | undefined,
  secondary: number | undefined,
  mergedPageCount: number
): number {
  if (mergedPageCount > 0) return mergedPageCount
  return Math.max(Number(primary) || 0, Number(secondary) || 0)
}

function tagScenario(
  scenario: WebsiteMenuUrlScenario,
  source: PlatformAuditSource
): WebsiteMenuUrlScenario {
  const existing =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  return {
    ...scenario,
    element_metadata: {
      ...existing,
      analytics_platform: source.platform,
      analytics_platform_label: source.label,
      source_audit_id: source.auditId,
    },
  }
}

function parseDiagnosisInstant(value?: string | null): number | null {
  if (!value) return null
  const trimmed = String(value).trim()
  if (!trimmed) return null
  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(trimmed)
  const normalized = hasTimezone ? trimmed : `${trimmed}Z`
  const ms = new Date(normalized).getTime()
  return Number.isFinite(ms) ? ms : null
}

function wallClockSpanSeconds(
  box: WebsiteMenuBoxes
): { start: number; end: number } | null {
  const startMs =
    parseDiagnosisInstant(box.diagnosis_started_at) ??
    parseDiagnosisInstant(box.diagnosis_on)
  if (startMs == null) return null

  const finishedMs = parseDiagnosisInstant(box.diagnosis_finished_at)
  const durationSec = box.diagnosis_duration_seconds
  const endMs =
    finishedMs ??
    (durationSec != null &&
    Number.isFinite(Number(durationSec)) &&
    Number(durationSec) > 0
      ? startMs + Number(durationSec) * 1000
      : null)
  if (endMs == null || endMs < startMs) return null
  return { start: startMs, end: endMs }
}

/** End-to-end duration across sequential multi-platform runs (not a sum of overlaps). */
export function resolveMergedDiagnosisDurationSeconds(
  ...boxes: Array<WebsiteMenuBoxes | null | undefined>
): number | null {
  const spans = boxes
    .filter((box): box is WebsiteMenuBoxes => box != null)
    .map(wallClockSpanSeconds)
    .filter((span): span is { start: number; end: number } => span != null)

  if (spans.length === 0) {
    const durations = boxes
      .filter((box): box is WebsiteMenuBoxes => box != null)
      .map((box) => box.diagnosis_duration_seconds)
      .filter(
        (value): value is number =>
          value != null && Number.isFinite(Number(value)) && Number(value) > 0
      )
      .map(Number)
    if (durations.length === 0) return null
    if (durations.length === 1) return durations[0] ?? null
    return Math.max(...durations)
  }

  const minStart = Math.min(...spans.map((span) => span.start))
  const maxEnd = Math.max(...spans.map((span) => span.end))
  const seconds = Math.round((maxEnd - minStart) / 1000)
  return seconds > 0 ? seconds : 1
}

function mergeDiagnosisTiming(
  primary: WebsiteMenuBoxes,
  secondary: WebsiteMenuBoxes
): Pick<
  WebsiteMenuBoxes,
  "diagnosis_on" | "diagnosis_started_at" | "diagnosis_finished_at" | "diagnosis_duration_seconds"
> {
  const spans = [primary, secondary]
    .map(wallClockSpanSeconds)
    .filter((span): span is { start: number; end: number } => span != null)

  const mergedDuration = resolveMergedDiagnosisDurationSeconds(primary, secondary)

  if (spans.length === 0) {
    return {
      diagnosis_on: primary.diagnosis_on ?? secondary.diagnosis_on ?? null,
      diagnosis_started_at:
        primary.diagnosis_started_at ?? secondary.diagnosis_started_at ?? null,
      diagnosis_finished_at:
        primary.diagnosis_finished_at ?? secondary.diagnosis_finished_at ?? null,
      diagnosis_duration_seconds: mergedDuration,
    }
  }

  const minStart = Math.min(...spans.map((span) => span.start))
  const maxEnd = Math.max(...spans.map((span) => span.end))
  const startedAt = new Date(minStart).toISOString()
  const finishedAt = new Date(maxEnd).toISOString()

  return {
    diagnosis_on: startedAt,
    diagnosis_started_at: startedAt,
    diagnosis_finished_at: finishedAt,
    diagnosis_duration_seconds: mergedDuration,
  }
}

function mergeBoxes(primary: WebsiteMenuBoxes, secondary: WebsiteMenuBoxes): WebsiteMenuBoxes {
  const timing = mergeDiagnosisTiming(primary, secondary)

  return {
    ...primary,
    overview: sumOptional(primary.overview, secondary.overview),
    accurate: sumOptional(primary.accurate, secondary.accurate),
    mistracked: sumOptional(primary.mistracked, secondary.mistracked),
    dark_data: sumOptional(primary.dark_data, secondary.dark_data),
    unutilized: sumOptional(primary.unutilized, secondary.unutilized),
    diagnostic_score:
      primary.diagnostic_score != null && secondary.diagnostic_score != null
        ? Math.round((Number(primary.diagnostic_score) + Number(secondary.diagnostic_score)) / 2)
        : primary.diagnostic_score ?? secondary.diagnostic_score,
    overall_status: primary.overall_status ?? secondary.overall_status,
    diagnosis_on: timing.diagnosis_on,
    diagnosis_started_at: timing.diagnosis_started_at,
    diagnosis_finished_at: timing.diagnosis_finished_at,
    diagnosis_duration_seconds: timing.diagnosis_duration_seconds,
    total_pages_scanned: Math.max(primary.total_pages_scanned, secondary.total_pages_scanned),
    total_issues_found: sumOptional(primary.total_issues_found, secondary.total_issues_found),
  }
}

function mergeLabelMetric(
  field:
    | "urls"
    | "interactions"
    | "accurate"
    | "mistracked"
    | "dark_data"
    | "unutilized"
    | "not_present"
    | "unknown",
  existing: WebsiteMenuLabelNode,
  node: WebsiteMenuLabelNode
): number {
  const left = Number(existing[field]) || 0
  const right = Number(node[field]) || 0
  if (field === "urls") {
    return Math.max(left, right)
  }
  return sumOptional(left, right)
}

function mergeLabelNodes(
  primary: WebsiteMenuLabelNode[],
  secondary: WebsiteMenuLabelNode[]
): WebsiteMenuLabelNode[] {
  const byKey = new Map<string, WebsiteMenuLabelNode>()
  for (const node of primary) {
    byKey.set(node.key, { ...node })
  }
  for (const node of secondary) {
    const existing = byKey.get(node.key)
    if (!existing) {
      byKey.set(node.key, { ...node })
      continue
    }
    byKey.set(node.key, {
      ...existing,
      urls: mergeLabelMetric("urls", existing, node),
      interactions: mergeLabelMetric("interactions", existing, node),
      accurate: mergeLabelMetric("accurate", existing, node),
      mistracked: mergeLabelMetric("mistracked", existing, node),
      dark_data: mergeLabelMetric("dark_data", existing, node),
      unutilized: mergeLabelMetric("unutilized", existing, node),
      not_present: mergeLabelMetric("not_present", existing, node),
      unknown: mergeLabelMetric("unknown", existing, node),
      children: mergeLabelNodes(existing.children ?? [], node.children ?? []),
    })
  }
  return Array.from(byKey.values())
}

export function mergeWebsiteMenuPageResults(
  pages: WebsiteMenuPageResult[]
): WebsiteMenuPageResult[] {
  const byUrl = new Map<string, WebsiteMenuPageResult>()

  for (const page of pages) {
    const key = mergePageUrlKey(page)
    const existing = byUrl.get(key)
    const mergedScenarios = dedupeWebsiteMenuScenarios(
      [...(existing?.scenarios ?? []), ...(page.scenarios ?? [])],
      key
    )
    const metrics = countScenarioMetrics(mergedScenarios)

    byUrl.set(key, {
      ...(existing ?? page),
      url: existing?.url || page.url || key,
      ...metrics,
      scenarios: mergedScenarios,
    })
  }

  return Array.from(byUrl.values())
}

export function mergeWebsiteMenuLabelUrls(
  entries: Array<{ data: WebsiteMenuLabelUrls; source: PlatformAuditSource }>
): WebsiteMenuLabelUrls {
  if (entries.length === 0) {
    throw new Error("mergeWebsiteMenuLabelUrls requires at least one entry")
  }

  const [first, ...rest] = entries
  let merged: WebsiteMenuLabelUrls = {
    ...first.data,
    page_results: (first.data.page_results ?? []).map((page) => ({
      ...page,
      scenarios: (page.scenarios ?? []).map((scenario) => tagScenario(scenario, first.source)),
    })),
  }

  for (const entry of rest) {
    const taggedPages = (entry.data.page_results ?? []).map((page) => ({
      ...page,
      scenarios: (page.scenarios ?? []).map((scenario) => tagScenario(scenario, entry.source)),
    }))
    merged = {
      ...merged,
      urls: resolveMergedUrlCount(merged.urls, entry.data.urls, merged.page_results?.length ?? 0),
      interactions: sumOptional(merged.interactions, entry.data.interactions),
      accurate: sumOptional(merged.accurate, entry.data.accurate),
      mistracked: sumOptional(merged.mistracked, entry.data.mistracked),
      dark_data: sumOptional(merged.dark_data, entry.data.dark_data),
      unutilized: sumOptional(merged.unutilized, entry.data.unutilized),
      not_present: sumOptional(merged.not_present, entry.data.not_present),
      unknown: sumOptional(merged.unknown, entry.data.unknown),
      page_results: mergeWebsiteMenuPageResults([
        ...(merged.page_results ?? []),
        ...taggedPages,
      ]),
      children: mergeWebsiteMenuLabelUrlsChildren(
        merged.children ?? [],
        entry.data.children ?? [],
        first.source,
        entry.source
      ),
    }
  }

  merged = {
    ...merged,
    page_results: mergeWebsiteMenuPageResults(merged.page_results ?? []),
    urls: resolveMergedUrlCount(
      merged.urls,
      undefined,
      merged.page_results?.length ?? 0
    ),
  }

  return merged
}

function isMissingMenuLabelError(error: unknown): boolean {
  const message =
    error instanceof Error
      ? error.message
      : typeof error === "object" && error && "message" in error
        ? String((error as { message?: unknown }).message ?? "")
        : String(error ?? "")
  return /no website-menu label matched/i.test(message)
}

/** Fetch label URLs per platform; skip audits that do not have this menu label yet. */
export async function fetchMergedWebsiteMenuLabelUrls(
  sources: PlatformAuditSource[],
  label: string,
  fetchUrls: (auditId: number, label: string) => Promise<WebsiteMenuLabelUrls>
): Promise<WebsiteMenuLabelUrls> {
  const settled = await Promise.allSettled(
    sources.map(async (source) => ({
      data: await fetchUrls(source.auditId, label),
      source,
    }))
  )

  const entries = settled
    .filter(
      (
        result
      ): result is PromiseFulfilledResult<{
        data: WebsiteMenuLabelUrls
        source: PlatformAuditSource
      }> => result.status === "fulfilled"
    )
    .map((result) => result.value)

  if (entries.length === 0) {
    const rejected = settled.find((result) => result.status === "rejected") as
      | PromiseRejectedResult
      | undefined
    if (rejected?.reason) throw rejected.reason
    throw new Error(`No website-menu label matched '${label}' for any platform audit.`)
  }

  const skipped = settled.filter(
    (result) =>
      result.status === "rejected" &&
      isMissingMenuLabelError((result as PromiseRejectedResult).reason)
  ).length

  const merged = mergeWebsiteMenuLabelUrls(entries)
  if (skipped > 0 && entries.length < sources.length) {
    return {
      ...merged,
      subtitle: [merged.subtitle, `${skipped} platform(s) have no data for this label yet.`]
        .filter(Boolean)
        .join(" · "),
    }
  }
  return merged
}

function mergeWebsiteMenuLabelUrlsChildren(
  primary: WebsiteMenuLabelUrls[],
  secondary: WebsiteMenuLabelUrls[],
  primarySource: PlatformAuditSource,
  secondarySource: PlatformAuditSource
): WebsiteMenuLabelUrls[] {
  const byKey = new Map<string, WebsiteMenuLabelUrls>()
  for (const child of primary) {
    byKey.set(child.key, child)
  }
  for (const child of secondary) {
    const existing = byKey.get(child.key)
    if (!existing) {
      byKey.set(child.key, {
        ...child,
        page_results: (child.page_results ?? []).map((page) => ({
          ...page,
          scenarios: (page.scenarios ?? []).map((scenario) =>
            tagScenario(scenario, secondarySource)
          ),
        })),
      })
      continue
    }
    byKey.set(
      child.key,
      mergeWebsiteMenuLabelUrls([
        { data: existing, source: primarySource },
        { data: child, source: secondarySource },
      ])
    )
  }
  return Array.from(byKey.values())
}

export function mergeWebsiteMenuResults(
  entries: Array<{ menu: WebsiteMenuResults; source: PlatformAuditSource }>
): WebsiteMenuResults {
  if (entries.length === 0) {
    throw new Error("mergeWebsiteMenuResults requires at least one entry")
  }

  const [first, ...rest] = entries
  let merged: WebsiteMenuResults = { ...first.menu }

  for (const entry of rest) {
    merged = {
      ...merged,
      boxes: mergeBoxes(merged.boxes, entry.menu.boxes),
      labels: mergeLabelNodes(merged.labels ?? [], entry.menu.labels ?? []),
      totals: merged.totals
        ? entry.menu.totals
          ? {
              ...merged.totals,
              urls: Math.max(Number(merged.totals.urls) || 0, Number(entry.menu.totals.urls) || 0),
              interactions: sumOptional(
                merged.totals.interactions,
                entry.menu.totals.interactions
              ),
              accurate: sumOptional(merged.totals.accurate, entry.menu.totals.accurate),
              mistracked: sumOptional(merged.totals.mistracked, entry.menu.totals.mistracked),
              dark_data: sumOptional(merged.totals.dark_data, entry.menu.totals.dark_data),
              unutilized: sumOptional(merged.totals.unutilized, entry.menu.totals.unutilized),
            }
          : merged.totals
        : entry.menu.totals,
    }
  }

  return merged
}

export function platformAuditSourcesFromSessions(
  sessions: Partial<Record<AuditType, { sessionId: string; auditId?: number | null }>>
): PlatformAuditSource[] {
  const out: PlatformAuditSource[] = []
  const seenAuditIds = new Set<number>()
  for (const [platform, session] of Object.entries(sessions) as Array<
    [AuditType, { sessionId: string; auditId?: number | null } | undefined]
  >) {
    if (!session?.auditId) continue
    if (seenAuditIds.has(session.auditId)) continue
    seenAuditIds.add(session.auditId)
    out.push({
      platform,
      auditId: session.auditId,
      label: AUDIT_PLATFORM_LABELS[platform] ?? platform,
    })
  }
  return out
}

export function scenarioPlatformLabel(scenario: WebsiteMenuUrlScenario): string {
  const meta =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  return String(meta.analytics_platform_label ?? meta.analytics_platform ?? "").trim()
}

export function scenarioPlatformKey(scenario: WebsiteMenuUrlScenario): string {
  const meta =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  return String(meta.analytics_platform ?? "").trim()
}

export function scenarioSourceAuditId(scenario: WebsiteMenuUrlScenario): number | null {
  const meta =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  const raw = meta.source_audit_id
  if (raw == null || raw === "") return null
  const parsed = Number(raw)
  return Number.isFinite(parsed) ? parsed : null
}
