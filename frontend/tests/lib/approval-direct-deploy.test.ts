/**
 * Unit coverage for isDirectDeployAllowed / shouldQueueDeployRequests under
 * APPROVAL_ENABLED on/off.
 */

jest.mock("@/lib/user-roles", () => {
  const actual = jest.requireActual("@/lib/user-roles")
  return {
    ...actual,
    getStoredUserRole: jest.fn(),
  }
})

import { getStoredUserRole } from "@/lib/user-roles"
import {
  isDirectDeployAllowed,
  setApprovalEnabledForTests,
  shouldQueueDeployRequests,
} from "@/lib/approval-mode"

const mockedRole = getStoredUserRole as jest.MockedFunction<typeof getStoredUserRole>

describe("direct deploy vs approval queue", () => {
  afterEach(() => {
    setApprovalEnabledForTests(null)
    mockedRole.mockReset()
  })

  it("admins always deploy directly", () => {
    mockedRole.mockReturnValue("admin")
    setApprovalEnabledForTests(true)
    expect(isDirectDeployAllowed()).toBe(true)
    expect(shouldQueueDeployRequests()).toBe(false)
  })

  it("editors queue when approval is on", () => {
    mockedRole.mockReturnValue("editor")
    setApprovalEnabledForTests(true)
    expect(isDirectDeployAllowed()).toBe(false)
    expect(shouldQueueDeployRequests()).toBe(true)
  })

  it("editors deploy directly when approval is off", () => {
    mockedRole.mockReturnValue("editor")
    setApprovalEnabledForTests(false)
    expect(isDirectDeployAllowed()).toBe(true)
    expect(shouldQueueDeployRequests()).toBe(false)
  })

  it("viewers never deploy or queue", () => {
    mockedRole.mockReturnValue("viewer")
    setApprovalEnabledForTests(false)
    expect(isDirectDeployAllowed()).toBe(false)
    expect(shouldQueueDeployRequests()).toBe(false)
  })
})
