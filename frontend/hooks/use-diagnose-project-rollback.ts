"use client"

import { useCallback, useRef } from "react"
import { ProjectsApi } from "@/lib/api/projects-api"

type UseDiagnoseProjectRollbackOptions = {
  /** Called after the orphan project is deleted from the backend. */
  onRolledBack?: (projectId: number) => void | Promise<void>
}

/**
 * Tracks projects created during the diagnose / smart-scan flow. If the user
 * closes or skips the audit wizard without completing it, the orphan project is removed.
 */
export function useDiagnoseProjectRollback(options: UseDiagnoseProjectRollbackOptions = {}) {
  const flowProjectIdRef = useRef<number | null>(null)
  const flowCommittedRef = useRef(false)
  const depthDialogOpenRef = useRef(false)
  const onRolledBackRef = useRef(options.onRolledBack)
  onRolledBackRef.current = options.onRolledBack

  const beginFlow = useCallback((projectId: number) => {
    flowProjectIdRef.current = projectId
    flowCommittedRef.current = false
  }, [])

  const clearFlow = useCallback(() => {
    flowProjectIdRef.current = null
    flowCommittedRef.current = false
  }, [])

  const markFlowCommitted = useCallback(() => {
    flowCommittedRef.current = true
  }, [])

  const setDepthDialogOpen = useCallback((open: boolean) => {
    depthDialogOpenRef.current = open
  }, [])

  const rollbackIfNeeded = useCallback(async (): Promise<boolean> => {
    const projectId = flowProjectIdRef.current
    if (projectId == null || flowCommittedRef.current) return false

    try {
      const result = await ProjectsApi.deleteProject(projectId)
      if (!result.success) {
        console.warn("Failed to roll back diagnose project:", projectId)
        return false
      }
      clearFlow()
      await onRolledBackRef.current?.(projectId)
      return true
    } catch (error) {
      console.warn("Failed to roll back diagnose project:", error)
      return false
    }
  }, [clearFlow])

  const handleDuplicateAcknowledge = useCallback(() => {
    if (!depthDialogOpenRef.current) {
      void rollbackIfNeeded()
    }
  }, [rollbackIfNeeded])

  const handleDepthDialogClose = useCallback(() => {
    depthDialogOpenRef.current = false
    void rollbackIfNeeded()
  }, [rollbackIfNeeded])

  return {
    beginFlow,
    clearFlow,
    markFlowCommitted,
    setDepthDialogOpen,
    handleDuplicateAcknowledge,
    handleDepthDialogClose,
    rollbackIfNeeded,
  }
}
