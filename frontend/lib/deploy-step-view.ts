import type { ImplementationStep } from "@/lib/api/autotag-api"

/**
 * Pure view-model for the step-by-step deploy screen (WBS 1.2).
 *
 * The generic step renderer is driven entirely by these helpers so the "mock"
 * badge and status decisions are unit-testable without React. A cloud step is
 * shown as "simulated" when the backend result says so (MockAEPClient, WBS 1.4)
 * or when AEP is known to be not connected (preflight banner, WBS 1.6).
 */

/** Steps that call Adobe Experience Platform cloud APIs (vs IMS auth or Tags/Launch). */
export const AEP_CLOUD_STEP_IDS = new Set<string>([
  "tenant_id",
  "datatypes",
  "fieldgroup",
  "schema",
  "dataset",
  "datastream",
  "data_link",
])

export const MOCK_BADGE_LABEL = "Simulated"

export interface DeployStepContext {
  /** From the preflight banner (WBS 1.6): is AEP entitled/live? undefined = unknown. */
  aepConnected?: boolean
}

export function isAepCloudStep(step: Pick<ImplementationStep, "id">): boolean {
  return AEP_CLOUD_STEP_IDS.has(String(step.id || "").toLowerCase())
}

/**
 * True when the step ran (or will run) against the mock instead of live AEP.
 * Signals: the backend result flag, or an AEP cloud step while AEP is not connected.
 */
export function isStepMocked(
  step: ImplementationStep,
  ctx: DeployStepContext = {}
): boolean {
  const result = step.result
  if (result && (result.mock === true || result.simulated === true)) return true
  if (ctx.aepConnected === false && isAepCloudStep(step)) return true
  return false
}

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending",
  running: "In progress",
  completed: "Completed",
  error: "Failed",
}

export function deployStepStatusLabel(status: string): string {
  return STATUS_LABELS[String(status || "").toLowerCase()] ?? "Pending"
}

/** Maps a step status to a shadcn Badge variant name (see components/ui/badge.tsx). */
const STATUS_VARIANTS: Record<string, string> = {
  pending: "pending",
  running: "running",
  completed: "completed",
  error: "failed",
}

export function deployStepStatusVariant(status: string): string {
  return STATUS_VARIANTS[String(status || "").toLowerCase()] ?? "pending"
}

export interface DeployStepView {
  id: string
  name: string
  status: string
  statusLabel: string
  statusVariant: string
  showMockBadge: boolean
  mockBadgeLabel: string
  error: string | null
}

export function toDeployStepView(
  step: ImplementationStep,
  ctx: DeployStepContext = {}
): DeployStepView {
  const status = String(step.status || "pending").toLowerCase()
  return {
    id: step.id,
    name: step.name,
    status,
    statusLabel: deployStepStatusLabel(status),
    statusVariant: deployStepStatusVariant(status),
    showMockBadge: isStepMocked(step, ctx),
    mockBadgeLabel: MOCK_BADGE_LABEL,
    error: step.error ?? null,
  }
}

export function toDeployStepViews(
  steps: ImplementationStep[] | null | undefined,
  ctx: DeployStepContext = {}
): DeployStepView[] {
  return (steps ?? []).map((step) => toDeployStepView(step, ctx))
}
