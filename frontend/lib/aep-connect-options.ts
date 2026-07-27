/** Parse + label helpers for the AEP connect-form auto-fetched dropdowns
 * (property environments, property-bound datastreams from Web SDK extension).
 * Backed by POST /api/adobe/reactor/properties/{id}/aep-setup. */

export type AepSandboxOption = { name: string; title: string; state: string; type: string }
export type AepSandboxesResult = { sandboxes: AepSandboxOption[] }

export type AepSchemaOption = { id: string; title: string; version: string }
export type AepEnvironmentOption = {
  id: string
  stage: string
  name: string
  archive: string
}
export type AepDatastreamOption = { id: string; name: string }
/** Per-environment edgeConfigId from the property's alloy extension settings. */
export type AepPropertyDatastream = { scope: string; id: string }

export type AepSchemasResult = { tenantId: string; sandboxName: string; schemas: AepSchemaOption[] }
export type AepDatastreamsResult = { sandboxName: string; datastreams: AepDatastreamOption[] }
export type AepSetupResult = {
  environments: AepEnvironmentOption[]
  websdkInstalled: boolean
  instanceName: string
  propertyDatastreams: AepPropertyDatastream[]
}

function asString(value: unknown): string {
  return value == null ? "" : String(value).trim()
}

export function parseAepSandboxesResponse(res: unknown): AepSandboxesResult {
  const body = (res ?? {}) as { sandboxes?: unknown }
  const sandboxes: AepSandboxOption[] = []
  if (Array.isArray(body.sandboxes)) {
    for (const raw of body.sandboxes) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { name?: unknown; title?: unknown; state?: unknown; type?: unknown }
      const name = asString(row.name)
      if (!name) continue
      sandboxes.push({
        name,
        title: asString(row.title) || name,
        state: asString(row.state),
        type: asString(row.type),
      })
    }
  }
  return { sandboxes }
}

export function sandboxOptionLabel(sandbox: AepSandboxOption): string {
  const detail = sandbox.title && sandbox.title !== sandbox.name ? sandbox.title : sandbox.type
  return detail ? `${sandbox.name} — ${detail}` : sandbox.name
}

export function autoSelectSandboxName(sandboxes: AepSandboxOption[]): string {
  return sandboxes.length === 1 ? sandboxes[0].name : ""
}

export function parseAepSchemasResponse(res: unknown): AepSchemasResult {
  const body = (res ?? {}) as {
    tenant_id?: unknown
    sandbox_name?: unknown
    schemas?: unknown
  }
  const schemas: AepSchemaOption[] = []
  if (Array.isArray(body.schemas)) {
    for (const raw of body.schemas) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { id?: unknown; title?: unknown; version?: unknown }
      const id = asString(row.id)
      if (!id) continue
      schemas.push({
        id,
        title: asString(row.title) || id,
        version: asString(row.version) || "1.0",
      })
    }
  }
  return {
    tenantId: asString(body.tenant_id),
    sandboxName: asString(body.sandbox_name),
    schemas,
  }
}

export function parseAepDatastreamsResponse(res: unknown): AepDatastreamsResult {
  const body = (res ?? {}) as { sandbox_name?: unknown; datastreams?: unknown }
  const datastreams: AepDatastreamOption[] = []
  if (Array.isArray(body.datastreams)) {
    for (const raw of body.datastreams) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { id?: unknown; name?: unknown }
      const id = asString(row.id)
      if (!id) continue
      datastreams.push({
        id,
        name: asString(row.name) || id,
      })
    }
  }
  return {
    sandboxName: asString(body.sandbox_name),
    datastreams,
  }
}

export function parseAepSetupResponse(res: unknown): AepSetupResult {
  const body = (res ?? {}) as {
    environments?: unknown
    websdk?: {
      installed?: unknown
      instance_name?: unknown
      datastreams?: unknown
    }
  }
  const environments: AepEnvironmentOption[] = []
  if (Array.isArray(body.environments)) {
    for (const raw of body.environments) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { id?: unknown; stage?: unknown; name?: unknown; archive?: unknown }
      const id = asString(row.id)
      if (!id) continue
      environments.push({
        id,
        stage: asString(row.stage),
        name: asString(row.name),
        archive: asString(row.archive),
      })
    }
  }
  const websdk = body.websdk ?? {}
  const propertyDatastreams: AepPropertyDatastream[] = []
  if (Array.isArray(websdk.datastreams)) {
    for (const raw of websdk.datastreams) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { scope?: unknown; id?: unknown }
      const id = asString(row.id)
      if (!id) continue
      propertyDatastreams.push({
        scope: asString(row.scope) || "production",
        id,
      })
    }
  }
  return {
    environments,
    websdkInstalled: Boolean(websdk.installed),
    instanceName: asString(websdk.instance_name) || "alloy",
    propertyDatastreams,
  }
}

/** "development — launch-abc-development.min.js" (the archive is how users recognize
 * the environment their site's snippet loads). */
