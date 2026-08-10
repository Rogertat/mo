import { saveProjectCompleteDetailsAction } from "@/app/actions"
import { getGoalNamesFromAuditCategories, metricMatchesAuditIssueTypes } from "@/lib/constants/audit-to-goal-mapping"
import { asString, firstString } from "@/lib/as-string"
import {
  enrichHealRowsWithSourceUrls,
} from "@/lib/audit-heal-records"
import {
  collectIssueTypesFromHealContext,
  ensureHealInteractionMappingsLoaded,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import {
  ensureProjectGoalsForAdobeHeal,
  ensureProjectGoalsForGtmHeal,
} from "@/lib/audit-heal-goals-resolver"
import { enrichHealRowsWithExpectedContracts } from "@/lib/tracking-contract"
import { getKpiRelationships } from "@/app/actions"
import { KpiApi, type Kpi, type KpiCategory } from "@/lib/api/kpi-api"
import { ProjectsApi } from "@/lib/api/projects-api"
import { API_CONFIG, ApiError, getAuthRequestHeaders } from "@/lib/api-config"
import { shouldRequestHealProof } from "@/lib/heal-proof-policy"
import {
  getAutotagByProject,
  triggerDynamicImplementation,
  updateConfigDirect,
} from "@/lib/api/autotag-api"
import {
  buildDeployCredentials,
  buildDeployXdrConfig,
} from "@/lib/audit-deploy-credentials"
import {
  normalizeDeployAuditType,
  parseAutotagSchema,
  logHealConnection,
} from "@/lib/audit-deploy-connection"
import { selectAdobeHealAutotagConfiguration } from "@/lib/adobe-launch-setup"
import type { AdobeLaunchEmbedEnvironment } from "@/lib/adobe-launch-setup"
import {
  fetchIntegrationCredentials,
  fetchPlatformIntegrationStatus,
  ensureHealAutotagConfig,
} from "@/lib/api/configuration-api"
import { selectGtmHealAutotagConfiguration } from "@/lib/audit-gtm-connection"
import type { AdobeHealValidationResult } from "@/lib/audit-adobe-heal-validation"
import {
  submitDeployRequest,
  type DeployRequest,
  type DeployRequestPlatform,
} from "@/lib/api/approvals-api"

export { isDirectDeployAllowed, shouldQueueDeployRequests } from "@/lib/approval-mode"

function deployRequestPlatform(deployPlatform: string): DeployRequestPlatform {
  if (deployPlatform === "gtm") return "gtm"
  if (deployPlatform === "aep_websdk") return "aep"
  return "adobe"
}

/** Best-effort config for a request; null lets the backend create a placeholder (P3). */
async function resolveRequestConfigId(projectId: number): Promise<number | null> {
  try {
    const autotagRes = await getAutotagByProject(projectId)
    const id = autotagRes?.configurations?.[0]?.id
    return typeof id === "number" ? id : null
  } catch {
    return null
  }
}

type KpiRelationshipData = {
  kpis: Array<{ kpi_id: number; kpi_name: string }>
  metrics: Array<{
    metric_id: number
    metric_name: string
    kpi_id: number
    events: Array<{
      id: number
      name: string
      event_scope?: string
      event_trigger_type?: string
      datalayer_path?: string[]
      datalayer_event_name?: string
      aep_xdm_path?: string | null
    }>
  }>
  dimensions: Array<{
    dimension_id: number
    dimension_name: string
    kpi_id: number
    evars: Array<{ id: number; name: string; datalayer_path?: string[] }>
    properties: Array<{ id: number; name: string }>
  }>
}

function createKpiDetails(
  kpiId: number,
  kpis: Kpi[],
  kpiRelationships: Record<number, KpiRelationshipData>,
  issueTypes: string[]
) {
  const kpi = kpis.find((k) => k.kpi_id === kpiId)
  const relationships = kpiRelationships[kpiId]
  if (!kpi || !relationships) return null

  const kpiName = asString(kpi.kpi_name)
  const metrics =
    relationships.metrics
      ?.filter((m) => m.kpi_id === kpiId)
      .filter(
        (m) =>
          metricMatchesAuditIssueTypes(m.metric_name, issueTypes) ||
          metricMatchesAuditIssueTypes(kpiName, issueTypes)
      )
      .map((m) => ({
        metric_id: m.metric_id,
        metric_name: m.metric_name,
        events: (m.events ?? []).map((e) => ({
          event_id: e.id,
          event_name: e.name,
          event_scope: e.event_scope ?? "Global",
          event_trigger_type: e.event_trigger_type,
          datalayer_path: e.datalayer_path ?? [],
          datalayer_event_name: e.datalayer_event_name,
          aep_xdm_path: e.aep_xdm_path ?? undefined,
        })),
      })) ?? []

  if (metrics.length === 0) return null

  const dimensions =
    relationships.dimensions
      ?.filter((d) => d.kpi_id === kpiId)
      .map((d) => ({
        dimension_id: d.dimension_id,
        dimension_name: d.dimension_name,
        evars: (d.evars ?? []).map((ev) => ({
          evar_id: ev.id,
          evar_name: ev.name,
          data_layer_path: ev.datalayer_path ?? [],
        })),
        properties: (d.properties ?? []).map((p) => ({
          property_id: p.id,
          property_name: p.name,
        })),
      })) ?? []

  return {
    kpi_id: kpi.kpi_id,
    kpi_name: kpi.kpi_name,
    metrics,
    dimensions,
  }
}

function processKpiCategoriesForGoal(
  categories: Record<number, number[]>,
  goalId: number,
  kpiCategories: KpiCategory[],
  kpis: Kpi[],
  kpiRelationships: Record<number, KpiRelationshipData>,
  issueTypes: string[]
) {
  return Object.entries(categories)
    .map(([categoryIdStr, kpiIds]) => {
      const categoryId = Number.parseInt(categoryIdStr, 10)
      const category = kpiCategories.find(
        (c) => c.kpi_category_id === categoryId && c.associated_goal_id === goalId
      )
      const kpiDetails = kpiIds
        .map((kpiId) => createKpiDetails(kpiId, kpis, kpiRelationships, issueTypes))
        .filter(Boolean)

      if (!category || kpiDetails.length === 0) return null

      return {
        kpi_category_id: category.kpi_category_id,
        kpi_category_name: category.kpi_category_name,
        kpis: kpiDetails,
      }
    })
    .filter(Boolean)
}

export type AuditAutoHealOptions = {
  deployAllGoals?: boolean
  rowKeys?: string[]
  scenarioIds?: string[]
  rows?: HealScenarioRow[]
  publishEnvironment?: AdobeLaunchEmbedEnvironment
  originalAuditId?: number
  auditSessionId?: string
  defineGoalsContractConfirmed?: boolean
  healUrl?: string
  /** Set when an admin executes an approved request (consume-once binding). */
  deployRequestId?: number
  /**
   * AEP preview-then-apply: fingerprint returned by previewAepAutoHeal. The backend
   * verifies the plan it runs matches this exactly (409 otherwise) — the plan shown
   * in the preview dialog is provably the plan applied.
   */
  previewFingerprint?: string
}

const AEP_HEAL_INTERACTION_CATEGORY: Record<string, string> = {
  tabs: "Tab",
  dropdown: "Dropdown",
  location: "Location",
  hover: "Hover",
  hover_dropdown: "Hover",
  button_click: "Click",
  click: "Click",
  cta: "Click",
  text_link: "Click",
  login: "Authentication",
  signup: "Authentication",
  password_toggle: "Authentication", // NOSONAR - interaction filter key, not a credential
  otp_verification: "Authentication",
  forgot_password: "Authentication", // NOSONAR - interaction filter key, not a credential
  social_login: "Authentication",
  text_input: "Input",
  checkbox_selection: "Input",
  radio_button_selection: "Input",
  date_picker: "Input",
  file_upload: "Input",
  otp_input: "Input",
  search: "Search",
}

/** Stamp interaction category + control label onto element_metadata for scoped AEP heals. */
function enrichAepHealRowElementMetadata(row: HealScenarioRow): Record<string, unknown> {
  const meta = {
    ...(row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}),
  } as Record<string, unknown>
  const filterKey = firstString(row.interaction_filter_key, meta.interaction_kind)
    .trim()
    .toLowerCase()
  if (!asString(meta.interaction_category)) {
    const category = AEP_HEAL_INTERACTION_CATEGORY[filterKey]
    if (category) meta.interaction_category = category
  }
  if (filterKey && !asString(meta.interaction_kind)) {
    meta.interaction_kind = filterKey
  }
  const label = firstString(meta.control_label, meta.text, row.scenario_title)
  if (label && !asString(meta.control_label)) {
    meta.control_label = label
  }
  return meta
}

