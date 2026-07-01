import { renderHook, act } from "@testing-library/react"
import { ProjectsApi } from "@/lib/api/projects-api"
import { useDiagnoseProjectRollback } from "@/hooks/use-diagnose-project-rollback"

jest.mock("@/lib/api/projects-api", () => ({
  ProjectsApi: {
    deleteProject: jest.fn(),
  },
}))

describe("useDiagnoseProjectRollback", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    ;(ProjectsApi.deleteProject as jest.Mock).mockResolvedValue({ success: true, id: 42 })
  })

  it("deletes the diagnose project when the wizard is closed before completion", async () => {
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(42)
      result.current.setDepthDialogOpen(true)
    })

    await act(async () => {
      result.current.handleDepthDialogClose()
    })

    expect(ProjectsApi.deleteProject).toHaveBeenCalledWith(42)
    expect(onRolledBack).toHaveBeenCalledWith(42)
  })

  it("does not delete after the flow is committed", async () => {
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(42)
      result.current.markFlowCommitted()
      result.current.setDepthDialogOpen(true)
    })

    await act(async () => {
      result.current.handleDepthDialogClose()
    })

    expect(ProjectsApi.deleteProject).not.toHaveBeenCalled()
    expect(onRolledBack).not.toHaveBeenCalled()
  })

  it("rolls back immediately when duplicate alert is acknowledged outside the depth dialog", async () => {
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(7)
      result.current.setDepthDialogOpen(false)
    })

    await act(async () => {
      result.current.handleDuplicateAcknowledge()
    })

    expect(ProjectsApi.deleteProject).toHaveBeenCalledWith(7)
    expect(onRolledBack).toHaveBeenCalledWith(7)
  })

  it("does not roll back when deleteProject fails", async () => {
    ;(ProjectsApi.deleteProject as jest.Mock).mockResolvedValue({ success: false, id: 9 })
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(9)
    })

    await act(async () => {
      await result.current.rollbackIfNeeded()
    })

    expect(onRolledBack).not.toHaveBeenCalled()
  })
})
