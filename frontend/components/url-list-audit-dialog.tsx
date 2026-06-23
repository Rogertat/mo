"use client"

import { useEffect, useMemo, useState } from "react"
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
import { Upload, X, Plus, FileText } from "lucide-react"
import * as XLSX from "xlsx"
import { InteractionScopePicker } from "@/components/interaction-scope-picker"

function extractUrlsFromSpreadsheet(buffer: ArrayBuffer): string[] {
  const workbook = XLSX.read(buffer, { type: "array" })
  const sheetName = workbook.SheetNames[0]
  if (!sheetName) return []
  const rows = XLSX.utils.sheet_to_json<(string | number | null)[]>(workbook.Sheets[sheetName], {
    header: 1,
    defval: "",
  })
  const urls: string[] = []
  for (const row of rows) {
    if (!Array.isArray(row)) continue
    for (const cell of row) {
      const val = String(cell ?? "").trim()
      if (val.length > 0) urls.push(val)
    }
  }
  return urls
}

interface UrlListAuditDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (
    urls: string[],
    auditType?: "adobe_launch" | "aep_websdk" | "gtm",
    auditDepth?: "single" | "10" | "25" | "50" | "100" | "all",
    interactionScope?: string[]
  ) => void
  readonly baseUrl: string
  readonly maxUrls?: number
  readonly initialUrls?: string[]
  readonly readOnlyList?: boolean
  readonly auditTypeLabel?: string
  readonly allowAuditTypeSelection?: boolean
  readonly defaultAuditType?: "adobe_launch" | "aep_websdk" | "gtm"
  readonly allowedAuditTypes?: Array<"adobe_launch" | "aep_websdk" | "gtm">
  /** `initial` = first audit from production URL (dashboard); `reaudit` = prior audit URL list */
  readonly listContext?: "reaudit" | "initial"
  readonly manualEntryOnly?: boolean
  readonly allowAnyDomain?: boolean
  readonly projectId?: number
  readonly interactionScope?: string[]
  readonly onInteractionScopeChange?: (scope: string[]) => void
  /** When true, interaction scope is supplied by the parent (e.g. diagnostic dashboard). */
  readonly hideInteractionPicker?: boolean
  readonly dialogTitle?: string
}