/** One preview line item (a rule / data element the heal will create, reuse or skip). */
export type AepHealPreviewItem = {
  name: string
  action: string
  summary: string
  simulated?: boolean
  scenario_id?: string
  recipe_id?: string
  trigger?: string
  issue?: string
  control_label?: string
  section_heading?: string
  interaction_category?: string
  data_element_id?: string
}

/** Response of POST /aep/heal-preview — everything the heal WOULD do, written by the backend
 * in plain language (the dialog renders the summaries verbatim). */
export type AepHealPreview = {
  preview_fingerprint: string
  /** Release 8 — live vs simulated execution for this heal run. */
  mode?: "live" | "simulated"
  live_binding_blocked?: boolean
  property_id: string
  environment: string
  nothing_to_do: boolean
  headline: string
  extension: { action: string; extension_id: string; summary: string }
  datastream_binding: {
    will_bind: boolean
    summary: string
    warning?: boolean
    mode?: "live" | "simulated"
    live_required_error?: string
  }
  library: { environment: string; summary: string }
  rules: AepHealPreviewItem[]
  data_elements: AepHealPreviewItem[]
  manual_fixes?: AepHealPreviewItem[]
  tier2_gate?: {
    live_correction_enabled?: boolean
    simulated?: boolean
    tier2_available?: boolean
    manual_fix_count?: number
  }
  skipped_scenarios: string[]
  grouped_scenarios: string[]
}

function mapAepHealRowForRequest(
  row: HealScenarioRow,
  options?: AuditAutoHealOptions
): Record<string, unknown> {
  return {
    scenario_id: row.scenario_id,
    category: row.category,
    scenario_title: row.scenario_title,
    // Phase 3 (per-element heal): the audited element's address rides with the row
    // so the backend can deploy one scoped rule per element (parity with the
    // adobe_launch branch, which always sent element_metadata).
    row_key: row.row_key,
    source_url: row.source_url,
    interaction_filter_key: row.interaction_filter_key,
    element_metadata: enrichAepHealRowElementMetadata(row),
    expected_contract: row.expected_contract,
    observed_contract: row.observed_contract,
    contract_provenance: row.contract_provenance,
    audit_id: options?.originalAuditId,
    audit_session_id: options?.auditSessionId,
    discovery_id:
      row.discovery_id ??
      (row.element_metadata as { discovery_id?: string } | undefined)?.discovery_id,
  }
}

function resolveAepHealUrl(
  options: AuditAutoHealOptions | undefined,
  healRows: HealScenarioRow[]
): string | undefined {
  return (
    options?.healUrl ??
    healRows.find((row) => row.source_url)?.source_url ??
    undefined
  )
}

/**
 * The exact request body of the AEP heal trigger — built by ONE function so the preview
 * and the trigger send byte-identical selections (the backend's fingerprint match, and
 * with it the no-drift guarantee, rests on this).
 */
