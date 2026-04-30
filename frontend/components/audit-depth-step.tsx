"use client"

import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { Clock } from "lucide-react"

interface AuditDepthStepProps {
  readonly projectName?: string
  readonly onConfirm: (depth: string) => void
  readonly onCancel: () => void
  readonly isLoading?: boolean
}

export function AuditDepthStep({ projectName, onConfirm, onCancel, isLoading = false }: AuditDepthStepProps) {
  const [selectedDepth, setSelectedDepth] = useState("single")
  const [isAdminUser, setIsAdminUser] = useState<boolean>(false)

  useEffect(() => {
    try {
      const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user")
      const parsedUser = rawUser ? JSON.parse(rawUser) : null
      const role = String(parsedUser?.role || "").trim().toLowerCase()
      setIsAdminUser(role === "admin")
    } catch {
      setIsAdminUser(false)
    }
  }, [])

  useEffect(() => {
    if (isAdminUser) return
    if (["50", "100", "all"].includes(selectedDepth)) {
      setSelectedDepth("25")
    }
  }, [isAdminUser, selectedDepth])

  const handleConfirm = () => {
    if (isLoading) return // Prevent multiple clicks
    onConfirm(selectedDepth)
  }

  return (
    <div className="flex-1 bg-white p-[21.6px] overflow-y-hidden">
      <div className="max-w-2xl mx-auto">
        <div className="mb-[14.4px]">
          <div className="mb-[3.6px]">
            <h2 className="text-xl font-semibold">Select Audit Depth</h2>
          </div>
          <p className="text-sm text-muted-foreground">
            {projectName ? `Choose how many pages to audit for ${projectName}` : "Choose how many pages to audit"}
          </p>
        </div>

        <div className="py-[7.2px]">
          <RadioGroup value={selectedDepth} onValueChange={setSelectedDepth} className="space-y-[5.4px]">
            <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="single" id="depth-single" className="mt-0.5" />
              <Label htmlFor="depth-single" className="flex-1 cursor-pointer">
                <div className="font-medium text-xs leading-tight">Single Page Audit</div>
                <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Analyze only the current page</div>
                <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                  <Clock className="h-2.5 w-2.5" />
                  <span>Estimated: 30 seconds - 1 minute</span>
                </div>
              </Label>
            </div>

            <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="10" id="depth-10" className="mt-0.5" />
              <Label htmlFor="depth-10" className="flex-1 cursor-pointer">
                <div className="font-medium text-xs leading-tight">Quick Audit (10 pages)</div>
                <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Fast scan of main pages</div>
                <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                  <Clock className="h-2.5 w-2.5" />
                  <span>Estimated: 5-10 mins</span>
                </div>
              </Label>
            </div>

            <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="25" id="depth-25" className="mt-0.5" />
              <Label htmlFor="depth-25" className="flex-1 cursor-pointer">
                <div className="font-medium text-xs leading-tight">Focused Audit (25 pages)</div>
                <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Balanced scan across important sections</div>
                <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                  <Clock className="h-2.5 w-2.5" />
                  <span>Estimated: 15-20 mins</span>
                </div>
              </Label>
            </div>

            {isAdminUser && (
              <>
                <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="50" id="depth-50" className="mt-0.5" />
                  <Label htmlFor="depth-50" className="flex-1 cursor-pointer">
                    <div className="font-medium text-xs leading-tight">Standard Audit (50 pages)</div>
                    <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Comprehensive analysis of key sections</div>
                    <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                      <Clock className="h-2.5 w-2.5" />
                      <span>Estimated: 30-40 mins</span>
                    </div>
                  </Label>
                </div>

                <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="100" id="depth-100" className="mt-0.5" />
                  <Label htmlFor="depth-100" className="flex-1 cursor-pointer">
                    <div className="font-medium text-xs leading-tight">Deep Audit (100 pages)</div>
                    <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Complete site-wide analysis</div>
                    <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                      <Clock className="h-2.5 w-2.5" />
                      <span>Estimated: 60 mins</span>
                    </div>
                  </Label>
                </div>

                <div className="flex items-start space-x-[5.4px] rounded-lg border border-gray-200 p-[8px] hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="all" id="depth-all" className="mt-0.5" />
                  <Label htmlFor="depth-all" className="flex-1 cursor-pointer">
                    <div className="font-medium text-xs leading-tight">Full Audit (All pages)</div>
                    <div className="text-[10px] text-gray-500 leading-tight mt-0.5">Exhaustive audit of entire website</div>
                    <div className="flex items-center gap-[3.6px] mt-[1.8px] text-[10px] text-blue-600">
                      <Clock className="h-2.5 w-2.5" />
                      <span>Estimated: More than 1 hour (depends on website)</span>
                    </div>
                  </Label>
                </div>
              </>
            )}
          </RadioGroup>
        </div>

        <div className="flex justify-end gap-[10.8px] mt-[14.4px]">
          <Button 
            variant="outline" 
            onClick={onCancel}
            disabled={isLoading}
            className="h-[32.4px]"
          >
            Cancel
          </Button>
          <Button 
            onClick={handleConfirm} 
            disabled={isLoading}
            className="bg-[#22c55e] hover:bg-[#16a34a] text-white disabled:opacity-50 disabled:cursor-not-allowed h-[32.4px]"
          >
            {isLoading ? "Starting Audit..." : "Start Audit"}
          </Button>
        </div>
      </div>
    </div>
  )
}

