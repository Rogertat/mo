from pathlib import Path

path = Path("frontend/lib/audit-heal-records.ts")
text = path.read_text(encoding="utf-8")

marker = "export function mergeAepHealRecordsFromBackend("
idx = text.find(marker)
assert idx > 0

# Find function end: next export function after this one, or end of file content before last few lines
# The function ends before EOF after return merged
fn_end = text.find("\n}\n", text.find("return merged\n}", idx))
assert fn_end > idx
# include the closing brace
fn_end = text.find("return merged\n}", idx)
fn_end = text.find("\n}", fn_end) + 2

old_fn = text[idx:fn_end]

helpers = r'''
function parseAepCreatedBuckets(manifest: Record<string, unknown>): {
  rules: Array<Record<string, unknown>>
  dataElements: Array<Record<string, unknown>>
} {
  const rawCreated = manifest.created
  if (Array.isArray(rawCreated)) {
    const rules: Array<Record<string, unknown>> = []
    const dataElements: Array<Record<string, unknown>> = []
    for (const item of rawCreated as Array<Record<string, unknown>>) {
      if (!item || typeof item !== "object") continue
      const kind = asString(item.type).toLowerCase()
      if (kind === "rule" || kind === "rules") rules.push(item)
      else if (kind === "data_element" || kind === "data_elements") dataElements.push(item)
    }
    return { rules, dataElements }
  }
  const created = (rawCreated ?? {}) as Record<string, unknown>
  return {
    rules: Array.isArray(created.rules)
      ? (created.rules as Array<Record<string, unknown>>)
      : [],
    dataElements: Array.isArray(created.data_elements)
      ? (created.data_elements as Array<Record<string, unknown>>)
      : [],
  }
}

function buildAepScenarioSets(rules: Array<Record<string, unknown>>): {
  active: Set<string>
  rolledBack: Set<string>
} {
  const active = new Set<string>()
  const rolledBack = new Set<string>()
  for (const rule of rules) {
    const scenarioId = asString(rule?.scenario_id)
    if (!scenarioId) continue
    if (rule?.rolled_back) rolledBack.add(scenarioId)
    else active.add(scenarioId)
  }
  return { active, rolledBack }
}

function parseAepExecutionMode(
  manifest: Record<string, unknown>,
  completion: Record<string, unknown>
): "simulated" | "live" | undefined {
  const raw = firstString(manifest.execution_mode, completion.execution_mode).toLowerCase()
  if (raw === "simulated") return "simulated"
  if (raw === "live") return "live"
  return undefined
}

function preserveAepVerificationStatus(
  completion: Record<string, unknown>,
  prior?: AuditHealRecord
): HealVerificationStatus | undefined {
  const completionVerification = mapCanonicalVerificationStatus(
    asString(completion.verification_status)
  )
  if (completionVerification) return completionVerification
  const priorStatus = asString(prior?.verificationStatus)
  const keepPrior = [
    "verifying",
    "pending",
    "published_unverified",
    "verified",
    "failed",
    "inconclusive",
    "partial",
  ].includes(priorStatus)
  return keepPrior ? prior?.verificationStatus : undefined
}

type AepRowMergeContext = {
  implId?: string
  healedByEmail?: string
  healedAt: string
  rolledBackAt?: string
  rolledBackByEmail?: string
  issueTypes: string[]
  categories: string[]
  executionMode?: "simulated" | "live"
  rules: Array<Record<string, unknown>>
  dataElements: Array<Record<string, unknown>>
  activeScenarios: Set<string>
  rolledBackScenarios: Set<string>
  backendImplementationIds: Set<string>
  configId: number
  completion: Record<string, unknown>
}

function mergeOneAepRowKey(
  merged: Record<string, AuditHealRecord>,
  key: string,
  ctx: AepRowMergeContext
): void {
  const parts = key.split("::")
  const scenarioSegment = parts.length >= 3 ? parts[parts.length - 2].trim() : ""
  const isActive = !!scenarioSegment && ctx.activeScenarios.has(scenarioSegment)
  const isRolledBack =
    !isActive && !!scenarioSegment && ctx.rolledBackScenarios.has(scenarioSegment)
  if (!isActive && !isRolledBack) return

  const prior = merged[key]
  const { url, rowKey } = parseStorageKey(key, prior?.url ?? "")
  const healedActor = isAdminActor({ email: ctx.healedByEmail })
    ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
    : { userEmail: ctx.healedByEmail }

  const priorHistory = (prior?.history ?? []).filter((event) => {
    const eventImpl = asString(event.implementationId)
    if (!eventImpl.startsWith("aep_impl_")) return true
    return eventImpl === ctx.implId || ctx.backendImplementationIds.has(eventImpl)
  })

  const scenarioRules = ctx.rules.filter(
    (rule) => asString(rule?.scenario_id) === scenarioSegment
  )
  const createdRuleNames = scenarioRules
    .map((rule) => asString(rule?.name))
    .filter(Boolean)
  const removedRuleNames = scenarioRules
    .filter((rule) => !!rule?.rolled_back)
    .map((rule) => asString(rule?.name))
    .filter(Boolean)
  const createdDataElementCount = ctx.dataElements.filter(
    (de) => asString(de?.scenario_id) === scenarioSegment
  ).length

  const preservedVerification = preserveAepVerificationStatus(ctx.completion, prior)
  const events: HealStatusEvent[] = [
    ...priorHistory,
    {
      action: "healed",
      at: ctx.healedAt,
      ...healedActor,
      implementationId: ctx.implId ?? undefined,
      scenarioId: scenarioSegment || undefined,
      createdRuleNames: createdRuleNames.length ? createdRuleNames : undefined,
      createdDataElementCount: createdDataElementCount || undefined,
      executionMode: ctx.executionMode,
      verificationStatus: preservedVerification,
    },
  ]
  if (isRolledBack) {
    const rollbackActor = isAdminActor({ email: ctx.rolledBackByEmail })
      ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
      : { userEmail: ctx.rolledBackByEmail }
    events.push({
      action: "rolled_back",
      at: ctx.rolledBackAt ?? ctx.healedAt,
      ...rollbackActor,
      implementationId: ctx.implId ?? undefined,
      removedRuleNames: removedRuleNames.length ? removedRuleNames : undefined,
    })
  }

  const effectiveRolledBack =
    Boolean(isRolledBack) ||
    shouldPreserveOptimisticRollback(prior, Boolean(isRolledBack), ctx.healedAt)

  merged[key] = {
    rowKey: prior?.rowKey || rowKey,
    url: prior?.url || url,
    issueTypes: preferList(prior?.issueTypes, ctx.issueTypes),
    categories: preferList(prior?.categories, ctx.categories),
    scenarioIds: scenarioSegment ? [scenarioSegment] : prior?.scenarioIds ?? [],
    platform: "aep_websdk",
    configId: ctx.configId || prior?.configId,
    healedAt: prior?.healedAt ?? ctx.healedAt,
    history: consolidateHealHistory(events),
    category: prior?.category,
    verificationStatus: preservedVerification,
    beforeHealthScore: prior?.beforeHealthScore,
    afterHealthScore: prior?.afterHealthScore,
    scoreDelta: prior?.scoreDelta,
    beforeCategoryScore: prior?.beforeCategoryScore,
    afterCategoryScore: prior?.afterCategoryScore,
    categoryScoreDelta: prior?.categoryScoreDelta,
    verificationAuditId: prior?.verificationAuditId,
    implementationId: effectiveRolledBack ? undefined : ctx.implId || prior?.implementationId,
    rolledBack: effectiveRolledBack,
    rolledBackAt: rolledBackAtValue(
      effectiveRolledBack,
      isRolledBack,
      ctx.rolledBackAt,
      prior?.rolledBackAt
    ),
  }
  if (!effectiveRolledBack) {
    merged[key] = applyCompletionProofState(merged[key], ctx.completion)
  }
}

function applyAepConfigManifest(
  merged: Record<string, AuditHealRecord>,
  config: Record<string, unknown>,
  backendImplementationIds: Set<string>
): void {
  const completion = (config.completion_details ?? {}) as Record<string, unknown>
  const manifest = completion.aep_heal_manifest as Record<string, unknown> | undefined
  if (!manifest || typeof manifest !== "object") return

  const { rules, dataElements } = parseAepCreatedBuckets(manifest)
  const healCtx = (manifest.heal_context ?? {}) as Record<string, unknown>
  const rowKeys = (Array.isArray(healCtx.row_keys) ? healCtx.row_keys : [])
    .map((key) => asString(key))
    .filter(Boolean)
  if (rules.length === 0 || rowKeys.length === 0) return

  const implId = firstString(manifest.implementation_id, config.implementation_id)
  if (implId) backendImplementationIds.add(implId)

  const rollbackResult = (completion.aep_rollback_result ?? {}) as Record<string, unknown>
  const { active, rolledBack } = buildAepScenarioSets(rules)
  const ctx: AepRowMergeContext = {
    implId: implId || undefined,
    healedByEmail: asString(manifest.healed_by_email) || undefined,
    healedAt:
      firstString(completion.implementation_completed_at, manifest.healed_at) ||
      new Date().toISOString(),
    rolledBackAt:
      firstString(rollbackResult.completed_at, manifest.rolled_back_at) || undefined,
    rolledBackByEmail:
      firstString(rollbackResult.rolled_back_by_email, manifest.rolled_back_by_email) ||
      undefined,
    issueTypes: readStringList(healCtx.issue_types),
    categories: readStringList(healCtx.categories),
    executionMode: parseAepExecutionMode(manifest, completion),
    rules,
    dataElements,
    activeScenarios: active,
    rolledBackScenarios: rolledBack,
    backendImplementationIds,
    configId: Number(config.id) || 0,
    completion,
  }

  for (const key of [...new Set(rowKeys)]) {
    mergeOneAepRowKey(merged, key, ctx)
  }
}

function pruneStaleAepLocalRecords(
  merged: Record<string, AuditHealRecord>,
  backendImplementationIds: Set<string>
): void {
  for (const key of Object.keys(merged)) {
    const record = merged[key]
    const localImplId = asString(record?.implementationId)
    if (!localImplId || record.rolledBack) continue
    if (isHealRecordAwaitingProof(record)) continue
    const isAepRecord =
      record.platform === "aep_websdk" || localImplId.startsWith("aep_impl_")
    if (isAepRecord && !backendImplementationIds.has(localImplId)) {
      delete merged[key]
    }
  }
}

export function mergeAepHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const merged = { ...readHealRecords(projectId) }
  const response = (autotagRes ?? {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  const ordered = [...configurations].sort(
    (a, b) => Number(a?.id) - Number(b?.id)
  )
  const backendImplementationIds = new Set<string>()

  for (const config of ordered) {
    applyAepConfigManifest(merged, config, backendImplementationIds)
  }

  pruneStaleAepLocalRecords(merged, backendImplementationIds)

  Object.keys(merged).forEach((key) => {
    merged[key] = normalizeHealRecord(merged[key])
  })

  if (projectId) {
    writeHealRecords(projectId, merged)
  }
  return merged
}
'''

new_text = text[:idx] + helpers + text[fn_end:]
path.write_text(new_text, encoding="utf-8")
print("OK", len(old_fn), "->", len(helpers))
