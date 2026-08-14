import { asString } from "@/lib/as-string"
/** Shared credential / XDR builders for Adobe and AEP Auto Heal deploy (mirrors configure form). */

export const DEFAULT_ADOBE_OAUTH_SCOPES =
  "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles"

const DEFAULT_ADOBE_IMS_HOST = "ims-na1.adobelogin.com"

function firstNonEmptyString(
  schema: Record<string, unknown>,
  ...keys: string[]
): string {
  for (const key of keys) {
    const value = schema[key]
    if (value != null && asString(value)) {
      return asString(value)
    }
  }
  return ""
}

function normalizeAdobeImsHost(raw: unknown): string {
  const value = asString(raw) || DEFAULT_ADOBE_IMS_HOST
  if (value.startsWith("https://")) {
    return value.replace(/^https:\/\//, "").replace(/\/$/, "")
  }
  if (value.startsWith("http://")) {
    return value.replace(/^http:\/\//, "").replace(/\/$/, "")
  }
  return value.replace(/\/$/, "")
}

/** Map saved auto_tag_schema_details to the backend AdobeCredentials payload. */
export function buildAdobeDeployCredentials(
  schemaDetails: Record<string, unknown>
) {
  return {
    client_secret: firstNonEmptyString(schemaDetails, "client_secret", "secret"),
    api_key: firstNonEmptyString(schemaDetails, "api_key", "client_id"),
    ims_org: firstNonEmptyString(schemaDetails, "ims_org", "organization_id"),
    technical_account_id: firstNonEmptyString(
      schemaDetails,
      "technical_account_id",
      "account_id"
    ),
    ims: normalizeAdobeImsHost(schemaDetails.ims),
    scopes:
      firstNonEmptyString(schemaDetails, "scopes", "scope") ||
      DEFAULT_ADOBE_OAUTH_SCOPES,
    company_id: firstNonEmptyString(schemaDetails, "company_id"),
  }
}

export function buildDeployCredentials(schemaDetails: Record<string, unknown>) {
  if (schemaDetails.username || schemaDetails.key) {
    return {
      username: asString(schemaDetails.username),
      key: asString(schemaDetails.key),
    }
  }

  return buildAdobeDeployCredentials(schemaDetails)
}

export function buildDeployXdrConfig(
  projectDetails: Record<string, unknown>,
  projectId: number,
  fallback?: { title?: string; domain?: string; platform?: string }
) {
  return {
    project_id: projectDetails.project_id || projectId,
    created_date: new Date().toISOString(),
    updated_date: new Date().toISOString(),
    project_title:
      projectDetails.project_title ||
      fallback?.title ||
      `Project ${projectId}`,
    project_domain: projectDetails.project_domain || fallback?.domain || "",
    project_platform:
      projectDetails.project_platform || fallback?.platform || "Web",
    details: projectDetails.details || null,
    goals: projectDetails.goals || [],
    project_details: projectDetails.project_details || null,
  }
}
