/** Parse + label helpers for the AEP connect-form auto-fetched dropdowns
 * (property environments, property-bound datastreams from Web SDK extension).
 * Backed by POST /api/adobe/reactor/properties/{id}/aep-setup. */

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
