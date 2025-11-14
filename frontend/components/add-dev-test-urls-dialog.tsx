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

interface AddDevTestUrlsDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onSuccess: () => void
  readonly projectId: number
  readonly projectName: string
  readonly currentDevUrl?: string
  readonly currentTestUrl?: string
}

export function AddDevTestUrlsDialog({ 
  open, 
  onClose, 
  onSuccess,
  projectId,
  projectName,
  currentDevUrl,
  currentTestUrl
}: AddDevTestUrlsDialogProps) {
  const { toast } = useToast()
  const [devUrl, setDevUrl] = useState(currentDevUrl ?? "")
  const [testUrl, setTestUrl] = useState(currentTestUrl ?? "")
  const [isLoading, setIsLoading] = useState(false)
  const [devUrlError, setDevUrlError] = useState<string>("")
  const [testUrlError, setTestUrlError] = useState<string>("")

  useEffect(() => {
    if (open) {
      setDevUrl(currentDevUrl ?? "")
      setTestUrl(currentTestUrl ?? "")
      setDevUrlError("")
      setTestUrlError("")
    }
  }, [open, currentDevUrl, currentTestUrl])

  // Validate URLs for duplicates within the same project
  const validateUrls = async (devUrlToCheck: string, testUrlToCheck: string): Promise<boolean> => {
    try {
      // Get the current project to check against existing URLs
      const project = await ProjectsApi.getProjectById(projectId)
      
      const normalizedDevUrl = devUrlToCheck.trim().toLowerCase()
      const normalizedTestUrl = testUrlToCheck.trim().toLowerCase()
      
      // Check if dev URL matches existing URLs in the same project
      if (normalizedDevUrl) {
        const existingDevUrl = project.project_dev_url?.toLowerCase()
        const existingTestUrl = project.project_qa_url?.toLowerCase()
        const existingProdUrl = project.project_domain_url?.toLowerCase()
        
        // Don't check against the current dev URL (when editing)
        if (normalizedDevUrl === existingDevUrl && normalizedDevUrl !== (currentDevUrl?.toLowerCase() ?? "")) {
          setDevUrlError("Dev URL already exists for this project")
          return false
        }
        
        if (normalizedDevUrl === existingTestUrl) {
          setDevUrlError("Dev URL cannot be the same as Test URL")
          return false
        }
        
        if (normalizedDevUrl === existingProdUrl) {
          setDevUrlError("Dev URL cannot be the same as Production URL")
          return false
        }
      }
      
      // Check if test URL matches existing URLs in the same project
      if (normalizedTestUrl) {
        const existingDevUrl = project.project_dev_url?.toLowerCase()
        const existingTestUrl = project.project_qa_url?.toLowerCase()
        const existingProdUrl = project.project_domain_url?.toLowerCase()
        
        // Don't check against the current test URL (when editing)
        if (normalizedTestUrl === existingTestUrl && normalizedTestUrl !== (currentTestUrl?.toLowerCase() ?? "")) {
          setTestUrlError("Test URL already exists for this project")
          return false
        }
        
        if (normalizedTestUrl === existingDevUrl) {
          setTestUrlError("Test URL cannot be the same as Dev URL")
          return false
        }
        
        if (normalizedTestUrl === existingProdUrl) {
          setTestUrlError("Test URL cannot be the same as Production URL")
          return false
        }
      }
      
      // Check if dev and test URLs are the same
      if (normalizedDevUrl && normalizedTestUrl && normalizedDevUrl === normalizedTestUrl) {
        setDevUrlError("Dev URL cannot be the same as Test URL")
        setTestUrlError("Test URL cannot be the same as Dev URL")
        return false
      }
      
      return true
    } catch (error) {
      console.error("Error validating URLs:", error)
      return true // Allow save if validation fails (backend will also validate)
    }
  }

  const handleSave = async () => {
    setDevUrlError("")
    setTestUrlError("")
    
    const trimmedDevUrl = devUrl.trim()
    const trimmedTestUrl = testUrl.trim()
    
    // Both fields are optional, but at least one should be filled
    if (!trimmedDevUrl && !trimmedTestUrl) {
      toast({
        title: "Error",
        description: "Please enter at least one URL (Dev or Test)",
        variant: "destructive",
      })
      return
    }
    
    // Validate URLs
    const isValid = await validateUrls(trimmedDevUrl, trimmedTestUrl)
    if (!isValid) {
      return
    }

    setIsLoading(true)
    try {
      const updateData: any = {}
      
      // Only include dev/test URLs if they have values
      if (trimmedDevUrl) {
        updateData.devUrl = trimmedDevUrl
      } else {
        updateData.devUrl = undefined
      }
      
      if (trimmedTestUrl) {
        updateData.qaUrl = trimmedTestUrl
      } else {
        updateData.qaUrl = undefined
      }
      
      await ProjectsApi.updateProject(projectId, updateData)
      
      toast({
        title: "Success",
        description: "Dev and Test URLs updated successfully",
      })
      
      onSuccess()
      onClose()
    } catch (error: any) {
      console.error("Error updating project URLs:", error)
      
      // Check if error is about duplicate URLs
      const errorMessage = error?.message || error?.response?.data?.detail || "Failed to update URLs"
      if (errorMessage.toLowerCase().includes("already exists") || errorMessage.toLowerCase().includes("duplicate")) {
        if (errorMessage.toLowerCase().includes("dev")) {
          setDevUrlError("Dev URL already exists for this project")
        } else if (errorMessage.toLowerCase().includes("test") || errorMessage.toLowerCase().includes("qa")) {
          setTestUrlError("Test URL already exists for this project")
        }
      } else {
        toast({
          title: "Error",
          description: errorMessage || "Failed to update project URLs. Please try again.",
          variant: "destructive",
        })
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Add/Edit Dev & Test URLs: {projectName}</DialogTitle>
          <DialogDescription>
            Add or update Dev and Test URLs for this project. Both fields are optional.
          </DialogDescription>
        </DialogHeader>

        <div className="py-4 space-y-4">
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
                setDevUrlError("")
              }}
              className={`w-full ${devUrlError ? "border-red-500" : ""}`}
            />
            {devUrlError && (
              <p className="text-sm text-red-500 mt-1">{devUrlError}</p>
            )}
          </div>

          <div>
            <Label htmlFor="testUrl" className="text-sm font-medium mb-2 block">
              Test URL (Optional)
            </Label>
            <Input
              id="testUrl"
              type="url"
              placeholder="https://test.example.com"
              value={testUrl}
              onChange={(e) => {
                setTestUrl(e.target.value)
                setTestUrlError("")
              }}
              className={`w-full ${testUrlError ? "border-red-500" : ""}`}
            />
            {testUrlError && (
              <p className="text-sm text-red-500 mt-1">{testUrlError}</p>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={isLoading}>
            Cancel
          </Button>
          <Button onClick={handleSave} disabled={isLoading} className="bg-green-600 hover:bg-green-700">
            <Save className="h-4 w-4 mr-2" />
            {isLoading ? "Saving..." : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