function buildAepHealRequestBody(
  projectId: number,
  configId: number,
  auditCategories: string[],
  issueTypes: string[],
  options?: AuditAutoHealOptions
): Record<string, unknown> {
  const healRows = options?.rows ?? []
  return {
    config_id: configId,
    project_id: projectId,
    issue_types: collectIssueTypesFromHealContext(issueTypes, options?.scenarioIds ?? []),
    categories: auditCategories,
    scenario_ids: options?.scenarioIds ?? [],
    row_keys: options?.rowKeys ?? [],
    heal_rows: healRows.map((row) => mapAepHealRowForRequest(row, options)),
    publish_environment: options?.publishEnvironment ?? "staging",
    original_audit_id: options?.originalAuditId,
    // The audited page this heal targets. The backend persists it as
    // completion_details.heal_url, which the scheduled re-check's runtime proof needs.
    heal_url: resolveAepHealUrl(options, healRows),
    auto_verify: shouldRequestHealProof("aep_websdk"),
  }
}

const GTM_CONFIG_MISSING_ERROR =
  "GTM configuration not found. Connect GTM under Configuration → App Integrations before Auto Heal."

async function ensureGtmHealConfigFromIntegrations(projectId: number): Promise<number> {
  logHealConnection("gtm", "no complete project config — ensuring from App Integrations", {
    projectId,
  })
  try {
    return await ensureGtmHealConfigFromIntegrationsInner(projectId)
  } catch (error) {
    logHealConnection("gtm", "ensure heal config failed", {
      error: error instanceof Error ? error.message : asString(error),
    })
    if (error instanceof Error && error.message.trim()) throw error
    return 0
  }
}

async function ensureGtmHealConfigFromIntegrationsInner(projectId: number): Promise<number> {
  const ensured = await ensureHealAutotagConfig({
    projectId,
    platform: "gtm",
  })
  const autotagRes = await getAutotagByProject(projectId)
  const selected = selectGtmHealAutotagConfiguration(autotagRes?.configurations)
  const configId = Number(
    selected?.id ?? autotagRes?.configurations?.[0]?.id ?? ensured?.config_id ?? 0
  )
  if (configId <= 0) return 0
  logHealConnection("gtm", "ensured project heal config", { configId })
  return configId
}

/**
 * Resolve the GTM configuration id Auto Heal runs against.
 * Parity with AEP/Launch: if the project has no autotag_configure row yet but
 * App Integrations GTM is connected, create one from those credentials.
 */
async function resolveGtmHealConfigId(projectId: number): Promise<number> {
  const autotagRes = await getAutotagByProject(projectId)
  const selected = selectGtmHealAutotagConfiguration(autotagRes?.configurations)
  if (selected?.id) return Number(selected.id)

  const existingId = Number(autotagRes?.configurations?.[0]?.id ?? 0)
  const platformStatus = await fetchPlatformIntegrationStatus().catch(() => null)
  const gtmConnected = platformStatus?.platforms?.gtm?.connected === true
  logHealConnection("gtm", "heal start — App Integrations status", {
    projectId,
    connected: gtmConnected,
    status: platformStatus?.platforms?.gtm?.status ?? null,
    existingConfigId: existingId || null,
  })

  if (!gtmConnected) {
    throw new Error(GTM_CONFIG_MISSING_ERROR)
  }

  const ensuredId = await ensureGtmHealConfigFromIntegrations(projectId)
  if (ensuredId > 0) return ensuredId

  // Incomplete project schema is still usable when App Integrations is connected —
  // the backend merges GTM credentials from App Integrations at execute time.
  if (existingId > 0) {
    logHealConnection("gtm", "using existing project config with App Integrations credentials", {
      configId: existingId,
    })
    return existingId
  }

  throw new Error(GTM_CONFIG_MISSING_ERROR)
}

/**
 * Resolve the AEP configuration id the heal (and its preview) runs against.
 * Parity with Adobe Launch: if the project has no autotag_configure row yet but
 * App Integrations adobe_experience_platform is connected, create one from those
 * credentials so Auto Heal is not blocked on a prior Configure visit.
 */
async function resolveAepHealConfigId(projectId: number): Promise<number> {
  let autotagRes = await getAutotagByProject(projectId)
  let latestConfig = autotagRes?.configurations?.[0]
  if (latestConfig?.id) {
    return Number(latestConfig.id)
  }

  const platformStatus = await fetchPlatformIntegrationStatus().catch(() => null)
  const aepConnected =
    platformStatus?.platforms?.adobe_experience_platform?.connected === true
  logHealConnection("aep_websdk", "heal start — App Integrations status", {
    projectId,
    connected: aepConnected,
    status: platformStatus?.platforms?.adobe_experience_platform?.status ?? null,
  })

  if (!aepConnected) {
    throw new Error(
      "AEP Web SDK configuration not found. Connect AEP Web SDK under Configuration → App Integrations before Auto Heal."
    )
  }

  logHealConnection("aep_websdk", "no project config — ensuring from App Integrations", {
    projectId,
  })
  try {
    const ensured = await ensureHealAutotagConfig({
      projectId,
      platform: "aep_websdk",
    })
    autotagRes = await getAutotagByProject(projectId)
    latestConfig = autotagRes?.configurations?.[0]
    const configId = Number(latestConfig?.id || ensured?.config_id || 0)
    if (configId > 0) {
      logHealConnection("aep_websdk", "ensured project heal config", { configId })
      return configId
    }
  } catch (error) {
    logHealConnection("aep_websdk", "ensure heal config failed", {
      error: error instanceof Error ? error.message : asString(error),
    })
    if (error instanceof Error && error.message.trim()) {
      throw error
    }
  }

  throw new Error(
    "No Auto-Tag configuration found for this project. Connect AEP Web SDK under Configuration → App Integrations, then retry Auto Heal."
  )
}

/**
 * Read-only preview of an AEP Auto Heal (Phase 4 "Preview first"): what will be created,
 * reused or skipped — WITHOUT writing anything to Adobe. Throws ApiError so callers can
 * surface status-specific failures (e.g. 428 when Configuration credentials are missing).
 */
