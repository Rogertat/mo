"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Upload, X, Plus, FileText } from "lucide-react"
import * as XLSX from "xlsx"
import { asString } from "@/lib/as-string"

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
      const val = asString(cell)
      if (val.length > 0) urls.push(val)
    }
  }
  return urls
}

export function normalizeManualUrlList(
  inputUrls: string[],
  options: {
    maxUrls: number
    baseUrl?: string
    allowAnyDomain?: boolean
  }
): { urls: string[] } | { error: string } {
  const normalizedBaseHost = (() => {
    const baseUrl = options.baseUrl?.trim()
    if (!baseUrl) return ""
    const withScheme =
      baseUrl.startsWith("http://") || baseUrl.startsWith("https://") ? baseUrl : `https://${baseUrl}`
    try {
      return new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
    } catch {
      return ""
    }
  })()

  const normalized = inputUrls
    .map((url) => url.trim())
    .filter((url) => url.length > 0)
    .map((url) => (url.startsWith("http://") || url.startsWith("https://") ? url : `https://${url}`))

  const deduped = Array.from(new Set(normalized))
  if (deduped.length === 0) {
    return { error: "Please provide at least one valid URL." }
  }

  if (deduped.length > options.maxUrls) {
    return { error: `You can upload up to ${options.maxUrls} URLs only.` }
  }

  for (const url of deduped) {
    try {
      const host = new URL(url).hostname.replace(/^www\./i, "").toLowerCase()
      if (!options.allowAnyDomain && normalizedBaseHost && host !== normalizedBaseHost) {
        return { error: `All URLs must belong to ${normalizedBaseHost}. Found: ${host}` }
      }
    } catch {
      return { error: `Invalid URL: ${url}` }
    }
  }

  return { urls: deduped }
}

interface ManualUrlEntryPanelProps {
  readonly baseUrl?: string
  readonly maxUrls?: number
  readonly allowAnyDomain?: boolean
  readonly urls: string[]
  readonly onUrlsChange: (urls: string[]) => void
  readonly errorMessage?: string
  readonly onErrorMessageChange?: (message: string) => void
  readonly uploadInputId?: string
  readonly uploadSectionRef?: React.Ref<HTMLDivElement>
}

