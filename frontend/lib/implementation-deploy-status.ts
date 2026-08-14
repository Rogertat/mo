import type { ImplementationStatus } from "@/lib/api/autotag-api"

export function isImplementationDeployComplete(
  response: ImplementationStatus,
  implementationId: string
): boolean {
  if (String(response.implementation_id || "") !== implementationId) return false
  if (response.status !== "completed") return false
  if (response.implementation_finalized !== true) return false

  const steps = response.steps ?? []
  if (steps.length === 0) return false
  if (steps.some((step) => step.status === "running" || step.status === "pending")) {
    return false
  }
  if (steps.some((step) => step.status === "error")) return false

  return steps.every((step) => step.status === "completed")
}