export async function previewAepAutoHeal(
  projectId: number,
  auditCategories: string[],
  issueTypes: string[] = [],
  options?: AuditAutoHealOptions
): Promise<AepHealPreview> {
  await ensureHealInteractionMappingsLoaded()
  const configId = await resolveAepHealConfigId(projectId)
  const body = buildAepHealRequestBody(
    projectId,
    configId,
    auditCategories,
    issueTypes,
    options
  )
  const resp = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/aep/heal-preview`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(body),
  })
  if (!resp.ok) {
    const errorData = await resp.json().catch(() => ({}))
    throw new ApiError(
      (errorData as { detail?: string }).detail ??
        `Failed to preview Auto Heal: ${resp.status}`,
      resp.status,
      errorData
    )
  }
  return (await resp.json()) as AepHealPreview
}

/**
 * Editor path: file an Auto Heal request instead of deploying. Runs BEFORE any
 * config/goal work so it always files — even on an unconnected project (P3) —
 * and never mutates the project (goal resolution happens at Approve & Run,
 * when `lib/approvals-run.ts` replays these same inputs through
 * runAuditAutoHealDeploy in the admin's browser).
 */
export async function submitAuditAutoHealRequest(
  projectId: number,
  auditCategories: string[],
  issueTypes: string[] = [],
  auditType?: string | null,
  options?: AuditAutoHealOptions
): Promise<DeployRequest> {
  const deployPlatform = normalizeDeployAuditType(auditType)
  if (!["adobe_launch", "gtm", "aep_websdk"].includes(deployPlatform)) {
    throw new Error(
      "Auto Heal requests support Adobe Launch, GTM and AEP Web SDK audits."
    )
  }
  const healUrl =
    options?.healUrl ?? options?.rows?.find((row) => row.source_url)?.source_url
  return submitDeployRequest({
    projectId,
    configId: await resolveRequestConfigId(projectId),
    deploymentType: deployRequestPlatform(deployPlatform),
    action: "heal",
    payload: {
      replay: "auto_heal_ui",
      audit_type: auditType ?? null,
      categories: auditCategories,
      issue_types: issueTypes,
      scenario_ids: options?.scenarioIds ?? [],
      row_keys: options?.rowKeys ?? [],
      heal_rows: options?.rows ?? [],
      deploy_all_goals: options?.deployAllGoals === true,
      publish_environment: options?.publishEnvironment ?? null,
      original_audit_id: options?.originalAuditId ?? null,
      audit_session_id: options?.auditSessionId ?? null,
      define_goals_contract_confirmed: options?.defineGoalsContractConfirmed === true,
      heal_url: healUrl ?? null,
    },
  })
}

export async function runAuditAutoHealDeploy(
  projectId: number,
  auditCategories: string[],
  issueTypes: string[] = [],
  auditType?: string | null,
  options?: AuditAutoHealOptions
): Promise<{ implementationId: string; configId: number }> {
  await ensureHealInteractionMappingsLoaded()
  const deployPlatform = normalizeDeployAuditType(auditType)

  if (deployPlatform === "adobe_launch") {
    const healRows = enrichHealRowsWithExpectedContracts(
      enrichHealRowsWithSourceUrls(
        options?.rows ?? [],
        options?.rowKeys ?? [],
        options?.healUrl
      ),
      "adobe_launch"
    )
    const scopedProjectData = await ensureProjectGoalsForAdobeHeal({
      projectId,
      auditCategories,
      scenarioIds: options?.scenarioIds ?? [],
      rows: healRows,
      deployAllGoals: options?.deployAllGoals === true,
    })

    const autotagRes = await getAutotagByProject(projectId)
    const platformStatus = await fetchPlatformIntegrationStatus().catch(() => null)
    const adobeConnected =
      platformStatus?.platforms?.adobe_launch?.connected === true
    logHealConnection("adobe_launch", "heal start — App Integrations status", {
      projectId,
      connected: adobeConnected,
      status: platformStatus?.platforms?.adobe_launch?.status ?? null,
    })
    let integrationPropertyId = ""
    if (adobeConnected) {
      try {
        const creds = await fetchIntegrationCredentials("adobe_launch")
        integrationPropertyId = firstString(creds.propertyId, creds.property_id)
        logHealConnection("adobe_launch", "loaded App Integrations credentials", {
          hasPropertyId: Boolean(integrationPropertyId),
          propertyId: integrationPropertyId
            ? `${integrationPropertyId.slice(0, 8)}…`
            : null,
          propertyName: firstString(creds.propertyName, creds.property_name) || null,
          hasCompanyId: Boolean(firstString(creds.companyId, creds.company_id)),
        })
      } catch (error) {
        logHealConnection("adobe_launch", "failed to load App Integrations credentials", {
          error: error instanceof Error ? error.message : asString(error),
        })
        integrationPropertyId = ""
      }
    }
    let healableConfig = selectAdobeHealAutotagConfiguration(
      autotagRes?.configurations,
      {
        appIntegrationConnected: adobeConnected,
        integrationPropertyId,
      }
    )
    if (!healableConfig && adobeConnected) {
      logHealConnection("adobe_launch", "no project config — ensuring from App Integrations", {
        projectId,
      })
      try {
        const ensured = await ensureHealAutotagConfig({
          projectId,
          platform: "adobe_launch",
        })
        const refreshed = await getAutotagByProject(projectId)
        healableConfig = selectAdobeHealAutotagConfiguration(
          refreshed?.configurations,
          {
            appIntegrationConnected: true,
            integrationPropertyId,
          }
        )
        if (!healableConfig && ensured?.config_id) {
          healableConfig = {
            id: Number(ensured.config_id),
            schema: {},
            propertyId: integrationPropertyId ?? "",
          }
        }
        logHealConnection("adobe_launch", "ensured project heal config", {
          configId: healableConfig?.id ?? ensured?.config_id ?? null,
        })
      } catch (error) {
        logHealConnection("adobe_launch", "ensure heal config failed", {
          error: error instanceof Error ? error.message : asString(error),
        })
      }
    }
    if (!healableConfig) {
      throw new Error(
        adobeConnected
          ? "No Auto-Tag configuration found for this project. Open Configure, save once (credentials come from App Integrations), then retry Auto Heal."
          : "Connect Adobe Launch under Configuration → App Integrations, then retry Auto Heal."
      )
    }

    const mergedIssueTypes = collectIssueTypesFromHealContext(
      issueTypes,
      options?.scenarioIds ?? []
    )

    const savedPublishEnvironment = firstString(healableConfig.schema?.launch_embed_environment, healableConfig.schema?.launchEmbedEnvironment)
    const publishEnvironment =
      options?.publishEnvironment ??
      (savedPublishEnvironment || "staging")

    const triggerResp = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/adobe/trigger-implementation`,
      {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          config_id: healableConfig.id,
          project_id: projectId,
          audit_type: "launch",
          issue_types: mergedIssueTypes,
          categories: auditCategories,
          scenario_ids: options?.scenarioIds ?? [],
          deploy_all_goals: options?.deployAllGoals === true,
          row_keys: options?.rowKeys ?? [],
          heal_rows: healRows.map((row) => ({
            scenario_id: row.scenario_id,
            category: row.category,
            scenario_title: row.scenario_title,
            row_key: row.row_key,
            storage_key: row.storage_key,
            source_url: row.source_url,
            interaction_filter_key: row.interaction_filter_key,
            gap_code: row.gap_code,
            expected_contract: row.expected_contract,
            observed_contract: row.observed_contract,
            contract_provenance: row.contract_provenance,
            audit_id: options?.originalAuditId,
            audit_session_id: options?.auditSessionId,
            discovery_id:
              row.discovery_id ??
              (row.element_metadata as { discovery_id?: string } | undefined)?.discovery_id,
            element_context: row.element_context,
            element_metadata: row.element_metadata,
            prescriptive_mode: row.prescriptive_mode,
            status: row.status,
          })),
          scoped_project_data: scopedProjectData,
          auto_verify: shouldRequestHealProof("adobe_launch"),
          publish_environment: publishEnvironment,
          original_audit_id: options?.originalAuditId,
          audit_session_id: options?.auditSessionId,
          define_goals_contract_confirmed: options?.defineGoalsContractConfirmed === true,
          heal_url: options?.healUrl ?? healRows.find((row) => row.source_url)?.source_url,
          deploy_request_id: options?.deployRequestId,
        }),
      }
    )

    if (!triggerResp.ok) {
      const errorData = await triggerResp.json().catch(() => ({}))
      throw new ApiError(
        (errorData as { detail?: string }).detail ??
          `Failed to start Adobe Launch Auto-Heal: ${triggerResp.status}`,
        triggerResp.status,
        errorData
      )
    }

    const triggerData = await triggerResp.json()
    const implementationId = asString(triggerData.implementation_id)
    if (!implementationId) {
      throw new Error("Adobe Launch Auto-Heal started but no implementation id was returned.")
    }

    return {
      implementationId,
      configId: healableConfig.id,
    }
  }

  const project = await ProjectsApi.getProjectById(projectId)
  // Legacy Adobe Analytics dynamic deploy still maps audit categories to industry KPI goals.
  // Launch, GTM, and AEP Web SDK use their own goal/contract paths (ensureProjectGoals* or heal_rows).
  const usesLegacyIndustryGoalAutoSelect =
    deployPlatform !== "aep_websdk" &&
    deployPlatform !== "gtm" &&
    deployPlatform !== "adobe_launch"
  if (usesLegacyIndustryGoalAutoSelect) {
  const industryId = project.project_industry_id
  if (!industryId) {
    throw new Error("Project industry is required to auto-select goals for Auto Heal.")
  }

  const goalNames = getGoalNamesFromAuditCategories(auditCategories)
  if (goalNames.length === 0) {
    throw new Error("No goals mapped for the selected audit categories.")
  }

  const industryGoals = await KpiApi.getGoals(industryId)
  const matchingGoals = industryGoals.filter((g) =>
    goalNames.includes(g.name || g.goal_name)
  )
  if (matchingGoals.length === 0) {
    throw new Error("No matching industry goals found for the selected audit issues.")
  }

  const matchingGoalIds = matchingGoals.map((g) => g.id)
  const { categories: kpiCategories } = await KpiApi.getKpiCategoriesByGoal(matchingGoalIds)
  const visibleCategories = kpiCategories.filter((cat) =>
    matchingGoalIds.includes(cat.associated_goal_id)
  )
  if (visibleCategories.length === 0) {
    throw new Error("No KPI categories found for the mapped goals.")
  }

  const categoryIds = visibleCategories.map((c) => c.kpi_category_id)
  const kpis = await KpiApi.getKpisByCategory(categoryIds, matchingGoalIds)
  const visibleKpis = kpis.filter((kpi) =>
    visibleCategories.some(
      (cat) =>
        cat.kpi_category_id === kpi.kpi_category_id &&
        cat.associated_goal_id === kpi.kpi_goal_id
    )
  )
  if (visibleKpis.length === 0) {
    throw new Error("No KPIs found for the mapped goals.")
  }

  const kpiIds = visibleKpis.map((k) => k.kpi_id)
  const relationshipsResponse = await getKpiRelationships(kpiIds)
  const kpiRelationships: Record<number, KpiRelationshipData> = {}
  kpiIds.forEach((kpiId) => {
    kpiRelationships[kpiId] = relationshipsResponse as KpiRelationshipData
  })

  const groupedByGoal: Record<number, Record<number, number[]>> = {}
  visibleKpis.forEach((kpi) => {
    const category = visibleCategories.find(
      (cat) =>
        cat.kpi_category_id === kpi.kpi_category_id &&
        cat.associated_goal_id === kpi.kpi_goal_id
    )
    if (!category) return
    const goalId = category.associated_goal_id
    const categoryId = category.kpi_category_id
    if (!groupedByGoal[goalId]) groupedByGoal[goalId] = {}
    if (!groupedByGoal[goalId][categoryId]) groupedByGoal[goalId][categoryId] = []
    groupedByGoal[goalId][categoryId].push(kpi.kpi_id)
  })

  const goalDetails = Object.entries(groupedByGoal)
    .map(([goalIdStr, categories]) => {
      const goalId = Number.parseInt(goalIdStr, 10)
      const goal = matchingGoals.find((g) => g.id === goalId)
      const kpi_categories = processKpiCategoriesForGoal(
        categories,
        goalId,
        visibleCategories,
        visibleKpis,
        kpiRelationships,
        issueTypes
      )
      if (!goal || kpi_categories.length === 0) return null
      return {
        goal_id: goal.id,
        goal_name: goal.name || goal.goal_name,
        kpi_categories,
      }
    })
    .filter(Boolean)

  if (goalDetails.length === 0) {
    throw new Error(
      issueTypes.length
        ? `No deployable metrics found for issue type(s): ${issueTypes.join(", ")}.`
        : "No deployable goals found for the selected audit categories."
    )
  }

  const saveResult = await saveProjectCompleteDetailsAction(projectId, {
    project_title: project.title ?? project.project_name ?? `Project ${projectId}`,
    goals: goalDetails,
  })
  if (!saveResult.success) {
    throw new Error(saveResult.message ?? "Failed to save goals for Auto Heal.")
  }
  } // end legacy industry goal auto-selection

  const autotagRes = await getAutotagByProject(projectId)
  logHealConnection(deployPlatform, "heal start — resolving config", {
    projectId,
    configCount: Array.isArray(autotagRes?.configurations)
      ? autotagRes.configurations.length
      : 0,
  })
  let gtmConfig =
    deployPlatform === "gtm"
      ? selectGtmHealAutotagConfiguration(autotagRes?.configurations)
      : null
  let latestConfig =
    gtmConfig != null
      ? { id: gtmConfig.id, auto_tag_project_details: undefined }
      : autotagRes?.configurations?.[0]
  // AEP / GTM parity with Adobe Launch: seed a project config from App Integrations when missing.
  if (deployPlatform === "aep_websdk" && !latestConfig?.id) {
    latestConfig = { id: await resolveAepHealConfigId(projectId) }
  }
  if (deployPlatform === "gtm" && !latestConfig?.id) {
    const gtmConfigId = await resolveGtmHealConfigId(projectId)
    gtmConfig = { id: gtmConfigId, schema: gtmConfig?.schema ?? {} }
    latestConfig = { id: gtmConfigId, auto_tag_project_details: undefined }
  }
  if (!latestConfig?.id) {
    let label = "Adobe Launch"
    if (deployPlatform === "gtm") label = "GTM"
    else if (deployPlatform === "aep_websdk") label = "AEP Web SDK"
    logHealConnection(deployPlatform, "heal blocked — no configuration", {
      projectId,
    })
    throw new Error(`${label} configuration not found. Connect ${label} before Auto Heal.`)
  }

  if (deployPlatform === "gtm") {
    // Ensure we always have a resolvable config id even when project schema is incomplete
    // but App Integrations GTM is connected (UI already treats that as configured).
    const configId =
      gtmConfig?.id ??
      (await resolveGtmHealConfigId(projectId))
    const healRows = enrichHealRowsWithExpectedContracts(
      enrichHealRowsWithSourceUrls(
        options?.rows ?? [],
        options?.rowKeys ?? [],
        options?.healUrl
      ),
      "gtm"
    )
    const scopedProjectData = await ensureProjectGoalsForGtmHeal({
      projectId,
      auditCategories,
      scenarioIds: options?.scenarioIds ?? [],
      rows: healRows,
      deployAllGoals: options?.deployAllGoals === true,
    })
    const mergedIssueTypes = collectIssueTypesFromHealContext(
      issueTypes,
      options?.scenarioIds ?? []
    )
    const triggerResp = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/gtm/trigger-implementation`,
      {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          config_id: configId,
          project_id: projectId,
          issue_types: mergedIssueTypes,
          categories: auditCategories,
          scenario_ids: options?.scenarioIds ?? [],
          deploy_all_goals: options?.deployAllGoals === true,
          row_keys: options?.rowKeys ?? [],
          heal_rows: healRows.map((row) => ({
            scenario_id: row.scenario_id,
            category: row.category,
            scenario_title: row.scenario_title,
            row_key: row.row_key,
            storage_key: row.storage_key,
            source_url: row.source_url,
            interaction_filter_key: row.interaction_filter_key,
            gap_code: row.gap_code,
            expected_contract: row.expected_contract,
            observed_contract: row.observed_contract,
            element_context: row.element_context,
            element_metadata: row.element_metadata,
            prescriptive_mode: row.prescriptive_mode,
            status: row.status,
          })),
          scoped_project_data: scopedProjectData,
          original_audit_id: options?.originalAuditId,
          heal_url:
            options?.healUrl ??
            healRows.find((row) => row.source_url)?.source_url ??
            undefined,
          auto_verify: shouldRequestHealProof("gtm"),
          deploy_request_id: options?.deployRequestId,
        }),
      }
    )

    if (!triggerResp.ok) {
      const errorData = await triggerResp.json().catch(() => ({}))
      throw new Error(
        (errorData as { detail?: string }).detail ??
          `Failed to start GTM deploy: ${triggerResp.status}`
      )
    }

    const triggerData = await triggerResp.json()
    const implementationId = asString(triggerData.implementation_id)
    if (!implementationId) {
      throw new Error("GTM deploy started but no implementation id was returned.")
    }

    return {
      implementationId,
      configId,
    }
  }

  if (deployPlatform === "aep_websdk") {
    // AEP Web SDK Auto-Heal: send the heal scenarios to the dedicated heal endpoint (with
    // heal_context) so the backend routes through the AEP Web SDK heal branch. Mirrors the
    // Adobe/GTM triggers; always live Reactor writes via RealTagsClient. The selection body
    // comes from the SAME builder the preview uses, so a previewed fingerprint always
    // describes exactly this request.
    const configId = Number(latestConfig.id)

    const triggerResp = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/aep/trigger-implementation`,
      {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          ...buildAepHealRequestBody(
            projectId,
            configId,
            auditCategories,
            issueTypes,
            options
          ),
          deploy_request_id: options?.deployRequestId,
          preview_fingerprint: options?.previewFingerprint,
        }),
      }
    )

    if (!triggerResp.ok) {
      const errorData = await triggerResp.json().catch(() => ({}))
      // ApiError (not bare Error) so callers can act on the status (e.g. 409 plan drift).
      throw new ApiError(
        (errorData as { detail?: string }).detail ??
          `Failed to start AEP Web SDK Auto-Heal: ${triggerResp.status}`,
        triggerResp.status,
        errorData
      )
    }

    const triggerData = await triggerResp.json()
    const implementationId = asString(triggerData.implementation_id)
    if (!implementationId) {
      throw new Error("AEP Web SDK Auto-Heal started but no implementation id was returned.")
    }

    return {
      implementationId,
      configId,
    }
  }

  const schemaDetails = parseAutotagSchema(autotagRes) ?? {}
  const projectDetails =
    (latestConfig.auto_tag_project_details as Record<string, unknown>) ?? {}
  const credentials = buildDeployCredentials(schemaDetails)
  const xdrConfig = buildDeployXdrConfig(projectDetails, projectId, {
    title: project.title || project.project_name,
    domain: project.project_domain_url,
    platform: project.project_platform,
  })

  const sandboxName = firstString(schemaDetails.x_sandbox_name, schemaDetails.sandbox_name)

  await updateConfigDirect({
    credentials,
    xdr_config: {
      ...xdrConfig,
      project_details: null,
      x_sandbox_name: sandboxName,
    },
  })

  const isWebSdk = deployPlatform === "aep_websdk"
  const dynamicResult = await triggerDynamicImplementation({
    xdr_config: xdrConfig,
    credentials,
    config_structure: "auto",
    credentials_structure: "auto",
    report_suite_dev: isWebSdk ? "" : asString(schemaDetails.report_suite_dev),
    report_suite_staging: isWebSdk
      ? ""
      : asString(schemaDetails.report_suite_staging),
    report_suite_prod: isWebSdk ? "" : asString(schemaDetails.report_suite_prod),
  })

  const implementationId = asString(dynamicResult.implementation_id)
  if (!implementationId) {
    throw new Error("Deploy started but no implementation id was returned.")
  }

  return {
    implementationId,
    configId: Number(latestConfig.id),
  }
}