export function ManualUrlEntryPanel({
  baseUrl = "",
  maxUrls = 100,
  allowAnyDomain = false,
  urls,
  onUrlsChange,
  errorMessage = "",
  onErrorMessageChange,
  uploadInputId = "manual-url-file-upload",
  uploadSectionRef,
}: ManualUrlEntryPanelProps) {
  const [bulkMode, setBulkMode] = useState(false)
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)
  const [currentPage, setCurrentPage] = useState(1)
  const urlsPerPage = 8

  const normalizedBaseHost = useMemo(() => {
    const withScheme =
      baseUrl.startsWith("http://") || baseUrl.startsWith("https://") ? baseUrl : `https://${baseUrl}`
    try {
      return new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
    } catch {
      return ""
    }
  }, [baseUrl])

  const totalPages = Math.max(1, Math.ceil(urls.length / urlsPerPage))
  const startIndex = (currentPage - 1) * urlsPerPage
  const paginatedUrls = urls.slice(startIndex, startIndex + urlsPerPage)

  useEffect(() => {
    setCurrentPage((prev) => Math.min(prev, totalPages))
  }, [totalPages])

  const setError = (message: string) => {
    onErrorMessageChange?.(message)
  }

  const handleAddUrl = () => {
    if (urls.length >= maxUrls) {
      setError(`You can upload up to ${maxUrls} URLs only.`)
      return
    }
    const nextUrls = [...urls, ""]
    onUrlsChange(nextUrls)
    setCurrentPage(Math.max(1, Math.ceil(nextUrls.length / urlsPerPage)))
  }

  const handleRemoveUrl = (index: number) => {
    const nextUrls = urls.filter((_, i) => i !== index)
    onUrlsChange(nextUrls.length > 0 ? nextUrls : [""])
    const nextTotalPages = Math.max(1, Math.ceil(Math.max(1, nextUrls.length) / urlsPerPage))
    setCurrentPage((prev) => Math.min(prev, nextTotalPages))
  }

  const handleUrlChange = (index: number, value: string) => {
    const newUrls = [...urls]
    newUrls[index] = value
    onUrlsChange(newUrls)
    setError("")

    const trimmed = value.trim()
    if (!trimmed || !normalizedBaseHost || allowAnyDomain) return
    try {
      const withScheme =
        trimmed.startsWith("http://") || trimmed.startsWith("https://")
          ? trimmed
          : `https://${trimmed}`
      const host = new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
      if (host !== normalizedBaseHost) {
        setError(`All URLs must belong to ${normalizedBaseHost}. Found: ${host}`)
      }
    } catch {
      // Ignore transient typing states; final validation still runs on confirm.
    }
  }

  const applyParsedUrls = (parsed: string[]) => {
    if (parsed.length === 0) {
      setError("No URLs found in the uploaded file.")
      return
    }
    if (parsed.length > maxUrls) {
      setError(`You can upload up to ${maxUrls} URLs only.`)
      onUrlsChange(parsed.slice(0, maxUrls))
      setCurrentPage(1)
      return
    }
    onUrlsChange(parsed)
    setCurrentPage(1)
    setError("")
  }

  const parseUploadedUrls = (content: string) => {
    const parsed = content
      .split(/[,\n]/)
      .map((url) => url.trim())
      .filter((url) => url.length > 0)
    applyParsedUrls(parsed)
  }

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploadedFile(file)
    setError("")

    const lowerName = file.name.toLowerCase()
    if (lowerName.endsWith(".xlsx") || lowerName.endsWith(".xls")) {
      const reader = new FileReader()
      reader.onload = (e) => {
        const buffer = e.target?.result
        if (!(buffer instanceof ArrayBuffer)) return
        applyParsedUrls(extractUrlsFromSpreadsheet(buffer))
      }
      reader.readAsArrayBuffer(file)
      return
    }

    const reader = new FileReader()
    reader.onload = (e) => {
      const content = asString(e.target?.result)
      parseUploadedUrls(content)
    }
    reader.readAsText(file)
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted-foreground">
        Add URLs manually or upload an Excel, CSV, or TXT file
        {normalizedBaseHost && !allowAnyDomain ? ` for ${normalizedBaseHost}` : ""} (max {maxUrls}).
      </p>

      {!bulkMode ? (
        <>
          <div>
            <Label className="text-sm font-medium mb-2 block">Manual URL list</Label>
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
                      className="flex-1"
                    />
                    {urls.length > 1 && (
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
                )
              })}
            </div>
            <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Page {currentPage} of {totalPages}
              </span>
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
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleAddUrl}
              className="mt-2 w-full"
            >
              <Plus className="h-4 w-4 mr-2" />
              Add another URL
            </Button>
          </div>

          <div ref={uploadSectionRef}>
            <Button
              type="button"
              variant="outline"
              onClick={() => setBulkMode(true)}
              className="w-full"
            >
              <Upload className="h-4 w-4 mr-2" />
              Upload from Excel / CSV
            </Button>
          </div>
        </>
      ) : (
        <>
          <div ref={uploadSectionRef}>
            <Label className="text-sm font-medium mb-2 block">Upload file with URLs</Label>
            <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-gray-400 transition-colors">
              <input
                type="file"
                id={uploadInputId}
                accept=".txt,.csv,.xlsx,.xls"
                onChange={handleFileUpload}
                className="hidden"
              />
              <label
                htmlFor={uploadInputId}
                className="cursor-pointer flex flex-col items-center gap-2"
              >
                <Upload className="h-8 w-8 text-gray-400" />
                <span className="text-sm font-medium text-gray-700">Click to upload</span>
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

          <Button type="button" variant="outline" onClick={() => setBulkMode(false)} className="w-full">
            Back to manual entry
          </Button>
        </>
      )}

      {errorMessage ? <p className="text-sm text-red-600">{errorMessage}</p> : null}
    </div>
  )
}
