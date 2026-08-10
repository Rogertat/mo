import type { DeployRequest } from "@/lib/api/approvals-api"
import { normalizeDeployRequestPlatform } from "@/lib/api/approvals-api"
import { asString } from "@/lib/as-string"
import {
  rollbackAdobeAutoHealDeploy,
  rollbackAepAutoHealDeploy,
  rollbackGtmAutoHealDeploy,
  runAuditAutoHealDeploy,
  type AuditAutoHealOptions,
} from "@/lib/audit-auto-heal-service"
import type { HealScenarioRow } from "@/lib/audit-heal-scenario-registry"
import type { AdobeLaunchEmbedEnvironment } from "@/lib/adobe-launch-setup"

/**
 * Execute an approved deploy request in the ADMIN's browser (Approve & Run).
 *
 * Heal requests replay the editor's original Auto Heal inputs through the SAME
 * pipeline a direct admin heal uses — goal resolution and config selection run
 * NOW (this is why filing a request never mutates the project), and the
 * trigger carries `deploy_request_id` so the backend consumes the approval
 * exactly once and re-points placeholder configs to the connected one.
 */

export interface RunApprovedDeployResult {
  implementationId: string
  configId: number
  /** Non-fatal notes from the run (rollbacks: e.g. a disable-step hiccup). */
  warnings?: string[]
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => asString(item)) : []
}

function buildHealOptionsFromPayload(
  request: DeployRequest,
  payload: Record<string, unknown>
): AuditAutoHealOptions {
  return {
    deployAllGoals: payload.deploy_all_goals === true,
    rowKeys: asStringArray(payload.row_keys),
    scenarioIds: asStringArray(payload.scenario_ids),
    rows: (Array.isArray(payload.heal_rows) ? payload.heal_rows : []) as HealScenarioRow[],
    publishEnvironment:
      (payload.publish_environment as AdobeLaunchEmbedEnvironment | null) ?? undefined,
    originalAuditId:
      typeof payload.original_audit_id === "number" ? payload.original_audit_id : undefined,
    auditSessionId:
      typeof payload.audit_session_id === "string" ? payload.audit_session_id : undefined,
    defineGoalsContractConfirmed:
      payload.define_goals_contract_confirmed === true,
    healUrl: typeof payload.heal_url === "string" ? payload.heal_url : undefined,
    deployRequestId: request.id,
  }
}

async function runApprovedRollback(
  request: DeployRequest,
  payload: Record<string, unknown>
): Promise<RunApprovedDeployResult> {
  const implementationId = asString(payload.implementation_id)
  if (!implementationId) {
    throw new Error("This rollback request does not name a deploy to roll back.")
  }
  const shared = {
    includeBase: payload.include_base === true,
    deployRequestId: request.id,
  }
  const platform = normalizeDeployRequestPlatform(request.deployment_type)
  let rollbackResult: { errors?: string[]; warnings?: string[]; warning?: string }
  if (platform === "gtm") {
    rollbackResult = await rollbackGtmAutoHealDeploy(
      request.project_id,
      request.config_id,
      implementationId,
      {
        ...shared,
        scenarioIds: asStringArray(payload.scenario_ids),
        rowKeys: asStringArray(payload.row_keys),
      }
    )
  } else if (platform === "aep") {
    rollbackResult = await rollbackAepAutoHealDeploy(request.project_id, request.config_id, implementationId, {
      ...shared,
      scenarioIds: asStringArray(payload.scenario_ids),
    })
  } else {
    rollbackResult = await rollbackAdobeAutoHealDeploy(
      request.project_id,
      request.config_id,
      implementationId,
      {
        ...shared,
        scenarioIds: asStringArray(payload.scenario_ids),
      }
    )
  }
  // The rollback endpoints answer 200 with per-entity errors in the body —
  // a run with errors did NOT fully roll back and must not read as success
  // (the backend has already recorded run_status=failed on the request row).
  const errors = asStringArray(rollbackResult?.errors)
  if (errors.length) {
    throw new Error(`Rollback failed: ${errors.join("; ")}`)
  }
  const warnings = asStringArray(rollbackResult?.warnings)
  if (rollbackResult?.warning) warnings.push(asString(rollbackResult.warning))
  return { implementationId, configId: request.config_id, warnings }
}

export async function runApprovedDeployRequest(
  request: DeployRequest
): Promise<RunApprovedDeployResult> {
  if (!request.runnable || !request.action) {
    throw new Error(
      "This request predates the approval gate and has no reviewed work to run. Ask the requester to submit a new request."
    )
  }
  const payload = request.payload ?? {}

  if (request.action === "heal") {
    const result = await runAuditAutoHealDeploy(
      request.project_id,
      asStringArray(payload.categories),
      asStringArray(payload.issue_types),
      typeof payload.audit_type === "string" ? payload.audit_type : request.deployment_type,
      buildHealOptionsFromPayload(request, payload)
    )
    return { implementationId: result.implementationId, configId: result.configId }
  }

  return runApprovedRollback(request, payload)
}