export type GtmRollbackResult = {
  status?: string
  gtm_rollback_status?: string
  db_save_status?: string
  warning?: string
  message?: string
  partial?: boolean
}

export type AdobeRollbackResult = {
  status?: string
  adobe_rollback_status?: string
  db_save_status?: string
  warning?: string
  message?: string
  disabled?: {
    rules?: Array<{ id?: string; name?: string; revision_id?: string }>
    data_elements?: Array<{ id?: string; name?: string }>
  }
  retained?: {
    rules?: Array<{ id?: string; name?: string }>
    data_elements?: Array<{ id?: string; name?: string }>
  }
  errors?: string[]
  partial?: boolean
  scenario_ids?: string[]
  remaining_active_rules?: number
}

export type RollbackRequestOptions = {
  includeBase?: boolean
  scenarioIds?: string[]
  /** Storage keys of the audited rows so the table chips can map the request. */
  rowKeys?: string[]
  healUrl?: string
}

/**
 * Editor path: file a Rollback request (nothing is removed until an admin
 * approves and runs it). `row_keys` ride in the payload so the audit-row chips
 * map the request, and `heal_url` gives the reviewer the target site.
 */
export async function submitAuditRollbackRequest(
  deployPlatform: string,
  projectId: number,
  configId: number | null,
  implementationId: string,
  options?: RollbackRequestOptions
): Promise<DeployRequest> {
  return submitDeployRequest({
    projectId,
    configId,
    deploymentType: deployRequestPlatform(normalizeDeployAuditType(deployPlatform)),
    action: "rollback",
    payload: {
      implementation_id: implementationId,
      include_base: options?.includeBase === true,
      scenario_ids: options?.scenarioIds ?? [],
      row_keys: options?.rowKeys ?? [],
      heal_url: options?.healUrl ?? null,
    },
  })
}

