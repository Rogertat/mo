import { PAGELOAD_CANONICAL, canonicalizeTriggerType } from "@/lib/adobe-trigger-types"
import { DEFAULT_HEAL_INTERACTION_MAPPINGS_API } from "@/lib/heal-interaction-defaults"

export type HealInteractionMappingsState = {
  interactionTriggerTypes: Readonly<Record<string, ReadonlySet<string>>>
  issueTypeToInteraction: Readonly<Record<string, string>>
  formPhaseTriggerTypes: Readonly<Record<string, ReadonlySet<string>>>
  pathRootsByInteraction: Readonly<Record<string, ReadonlySet<string>>>
  scenarioIssueTypes: Readonly<Record<string, readonly string[]>>
  launchInfrastructureScenarioIds: ReadonlySet<string>
  interactionTypesRequiringRules: ReadonlySet<string>
  interactionTypesRequiringDataLayer: ReadonlySet<string>
}

type ApiHealInteractionMappings = {
  interaction_trigger_types?: Readonly<Record<string, readonly string[]>>
  issue_type_to_interaction?: Readonly<Record<string, string>>
  form_phase_trigger_types?: Readonly<Record<string, readonly string[]>>
  path_roots_by_interaction?: Readonly<Record<string, readonly string[]>>
  scenario_issue_types?: Readonly<Record<string, readonly string[]>>
  launch_infrastructure_scenario_ids?: readonly string[]
  interaction_types_requiring_rules?: readonly string[]
  interaction_types_requiring_data_layer?: readonly string[]
}

export type HealInteractionMappingsApiPayload = ApiHealInteractionMappings

let activeMappings: HealInteractionMappingsState = normalizeApiPayload(
  DEFAULT_HEAL_INTERACTION_MAPPINGS_API
)
let loadPromise: Promise<HealInteractionMappingsState> | null = null
let loadedFromApi = false

function toSetMap(
  input: Readonly<Record<string, readonly string[]>> | undefined
): Record<string, ReadonlySet<string>> {
  const out: Record<string, ReadonlySet<string>> = {}
  for (const [key, values] of Object.entries(input || {})) {
    const normalized = (values || []).map((value) => String(value || "").trim()).filter(Boolean)
    if (normalized.length > 0) {
      out[key] = new Set(normalized)
    }
  }
  return out
}

function normalizeApiPayload(payload: ApiHealInteractionMappings): HealInteractionMappingsState {
  const scenarioIssueTypes: Record<string, string[]> = {}
  for (const [scenarioId, issueTypes] of Object.entries(payload.scenario_issue_types || {})) {
    const sid = String(scenarioId || "").trim().toLowerCase()
    const values = (issueTypes || []).map((value) => String(value || "").trim()).filter(Boolean)
    if (sid && values.length > 0) {
      scenarioIssueTypes[sid] = values
    }
  }

  return {
    interactionTriggerTypes: toSetMap(payload.interaction_trigger_types),
    issueTypeToInteraction: Object.fromEntries(
      Object.entries(payload.issue_type_to_interaction || {}).filter(
        ([issueType, interaction]) => Boolean(String(issueType || "").trim() && String(interaction || "").trim())
      )
    ),
    formPhaseTriggerTypes: toSetMap(payload.form_phase_trigger_types),
    pathRootsByInteraction: toSetMap(payload.path_roots_by_interaction),
    scenarioIssueTypes,
    launchInfrastructureScenarioIds: new Set(
      (payload.launch_infrastructure_scenario_ids || [])
        .map((value) => String(value || "").trim().toLowerCase())
        .filter(Boolean)
    ),
    interactionTypesRequiringRules: new Set(
      (payload.interaction_types_requiring_rules || [])
        .map((value) => String(value || "").trim())
        .filter(Boolean)
    ),
    interactionTypesRequiringDataLayer: new Set(
      (payload.interaction_types_requiring_data_layer || [])
        .map((value) => String(value || "").trim())
        .filter(Boolean)
    ),
  }
}

export function setHealInteractionMappings(mappings: HealInteractionMappingsState): void {
  activeMappings = mappings
}

export function areHealInteractionMappingsLoaded(): boolean {
  return loadedFromApi || activeMappings !== null
}

export function getHealInteractionMappings(): HealInteractionMappingsState {
  return activeMappings
}

async function fetchHealInteractionMappingsFromApi(): Promise<HealInteractionMappingsState> {
  const { API_CONFIG, getAuthRequestHeaders } = await import("@/lib/api-config")
  const response = await fetch(`${API_CONFIG.BASE_URL}/heal/interaction-mappings`, {
    method: "GET",
    headers: getAuthRequestHeaders(),
    credentials: "include",
  })
  if (!response.ok) {
    throw new Error(`Failed to load heal interaction mappings (${response.status})`)
  }
  const payload = (await response.json()) as ApiHealInteractionMappings
  const mappings = normalizeApiPayload(payload)
  activeMappings = mappings
  loadedFromApi = true
  return mappings
}

