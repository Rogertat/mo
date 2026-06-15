import type { AuditType } from "@/lib/audit-api"
import { normalizeAuditTypeValue } from "@/lib/audit-reaudit-dialog-types"
import { isGtmConfigurationSaved } from "@/lib/audit-gtm-connection"

export type DeployAuditType = AuditType

export function normalizeDeployAuditType(auditType?: string | null): DeployAuditType {
  return normalizeAuditTypeValue(auditType) ?? "adobe_launch"
}

export function parseAutotagSchema(res: unknown): Record<string, unknown> | null {
  const latest = (res as { configurations?: Array<{ auto_tag_schema_details?: unknown }> })
    ?.configurations?.[0]
  if (!latest) return null

  const raw = latest.auto_tag_schema_details
  if (typeof raw === "string") {
    try {
      return JSON.parse(raw) as Record<string, unknown>
    } catch {
      return null
    }
  }
  if (raw && typeof raw === "object") {
    return raw as Record<string, unknown>
  }
  return null
}

export function isAdobeLaunchConfigurationSaved(res: unknown): boolean {
  const schema = parseAutotagSchema(res)
  if (!schema) return false

  const hasProperty = Boolean(
    String(schema.property_id || schema.selected_existing_property || "").trim() ||
      String(schema.property_name || "").trim()
  )

  return !!(
    String(schema.client_id || "").trim() &&
    String(schema.client_secret || "").trim() &&
    String(schema.organization_id || "").trim() &&
    String(schema.company_id || "").trim() &&
    hasProperty &&
    String(schema.report_suite_dev || "").trim() &&
    String(schema.report_suite_staging || "").trim() &&
    String(schema.report_suite_prod || "").trim()
  )
}

export function isAepWebSdkConfigurationSaved(res: unknown): boolean {
  const schema = parseAutotagSchema(res)
  if (!schema) return false

  const hasProperty = Boolean(
    String(schema.property_id || schema.selected_existing_property || "").trim() ||
      String(schema.property_name || "").trim()
  )

  return !!(
    String(schema.client_id || "").trim() &&
    String(schema.client_secret || "").trim() &&
    String(schema.organization_id || "").trim() &&
    String(schema.company_id || "").trim() &&
    hasProperty &&
    String(schema.x_sandbox_name || schema.sandbox_name || "").trim()
  )
}

export function isDeployConfigurationSaved(
  res: unknown,
  auditType?: string | null
): boolean {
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
    return `${label} is connected. Select individual issues and use Auto Heal Now on each row.`
  }
  return `Connect ${label} to enable Auto Heal.`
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
      return disconnecting ? "Disconnecting…" : "Disconnect GTM"
    }
    return `Reconfigure ${label}`
  }
  return `Connect with ${label}`
}

export function autoHealConnectDisabledTitle(auditType?: string | null): string {
  return `Connect ${deployPlatformLabel(auditType)} to enable Auto Heal`
}

export function deployConnectDialogTitle(auditType?: string | null): string {
  return `Connect ${deployPlatformLabel(auditType)} for Auto Heal`
}