export async function rollbackGtmAutoHealDeploy(
  projectId: number,
  configId: number,
  implementationId: string,
  options?: {
    includeBase?: boolean
    scenarioIds?: string[]
    rowKeys?: string[]
    deployRequestId?: number
  }
): Promise<GtmRollbackResult> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/rollback`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: projectId,
      config_id: configId,
      implementation_id: implementationId,
      include_base: options?.includeBase === true,
      scenario_ids: options?.scenarioIds ?? [],
      row_keys: options?.rowKeys ?? [],
      deploy_request_id: options?.deployRequestId,
    }),
  })

  const data = (await response.json().catch(() => ({}))) as GtmRollbackResult & {
    detail?: string
  }

  if (!response.ok) {
    throw new Error(data.detail ?? data.message ?? `Failed to roll back GTM deploy: ${response.status}`)
  }

  return data
}

export async function rollbackAdobeAutoHealDeploy(
  projectId: number,
  configId: number,
  implementationId: string,
  options?: { includeBase?: boolean; scenarioIds?: string[]; deployRequestId?: number }
): Promise<AdobeRollbackResult> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/adobe/rollback`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: projectId,
      config_id: configId,
      implementation_id: implementationId,
      include_base: options?.includeBase === true,
      scenario_ids: options?.scenarioIds ?? [],
      deploy_request_id: options?.deployRequestId,
    }),
  })

  const data = (await response.json().catch(() => ({}))) as AdobeRollbackResult & {
    detail?: string
  }

  if (!response.ok) {
    throw new ApiError(
      data.detail ?? data.message ?? `Failed to roll back Adobe Launch deploy: ${response.status}`,
      response.status,
      data
    )
  }

  return data
}

