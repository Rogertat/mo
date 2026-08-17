import {
  canAccessWorkspaceAdminScreens,
  canHealOrRollback,
  canRunAudit,
  isWorkspaceAdminPath,
} from "@/lib/user-roles"

describe("workspace admin screens", () => {
  it("allows only admin to open Configuration and Settings", () => {
    expect(canAccessWorkspaceAdminScreens("admin")).toBe(true)
    expect(canAccessWorkspaceAdminScreens("Admin")).toBe(true)
    expect(canAccessWorkspaceAdminScreens("editor")).toBe(false)
    expect(canAccessWorkspaceAdminScreens("viewer")).toBe(false)
    expect(canAccessWorkspaceAdminScreens("")).toBe(false)
  })

  it("recognizes configuration and settings paths", () => {
    expect(isWorkspaceAdminPath("/configuration")).toBe(true)
    expect(isWorkspaceAdminPath("/configuration/integrations")).toBe(true)
    expect(isWorkspaceAdminPath("/settings")).toBe(true)
    expect(isWorkspaceAdminPath("/settings/white-labeling")).toBe(true)
    expect(isWorkspaceAdminPath("/")).toBe(false)
    expect(isWorkspaceAdminPath("/audit")).toBe(false)
    expect(isWorkspaceAdminPath("/schedule")).toBe(false)
    expect(isWorkspaceAdminPath("/approvals")).toBe(false)
  })
})

describe("audit and heal capabilities", () => {
  it("lets admin, editor, and viewer run audits", () => {
    expect(canRunAudit("admin")).toBe(true)
    expect(canRunAudit("editor")).toBe(true)
    expect(canRunAudit("viewer")).toBe(true)
    expect(canRunAudit("Viewer")).toBe(true)
    expect(canRunAudit("")).toBe(false)
    expect(canRunAudit("publisher")).toBe(false)
  })

  it("lets admin and editor heal or roll back, not viewer", () => {
    expect(canHealOrRollback("admin")).toBe(true)
    expect(canHealOrRollback("editor")).toBe(true)
    expect(canHealOrRollback("viewer")).toBe(false)
    expect(canHealOrRollback("")).toBe(false)
  })
})
