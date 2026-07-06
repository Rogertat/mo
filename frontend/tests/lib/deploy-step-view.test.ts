import {
  AEP_CLOUD_STEP_IDS,
  MOCK_BADGE_LABEL,
  deployStepStatusLabel,
  deployStepStatusVariant,
  isAepCloudStep,
  isStepMocked,
  toDeployStepView,
  toDeployStepViews,
} from "@/lib/deploy-step-view"
import type { ImplementationStep } from "@/lib/api/autotag-api"

function step(overrides: Partial<ImplementationStep> = {}): ImplementationStep {
  return {
    id: "auth",
    name: "Authentication",
    description: "",
    status: "pending",
    started_at: null,
    completed_at: null,
    ...overrides,
  }
}

describe("isAepCloudStep", () => {
  it("recognises AEP cloud steps", () => {
    for (const id of ["tenant_id", "datatypes", "fieldgroup", "schema", "dataset", "datastream"]) {
      expect(isAepCloudStep(step({ id }))).toBe(true)
    }
  })

  it("excludes auth and Tags steps", () => {
    expect(isAepCloudStep(step({ id: "auth" }))).toBe(false)
    expect(isAepCloudStep(step({ id: "property" }))).toBe(false)
    expect(isAepCloudStep(step({ id: "rules" }))).toBe(false)
  })
})

describe("isStepMocked", () => {
  it("is true when the backend result flags mock", () => {
    expect(isStepMocked(step({ id: "schema", result: { mock: true } }))).toBe(true)
    expect(isStepMocked(step({ id: "dataset", result: { simulated: true } }))).toBe(true)
  })

  it("is true for a cloud step when AEP is not connected", () => {
    expect(isStepMocked(step({ id: "schema" }), { aepConnected: false })).toBe(true)
  })

  it("is false for a cloud step when AEP IS connected and no mock flag", () => {
    expect(isStepMocked(step({ id: "schema" }), { aepConnected: true })).toBe(false)
  })

  it("is false for non-cloud steps regardless of connection", () => {
    expect(isStepMocked(step({ id: "auth" }), { aepConnected: false })).toBe(false)
    expect(isStepMocked(step({ id: "property" }), { aepConnected: false })).toBe(false)
  })

  it("is false for a cloud step when connection is unknown and no mock flag", () => {
    expect(isStepMocked(step({ id: "schema" }))).toBe(false)
  })

  it("respects an explicit mock flag even when AEP is connected", () => {
    expect(isStepMocked(step({ id: "schema", result: { mock: true } }), { aepConnected: true })).toBe(true)
  })
})

describe("status label + variant", () => {
  it("maps every status to a label", () => {
    expect(deployStepStatusLabel("pending")).toBe("Pending")
    expect(deployStepStatusLabel("running")).toBe("In progress")
    expect(deployStepStatusLabel("completed")).toBe("Completed")
    expect(deployStepStatusLabel("error")).toBe("Failed")
    expect(deployStepStatusLabel("weird")).toBe("Pending")
  })

  it("maps status to a shadcn Badge variant", () => {
    expect(deployStepStatusVariant("completed")).toBe("completed")
    expect(deployStepStatusVariant("error")).toBe("failed")
    expect(deployStepStatusVariant("running")).toBe("running")
    expect(deployStepStatusVariant("pending")).toBe("pending")
  })
})

describe("toDeployStepView", () => {
  it("builds a complete view across all step states", () => {
    const running = toDeployStepView(step({ id: "datatypes", status: "running", result: { mock: true } }), {
      aepConnected: false,
    })
    expect(running).toEqual({
      id: "datatypes",
      name: "Authentication",
      status: "running",
      statusLabel: "In progress",
      statusVariant: "running",
      showMockBadge: true,
      mockBadgeLabel: MOCK_BADGE_LABEL,
      error: null,
    })
  })

  it("surfaces an error message", () => {
    const view = toDeployStepView(step({ id: "schema", status: "error", error: "Api Key is invalid" }))
    expect(view.status).toBe("error")
    expect(view.statusLabel).toBe("Failed")
    expect(view.error).toBe("Api Key is invalid")
  })
})

describe("toDeployStepViews", () => {
  it("maps a full step list and badges only simulated cloud steps", () => {
    const steps: ImplementationStep[] = [
      step({ id: "auth", name: "Authentication", status: "completed" }),
      step({ id: "tenant_id", name: "Retrieve Tenant ID", status: "completed", result: { mock: true } }),
      step({ id: "schema", name: "Create Schema", status: "running" }),
    ]
    const views = toDeployStepViews(steps, { aepConnected: false })
    expect(views.map((v) => v.showMockBadge)).toEqual([false, true, true])
  })

  it("returns [] for null/undefined", () => {
    expect(toDeployStepViews(null)).toEqual([])
    expect(toDeployStepViews(undefined)).toEqual([])
  })
})

describe("AEP_CLOUD_STEP_IDS", () => {
  it("includes the datastream/data_link steps (WBS 1.5/2.6)", () => {
    expect(AEP_CLOUD_STEP_IDS.has("datastream")).toBe(true)
    expect(AEP_CLOUD_STEP_IDS.has("data_link")).toBe(true)
  })
})
