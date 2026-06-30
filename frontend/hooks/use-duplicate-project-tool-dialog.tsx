"use client"

import { useCallback, useState } from "react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import {
  duplicateDomainToolConflictMessage,
  duplicateDomainToolExistingProjectId,
  isDuplicateDomainToolConflict,
} from "@/lib/duplicate-project-tool-error"

export function useDuplicateProjectToolDialog() {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState("")
  const [existingProjectId, setExistingProjectId] = useState<number | null>(null)

  const handleConflict = useCallback((error: unknown): boolean => {
    if (!isDuplicateDomainToolConflict(error)) return false
    setMessage(duplicateDomainToolConflictMessage(error))
    setExistingProjectId(duplicateDomainToolExistingProjectId(error))
    setOpen(true)
    return true
  }, [])

  const dialog = (
    <AlertDialog open={open} onOpenChange={setOpen}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Project already exists</AlertDialogTitle>
          <AlertDialogDescription className="space-y-2">
            <span className="block">
              A project with this domain and selected analytics tool already exists.
            </span>
            {existingProjectId ? (
              <span className="block text-sm text-muted-foreground">
                Existing project ID: {existingProjectId}
              </span>
            ) : null}
            {message ? (
              <span className="block text-sm text-muted-foreground">{message}</span>
            ) : null}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogAction onClick={() => setOpen(false)}>OK</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )

  return { handleConflict, dialog }
}