export async function cancelAdobeAutoHealRollback(
  implementationId: string
): Promise<{ status?: string; message?: string }> {
  const response = await fetch(
    `${API_CONFIG.AUTOTAG_API_BASE}/adobe/rollback/${encodeURIComponent(implementationId)}/cancel`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
    }
  )
  const data = (await response.json().catch(() => ({}))) as {
    status?: string
    message?: string
    detail?: string
  }
  if (!response.ok) {
    throw new ApiError(
      data.detail ?? data.message ?? `Failed to cancel Adobe rollback: ${response.status}`,
      response.status,
      data
    )
  }
  return data
}

export type AepRollbackResult = {
  status?: string
  aep_rollback_status?: string
  publish_status?: string
  warning?: string
  message?: string
  partial?: boolean
  remaining_active_rules?: number
  /** Fatal per-entity failures — a run with errors did NOT fully roll back. */
  errors?: string[]
  /** Non-fatal hiccups (e.g. the belt-and-braces disable step). */
  warnings?: string[]
}

export async function rollbackAepAutoHealDeploy(
  projectId: number,
  configId: number,
  implementationId: string,
  options?: { includeBase?: boolean; scenarioIds?: string[]; deployRequestId?: number }
): Promise<AepRollbackResult> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/aep/rollback`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: projectId,
      config_id: configId,
      implementation_id: implementationId,
      include_base: options?.includeBase === true,
      // Phase 4: per-row rollback — only these scenarios' rules are removed
      // (empty = the whole deploy, as before).
      scenario_ids: options?.scenarioIds ?? [],
      deploy_request_id: options?.deployRequestId,
    }),
  })

  const data = (await response.json().catch(() => ({}))) as AepRollbackResult & {
    detail?: string
  }

  if (!response.ok) {
    throw new ApiError(
      data.detail ?? data.message ?? `Failed to roll back AEP Web SDK deploy: ${response.status}`,
      response.status,
      data
    )
  }

  return data
}

export async function computeAdobeHealImpact(input: {
  originalAuditId: number
  rowResults: Array<{
    storage_key?: string
    scenario_id: string
    source_url?: string
    url?: string
    category?: string
    verification_status?: string
    after_status?: string
  }>
}): Promise<{
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScores?: Record<string, number>
  afterCategoryScores?: Record<string, number>
  scenarioCount?: number
} | null> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/adobe/heal-impact`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      original_audit_id: input.originalAuditId,
      row_results: input.rowResults,
    }),
  })

  const data = (await response.json().catch(() => ({}))) as {
    detail?: string
    before_health_score?: number
    after_health_score?: number
    score_delta?: number
    before_category_scores?: Record<string, number>
    after_category_scores?: Record<string, number>
    scenario_count?: number
  }

  if (!response.ok) {
    return null
  }

  if (
    typeof data.before_health_score !== "number" ||
    typeof data.after_health_score !== "number"
  ) {
    return null
  }

  return {
    beforeHealthScore: data.before_health_score,
    afterHealthScore: data.after_health_score,
    scoreDelta:
      typeof data.score_delta === "number"
        ? data.score_delta
        : data.after_health_score - data.before_health_score,
    beforeCategoryScores: data.before_category_scores,
    afterCategoryScores: data.after_category_scores,
    scenarioCount: data.scenario_count,
  }
}

