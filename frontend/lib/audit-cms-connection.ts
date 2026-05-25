/** Client-side CMS connection state for audit Auto Heal (demo: any filled fields = connected). */

export type CmsPlatformId = "wordpress" | "drupal"

export type CmsFieldConfig = {
  id: string
  label: string
  placeholder?: string
  type?: "text" | "password" | "url"
  required?: boolean
  help?: string
}

export type CmsConnectionState = {
  platform: CmsPlatformId
  connectedAt: string
  fields: Record<string, string>
}

export const CMS_PLATFORMS: ReadonlyArray<{
  id: CmsPlatformId
  label: string
  description: string
}> = [
  {
    id: "wordpress",
    label: "WordPress",
    description: "Connect via REST API or application password to deploy tracking fixes.",
  },
  {
    id: "drupal",
    label: "Drupal",
    description: "Connect via JSON:API or custom module endpoint to publish tag changes.",
  },
]

const STORAGE_PREFIX = "audit_cms_connection"

function storageKey(projectId?: number | string | null): string {
  const pid = projectId != null && String(projectId).trim() !== "" ? String(projectId) : "default"
  return `${STORAGE_PREFIX}_${pid}`
}

export function getCmsFieldsForPlatform(platform: CmsPlatformId): CmsFieldConfig[] {
  if (platform === "wordpress") {
    return [
      {
        id: "siteUrl",
        label: "Site URL",
        type: "url",
        placeholder: "https://www.example.com",
        required: true,
      },
      {
        id: "username",
        label: "Admin username",
        placeholder: "admin",
        required: true,
      },
      {
        id: "appPassword",
        label: "Application password",
        type: "password",
        placeholder: "xxxx xxxx xxxx xxxx",
        required: true,
        help: "Generate under Users → Profile → Application Passwords.",
      },
      {
        id: "restPath",
        label: "REST API path (optional)",
        placeholder: "/wp-json/wp/v2",
      },
    ]
  }
  return [
    {
      id: "siteUrl",
      label: "Site URL",
      type: "url",
      placeholder: "https://www.example.com",
      required: true,
    },
    {
      id: "username",
      label: "Username",
      placeholder: "api-user",
      required: true,
    },
    {
      id: "apiKey",
      label: "API key / token",
      type: "password",
      placeholder: "Enter API key",
      required: true,
    },
    {
      id: "jsonApiPath",
      label: "JSON:API base path (optional)",
      placeholder: "/jsonapi",
    },
  ]
}

export function loadCmsConnection(
  projectId?: number | string | null
): CmsConnectionState | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.localStorage.getItem(storageKey(projectId))
    if (!raw) return null
    const parsed = JSON.parse(raw) as CmsConnectionState
    if (!parsed?.platform || !parsed.connectedAt) return null
    return parsed
  } catch {
    return null
  }
}

export function saveCmsConnection(
  projectId: number | string | null | undefined,
  state: CmsConnectionState
): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(storageKey(projectId), JSON.stringify(state))
  } catch {
    /* ignore quota errors */
  }
}

export function clearCmsConnection(projectId?: number | string | null): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.removeItem(storageKey(projectId))
  } catch {
    /* ignore */
  }
}

/** Demo connect: all required fields must be non-empty; values are not validated against a server. */
export function canConnectWithFields(
  platform: CmsPlatformId,
  fields: Record<string, string>
): boolean {
  const configs = getCmsFieldsForPlatform(platform)
  return configs
    .filter((f) => f.required)
    .every((f) => String(fields[f.id] || "").trim().length > 0)
}

export function cmsPlatformLabel(platform: CmsPlatformId): string {
  return CMS_PLATFORMS.find((p) => p.id === platform)?.label ?? platform
}
