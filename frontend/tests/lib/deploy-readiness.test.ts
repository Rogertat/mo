import { deployReadiness } from "@/lib/deploy-readiness"
import type { ImplementationStep } from "@/lib/api/autotag-api"

function step(id: string, status: ImplementationStep["status"], mock = false): ImplementationStep {
  return {
    id,
    name: id,
    description: "",
    status,
    started_at: null,
    completed_at: null,
    result: mock ? { mock: true } : undefined,
  }
}

const CLOUD = ["tenant_id", "datatypes", "fieldgroup", "schema", "dataset"]
const PUBLISH = ["library_prepare", "library_revisions", "library_attach", "library_build"]
const ALL_STEP_IDS = [...CLOUD, "datastream", "websdk_extension", "xdm_data_elements", "websdk_rules", ...PUBLISH]

function allSteps(status: ImplementationStep["status"], mock = false) {
  return ALL_STEP_IDS.map((id) => step(id, status, mock))
}

describe("deployReadiness", () => {
  it("all completed + mock -> ready but not live", () => {
    const r = deployReadiness(allSteps("completed", true))
    expect(r.overallReady).toBe(true)
    expect(r.allLive).toBe(false)
    expect(r.areas.every((a) => a.mock)).toBe(true)
  })

  it("all completed + live -> ready AND live", () => {
    const r = deployReadiness(allSteps("completed", false))
    expect(r.overallReady).toBe(true)
    expect(r.allLive).toBe(true)
  })

  it("a pending step makes its area not ready", () => {
    const steps = allSteps("completed").map((s) => (s.id === "schema" ? step("schema", "running") : s))
    const r = deployReadiness(steps)
    const cloud = r.areas.find((a) => a.key === "cloud")!
    expect(cloud.ready).toBe(false)
    expect(r.overallReady).toBe(false)
  })

  it("missing steps -> area not ready", () => {
    const r = deployReadiness([step("tenant_id", "completed")])
    expect(r.overallReady).toBe(false)
    expect(r.areas.find((a) => a.key === "publish")!.ready).toBe(false)
  })

  it("handles null/empty", () => {
    expect(deployReadiness(null).overallReady).toBe(false)
    expect(deployReadiness([]).areas.length).toBe(5)
  })

  it("groups areas correctly", () => {
    const keys = deployReadiness([]).areas.map((a) => a.key)
    expect(keys).toEqual(["cloud", "datastream", "tags_extension", "tags_rules", "publish"])
  })

  it("publish area: an old run with only library_build still reads ready", () => {
    const oldIds = [...CLOUD, "datastream", "websdk_extension", "xdm_data_elements", "websdk_rules", "library_build"]
    const r = deployReadiness(oldIds.map((id) => step(id, "completed")))
    expect(r.areas.find((a) => a.key === "publish")!.ready).toBe(true)
    expect(r.overallReady).toBe(true)
  })

  it("publish area: a running publish sub-step keeps publish not ready", () => {
    const steps = allSteps("completed").map((s) =>
      s.id === "library_attach" ? step("library_attach", "running") : s
    )
    const r = deployReadiness(steps)
    expect(r.areas.find((a) => a.key === "publish")!.ready).toBe(false)
    expect(r.overallReady).toBe(false)
  })
})
