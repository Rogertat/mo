"use client"

import { useState, useEffect } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Save } from "lucide-react"
import { ProjectsApi } from "@/lib/api/projects-api"
import { useToast } from "@/components/ui/use-toast"

interface EditProjectUrlsDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onSuccess: () => void
  readonly projectId: number
  readonly projectName: string
  readonly currentProdUrl?: string
  readonly currentDevUrl?: string
  readonly currentQaUrl?: string
}

/** Accept http(s) URLs or bare host/path (scheme added for parse). */
function isValidHttpUrl(raw: string): boolean {
  const trimmed = raw.trim()
  if (!trimmed) return false
  const withScheme =
    /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`
  try {
    const parsed = new URL(withScheme)
    return (
      (parsed.protocol === "http:" || parsed.protocol === "https:") &&
      Boolean(parsed.hostname)
    )
  } catch {
    return false
  }
}

export function EditProjectUrlsDialog({ 
  open, 
  onClose, 
  onSuccess,
  projectId,
  projectName,
  currentProdUrl,
  currentDevUrl,
  currentQaUrl
}: EditProjectUrlsDialogProps) {
  const { toast } = useToast()
  const [prodUrl, setProdUrl] = useState(currentProdUrl ?? "")
  const [devUrl, setDevUrl] = useState(currentDevUrl ?? "")
  const [qaUrl, setQaUrl] = useState(currentQaUrl ?? "")
  const [prodUrlError, setProdUrlError] = useState("")
  const [devUrlError, setDevUrlError] = useState("")
  const [qaUrlError, setQaUrlError] = useState("")
  const [isLoading, setIsLoading] = useState(false)

  useEffect(() => {
    if (open) {
      setProdUrl(currentProdUrl ?? "")
      setDevUrl(currentDevUrl ?? "")
      setQaUrl(currentQaUrl ?? "")
      setProdUrlError("")
      setDevUrlError("")
      setQaUrlError("")
    }
  }, [open, currentProdUrl, currentDevUrl, currentQaUrl])

  const clearFieldErrors = () => {
    setProdUrlError("")
    setDevUrlError("")
    setQaUrlError("")
  }

  const validateBeforeSave = (
    trimmedProd: string,
    trimmedDev: string,
    trimmedQa: string
  ): boolean => {
    clearFieldErrors()
    let valid = true

    if (!trimmedProd) {
      setProdUrlError("Production URL is required")
      valid = false
    } else if (!isValidHttpUrl(trimmedProd)) {
      setProdUrlError("Enter a valid URL (e.g. https://example.com)")
      valid = false
    }

    if (trimmedDev && !isValidHttpUrl(trimmedDev)) {
      setDevUrlError("Enter a valid URL (e.g. https://dev.example.com)")
      valid = false
    }

    if (trimmedQa && !isValidHttpUrl(trimmedQa)) {
      setQaUrlError("Enter a valid URL (e.g. https://qa.example.com)")
      valid = false
    }

    return valid
  }

  const handleSave = async () => {
    const trimmedProdUrl = prodUrl.trim()
    const trimmedDevUrl = devUrl.trim()
    const trimmedQaUrl = qaUrl.trim()

    if (!validateBeforeSave(trimmedProdUrl, trimmedDevUrl, trimmedQaUrl)) {
      toast({
        title: "Error",
        description: "Fix the invalid URL fields before saving.",
        variant: "destructive",
      })
      return
    }

    setIsLoading(true)
    try {
      // Always send all three so empty Dev/QA clears stored values ("" → null on backend).
      await ProjectsApi.updateProject(projectId, {
        prodUrl: trimmedProdUrl,
        devUrl: trimmedDevUrl,
        qaUrl: trimmedQaUrl,
      })
      
      toast({
        title: "Success",
        description: "Project URLs updated successfully",
      })
      
      onSuccess()
      onClose()
    } catch (error) {
      console.error("Error updating project URLs:", error)
      toast({
        title: "Error",
        description: "Failed to update project URLs. Please try again.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Edit Project URLs: {projectName}</DialogTitle>
          <DialogDescription>
            Update the environment URLs for this project
          </DialogDescription>
        </DialogHeader>

        <div className="py-4 space-y-4">
          <div>
            <Label htmlFor="prodUrl" className="text-sm font-medium mb-2 block">
              Production URL <span className="text-red-500">*</span>
            </Label>
            <Input
              id="prodUrl"
              type="url"
              placeholder="https://example.com"
              value={prodUrl}
              onChange={(e) => {
                setProdUrl(e.target.value)
                if (prodUrlError) setProdUrlError("")
              }}
              className="w-full"
              aria-invalid={Boolean(prodUrlError)}
            />
            {prodUrlError ? (
              <p className="mt-1 text-sm text-red-600">{prodUrlError}</p>
            ) : null}
          </div>

          <div>
            <Label htmlFor="devUrl" className="text-sm font-medium mb-2 block">
              Dev URL (Optional)
            </Label>
            <Input
              id="devUrl"
              type="url"
              placeholder="https://dev.example.com"
              value={devUrl}
              onChange={(e) => {
                setDevUrl(e.target.value)
                if (devUrlError) setDevUrlError("")
              }}
              className="w-full"
              aria-invalid={Boolean(devUrlError)}
            />
            {devUrlError ? (
              <p className="mt-1 text-sm text-red-600">{devUrlError}</p>
            ) : null}
          </div>

          <div>
            <Label htmlFor="qaUrl" className="text-sm font-medium mb-2 block">
              QA URL (Optional)
            </Label>
            <Input
              id="qaUrl"
              type="url"
              placeholder="https://qa.example.com"
              value={qaUrl}
              onChange={(e) => {
                setQaUrl(e.target.value)
                if (qaUrlError) setQaUrlError("")
              }}
              className="w-full"
              aria-invalid={Boolean(qaUrlError)}
            />
            {qaUrlError ? (
              <p className="mt-1 text-sm text-red-600">{qaUrlError}</p>
            ) : null}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={isLoading}>
            Cancel
          </Button>
          <Button onClick={handleSave} disabled={isLoading} className="bg-green-600 hover:bg-green-700">
            <Save className="h-4 w-4 mr-2" />
            {isLoading ? "Saving..." : "Save URLs"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