async function fetchHealInteractionMappings(): Promise<HealInteractionMappingsState> {
  return fetchHealInteractionMappingsFromApi()
}

export async function fetchHealInteractionMappingsPayload(): Promise<HealInteractionMappingsApiPayload> {
  const { API_CONFIG, getAuthRequestHeaders } = await import("@/lib/api-config")
  const response = await fetch(`${API_CONFIG.BASE_URL}/heal/interaction-mappings`, {
    method: "GET",
    headers: getAuthRequestHeaders(),
    credentials: "include",
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(
      (err as { detail?: string })?.detail ||
        `Failed to load heal interaction mappings (${response.status})`
    )
  }
  const payload = (await response.json()) as HealInteractionMappingsApiPayload
  const mappings = normalizeApiPayload(payload)
  activeMappings = mappings
  loadedFromApi = true
  loadPromise = Promise.resolve(mappings)
  return payload
}

export async function saveHealInteractionMappingsPayload(
  payload: HealInteractionMappingsApiPayload
): Promise<HealInteractionMappingsApiPayload> {
  const { API_CONFIG, getAuthRequestHeaders } = await import("@/lib/api-config")
  const response = await fetch(`${API_CONFIG.BASE_URL}/heal/interaction-mappings`, {
    method: "PUT",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(
      (err as { detail?: string })?.detail ||
        `Failed to save heal interaction mappings (${response.status})`
    )
  }
  const saved = (await response.json()) as HealInteractionMappingsApiPayload
  activeMappings = normalizeApiPayload(saved)
  loadedFromApi = true
  loadPromise = Promise.resolve(activeMappings)
  return saved
}

export function healInteractionMappingsStateToApiPayload(
  state: HealInteractionMappingsState
): HealInteractionMappingsApiPayload {
  return {
    interaction_trigger_types: Object.fromEntries(
      Object.entries(state.interactionTriggerTypes).map(([key, values]) => [key, [...values]])
    ),
    issue_type_to_interaction: { ...state.issueTypeToInteraction },
    form_phase_trigger_types: Object.fromEntries(
      Object.entries(state.formPhaseTriggerTypes).map(([key, values]) => [key, [...values]])
    ),
    path_roots_by_interaction: Object.fromEntries(
      Object.entries(state.pathRootsByInteraction).map(([key, values]) => [key, [...values]])
    ),
    scenario_issue_types: Object.fromEntries(
      Object.entries(state.scenarioIssueTypes).map(([key, values]) => [key, [...values]])
    ),
    launch_infrastructure_scenario_ids: [...state.launchInfrastructureScenarioIds],
    interaction_types_requiring_rules: [...state.interactionTypesRequiringRules],
    interaction_types_requiring_data_layer: [...state.interactionTypesRequiringDataLayer],
  }
}

export async function ensureHealInteractionMappingsLoaded(): Promise<HealInteractionMappingsState> {
  if (loadedFromApi) {
    return activeMappings
  }
  if (!loadPromise) {
    loadPromise = fetchHealInteractionMappings().catch((error) => {
      loadPromise = null
      throw error
    })
  }
  try {
    return await loadPromise
  } catch {
    // Keep built-in defaults when the API is unavailable.
    return activeMappings
  }
}

export function invalidateHealInteractionMappingsCache(): void {
  activeMappings = normalizeApiPayload(DEFAULT_HEAL_INTERACTION_MAPPINGS_API)
  loadedFromApi = false
  loadPromise = null
}

export function normalizeTriggerType(value: unknown): string | null {
  return canonicalizeTriggerType(value)
}

export function getScenarioIssueTypesMap(): Readonly<Record<string, readonly string[]>> {
  return getHealInteractionMappings().scenarioIssueTypes
}

export function getLaunchInfrastructureScenarioIds(): ReadonlySet<string> {
  return getHealInteractionMappings().launchInfrastructureScenarioIds
}

export function getIssueTypeToInteractionMap(): Readonly<Record<string, string>> {
  return getHealInteractionMappings().issueTypeToInteraction
}

export function getFormPhaseTriggerTypesMap(): Readonly<Record<string, ReadonlySet<string>>> {
  return getHealInteractionMappings().formPhaseTriggerTypes
}

export function getInteractionTriggerTypesMap(): Readonly<Record<string, ReadonlySet<string>>> {
  return getHealInteractionMappings().interactionTriggerTypes
}

export function getPathRootsByInteractionMap(): Readonly<Record<string, ReadonlySet<string>>> {
  return getHealInteractionMappings().pathRootsByInteraction
}

export function getInteractionTypesRequiringDataLayer(): ReadonlySet<string> {
  return getHealInteractionMappings().interactionTypesRequiringDataLayer
}

export { PAGELOAD_CANONICAL }

/** Test-only helper: build mappings state from API-shaped JSON without HTTP. */
export function buildHealInteractionMappingsFromApiPayload(
  payload: ApiHealInteractionMappings
): HealInteractionMappingsState {
  return normalizeApiPayload(payload)
}
