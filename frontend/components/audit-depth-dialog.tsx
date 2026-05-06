"use client"

import { useState, useEffect, useMemo } from "react"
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
  readonly onConfirm: (depth: string, auditType: string) => void
  readonly projectName?: string
  readonly defaultAuditType?: "adobe_launch" | "aep_websdk" | "gtm"
  readonly allowedAuditTypes?: Array<"adobe_launch" | "aep_websdk" | "gtm">
}

export function AuditDepthDialog({ open, onClose, onConfirm, projectName, defaultAuditType, allowedAuditTypes }: AuditDepthDialogProps) {
  const [selectedDepth, setSelectedDepth] = useState("single")
  const [auditType, setAuditType] = useState<string>(defaultAuditType ?? "adobe_launch")
  const [isAdminUser, setIsAdminUser] = useState<boolean>(false)
  const resolvedAllowedAuditTypes = useMemo(
    () =>
      (Array.isArray(allowedAuditTypes) && allowedAuditTypes.length > 0)
        ? Array.from(new Set(allowedAuditTypes))
        : ["adobe_launch", "aep_websdk", "gtm"],
    [allowedAuditTypes]
  )
  const isPlatformLocked = resolvedAllowedAuditTypes.length === 1

  useEffect(() => {
    if (!open) return
    if (defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)) {
      setAuditType(defaultAuditType)
      return
    }
    setAuditType(resolvedAllowedAuditTypes[0] || "adobe_launch")
  }, [open, defaultAuditType, resolvedAllowedAuditTypes])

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
    onConfirm(selectedDepth, auditType)
    onClose()
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-md max-h-[95vh] flex flex-col">
        <DialogHeader className="flex-shrink-0 pb-2">
          <div className="flex items-center gap-2">
            <div className="p-1 bg-blue-100 rounded-lg">
              <FileSearch className="h-4.25 w-4.25 text-blue-600" />
            </div>
            <DialogTitle className="text-base">Select Audit Depth</DialogTitle>
          </div>
          <DialogDescription className="text-xs mt-1">
            {projectName ? `Choose how many pages to audit for ${projectName}` : "Choose how many pages to audit"}
          </DialogDescription>
        </DialogHeader>

        <div className="py-2.5 overflow-y-auto flex-1 min-h-0 space-y-3">
          {/* Audit type selector */}
          <div>
            <Label className="text-sm font-medium mb-1.5 block">Audit Type</Label>
            {isPlatformLocked ? (
              <div className="rounded-lg border border-gray-200 p-2.5 bg-gray-50">
                <div className="font-medium">
                  {auditType === "aep_websdk"
                    ? "AEP"
                    : auditType === "gtm"
                      ? "Google Tag Manager (GTM)"
                      : "Adobe Launch"}
                </div>
                <div className="text-sm text-gray-500">
                  {auditType === "aep_websdk"
                    ? "Validate Alloy SDK, window.alloy, config ID, XDM"
                    : auditType === "gtm"
                      ? "Validate GTM container, dataLayer, and tag firing behavior"
                      : "Validate DTM/Launch tags and rules"}
                </div>
              </div>
            ) : (
              <RadioGroup value={auditType} onValueChange={setAuditType} className="space-y-2">
                {resolvedAllowedAuditTypes.includes("adobe_launch") && (
                  <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                    <RadioGroupItem value="adobe_launch" id="audit-launch" className="mt-0.5" />
                    <Label htmlFor="audit-launch" className="flex-1 cursor-pointer">
                      <div className="font-medium">Adobe Launch</div>
                      <div className="text-sm text-gray-500">Validate DTM/Launch tags and rules</div>
                    </Label>
                  </div>
                )}
                {resolvedAllowedAuditTypes.includes("aep_websdk") && (
                  <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                    <RadioGroupItem value="aep_websdk" id="audit-aep" className="mt-0.5" />
                    <Label htmlFor="audit-aep" className="flex-1 cursor-pointer">
                      <div className="font-medium">AEP</div>
                      <div className="text-sm text-gray-500">Validate Alloy SDK, window.alloy, config ID, XDM</div>
                    </Label>
                  </div>
                )}
                {resolvedAllowedAuditTypes.includes("gtm") && (
                  <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                    <RadioGroupItem value="gtm" id="audit-gtm" className="mt-0.5" />
                    <Label htmlFor="audit-gtm" className="flex-1 cursor-pointer">
                      <div className="font-medium">Google Tag Manager (GTM)</div>
                      <div className="text-sm text-gray-500">
                        Validate GTM container, dataLayer, and tag firing behavior
                      </div>
                    </Label>
                  </div>
                )}
              </RadioGroup>
            )}
          </div>

          <Label className="text-sm font-medium mb-1.5 block">Depth</Label>
          <RadioGroup value={selectedDepth} onValueChange={setSelectedDepth} className="space-y-2">
            <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="single" id="depth-single" className="mt-0.5" />
              <Label htmlFor="depth-single" className="flex-1 cursor-pointer">
                <div className="font-medium">Single Page Audit</div>
                <div className="text-sm text-gray-500">Analyze only the current page</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 30 seconds - 1 minute</span>
                </div>
              </Label>
            </div>

            <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="10" id="depth-10" className="mt-0.5" />
              <Label htmlFor="depth-10" className="flex-1 cursor-pointer">
                <div className="font-medium">Quick Audit (10 pages)</div>
                <div className="text-sm text-gray-500">Fast scan of main pages</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 5-10 mins</span>
                </div>
              </Label>
            </div>

            <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
              <RadioGroupItem value="25" id="depth-25" className="mt-0.5" />
              <Label htmlFor="depth-25" className="flex-1 cursor-pointer">
                <div className="font-medium">Focused Audit (25 pages)</div>
                <div className="text-sm text-gray-500">Balanced scan across important sections</div>
                <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                  <Clock className="h-3 w-3" />
                  <span>Estimated: 15-20 mins</span>
                </div>
              </Label>
            </div>

            {isAdminUser && (
              <>
                <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="50" id="depth-50" className="mt-0.5" />
                  <Label htmlFor="depth-50" className="flex-1 cursor-pointer">
                    <div className="font-medium">Standard Audit (50 pages)</div>
                    <div className="text-sm text-gray-500">Comprehensive analysis of key sections</div>
                    <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                      <Clock className="h-3 w-3" />
                      <span>Estimated: 30-40 mins</span>
                    </div>
                  </Label>
                </div>

                <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="100" id="depth-100" className="mt-0.5" />
                  <Label htmlFor="depth-100" className="flex-1 cursor-pointer">
                    <div className="font-medium">Deep Audit (100 pages)</div>
                    <div className="text-sm text-gray-500">Complete site-wide analysis</div>
                    <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                      <Clock className="h-3 w-3" />
                      <span>Estimated: 60 mins</span>
                    </div>
                  </Label>
                </div>

                <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5 hover:bg-gray-50 transition-colors">
                  <RadioGroupItem value="all" id="depth-all" className="mt-0.5" />
                  <Label htmlFor="depth-all" className="flex-1 cursor-pointer">
                    <div className="font-medium">Full Audit (All pages)</div>
                    <div className="text-sm text-gray-500">Exhaustive audit of entire website</div>
                    <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                      <Clock className="h-3 w-3" />
                      <span>Estimated: More than 1 hour (depends on website)</span>
                    </div>
                  </Label>
                </div>
              </>
            )}
          </RadioGroup>
        </div>

        <DialogFooter className="flex-shrink-0 pt-2">
          <Button variant="outline" onClick={onClose} size="sm">
            Cancel
          </Button>
          <Button onClick={handleConfirm} className="bg-green-600 hover:bg-green-700" size="sm">
            Start Audit
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
