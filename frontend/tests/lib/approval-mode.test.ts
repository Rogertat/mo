import {
  isApprovalEnabled,
  setApprovalEnabledForTests,
} from "@/lib/approval-mode"
import {
  approvalsNavForRole,
  shouldShowApprovalsNav,
} from "@/lib/approvals-nav"

describe("approval mode flag", () => {
  afterEach(() => {
    setApprovalEnabledForTests(null)
  })

  it("defaults to disabled before a fetch", () => {
    setApprovalEnabledForTests(null)
    expect(isApprovalEnabled()).toBe(false)
  })

  it("hides approvals nav when the gate is off", () => {
    setApprovalEnabledForTests(false)
    expect(shouldShowApprovalsNav("admin")).toBe(false)
    expect(shouldShowApprovalsNav("editor")).toBe(false)
    expect(approvalsNavForRole("admin", 3)).toBeNull()
  })

  it("shows approvals nav when the gate is on", () => {
    setApprovalEnabledForTests(true)
    expect(shouldShowApprovalsNav("admin")).toBe(true)
    expect(shouldShowApprovalsNav("editor")).toBe(true)
    expect(approvalsNavForRole("admin", 2)?.badgeCount).toBe(2)
  })
})