export async function persistAdobeHealVerification(input: {
  projectId: number
  configId: number
  implementationId: string
  originalAuditId?: number
  verificationAuditId?: number
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScores?: Record<string, number>
  afterCategoryScores?: Record<string, number>
  scenarioCount?: number
  rowResults: Array<Record<string, unknown>>
}): Promise<{
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScores?: Record<string, number>
  afterCategoryScores?: Record<string, number>
  scenarioCount?: number
  originalAuditUpdated?: boolean
}> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/adobe/heal-verification`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: input.projectId,
      config_id: input.configId,
      implementation_id: input.implementationId,
      original_audit_id: input.originalAuditId,
      verification_audit_id: input.verificationAuditId,
      before_health_score: input.beforeHealthScore,
      after_health_score: input.afterHealthScore,
      score_delta: input.scoreDelta,
      before_category_scores: input.beforeCategoryScores,
      after_category_scores: input.afterCategoryScores,
      scenario_count: input.scenarioCount,
      row_results: input.rowResults,
    }),
  })

  const data = (await response.json().catch(() => ({}))) as {
    detail?: string
    before_health_score?: number
    after_health_score?: number
    score_delta?: number
    before_category_scores?: Record<string, number>
    after_category_scores?: Record<string, number>
    scenario_count?: number
    original_audit_updated?: boolean
  }
  if (!response.ok) {
    throw new Error(data.detail ?? `Failed to persist Adobe heal verification: ${response.status}`)
  }

  return {
    beforeHealthScore: data.before_health_score,
    afterHealthScore: data.after_health_score,
    scoreDelta: data.score_delta,
    beforeCategoryScores: data.before_category_scores,
    afterCategoryScores: data.after_category_scores,
    scenarioCount: data.scenario_count,
    originalAuditUpdated: data.original_audit_updated,
  }
}

/** Best-effort: write Auto Heal prerequisite validation to backend application logs. */
export async function logAdobeHealValidationToBackend(input: {
  projectId: number
  originalAuditId?: number
  auditSessionId?: string
  healUrl?: string
  scenarioIds?: string[]
  goalsLoaded?: boolean
  goalsConfigured?: boolean
  goalsAutoSelectable?: boolean
  validation: AdobeHealValidationResult
}): Promise<void> {
  try {
    const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/adobe/heal/validation-log`, {
      method: "POST",
      headers: getAuthRequestHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        project_id: input.projectId,
        original_audit_id: input.originalAuditId,
        audit_session_id: input.auditSessionId,
        heal_url: input.healUrl,
        scenario_ids: input.scenarioIds ?? [],
        goals_loaded: input.goalsLoaded,
        goals_configured: input.goalsConfigured,
        goals_auto_selectable: input.goalsAutoSelectable,
        checks: input.validation.checks,
        heal_scope: input.validation.healScope,
        site_blocker_ids: input.validation.siteBlockers
          .filter((check) => !check.passed)
          .map((check) => check.id),
        launch_blocker_ids: input.validation.launchBlockers
          .filter((check) => !check.passed)
          .map((check) => check.id),
      }),
    })
    if (!response.ok) {
      const detail = await response.text().catch(() => "")
      console.warn("Failed to log heal validation to backend:", detail || response.status)
    }
  } catch (error) {
    console.warn("Failed to log heal validation to backend:", error)
  }
}
