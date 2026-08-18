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

function mergeBoxes(primary: WebsiteMenuBoxes, secondary: WebsiteMenuBoxes): WebsiteMenuBoxes {
  const primaryDuration = primary.diagnosis_duration_seconds
  const secondaryDuration = secondary.diagnosis_duration_seconds
  const mergedDuration =
    primaryDuration != null &&
    secondaryDuration != null &&
    Number.isFinite(Number(primaryDuration)) &&
    Number.isFinite(Number(secondaryDuration))
      ? Number(primaryDuration) + Number(secondaryDuration)
      : primaryDuration ?? secondaryDuration ?? null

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
    diagnosis_on: primary.diagnosis_on ?? secondary.diagnosis_on,
    diagnosis_duration_seconds: mergedDuration,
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
