import type { AuditType } from "@/lib/audit-api"
import { normalizeAuditTypeValue } from "@/lib/audit-reaudit-dialog-types"
import {
  adobeLaunchCredentialsComplete,
  selectAdobeHealAutotagConfiguration,
} from "@/lib/adobe-launch-setup"
import { isGtmConfigurationSaved } from "@/lib/audit-gtm-connection"

const HEAL_CONNECTION_LOG = "[heal-connection]"

/** Browser console logs for Adobe / AEP / GTM connection checks during heal. */
export function logHealConnection(
  platform: string,
  message: string,
  details?: Record<string, unknown>
): void {
  if (details) {
    console.info(HEAL_CONNECTION_LOG, platform, message, details)
  } else {
    console.info(HEAL_CONNECTION_LOG, platform, message)
  }
}

export type DeployAuditType = AuditType

export function normalizeDeployAuditType(auditType?: string | null): DeployAuditType {
  return normalizeAuditTypeValue(auditType) ?? "adobe_launch"
}

export type HealHistorySchemaKey = "adobe_heal_history" | "gtm_heal_history"

type AutotagConfigurationRow = {
  id?: number
  auto_tag_schema_details?: unknown
}

export function parseAutotagSchemaRecord(raw: unknown): Record<string, unknown> | null {
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw) as unknown
      return parsed && typeof parsed === "object"
        ? (parsed as Record<string, unknown>)
        : null
    } catch {
      return null
    }
  }
  if (raw && typeof raw === "object") {
    return raw as Record<string, unknown>
  }
  return null
}

function autotagConfigurations(res: unknown): AutotagConfigurationRow[] {
  const configurations = (res as { configurations?: AutotagConfigurationRow[] })?.configurations
  return Array.isArray(configurations) ? configurations : []
}

/** Schema from the newest autotag row (API returns configs newest-first). */
export function parseAutotagSchema(res: unknown): Record<string, unknown> | null {
  const latest = autotagConfigurations(res)[0]
  if (!latest) return null
  return parseAutotagSchemaRecord(latest.auto_tag_schema_details)
}

/** Merge heal history from every autotag row — history is stored on the config that ran deploy. */
export function collectHealHistoryEntries(
  res: unknown,
  historyKey: HealHistorySchemaKey
): unknown[] {
  const merged: unknown[] = []
  const seenImplementationIds = new Set<string>()

  for (const config of autotagConfigurations(res)) {
    const schema = parseAutotagSchemaRecord(config.auto_tag_schema_details)
    if (!schema) continue
    const history = schema[historyKey]
    if (!Array.isArray(history)) continue

    for (const item of history) {
      if (!item || typeof item !== "object") continue
      const implementationId = String(
        (item as { implementation_id?: string }).implementation_id || ""
      ).trim()
      if (implementationId && seenImplementationIds.has(implementationId)) continue
      if (implementationId) seenImplementationIds.add(implementationId)
      merged.push(item)
    }
  }

  return merged
}

export function isAdobeLaunchConfigurationSaved(res: unknown): boolean {
  const configurations = (
    res as { configurations?: Array<{ auto_tag_schema_details?: unknown }> }
  )?.configurations
  const healable = selectAdobeHealAutotagConfiguration(configurations)
  const ok = Boolean(healable && adobeLaunchCredentialsComplete(healable.schema))
  logHealConnection("adobe_launch", ok ? "project schema healable" : "project schema incomplete", {
    hasHealableConfig: Boolean(healable),
    propertyId: healable?.propertyId
      ? `${String(healable.propertyId).slice(0, 8)}…`
      : null,
    credentialsComplete: healable
      ? adobeLaunchCredentialsComplete(healable.schema)
      : false,
  })
  return ok
}

export function isAepWebSdkConfigurationSaved(res: unknown): boolean {
  const schema = parseAutotagSchema(res)
  if (!schema) {
    logHealConnection("aep_websdk", "no autotag schema")
    return false
  }

  const hasProperty = Boolean(
    String(schema.property_id || schema.selected_existing_property || "").trim() ||
      String(schema.property_name || "").trim()
  )

  const ok = !!(
    String(schema.client_id || "").trim() &&
    String(schema.client_secret || "").trim() &&
    String(schema.organization_id || "").trim() &&
    String(schema.company_id || "").trim() &&
    hasProperty &&
    String(schema.x_sandbox_name || schema.sandbox_name || "").trim()
  )
  logHealConnection("aep_websdk", ok ? "project schema healable" : "project schema incomplete", {
    hasProperty,
    hasSandbox: Boolean(
      String(schema.x_sandbox_name || schema.sandbox_name || "").trim()
    ),
    propertyName: String(schema.property_name || "").trim() || null,
  })
  return ok
}

export function isDeployConfigurationSaved(
  res: unknown,
  auditType?: string | null,
  platformConnected?: boolean | null,
): boolean {
  // App Integrations is authoritative when the caller already checked platform status.
  if (platformConnected === true) {
    logHealConnection(
      normalizeDeployAuditType(auditType),
      "App Integrations connected — heal enabled",
      { platformConnected: true }
    )
    return true
  }
  if (platformConnected === false) {
    logHealConnection(
      normalizeDeployAuditType(auditType),
      "App Integrations not connected — heal blocked",
      { platformConnected: false }
    )
    return false
  }
  const platform = normalizeDeployAuditType(auditType)
  if (platform === "gtm") return isGtmConfigurationSaved(res)
  if (platform === "aep_websdk") return isAepWebSdkConfigurationSaved(res)
  return isAdobeLaunchConfigurationSaved(res)
}

export function deployOptionForAuditType(
  auditType?: string | null
): "adobe" | "websdk" | "gtm" {
  const platform = normalizeDeployAuditType(auditType)
  if (platform === "gtm") return "gtm"
  if (platform === "aep_websdk") return "websdk"
  return "adobe"
}

const PLATFORM_LABEL: Record<DeployAuditType, string> = {
  adobe_launch: "Adobe Launch",
  aep_websdk: "AEP Web SDK",
  gtm: "GTM",
}

export function deployPlatformLabel(auditType?: string | null): string {
  return PLATFORM_LABEL[normalizeDeployAuditType(auditType)]
}

export function deployConnectBannerText(
  configured: boolean,
  auditType?: string | null
): string {
  const label = deployPlatformLabel(auditType)
  if (configured) {
    return `${label} is connected via App Integrations. Select individual issues and use Auto Heal Now on each row.`
  }
  return `Connect ${label} under Configuration → App Integrations to enable Auto Heal.`
}

export function deployConnectButtonLabel(
  configured: boolean,
  auditType?: string | null,
  disconnecting?: boolean
): string {
  const label = deployPlatformLabel(auditType)
  const platform = normalizeDeployAuditType(auditType)
  if (configured) {
    if (platform === "gtm") {
      return disconnecting ? "Disconnecting…" : "Manage in App Integrations"
    }
    return `Manage ${label} in App Integrations`
  }
  return `Connect ${label} in App Integrations`
}

export function autoHealConnectDisabledTitle(auditType?: string | null): string {
  return `Connect ${deployPlatformLabel(auditType)} under Configuration → App Integrations to enable Auto Heal`
}

export function deployConnectDialogTitle(auditType?: string | null): string {
  return `Connect ${deployPlatformLabel(auditType)} in App Integrations`
}
