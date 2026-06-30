import { ApiError } from "@/lib/api-config"

const DUPLICATE_DOMAIN_TOOL_HINT = "url and analytics tool"

export function isDuplicateDomainToolConflict(error: unknown): boolean {
  if (!(error instanceof ApiError) || error.status !== 409) return false
  const message = String(error.message || "").toLowerCase()
  return message.includes(DUPLICATE_DOMAIN_TOOL_HINT)
}

export function duplicateDomainToolConflictMessage(error: unknown): string {
  if (error instanceof ApiError && error.message?.trim()) {
    return error.message.trim()
  }
  return (
    "A project with this domain and selected analytics tool already exists. " +
    "Choose a different tool or open the existing project."
  )
}

/** Extract project_id from backend duplicate detail when present. */
export function duplicateDomainToolExistingProjectId(error: unknown): number | null {
  if (!(error instanceof ApiError)) return null
  const match = String(error.message || "").match(/project_id=(\d+)/i)
  if (!match) return null
  const id = Number(match[1])
  return Number.isFinite(id) && id > 0 ? id : null
}
