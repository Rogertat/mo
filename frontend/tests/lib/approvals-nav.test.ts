import {
  approvalsNavForRole,
  approvalsNavTitle,
  shouldShowApprovalsNav,
} from "@/lib/approvals-nav"
import { setApprovalEnabledForTests } from "@/lib/approval-mode"

describe("approvals nav (Release 2)", () => {
  beforeEach(() => {
    setApprovalEnabledForTests(true)
  })
  afterEach(() => {
    setApprovalEnabledForTests(null)
  })

  it("shows for Admin and Editor only", () => {
    expect(shouldShowApprovalsNav("admin")).toBe(true)
    expect(shouldShowApprovalsNav("editor")).toBe(true)
    expect(shouldShowApprovalsNav("viewer")).toBe(false)
    expect(shouldShowApprovalsNav("publisher")).toBe(false)
    expect(shouldShowApprovalsNav(undefined)).toBe(false)
  })

  it("labels Approvals for admin and My Requests for editor", () => {
    expect(approvalsNavTitle("admin")).toBe("Approvals")
    expect(approvalsNavTitle("editor")).toBe("My Requests")
  })

  it("viewer does not get a nav item", () => {
    expect(approvalsNavForRole("viewer", 3)).toBeNull()
  })

  it("admin gets pending badge; editor does not", () => {
    expect(approvalsNavForRole("admin", 4)).toEqual({
      title: "Approvals",
      url: "/approvals",
      badgeCount: 4,
    })
    expect(approvalsNavForRole("editor", 4)).toEqual({
      title: "My Requests",
      url: "/approvals",
      badgeCount: 0,
    })
  })
})
