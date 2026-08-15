from pathlib import Path
import re

path = Path(r"frontend/lib/audit-heal-records.ts")
text = path.read_text(encoding="utf-8")
marker = "export function mergeHealRecordsFromBackend("
idx = text.find(marker)
assert idx > 0

for_start = text.find("  for (const item of backendHistory) {", idx)
assert for_start > 0
for_end_marker = "\n  Object.keys(merged).forEach((key) => {"
for_end = text.find(for_end_marker, for_start)
assert for_end > 0

loop_body = text[for_start:for_end]
inner_for = loop_body.find("    for (const key of [...new Set(rowKeys)]) {")
assert inner_for > 0
close_idx = loop_body.rfind("    }\n  }\n")
assert close_idx > inner_for

setup = loop_body[:inner_for]
inner = loop_body[inner_for : close_idx + len("    }\n")]
inner_lines = inner.splitlines(True)
inner_content = "".join(inner_lines[1:-1])


def dedent_n(s: str, n: int) -> str:
    out = []
    for line in s.splitlines(True):
        if line.startswith(" " * n):
            out.append(line[n:])
        else:
            out.append(line)
    return "".join(out)


inner_fn_body = dedent_n(inner_content, 2)

# Replace locals with ctx.* — longest first to avoid partial replacements
names = [
    "verificationBeforeCategoryScores",
    "verificationAfterCategoryScores",
    "rolledBackLaunchScenarios",
    "activeLaunchScenarios",
    "backendRollbackReadyIds",
    "manifestRolledBack",
    "rolledBackByEmail",
    "rowResultByKey",
    "rolledBackAt",
    "actorEmail",
    "actorRole",
    "issueTypes",
    "categories",
    "scenarioIds",
    "verification",
    "healedAt",
    "configId",
    "platform",
    "implId",
]
for name in names:
    inner_fn_body = re.sub(rf"\b{re.escape(name)}\b", f"ctx.{name}", inner_fn_body)

