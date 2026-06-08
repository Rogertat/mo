/** Shared credential / XDR builders for Adobe and AEP Auto Heal deploy (mirrors configure form). */

export function buildDeployCredentials(schemaDetails: Record<string, unknown>) {
  if (schemaDetails.username || schemaDetails.key) {
    return {
      username: String(schemaDetails.username || ""),
      key: String(schemaDetails.key || ""),
    }
  }

  return {
    client_secret: String(schemaDetails.client_secret || ""),
    api_key: String(schemaDetails.client_id || ""),
    ims_org: String(schemaDetails.organization_id || ""),
    technical_account_id: String(schemaDetails.company_id || ""),
    ims: "ims-na1.adobelogin.com",
    scopes:
      String(schemaDetails.scope || "").trim() ||
      "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    company_id: String(schemaDetails.company_id || ""),
  }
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
