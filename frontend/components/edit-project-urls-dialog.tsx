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
  const [isLoading, setIsLoading] = useState(false)

  useEffect(() => {
    if (open) {
      setProdUrl(currentProdUrl ?? "")
      setDevUrl(currentDevUrl ?? "")
      setQaUrl(currentQaUrl ?? "")
    }
  }, [open, currentProdUrl, currentDevUrl, currentQaUrl])

  const handleSave = async () => {
    if (!prodUrl.trim()) {
      toast({
        title: "Error",
        description: "Production URL is required",
        variant: "destructive",
      })
      return
    }

    setIsLoading(true)
    try {
      const updateData: any = {
        prodUrl: prodUrl.trim() || undefined,
      }
      
      // Only include dev/qa URLs if they have values
      const trimmedDevUrl = devUrl.trim()
      const trimmedQaUrl = qaUrl.trim()
      
      if (trimmedDevUrl) {
        updateData.devUrl = trimmedDevUrl
      } else {
        updateData.devUrl = undefined
      }
      
      if (trimmedQaUrl) {
        updateData.qaUrl = trimmedQaUrl
      } else {
        updateData.qaUrl = undefined
      }
      
      await ProjectsApi.updateProject(projectId, updateData)
      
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
              onChange={(e) => setProdUrl(e.target.value)}
              className="w-full"
            />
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
              onChange={(e) => setDevUrl(e.target.value)}
              className="w-full"
            />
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
              onChange={(e) => setQaUrl(e.target.value)}
              className="w-full"
            />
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

