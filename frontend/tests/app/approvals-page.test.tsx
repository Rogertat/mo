/**
 * Release 2 — Approvals page role actions.
 */
jest.mock("@/lib/api/approvals-api", () => ({
  listDeployRequests: jest.fn(),
  approveDeployRequest: jest.fn(),
  rejectDeployRequest: jest.fn(),
  cancelDeployRequest: jest.fn(),
  normalizeDeployRequestPlatform: jest.fn((value: string) => {
    const v = String(value || "").toLowerCase()
    if (v.includes("gtm")) return "gtm"
    if (v.includes("aep")) return "aep"
    return "adobe"
  }),
}))
jest.mock("@/lib/approvals-run", () => ({
  runApprovedDeployRequest: jest.fn(),
}))
jest.mock("@/lib/audit-auto-heal-service", () => ({
  submitAuditRollbackRequest: jest.fn(),
}))
jest.mock("@/lib/user-roles", () => {
  const actual = jest.requireActual("@/lib/user-roles")
  return {
    ...actual,
    getStoredUserRole: jest.fn(),
  }
})
jest.mock("@/lib/approval-mode", () => ({
  isApprovalEnabled: () => true,
  loadApprovalMode: () => Promise.resolve(true),
  isDirectDeployAllowed: () => false,
}))
jest.mock("@/hooks/use-visible-interval", () => {
  const React = require("react")
  return {
    useVisibleInterval: (callback: () => void) => {
      React.useEffect(() => {
        Promise.resolve(callback()).catch(() => {})
      }, [callback])
    },
  }
})
jest.mock("@/components/gtm-deploy-progress-dialog", () => ({
  GtmDeployProgressDialog: () => null,
}))

import React from "react"
import { render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import ApprovalsPage from "@/app/approvals/page"
import { listDeployRequests } from "@/lib/api/approvals-api"
import { getStoredUserRole } from "@/lib/user-roles"
import { runApprovedDeployRequest } from "@/lib/approvals-run"
import type { DeployRequest } from "@/lib/api/approvals-api"

const listMock = listDeployRequests as jest.MockedFunction<typeof listDeployRequests>
const roleMock = getStoredUserRole as jest.MockedFunction<typeof getStoredUserRole>
const runMock = runApprovedDeployRequest as jest.MockedFunction<typeof runApprovedDeployRequest>

function request(overrides: Partial<DeployRequest> = {}): DeployRequest {
  return {
    id: 11,
    project_id: 1,
    config_id: 10,
    deployment_type: "adobe",
    status: "pending",
    action: "heal",
    payload: { row_keys: ["r1"], scenario_ids: ["s1"] },
    payload_summary: {
      heal_url: "https://example.com",
      publish_environment: null,
      categories: ["Interaction Tracking Audit"],
      scenario_ids: ["s1"],
      row_keys: ["r1"],
      row_count: 1,
      include_base: false,
      implementation_id: null,
    },
    runnable: true,
    run_status: null,
    run_completed_at: null,
    run_error: null,
    requested_by_user_id: 5,
    requested_by_email: "editor@example.com",
    requested_by_role: "editor",
    reviewed_by_user_id: null,
    reviewed_by_email: null,
    review_comment: null,
    implementation_id: null,
    available_actions: ["approve", "reject", "cancel"],
    created_at: "2026-07-20T10:00:00+00:00",
    updated_at: "2026-07-20T10:00:00+00:00",
    project_title: "Demo",
    project_connected: true,
    ...overrides,
  }
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ApprovalsPage />
    </MemoryRouter>
  )
}

describe("Approvals page role actions (Release 2)", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    listMock.mockResolvedValue([])
  })

  it("resolves Approvals title for admin", async () => {
    roleMock.mockReturnValue("admin")
    listMock.mockResolvedValue([request()])
    renderPage()
    await waitFor(() => expect(screen.getByRole("heading", { name: "Approvals" })).toBeInTheDocument())
    expect(screen.getByRole("button", { name: "Approve & Run" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument()
  })

  it("resolves My Requests title for editor with cancel only", async () => {
    roleMock.mockReturnValue("editor")
    listMock.mockResolvedValue([request()])
    renderPage()
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "My Requests" })).toBeInTheDocument()
    )
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Approve & Run" })).not.toBeInTheDocument()
  })

  it("viewer sees read-only message and no deploy actions", async () => {
    roleMock.mockReturnValue("viewer")
    renderPage()
    await waitFor(() => expect(screen.getByRole("heading", { name: "Approvals" })).toBeInTheDocument())
    expect(screen.getByText(/Viewers have read-only access/i)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Approve & Run" })).not.toBeInTheDocument()
    expect(listMock).not.toHaveBeenCalled()
  })

  it("cancelled request cannot be run (no Approve & Run / Run)", async () => {
    roleMock.mockReturnValue("admin")
    listMock.mockResolvedValue([
      request({
        status: "cancelled",
        available_actions: [],
        runnable: true,
      }),
    ])
    renderPage()
    await waitFor(() => expect(screen.getByText(/request #11/i)).toBeInTheDocument())
    expect(screen.queryByRole("button", { name: "Approve & Run" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Run" })).not.toBeInTheDocument()
    expect(runMock).not.toHaveBeenCalled()
  })

  it("admin Approve & Run approves then replays the saved request", async () => {
    const { approveDeployRequest } = jest.requireMock("@/lib/api/approvals-api") as {
      approveDeployRequest: jest.Mock
    }
    roleMock.mockReturnValue("admin")
    listMock.mockResolvedValue([request()])
    approveDeployRequest.mockResolvedValue(
      request({ status: "approved", available_actions: [], reviewed_by_user_id: 1 })
    )
    runMock.mockResolvedValue({ implementationId: "impl-1", configId: 10 })
    renderPage()
    await waitFor(() => expect(screen.getByRole("button", { name: "Approve & Run" })).toBeInTheDocument())
    screen.getByRole("button", { name: "Approve & Run" }).click()
    await waitFor(() => expect(approveDeployRequest).toHaveBeenCalledWith(11))
    await waitFor(() =>
      expect(runMock).toHaveBeenCalledWith(
        expect.objectContaining({ id: 11, status: "approved", action: "heal" })
      )
    )
  })
})
