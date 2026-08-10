"use client"

import { useState } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { FolderOpen } from "lucide-react"

interface Project {
  id: number
  title?: string
  project_name?: string
  project_url?: string
  project_analytics_tool?: string
  project_platform?: string
}

type ProjectSelectionDialogProps = Readonly<{
  open: boolean
  onClose: () => void
  onConfirm: (project: Project) => void
  projects: Project[]
}>

export function ProjectSelectionDialog({ open, onClose, onConfirm, projects }: ProjectSelectionDialogProps) {
  const [selectedProjectId, setSelectedProjectId] = useState<string>("")

  const handleConfirm = () => {
    const project = projects.find(p => p.id.toString() === selectedProjectId)
    if (project) {
      onConfirm(project)
      onClose()
    }
  }

  const handleCancel = () => {
    setSelectedProjectId("")
    onClose()
  }

  return (
    <Dialog open={open} onOpenChange={handleCancel}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-3 mb-2">
            <div className="p-2 bg-blue-100 rounded-lg">
              <FolderOpen className="h-5 w-5 text-blue-600" />
            </div>
            <DialogTitle>Select Project</DialogTitle>
          </div>
          <DialogDescription>
            Choose a project to run the analytics audit on
          </DialogDescription>
        </DialogHeader>

        <div className="py-4">
          <RadioGroup value={selectedProjectId} onValueChange={setSelectedProjectId} className="space-y-3">
            {projects.map((project) => (
              <div key={project.id} className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
                <RadioGroupItem value={project.id.toString()} id={`project-${project.id}`} />
                <Label htmlFor={`project-${project.id}`} className="flex-1 cursor-pointer">
                  <div className="space-y-1">
                    <div className="font-medium text-gray-900">
                      {project.title ?? project.project_name ?? `Project ${project.id}`}
                    </div>
                    <div className="text-sm text-gray-500">
                      {project.project_url && (
                        <div>URL: {project.project_url}</div>
                      )}
                      {project.project_analytics_tool && (
                        <div>Analytics: {project.project_analytics_tool}</div>
                      )}
                      {project.project_platform && (
                        <div>Platform: {project.project_platform}</div>
                      )}
                    </div>
                  </div>
                </Label>
              </div>
            ))}
          </RadioGroup>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleCancel}>
            Cancel
          </Button>
          <Button 
            onClick={handleConfirm} 
            disabled={!selectedProjectId}
            className="bg-green-600 hover:bg-green-700"
          >
            Continue to Audit Depth
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
