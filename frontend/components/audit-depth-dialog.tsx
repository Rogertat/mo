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
import { FileSearch } from "lucide-react"

interface AuditDepthDialogProps {
  open: boolean
  onClose: () => void
  onConfirm: (depth: string) => void
  projectName?: string
}

export function AuditDepthDialog({ open, onClose, onConfirm, projectName }: AuditDepthDialogProps) {
  const [selectedDepth, setSelectedDepth] = useState("single")

  const handleConfirm = () => {
    onConfirm(selectedDepth)
    onClose()
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-3 mb-2">
            <div className="p-2 bg-blue-100 rounded-lg">
              <FileSearch className="h-5 w-5 text-blue-600" />
            </div>
            <DialogTitle>Select Audit Depth</DialogTitle>
          </div>
          <DialogDescription>
            {projectName ? `Choose how many pages to audit for ${projectName}` : "Choose how many pages to audit"}
          </DialogDescription>
        </DialogHeader>

        <div className="py-4">
          <RadioGroup value={selectedDepth} onValueChange={setSelectedDepth} className="space-y-3">
            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="single" id="depth-single" />
              <Label htmlFor="depth-single" className="flex-1 cursor-pointer">
                <div className="font-medium">Single Page Audit</div>
                <div className="text-sm text-gray-500">Analyze only the current page</div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="0-10" id="depth-0-10" />
              <Label htmlFor="depth-0-10" className="flex-1 cursor-pointer">
                <div className="font-medium">Quick Audit (0-10 pages)</div>
                <div className="text-sm text-gray-500">Fast scan of main pages</div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="10-50" id="depth-10-50" />
              <Label htmlFor="depth-10-50" className="flex-1 cursor-pointer">
                <div className="font-medium">Standard Audit (10-50 pages)</div>
                <div className="text-sm text-gray-500">Comprehensive analysis of key sections</div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="50+" id="depth-50-plus" />
              <Label htmlFor="depth-50-plus" className="flex-1 cursor-pointer">
                <div className="font-medium">Deep Audit (50+ pages)</div>
                <div className="text-sm text-gray-500">Complete site-wide analysis</div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="all" id="depth-all" />
              <Label htmlFor="depth-all" className="flex-1 cursor-pointer">
                <div className="font-medium">Full Audit (All pages)</div>
                <div className="text-sm text-gray-500">Exhaustive audit of entire website</div>
              </Label>
            </div>
          </RadioGroup>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={handleConfirm} className="bg-green-600 hover:bg-green-700">
            Start Audit
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
