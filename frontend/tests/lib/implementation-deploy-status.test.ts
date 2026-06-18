import { isImplementationDeployComplete } from "@/lib/implementation-deploy-status"
import type { ImplementationStatus } from "@/lib/api/autotag-api"

describe("isImplementationDeployComplete", () => {
  const implementationId = "adobe_impl_1_1710000000"

  it("requires implementation_finalized and all steps completed", () => {
    const response: ImplementationStatus = {
      implementation_id: implementationId,
      status: "completed",
      progress: 100,
      current_step: 7,
      total_steps: 7,
      implementation_finalized: true,
      steps: [
        { id: "auth", name: "Authentication", description: "", status: "completed", started_at: "2024-03-10T10:00:00Z", completed_at: "2024-03-10T10:01:00Z" },
        { id: "library_build", name: "Library Build", description: "", status: "completed", started_at: "2024-03-10T10:01:00Z", completed_at: "2024-03-10T10:05:00Z" },
      ],
      started_at: null,
      completed_at: null,
      logs: [],
    }

    expect(isImplementationDeployComplete(response, implementationId)).toBe(true)
  })

  it("rejects completed status before backend finalization", () => {
    const response: ImplementationStatus = {
      implementation_id: implementationId,
      status: "completed",
      progress: 85,
      current_step: 6,
      total_steps: 7,
      implementation_finalized: false,
      steps: [
        { id: "auth", name: "Authentication", description: "", status: "completed", started_at: "2024-03-10T10:00:00Z", completed_at: "2024-03-10T10:01:00Z" },
        { id: "library_build", name: "Library Build", description: "", status: "pending", started_at: null, completed_at: null },
      ],
      started_at: null,
      completed_at: null,
      logs: [],
    }

    expect(isImplementationDeployComplete(response, implementationId)).toBe(false)
  })
})