helper = f'''
function sortHealHistoryChronologically(entries: unknown[]): unknown[] {{
  return entries.slice().sort((left, right) => {{
    const leftAt = Date.parse(
      asString((left as {{ completed_at?: string }})?.completed_at)
    )
    const rightAt = Date.parse(
      asString((right as {{ completed_at?: string }})?.completed_at)
    )
    const leftTs = Number.isFinite(leftAt) ? leftAt : 0
    const rightTs = Number.isFinite(rightAt) ? rightAt : 0
    return leftTs - rightTs
  }})
}}

type HistoryItemMergeContext = {{
  implId: string
  platform: "gtm" | "adobe_launch" | "aep_websdk"
  healedAt: string
  configId: number
  actorEmail?: string
  actorRole?: string
  rolledBackByEmail?: string
  rolledBackAt?: string
  manifestRolledBack: boolean
  issueTypes: string[]
  categories: string[]
  scenarioIds: string[]
  activeLaunchScenarios: Set<string>
  rolledBackLaunchScenarios: Set<string>
  verification: Record<string, unknown>
  verificationBeforeCategoryScores?: Record<string, number>
  verificationAfterCategoryScores?: Record<string, number>
  rowResultByKey: Map<string, Record<string, unknown>>
  backendRollbackReadyIds: Set<string>
}}

function readStringList(value: unknown): string[] {{
  if (!Array.isArray(value)) return []
  return value.map((item) => asString(item))
}}

function collectLaunchRulesFromManifest(
  manifest: Record<string, unknown>
): Array<Record<string, unknown>> {{
  return ["created", "updated"].flatMap((field) => {{
    const bucket = manifest[field]
    if (Array.isArray(bucket)) {{
      return (bucket as Array<Record<string, unknown>>).filter((item) =>
        ["rule", "rules"].includes(asString(item.type).toLowerCase())
      )
    }}
    const nested = bucket as Record<string, unknown> | undefined
    return Array.isArray(nested?.rules)
      ? (nested.rules as Array<Record<string, unknown>>)
      : []
  }})
}}

function buildLaunchScenarioSets(
  platform: string,
  launchRules: Array<Record<string, unknown>>
): {{ active: Set<string>; rolledBack: Set<string> }} {{
  const active = new Set<string>()
  const rolledBack = new Set<string>()
  if (platform !== "adobe_launch") return {{ active, rolledBack }}
  for (const rule of launchRules) {{
    const scenarioId = asString(rule.scenario_id)
    if (!scenarioId) continue
    if (rule.rolled_back) rolledBack.add(scenarioId)
    else active.add(scenarioId)
  }}
  return {{ active, rolledBack }}
}}

function buildRowResultByKey(
  verification: Record<string, unknown>
): Map<string, Record<string, unknown>> {{
  const rowResults = Array.isArray(verification.row_results)
    ? (verification.row_results as Array<Record<string, unknown>>)
    : []
  const rowResultByKey = new Map<string, Record<string, unknown>>()
  for (const row of rowResults) {{
    const storageKey = firstString(row.storage_key, row.row_key)
    if (storageKey) rowResultByKey.set(storageKey, row)
  }}
  return rowResultByKey
}}

function categoryScoresFromVerification(
  verification: Record<string, unknown>,
  field: string
): Record<string, number> | undefined {{
  const value = verification[field]
  if (value && typeof value === "object") {{
    return value as Record<string, number>
  }}
  return undefined
}}

function mergeOneHistoryRowKey(
  merged: Record<string, AuditHealRecord>,
  key: string,
  ctx: HistoryItemMergeContext
): void {{
{inner_fn_body}}}

function buildHistoryItemMergeContext(
  historyItem: Record<string, unknown>,
  platform: "gtm" | "adobe_launch" | "aep_websdk",
  backendRollbackReadyIds: Set<string>
): {{ rowKeys: string[]; ctx: HistoryItemMergeContext }} | null {{
  const implId = asString(historyItem.implementation_id)
  if (!implId) return null

  const manifest =
    (historyItem.deploy_manifest as Record<string, unknown> | undefined) ||
    (historyItem.heal_manifest as Record<string, unknown> | undefined) ||
    {{}}
  const healCtx = (manifest.heal_context ?? {{}}) as Record<string, unknown>
  const rowKeys = [
    ...((historyItem.row_keys as unknown[] | undefined) ?? []),
    ...(Array.isArray(healCtx.row_keys) ? healCtx.row_keys : []),
  ]
    .map((key) => asString(key))
    .filter(Boolean)
  if (rowKeys.length === 0) return null

  const launchRules = collectLaunchRulesFromManifest(manifest)
  const {{ active, rolledBack }} = buildLaunchScenarioSets(platform, launchRules)
  const verification = (manifest.verification ?? {{}}) as Record<string, unknown>
  let scenarioIds = readStringList(healCtx.scenario_ids)
  if (!scenarioIds.length) {{
    scenarioIds = readStringList(historyItem.scenario_ids)
  }}

  return {{
    rowKeys,
    ctx: {{
      implId,
      platform,
      healedAt:
        firstString(historyItem.completed_at, manifest.healed_at) ||
        new Date().toISOString(),
      configId: Number(historyItem.config_id ?? 0),
      actorEmail:
        firstString(historyItem.actor_email, manifest.healed_by_email) || undefined,
      actorRole: asString(historyItem.actor_role) || undefined,
      rolledBackByEmail: asString(manifest.rolled_back_by_email) || undefined,
      rolledBackAt: manifest.rolled_back_at
        ? asString(manifest.rolled_back_at)
        : undefined,
      manifestRolledBack: Boolean(manifest.rolled_back),
      issueTypes: readStringList(healCtx.issue_types),
      categories: readStringList(healCtx.categories),
      scenarioIds,
      activeLaunchScenarios: active,
      rolledBackLaunchScenarios: rolledBack,
      verification,
      verificationBeforeCategoryScores: categoryScoresFromVerification(
        verification,
        "before_category_scores"
      ),
      verificationAfterCategoryScores: categoryScoresFromVerification(
        verification,
        "after_category_scores"
      ),
      rowResultByKey: buildRowResultByKey(verification),
      backendRollbackReadyIds,
    }},
  }}
}}

function applyBackendHistoryItems(
  merged: Record<string, AuditHealRecord>,
  backendHistory: unknown[],
  platform: "gtm" | "adobe_launch" | "aep_websdk",
  backendRollbackReadyIds: Set<string>
): void {{
  for (const item of backendHistory) {{
    if (!item || typeof item !== "object") continue
    const historyItem = item as Record<string, unknown>
    if (!isBackendHealDeployRollbackReady(historyItem)) continue
    const built = buildHistoryItemMergeContext(
      historyItem,
      platform,
      backendRollbackReadyIds
    )
    if (!built) continue
    for (const key of [...new Set(built.rowKeys)]) {{
      mergeOneHistoryRowKey(merged, key, built.ctx)
    }}
  }}
}}

'''

fn_prefix = text[idx:for_start]
old_sort = """  const backendHistory = collectHealHistoryEntries(autotagRes, historyKey)
    .slice()
    .sort((left, right) => {
      const leftAt = Date.parse(
        asString((left as { completed_at?: string })?.completed_at)
      )
      const rightAt = Date.parse(
        asString((right as { completed_at?: string })?.completed_at)
      )
      const leftTs = Number.isFinite(leftAt) ? leftAt : 0
      const rightTs = Number.isFinite(rightAt) ? rightAt : 0
      return leftTs - rightTs
    })"""
new_sort = """  const backendHistory = sortHealHistoryChronologically(
    collectHealHistoryEntries(autotagRes, historyKey)
  )"""
if old_sort not in fn_prefix:
    raise SystemExit("sort block not found")
fn_prefix = fn_prefix.replace(old_sort, new_sort)

call = """  applyBackendHistoryItems(
    merged,
    backendHistory,
    platform,
    backendRollbackReadyIds
  )
"""

new_text = text[:idx] + helper + fn_prefix + call + text[for_end:]
path.write_text(new_text, encoding="utf-8")
print(f"OK {len(text)} -> {len(new_text)}")
