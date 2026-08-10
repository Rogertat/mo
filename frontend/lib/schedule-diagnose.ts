import type { AuditType, QuickScanResponse } from "@/lib/audit-api"
import { ProjectsApi, ReferenceDataApi, type Project } from "@/lib/api/projects-api"
import { asString } from "@/lib/as-string"
import {
  duplicateDomainToolExistingProjectId,
  isDuplicateDomainToolConflict,
} from "@/lib/duplicate-project-tool-error"
import {
  detectedAuditTypeKeys,
  getDetectedTools,
  persistDetectedAuditTypesForProject,
  resolveDetectedToolsString,
  type DetectedAuditTypeKey,
} from "@/lib/quick-scan-detected-tools"
import {
  inferAllowedAuditTypesFromProjectTool,
  mergeAllowedAuditTypes,
  readDetectedAuditTypesFromScanResults,
  scheduleAuditTypeSelectOptions,
} from "@/lib/audit-reaudit-dialog-types"
import { ensureScanUrl } from "@/lib/audit-url-normalize"

function isPlaceholderToolLabel(value: unknown): boolean {
  const raw = asString(value).toLowerCase()
  if (!raw) return true
  return (
    raw.includes("no analytics") ||
    raw.includes("not specified") ||
    raw === "none" ||
    raw === "n/a"
  )
}

export function generateScheduleProjectName(url: string): string {
  try {
    let domain = url.replace(/^https?:\/\//, "").replace(/^www\./, "")
    domain = domain.split("/")[0]?.split(":")[0] || domain
    const mainPart = domain.split(".")[0] || domain
    return mainPart.charAt(0).toUpperCase() + mainPart.slice(1)
  } catch {
    return "Scheduled site"
  }
}

export function hostnameOfUrl(url: string): string {
  try {
    const withScheme =
      url.startsWith("http://") || url.startsWith("https://") ? url : `https://${url}`
    return new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
  } catch {
    return ""
  }
}

export function findProjectsForUrl(projects: Project[], url: string): Project[] {
  const host = hostnameOfUrl(url)
  if (!host) return []
  return projects.filter((p) => hostnameOfUrl(p.project_domain_url ?? "") === host)
}

/**
 * Explicit platforms only — never invent Launch from an empty analytics tool.
 * Empty/new projects must return [] so Diagnose runs a real smart scan.
 */
export function getExplicitScheduleAuditTypes(project: Project): AuditType[] {
  const scanDetected = readDetectedAuditTypesFromScanResults(project?.id)
  const fromDetected = isPlaceholderToolLabel(project?.project_detected_tools)
    ? []
    : inferAllowedAuditTypesFromProjectTool(project?.project_detected_tools)
  const fromAnalytics = isPlaceholderToolLabel(project?.project_analytics_tool)
    ? []
    : inferAllowedAuditTypesFromProjectTool(project?.project_analytics_tool)
  return mergeAllowedAuditTypes(scanDetected, fromDetected, fromAnalytics)
}

/** Known platforms for a project from stored tools + localStorage diagnose cache. */
export function resolveScheduleToolOptions(project: Project): {
  alignedType: AuditType | null
  options: { value: string; label: string }[]
  allowed: AuditType[]
} {
  const allowed = getExplicitScheduleAuditTypes(project)
  return {
    alignedType: allowed[0] ?? null,
    allowed,
    options: scheduleAuditTypeSelectOptions(allowed),
  }
}

export function projectHasKnownTools(project: Project): boolean {
  return getExplicitScheduleAuditTypes(project).length > 0
}

export async function createOrReuseScheduleProject(input: {
  url: string
  existingProjects: Project[]
}): Promise<{ project: Project; isNew: boolean }> {
  const url = ensureScanUrl(input.url)
  const matched = findProjectsForUrl(input.existingProjects, url)
  if (matched.length > 0) {
    // Prefer a project that already has real tool metadata.
    const project = matched.find(projectHasKnownTools) || matched[0]
    return { project, isNew: false }
  }

  const industries = await ReferenceDataApi.getIndustries()
  const industryList = Array.isArray(industries) ? industries : []
  const fallback =
    industryList.find((i: { name?: string }) => asString(i?.name).toLowerCase() === "other") ||
    industryList[0]
  if (!fallback?.id || !fallback?.name) {
    throw new Error("No industries available. Please refresh and try again.")
  }

  try {
    const project = await ProjectsApi.createProject({
      projectName: generateScheduleProjectName(url),
      platform: "Web",
      prodUrl: url,
      industry: fallback.name,
      industryId: fallback.id,
    })
    return { project, isNew: true }
  } catch (error) {
    if (isDuplicateDomainToolConflict(error)) {
      const existingId = duplicateDomainToolExistingProjectId(error)
      if (existingId) {
        const fromList = input.existingProjects.find((p) => Number(p.id) === existingId)
        if (fromList) return { project: fromList, isNew: false }
        const refreshed = await ProjectsApi.getProjects()
        const list = Array.isArray(refreshed) ? refreshed : []
        const found = list.find((p) => Number(p.id) === existingId)
        if (found) return { project: found, isNew: false }
      }
    }
    throw error
  }
}

export async function persistScheduleDiagnoseResults(
  projectId: number,
  results: QuickScanResponse
): Promise<{
  detectedKeys: DetectedAuditTypeKey[]
  detectedToolsString: string
  analyticsTool?: string
}> {
  persistDetectedAuditTypesForProject(projectId, results)
  const detected = getDetectedTools(results)
  const detectedToolsString = resolveDetectedToolsString(results)
  const keys = detectedAuditTypeKeys(results)

  if (detected.count === 1 && detected.tools[0]?.value) {
    const analyticsTool = detected.tools[0].value
    await ProjectsApi.updateProject(projectId, {
      analyticsTool,
      detectedTools: detectedToolsString,
    })
    return { detectedKeys: keys, detectedToolsString, analyticsTool }
  }

  await ProjectsApi.updateProject(projectId, {
    detectedTools: detectedToolsString,
  })
  return { detectedKeys: keys, detectedToolsString }
}
