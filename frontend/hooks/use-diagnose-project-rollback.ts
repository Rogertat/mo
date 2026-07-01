"use client"

import { useCallback, useRef } from "react"
import { ProjectsApi } from "@/lib/api/projects-api"

type UseDiagnoseProjectRollbackOptions = {
  /** Called after the orphan project is deleted from the backend. */
  onRolledBack?: (projectId: number) => void | Promise<void>
}

/**
 * Tracks projects created during the diagnose / smart-scan flow. When a duplicate
 * domain+tool conflict blocks progress, abandoning the flow removes the orphan project.
 */
export function useDiagnoseProjectRollback(options: UseDiagnoseProjectRollbackOptions = {}) {
  const flowProjectIdRef = useRef<number | null>(null)
  const duplicateBlockedRef = useRef(false)
  const depthDialogOpenRef = useRef(false)
  const onRolledBackRef = useRef(options.onRolledBack)
  onRolledBackRef.current = options.onRolledBack

  const beginFlow = useCallback((projectId: number) => {
    flowProjectIdRef.current = projectId
    duplicateBlockedRef.current = false
  }, [])

  const clearFlow = useCallback(() => {
    flowProjectIdRef.current = null
    duplicateBlockedRef.current = false
  }, [])

  const markDuplicateBlocked = useCallback(() => {
    if (flowProjectIdRef.current != null) {
      duplicateBlockedRef.current = true
    }
  }, [])

  const clearDuplicateBlocked = useCallback(() => {
    duplicateBlockedRef.current = false
  }, [])

  const setDepthDialogOpen = useCallback((open: boolean) => {
    depthDialogOpenRef.current = open
  }, [])

  const rollbackIfNeeded = useCallback(async (): Promise<boolean> => {
    const projectId = flowProjectIdRef.current
    if (projectId == null || !duplicateBlockedRef.current) return false

    try {
      await ProjectsApi.deleteProject(projectId)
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
    markDuplicateBlocked,
    clearDuplicateBlocked,
    setDepthDialogOpen,
    handleDuplicateAcknowledge,
    handleDepthDialogClose,
    rollbackIfNeeded,
  }
}
