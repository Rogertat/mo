"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { FileSearch, Clock } from "lucide-react"

interface AuditDepthStepProps {
  readonly projectName?: string
  readonly onConfirm: (depth: string) => void
  readonly onCancel: () => void
  readonly isLoading?: boolean
}

export function AuditDepthStep({ projectName, onConfirm, onCancel, isLoading = false }: AuditDepthStepProps) {
  const [selectedDepth, setSelectedDepth] = useState("single")

  const handleConfirm = () => {
    if (isLoading) return // Prevent multiple clicks
    onConfirm(selectedDepth)
  }

  return (
    <div className="flex-1 bg-white p-8 overflow-y-auto">
      <div className="max-w-2xl mx-auto">
        <div className="mb-8">
          <div className="flex items-center gap-3 mb-2">
            <div className="p-2 bg-blue-100 rounded-lg">
              <FileSearch className="h-5 w-5 text-blue-600" />
            </div>
            <h2 className="text-2xl font-semibold">Select Audit Depth</h2>
          </div>
          <p className="text-sm text-muted-foreground">
            {projectName ? `Choose how many pages to audit for ${projectName}` : "Choose how many pages to audit"}
          </p>
        </div>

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

        <div className="flex justify-end gap-3 mt-8">
          <Button 
            variant="outline" 
            onClick={onCancel}
            disabled={isLoading}
          >
            Cancel
          </Button>
          <Button 
            onClick={handleConfirm} 
            disabled={isLoading}
            className="bg-[#22c55e] hover:bg-[#16a34a] text-white disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isLoading ? "Starting Audit..." : "Start Audit"}
          </Button>
        </div>
      </div>
    </div>
  )
}

