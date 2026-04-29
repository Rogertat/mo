"use client"

import { useMemo, useState } from "react"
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

interface UrlListAuditDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (urls: string[]) => void
  readonly baseUrl: string
  readonly maxUrls?: number
}

export function UrlListAuditDialog({
  open,
  onClose,
  onConfirm,
  baseUrl,
  maxUrls = 25,
}: UrlListAuditDialogProps) {
  const [urls, setUrls] = useState<string[]>([""])
  const [bulkMode, setBulkMode] = useState(false)
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)
  const [errorMessage, setErrorMessage] = useState("")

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

  const handleAddUrl = () => {
    if (urls.length >= maxUrls) {
      setErrorMessage(`You can upload up to ${maxUrls} URLs only.`)
      return
    }
    setUrls([...urls, ""])
  }

  const handleRemoveUrl = (index: number) => {
    setUrls(urls.filter((_, i) => i !== index))
  }

  const handleUrlChange = (index: number, value: string) => {
    const newUrls = [...urls]
    newUrls[index] = value
    setUrls(newUrls)
    setErrorMessage("")
  }

  const parseUploadedUrls = (content: string) => {
    const parsed = content
      .split(/[,\n]/)
      .map((url) => url.trim())
      .filter((url) => url.length > 0)
    setUrls(parsed)
  }

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploadedFile(file)
    setErrorMessage("")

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
        if (normalizedBaseHost && host !== normalizedBaseHost) {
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
    onConfirm(validUrls)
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
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>URL List Audit</DialogTitle>
          <DialogDescription>
            Add or upload up to {maxUrls} URLs from {normalizedBaseHost || "the detected domain"}.
          </DialogDescription>
        </DialogHeader>

        <div className="py-4 space-y-4">
          {!bulkMode ? (
            <>
              <div>
                <Label className="text-sm font-medium mb-2 block">Add URLs individually</Label>
                <div className="space-y-2">
                  {urls.map((url, index) => (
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
                  ))}
                </div>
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
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setBulkMode(true)}
                className="w-full"
              >
                <Upload className="h-4 w-4 mr-2" />
                Switch to Bulk Upload
              </Button>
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
                    accept=".txt,.csv"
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
                      TXT or CSV with one URL per line (max {maxUrls})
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
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleClose}>
            Cancel
          </Button>
          <Button onClick={handleConfirm} className="bg-green-600 hover:bg-green-700">
            Upload URLs & Audit
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
