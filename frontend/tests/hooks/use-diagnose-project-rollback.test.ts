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
  })

  it("deletes the diagnose project when duplicate conflict is abandoned via depth dialog close", async () => {
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(42)
      result.current.markDuplicateBlocked()
      result.current.setDepthDialogOpen(true)
    })

    await act(async () => {
      result.current.handleDepthDialogClose()
    })

    expect(ProjectsApi.deleteProject).toHaveBeenCalledWith(42)
    expect(onRolledBack).toHaveBeenCalledWith(42)
  })

  it("does not delete when the user closes the wizard without a duplicate conflict", async () => {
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
      result.current.markDuplicateBlocked()
      result.current.setDepthDialogOpen(false)
    })

    await act(async () => {
      result.current.handleDuplicateAcknowledge()
    })

    expect(ProjectsApi.deleteProject).toHaveBeenCalledWith(7)
    expect(onRolledBack).toHaveBeenCalledWith(7)
  })

  it("skips rollback after tools are saved successfully", async () => {
    const onRolledBack = jest.fn()
    const { result } = renderHook(() =>
      useDiagnoseProjectRollback({ onRolledBack })
    )

    act(() => {
      result.current.beginFlow(9)
      result.current.markDuplicateBlocked()
      result.current.clearDuplicateBlocked()
      result.current.setDepthDialogOpen(true)
    })

    await act(async () => {
      result.current.handleDepthDialogClose()
    })

    expect(ProjectsApi.deleteProject).not.toHaveBeenCalled()
    expect(onRolledBack).not.toHaveBeenCalled()
  })
})
