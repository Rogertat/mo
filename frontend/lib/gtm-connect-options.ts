/** Parse + label helpers for GTM configure wizard dropdowns. */

export type GtmAccountOption = { account_id: string; name: string }

export type GtmContainerOption = {
  container_id: string
  name: string
  public_id: string | null
  label: string
}

export type GtmWorkspaceOption = {
  workspace_id: string
  name: string
  label: string
}

function asString(value: unknown): string {
  return value == null ? "" : String(value).trim()
}

export function parseGtmAccountsResponse(res: unknown): GtmAccountOption[] {
  const body = (res ?? {}) as { accounts?: unknown }
  const accounts: GtmAccountOption[] = []
  if (Array.isArray(body.accounts)) {
    for (const raw of body.accounts) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { account_id?: unknown; name?: unknown }
      const account_id = asString(row.account_id)
      if (!account_id) continue
      accounts.push({
        account_id,
        name: asString(row.name) || account_id,
      })
    }
  }
  accounts.sort((a, b) => a.name.localeCompare(b.name))
  return accounts
}

export function parseGtmContainersResponse(res: unknown): GtmContainerOption[] {
  const body = (res ?? {}) as { containers?: unknown }
  const containers: GtmContainerOption[] = []
  if (Array.isArray(body.containers)) {
    for (const raw of body.containers) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as {
        container_id?: unknown
        name?: unknown
        public_id?: unknown
        label?: unknown
      }
      const container_id = asString(row.container_id)
      if (!container_id) continue
      const name = asString(row.name) || container_id
      const public_id = asString(row.public_id) || null
      const label = asString(row.label) || (public_id ? `${name} (${public_id})` : name)
      containers.push({ container_id, name, public_id, label })
    }
  }
  containers.sort((a, b) => a.label.localeCompare(b.label))
  return containers
}

export function parseGtmWorkspacesResponse(res: unknown): GtmWorkspaceOption[] {
  const body = (res ?? {}) as { workspaces?: unknown }
  const workspaces: GtmWorkspaceOption[] = []
  if (Array.isArray(body.workspaces)) {
    for (const raw of body.workspaces) {
      if (!raw || typeof raw !== "object") continue
      const row = raw as { workspace_id?: unknown; name?: unknown; label?: unknown }
      const workspace_id = asString(row.workspace_id)
      if (!workspace_id) continue
      const name = asString(row.name) || workspace_id
      const label = asString(row.label) || `${name} (${workspace_id})`
      workspaces.push({ workspace_id, name, label })
    }
  }
  workspaces.sort((a, b) => a.label.localeCompare(b.label))
  return workspaces
}

export function autoSelectAccountId(accounts: GtmAccountOption[]): string {
  return accounts.length === 1 ? accounts[0].account_id : ""
}

export function autoSelectContainerId(containers: GtmContainerOption[]): string {
  return containers.length === 1 ? containers[0].container_id : ""
}

export function autoSelectWorkspaceId(workspaces: GtmWorkspaceOption[]): string {
  return workspaces.length === 1 ? workspaces[0].workspace_id : ""
}

export function containerOptionLabel(c: GtmContainerOption): string {
  return c.label
}

export function workspaceOptionLabel(w: GtmWorkspaceOption): string {
  return w.label
}