export function environmentOptionLabel(env: AepEnvironmentOption): string {
  const detail = env.archive || env.name
  return detail ? `${env.stage || "environment"} — ${detail}` : env.stage || env.id
}

export function datastreamOptionLabel(d: AepDatastreamOption): string {
  return `${d.name} — ${d.id}`
}

/** Preselect when the choice is unambiguous: a single option, or (for environments)
 * a single option of the preferred stage. */
export function autoSelectEnvironmentId(
  environments: AepEnvironmentOption[],
  preferredStage = "development"
): string {
  const preferred = environments.filter((e) => e.stage === preferredStage)
  if (preferred.length === 1) return preferred[0].id
  if (environments.length === 1) return environments[0].id
  return ""
}

export function autoSelectDatastreamId(datastreams: AepDatastreamOption[]): string {
  return datastreams.length === 1 ? datastreams[0].id : ""
}

function normalizeMatchName(value: string): string {
  return value
    .toLowerCase()
    .trim()
    .replace(/\s+/g, " ")
    .replace(/\s*-\s*datastream$/i, "")
    .replace(/\s*datastream$/i, "")
}

/** Tokens from Launch property names such as `01|example.com|web`. */
export function extractPropertyNameTokens(propertyName: string): string[] {
  const tokens = new Set<string>()
  const trimmed = propertyName.trim()
  if (!trimmed) return []

  tokens.add(normalizeMatchName(trimmed))

  const pipeParts = trimmed.split("|").map((part) => part.trim()).filter(Boolean)
  if (pipeParts.length >= 2) {
    tokens.add(normalizeMatchName(pipeParts[0].replace(/^01$/i, "")))
    tokens.add(normalizeMatchName(pipeParts[1]))
    if (pipeParts[2]) tokens.add(normalizeMatchName(pipeParts[2]))
    tokens.add(normalizeMatchName(pipeParts.slice(1).join(" ")))
  }

  const withoutPrefix = trimmed.replace(/^01\|/i, "").replace(/\|/g, " ")
  tokens.add(normalizeMatchName(withoutPrefix))

  return [...tokens].filter((token) => token.length >= 2)
}

/** Match a sandbox datastream to a Launch property name. Returns id or "". */
export function matchDatastreamForPropertyName(
  propertyName: string,
  datastreams: AepDatastreamOption[]
): string {
  const name = propertyName.trim()
  if (!name || !datastreams.length) return ""

  const propertyNorm = normalizeMatchName(name)
  const exact = datastreams.filter((stream) => normalizeMatchName(stream.name) === propertyNorm)
  if (exact.length === 1) return exact[0].id

  const tokens = extractPropertyNameTokens(name)
  const tokenMatches = datastreams.filter((stream) => {
    const streamNorm = normalizeMatchName(stream.name)
    if (!streamNorm) return false
    return tokens.some((token) => {
      if (token.length < 3) return streamNorm === token
      return streamNorm.includes(token) || token.includes(streamNorm)
    })
  })
  if (tokenMatches.length === 1) return tokenMatches[0].id

  if (tokenMatches.length > 1) {
    const strong = tokenMatches.filter((stream) => {
      const streamNorm = normalizeMatchName(stream.name)
      return tokens.some((token) => token.length >= 3 && streamNorm === token)
    })
    if (strong.length === 1) return strong[0].id
  }

  return autoSelectDatastreamId(datastreams)
}

export function resolveDatastreamForProperty(input: {
  propertyName: string
  datastreams: AepDatastreamOption[]
  propertyBoundId?: string
  currentSelection?: string
}): string {
  const { propertyName, datastreams, propertyBoundId, currentSelection } = input
  if (!datastreams.length) return ""

  if (
    currentSelection &&
    datastreams.some((stream) => stream.id === currentSelection)
  ) {
    return currentSelection
  }

  if (
    propertyBoundId &&
    datastreams.some((stream) => stream.id === propertyBoundId)
  ) {
    return propertyBoundId
  }

  return matchDatastreamForPropertyName(propertyName, datastreams)
}

/** Resolve the datastream id bound on the property's Web SDK extension for a publish environment. */
export function resolvePropertyDatastreamForEnvironment(
  environment: AepEnvironmentOption | undefined,
  propertyDatastreams: AepPropertyDatastream[]
): string {
  if (!propertyDatastreams.length) return ""
  const stage = (environment?.stage || "").trim().toLowerCase()
  if (stage) {
    const scoped = propertyDatastreams.find((d) => d.scope === stage)
    if (scoped?.id) return scoped.id
  }
  const production = propertyDatastreams.find((d) => d.scope === "production")
  if (production?.id) return production.id
  return propertyDatastreams[0]?.id || ""
}

export function schemaOptionLabel(schema: AepSchemaOption): string {
  return `${schema.title} — ${schema.id}`
}

export function autoSelectSchemaId(schemas: AepSchemaOption[]): string {
  return schemas.length === 1 ? schemas[0].id : ""
}

export function schemaVersionForId(
  schemas: AepSchemaOption[],
  schemaId: string
): string {
  const match = schemas.find((s) => s.id === schemaId)
  return match?.version || "1.0"
}
