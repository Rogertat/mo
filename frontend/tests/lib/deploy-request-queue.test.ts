import {
  availableActions,
  deployRequestStatusLabel,
  deployRequestStatusVariant,
  isTerminalStatus,
  normalizeStatus,
  toDeployRequestView,
  toDeployRequestViews,
  visibleActions,
  type DeployRequest,
} from "@/lib/deploy-request-queue"

function req(overrides: Partial<DeployRequest> = {}): DeployRequest {
  return {
    id: 1,
    project_id: 56,
    config_id: 3,
    deployment_type: "adobe",
    status: "pending",
    requested_by_user_id: 10,
    requested_by_email: "dev@x.com",
    requested_by_role: "auditor",
    reviewed_by_user_id: null,
    reviewed_by_email: null,
    review_comment: null,
    implementation_id: null,
    created_at: null,
    updated_at: null,
    ...overrides,
  }
}

describe("status helpers", () => {
  it("normalizes status", () => {
    expect(normalizeStatus("  Approved ")).toBe("approved")
    expect(normalizeStatus(null)).toBe("")
  })

  it("labels each status", () => {
    expect(deployRequestStatusLabel("pending")).toBe("Pending")
    expect(deployRequestStatusLabel("approved")).toBe("Approved")
    expect(deployRequestStatusLabel("rejected")).toBe("Rejected")
    expect(deployRequestStatusLabel("cancelled")).toBe("Cancelled")
    expect(deployRequestStatusLabel("weird")).toBe("Pending")
  })

  it("maps status to an existing badge variant", () => {
    expect(deployRequestStatusVariant("pending")).toBe("pending")
    expect(deployRequestStatusVariant("approved")).toBe("completed")
    expect(deployRequestStatusVariant("rejected")).toBe("failed")
    expect(deployRequestStatusVariant("cancelled")).toBe("inactive")
  })

  it("knows terminal statuses", () => {
    expect(isTerminalStatus("pending")).toBe(false)
    for (const s of ["approved", "rejected", "cancelled"]) {
      expect(isTerminalStatus(s)).toBe(true)
    }
  })
})

describe("availableActions", () => {
  it("pending allows approve/reject/cancel", () => {
    expect(new Set(availableActions("pending"))).toEqual(new Set(["approve", "reject", "cancel"]))
  })

  it("terminal statuses allow nothing", () => {
    for (const s of ["approved", "rejected", "cancelled"]) {
      expect(availableActions(s)).toEqual([])
    }
  })

  it("unknown status -> no actions", () => {
    expect(availableActions("bogus")).toEqual([])
  })
})

describe("visibleActions (permission-filtered)", () => {
  it("approver sees all pending actions", () => {
    expect(new Set(visibleActions(req(), { canApprove: true }))).toEqual(
      new Set(["approve", "reject", "cancel"])
    )
  })

  it("owner (non-approver) sees only cancel", () => {
    expect(visibleActions(req(), { isOwner: true, canApprove: false })).toEqual(["cancel"])
  })

  it("non-owner non-approver sees nothing", () => {
    expect(visibleActions(req(), {})).toEqual([])
  })

  it("no actions on a terminal request even for an approver", () => {
    expect(visibleActions(req({ status: "approved" }), { canApprove: true })).toEqual([])
  })
})

describe("toDeployRequestView", () => {
  it("maps backend fields and computes view fields", () => {
    const v = toDeployRequestView(
      req({ status: "approved", reviewed_by_email: "boss@x.com", review_comment: "ok" }),
      { canApprove: true }
    )
    expect(v.status).toBe("approved")
    expect(v.statusLabel).toBe("Approved")
    expect(v.statusVariant).toBe("completed")
    expect(v.isTerminal).toBe(true)
    expect(v.deploymentType).toBe("adobe")
    expect(v.requestedByRole).toBe("auditor")
    expect(v.reviewedByEmail).toBe("boss@x.com")
    expect(v.reviewComment).toBe("ok")
    expect(v.actions).toEqual([]) // terminal
  })

  it("pending request for an approver shows action buttons", () => {
    const v = toDeployRequestView(req(), { canApprove: true })
    expect(new Set(v.actions)).toEqual(new Set(["approve", "reject", "cancel"]))
  })

  it("toDeployRequestViews handles null/empty", () => {
    expect(toDeployRequestViews(null)).toEqual([])
    expect(toDeployRequestViews([req(), req({ id: 2 })]).length).toBe(2)
  })
})
