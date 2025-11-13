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
import { FileSearch, Clock } from "lucide-react"

interface AuditDepthDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (depth: string) => void
  readonly projectName?: string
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
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 30 seconds - 1 minute</span>
                </div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="10" id="depth-10" />
              <Label htmlFor="depth-10" className="flex-1 cursor-pointer">
                <div className="font-medium">Quick Audit (10 pages)</div>
                <div className="text-sm text-gray-500">Fast scan of main pages</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 2-3 minutes</span>
                </div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="50" id="depth-50" />
              <Label htmlFor="depth-50" className="flex-1 cursor-pointer">
                <div className="font-medium">Standard Audit (50 pages)</div>
                <div className="text-sm text-gray-500">Comprehensive analysis of key sections</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 5-10 minutes</span>
                </div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="100" id="depth-100" />
              <Label htmlFor="depth-100" className="flex-1 cursor-pointer">
                <div className="font-medium">Deep Audit (100 pages)</div>
                <div className="text-sm text-gray-500">Complete site-wide analysis</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 15-20 minutes</span>
                </div>
              </Label>
            </div>

            <div className="flex items-center space-x-3 rounded-lg border border-gray-200 p-4 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="all" id="depth-all" />
              <Label htmlFor="depth-all" className="flex-1 cursor-pointer">
                <div className="font-medium">Full Audit (All pages)</div>
                <div className="text-sm text-gray-500">Exhaustive audit of entire website</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 30+ minutes (varies by site size)</span>
                </div>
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