export function UrlListAuditDialog({
  open,
  onClose,
  onConfirm,
  baseUrl,
  maxUrls = 100,
  initialUrls,
  readOnlyList = false,
  auditTypeLabel,
  allowAuditTypeSelection = false,
  defaultAuditType = "adobe_launch",
  allowedAuditTypes,
  listContext = "reaudit",
  manualEntryOnly = false,
  allowAnyDomain = false,
  projectId,
  interactionScope: interactionScopeProp,
  onInteractionScopeChange,
  hideInteractionPicker = false,
  dialogTitle = "URL List Audit",
}: UrlListAuditDialogProps) {
  const [urls, setUrls] = useState<string[]>([""])
  const [bulkMode, setBulkMode] = useState(false)
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)
  const [errorMessage, setErrorMessage] = useState("")
  const [currentPage, setCurrentPage] = useState(1)
  const [selectedAuditType, setSelectedAuditType] = useState<"adobe_launch" | "aep_websdk" | "gtm">(defaultAuditType)
  const [selectedAuditDepth, setSelectedAuditDepth] = useState<"single" | "10" | "25" | "50" | "100" | "all" | "manual_entry">("single")
  const [localInteractionScope, setLocalInteractionScope] = useState<string[]>([])
  const interactionScope = interactionScopeProp ?? localInteractionScope
  const setInteractionScope = onInteractionScopeChange ?? setLocalInteractionScope
  const urlsPerPage = 8
  const resolvedAllowedAuditTypes = useMemo<Array<"adobe_launch" | "aep_websdk" | "gtm">>(() => {
    if (Array.isArray(allowedAuditTypes) && allowedAuditTypes.length > 0) {
      return Array.from(new Set(allowedAuditTypes))
    }
    return ["adobe_launch", "aep_websdk", "gtm"]
  }, [allowedAuditTypes])

  const normalizedBaseHost = useMemo(() => {
    const withScheme = baseUrl.startsWith("http://") || baseUrl.startsWith("https://")
      ? baseUrl
      : `https://${baseUrl}`
    try {
      return new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
    } catch {
      return ""
    }
  }, [baseUrl])

  useEffect(() => {
    if (!open) return
    const seeded = (Array.isArray(initialUrls) ? initialUrls : [])
      .map((u) => String(u || "").trim())
      .filter(Boolean)
    if (seeded.length > 0) {
      setUrls(seeded.slice(0, maxUrls))
    } else {
      setUrls([""])
    }
    setErrorMessage("")
    setUploadedFile(null)
    setCurrentPage(1)
    setSelectedAuditType(
      resolvedAllowedAuditTypes.includes(defaultAuditType)
        ? defaultAuditType
        : resolvedAllowedAuditTypes[0] || "adobe_launch"
    )
    setSelectedAuditDepth(manualEntryOnly ? "manual_entry" : "single")
    if (!hideInteractionPicker) {
      setInteractionScope([])
      if (onInteractionScopeChange) {
        onInteractionScopeChange([])
      }
    }
  }, [open, maxUrls, initialUrls?.length, Array.isArray(initialUrls) ? initialUrls.join("|") : "", defaultAuditType, resolvedAllowedAuditTypes, manualEntryOnly, hideInteractionPicker, onInteractionScopeChange, setInteractionScope])

  const totalPages = Math.max(1, Math.ceil(urls.length / urlsPerPage))
  const startIndex = (currentPage - 1) * urlsPerPage
  const paginatedUrls = urls.slice(startIndex, startIndex + urlsPerPage)

  useEffect(() => {
    setCurrentPage((prev) => Math.min(prev, totalPages))
  }, [totalPages])

  const handleAddUrl = () => {
    if (urls.length >= maxUrls) {
      setErrorMessage(`You can upload up to ${maxUrls} URLs only.`)
      return
    }
    const nextUrls = [...urls, ""]
    setUrls(nextUrls)
    setCurrentPage(Math.max(1, Math.ceil(nextUrls.length / urlsPerPage)))
  }

  const handleRemoveUrl = (index: number) => {
    const nextUrls = urls.filter((_, i) => i !== index)
    setUrls(nextUrls.length > 0 ? nextUrls : [""])
    const nextTotalPages = Math.max(1, Math.ceil(Math.max(1, nextUrls.length) / urlsPerPage))
    setCurrentPage((prev) => Math.min(prev, nextTotalPages))
  }

  const handleUrlChange = (index: number, value: string) => {
    const newUrls = [...urls]
    newUrls[index] = value
    setUrls(newUrls)
    setErrorMessage("")

    const trimmed = value.trim()
    if (!trimmed || !normalizedBaseHost) return
    try {
      const withScheme =
        trimmed.startsWith("http://") || trimmed.startsWith("https://")
          ? trimmed
          : `https://${trimmed}`
      const host = new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
      if (host !== normalizedBaseHost) {
        setErrorMessage(`All URLs must belong to ${normalizedBaseHost}. Found: ${host}`)
      }
    } catch {
      // Ignore transient typing states; final validation still runs on confirm.
    }
  }

  const parseUploadedUrls = (content: string) => {
    const parsed = content
      .split(/[,\n]/)
      .map((url) => url.trim())
      .filter((url) => url.length > 0)
    if (parsed.length > maxUrls) {
      setErrorMessage(`You can upload up to ${maxUrls} URLs only.`)
      setUrls(parsed.slice(0, maxUrls))
      setCurrentPage(1)
      return
    }
    setUrls(parsed)
    setCurrentPage(1)
  }

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploadedFile(file)
    setErrorMessage("")

    const lowerName = file.name.toLowerCase()
    if (lowerName.endsWith(".xlsx") || lowerName.endsWith(".xls")) {
      const reader = new FileReader()
      reader.onload = (e) => {
        const buffer = e.target?.result
        if (!(buffer instanceof ArrayBuffer)) return
        const parsed = extractUrlsFromSpreadsheet(buffer)
        if (parsed.length === 0) {
          setErrorMessage("No URLs found in the uploaded spreadsheet.")
          return
        }
        if (parsed.length > maxUrls) {
          setErrorMessage(`You can upload up to ${maxUrls} URLs only.`)
          setUrls(parsed.slice(0, maxUrls))
          setCurrentPage(1)
          return
        }
        setUrls(parsed)
        setCurrentPage(1)
      }
      reader.readAsArrayBuffer(file)
      return
    }

    const reader = new FileReader()
    reader.onload = (e) => {
      const content = String(e.target?.result || "")
      parseUploadedUrls(content)
    }
    reader.readAsText(file)
  }

  const normalizeAndValidate = (inputUrls: string[]): string[] | null => {
    const normalized = inputUrls
      .map((url) => url.trim())
      .filter((url) => url.length > 0)
      .map((url) => (url.startsWith("http://") || url.startsWith("https://") ? url : `https://${url}`))

    const deduped = Array.from(new Set(normalized))
    if (deduped.length === 0) {
      setErrorMessage("Please provide at least one valid URL.")
      return null
    }

    if (deduped.length > maxUrls) {
      setErrorMessage(`You can upload up to ${maxUrls} URLs only.`)
      return null
    }

    for (const url of deduped) {
      try {
        const host = new URL(url).hostname.replace(/^www\./i, "").toLowerCase()
        if (!allowAnyDomain && normalizedBaseHost && host !== normalizedBaseHost) {
          setErrorMessage(`All URLs must belong to ${normalizedBaseHost}. Found: ${host}`)
          return null
        }
      } catch {
        setErrorMessage(`Invalid URL: ${url}`)
        return null
      }
    }

    return deduped
  }

  const handleConfirm = () => {
    const validUrls = normalizeAndValidate(urls)
    if (!validUrls) return

    if (interactionScope.length === 0) {
      setErrorMessage("Select at least one interaction type to diagnose.")
      return
    }

    const auditDepthForApi: "single" | "10" | "25" | "50" | "100" | "all" =
      selectedAuditDepth === "manual_entry" ? "single" : selectedAuditDepth

    let urlsToSubmit = validUrls
    if (selectedAuditDepth === "single") {
      urlsToSubmit = validUrls.slice(0, 1)
    } else if (selectedAuditDepth === "10") {
      urlsToSubmit = validUrls.slice(0, 10)
    } else if (selectedAuditDepth === "25") {
      urlsToSubmit = validUrls.slice(0, 25)
    } else if (selectedAuditDepth === "50") {
      urlsToSubmit = validUrls.slice(0, 50)
    } else if (selectedAuditDepth === "100") {
      urlsToSubmit = validUrls.slice(0, 100)
    }

    onConfirm(urlsToSubmit, selectedAuditType, auditDepthForApi, interactionScope)
    handleClose()
  }

  const handleClose = () => {
    setUrls([""])
    setBulkMode(false)
    setUploadedFile(null)
    setErrorMessage("")
    onClose()
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-lg max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{dialogTitle}</DialogTitle>
          <DialogDescription>
            {manualEntryOnly && hideInteractionPicker
              ? `Add or upload up to ${maxUrls} URLs (Excel, CSV, or TXT).`
              : readOnlyList && listContext === "initial"
              ? `Using your production URL from ${normalizedBaseHost || "the detected domain"}.`
              : readOnlyList
                ? `Using previously audited URLs from ${normalizedBaseHost || "the detected domain"}.`
                : `Add or upload up to ${maxUrls} URLs from ${normalizedBaseHost || "the detected domain"}.`}
          </DialogDescription>
          {auditTypeLabel ? (
            <p className="text-xs text-muted-foreground pt-1">
              {listContext === "initial" ? "Platform" : "Platform for audit"}:{" "}
              <span className="font-medium">{auditTypeLabel}</span>
            </p>
          ) : null}
          {allowAuditTypeSelection ? (
            <div className="pt-2">
              <Label className="text-xs text-muted-foreground mb-1 block">
                {listContext === "initial" ? "Select Platform" : "Select Platform for audit"}
              </Label>
              <select
                className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                value={selectedAuditType}
                onChange={(e) => setSelectedAuditType(e.target.value as "adobe_launch" | "aep_websdk" | "gtm")}
              >
                {resolvedAllowedAuditTypes.includes("adobe_launch") && (
                  <option value="adobe_launch">Adobe Launch</option>
                )}
                {resolvedAllowedAuditTypes.includes("aep_websdk") && (
                  <option value="aep_websdk">AEP Web SDK</option>
                )}
                {resolvedAllowedAuditTypes.includes("gtm") && (
                  <option value="gtm">Google Tag Manager (GTM)</option>
                )}
              </select>
            </div>
          ) : null}
          {!manualEntryOnly && (
            <div className="pt-2">
              <Label className="text-xs text-muted-foreground mb-1 block">Page Depth</Label>
              <select
                className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                value={selectedAuditDepth}
                onChange={(e) => {
                  const value = e.target.value as "single" | "10" | "25" | "50" | "100" | "all" | "manual_entry"
                  setSelectedAuditDepth(value)
                  if (value !== "manual_entry") {
                    setBulkMode(false)
                  }
                }}
              >
                <option value="single">Single Page Audit</option>
                <option value="10">10 Page Audit</option>
                <option value="25">25 Page Audit</option>
                <option value="50">50 Page Audit</option>
                <option value="100">100 Page Audit</option>
                <option value="all">Entire Page Audit</option>
                <option value="manual_entry">Manual URL Entry</option>
              </select>
              {selectedAuditDepth === "single" &&
                urls.filter((u) => String(u || "").trim().length > 0).length > 1 && (
                  <p className="text-xs text-muted-foreground pt-1">
                    Only the first URL in the list will be audited.
                  </p>
                )}
            </div>
          )}
        </DialogHeader>

        <div className="py-4 space-y-4">
          {!bulkMode ? (
            <>
              <div>
                <Label className="text-sm font-medium mb-2 block">
                  {selectedAuditDepth === "manual_entry" ? "Manual URL List" : "Audited URL List"}
                </Label>
                <div className="space-y-2">
                  {paginatedUrls.map((url, pageIndex) => {
                    const index = startIndex + pageIndex
                    return (
                    <div key={`manual-url-${index}`} className="flex gap-2">
                      <Input
                        type="url"
                        placeholder="https://example.com/page"
                        value={url}
                        onChange={(e) => handleUrlChange(index, e.target.value)}
                        readOnly={readOnlyList && selectedAuditDepth !== "manual_entry"}
                        disabled={readOnlyList && selectedAuditDepth !== "manual_entry"}
                        className="flex-1"
                      />
                      {urls.length > 1 && selectedAuditDepth === "manual_entry" && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          onClick={() => handleRemoveUrl(index)}
                          className="flex-shrink-0"
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      )}
                    </div>
                  )})}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>Page {currentPage} of {totalPages}</span>
                  <div className="flex gap-1">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                      disabled={currentPage <= 1}
                    >
                      Previous
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                      disabled={currentPage >= totalPages}
                    >
                      Next
                    </Button>
                  </div>
                </div>
                {selectedAuditDepth === "manual_entry" && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleAddUrl}
                    className="mt-2 w-full"
                  >
                    <Plus className="h-4 w-4 mr-2" />
                    Add Another URL
                  </Button>
                )}
              </div>

              {selectedAuditDepth === "manual_entry" && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setBulkMode(true)}
                  className="w-full"
                >
                  <Upload className="h-4 w-4 mr-2" />
                  Switch to Bulk Upload
                </Button>
              )}
            </>
          ) : (
            <>
              <div>
                <Label className="text-sm font-medium mb-2 block">
                  Upload File with URLs
                </Label>
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-gray-400 transition-colors">
                  <input
                    type="file"
                    id="url-list-file-upload"
                    accept=".txt,.csv,.xlsx,.xls"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <label
                    htmlFor="url-list-file-upload"
                    className="cursor-pointer flex flex-col items-center gap-2"
                  >
                    <Upload className="h-8 w-8 text-gray-400" />
                    <span className="text-sm font-medium text-gray-700">
                      Click to upload
                    </span>
                    <span className="text-xs text-gray-500">
                      Excel, CSV, or TXT with one URL per row (max {maxUrls})
                    </span>
                  </label>
                  {uploadedFile && (
                    <div className="mt-4 flex items-center justify-center gap-2 text-sm text-gray-600">
                      <FileText className="h-4 w-4" />
                      <span>{uploadedFile.name}</span>
                      <span className="text-gray-400">
                        ({urls.length} URL{urls.length !== 1 ? "s" : ""} found)
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setBulkMode(false)}
                className="w-full"
              >
                Cancel Bulk Upload
              </Button>
            </>
          )}

          {errorMessage && (
            <p className="text-sm text-red-600">{errorMessage}</p>
          )}

          {!hideInteractionPicker ? (
            <InteractionScopePicker
              value={interactionScope}
              onChange={setInteractionScope}
              label="Interaction types to diagnose"
            />
          ) : null}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleClose}>
            Cancel
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={interactionScope.length === 0}
            className="bg-green-600 hover:bg-green-700 disabled:opacity-50"
          >
            {manualEntryOnly ? "Start audit" : readOnlyList ? "Run Audit" : "Upload URLs & Audit"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
