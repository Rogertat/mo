"use client"

import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Eye, Plus, Trash2 } from "lucide-react"
import { cn } from "@/lib/utils"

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
    return { error: `You can add up to ${options.maxUrls} URLs only.` }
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
  /** Optional ref for scroll-into-view when the panel opens. */
  readonly panelRef?: React.Ref<HTMLDivElement>
  /** @deprecated Upload removed — kept so older call sites compile. */
  readonly uploadInputId?: string
  /** @deprecated Upload removed — use panelRef. */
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
  panelRef,
  uploadSectionRef,
}: ManualUrlEntryPanelProps) {
  const [draftUrl, setDraftUrl] = useState("")
  const [previewOpen, setPreviewOpen] = useState(false)
  const resolvedRef = panelRef ?? uploadSectionRef

  const normalizedBaseHost = useMemo(() => {
    const withScheme =
      baseUrl.startsWith("http://") || baseUrl.startsWith("https://") ? baseUrl : `https://${baseUrl}`
    try {
      return new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
    } catch {
      return ""
    }
  }, [baseUrl])

  const filledUrls = useMemo(
    () => urls.map((url) => url.trim()).filter((url) => url.length > 0),
    [urls]
  )
  const filledCount = filledUrls.length

  useEffect(() => {
    // Keep a single blank draft when parent still seeds `[""]`.
    if (urls.length === 1 && urls[0] === "") {
      setDraftUrl("")
    }
  }, [urls])

  const setError = (message: string) => {
    onErrorMessageChange?.(message)
  }

  const commitUrls = (next: string[]) => {
    const cleaned = next.map((url) => url.trim()).filter((url) => url.length > 0)
    onUrlsChange(cleaned.length > 0 ? cleaned : [""])
  }

  const handleAddUrl = () => {
    const trimmed = draftUrl.trim()
    if (!trimmed) {
      setError("Enter a URL before adding.")
      return
    }
    if (filledCount >= maxUrls) {
      setError(`You can add up to ${maxUrls} URLs only.`)
      return
    }

    const withScheme =
      trimmed.startsWith("http://") || trimmed.startsWith("https://")
        ? trimmed
        : `https://${trimmed}`

    if (!allowAnyDomain && normalizedBaseHost) {
      try {
        const host = new URL(withScheme).hostname.replace(/^www\./i, "").toLowerCase()
        if (host !== normalizedBaseHost) {
          setError(`All URLs must belong to ${normalizedBaseHost}. Found: ${host}`)
          return
        }
      } catch {
        setError(`Invalid URL: ${trimmed}`)
        return
      }
    }

    const next = [...filledUrls, withScheme]
    const deduped = Array.from(new Set(next))
    if (deduped.length > maxUrls) {
      setError(`You can add up to ${maxUrls} URLs only.`)
      return
    }
    commitUrls(deduped)
    setDraftUrl("")
    setError("")
  }

  const handleRemoveUrl = (index: number) => {
    const next = filledUrls.filter((_, i) => i !== index)
    commitUrls(next)
  }

  const handleClearAll = () => {
    commitUrls([])
    setDraftUrl("")
    setError("")
  }

  return (
    <div ref={resolvedRef} className="space-y-4">
      <div className="space-y-2">
        <Label className="text-sm font-semibold text-[#202124]">Manual URL(s)</Label>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <Input
            type="url"
            placeholder="https://example.com/page"
            value={draftUrl}
            onChange={(e) => {
              setDraftUrl(e.target.value)
              setError("")
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault()
                handleAddUrl()
              }
            }}
            className="h-10 flex-1 rounded-md border-[#E5E7EB]"
          />
          <Button
            type="button"
            variant="outline"
            onClick={handleAddUrl}
            disabled={filledCount >= maxUrls}
            className="h-10 shrink-0 rounded-md border-[#198754] bg-white px-3 text-sm font-medium text-[#198754] hover:bg-[#E9F8EF] hover:text-[#16784A]"
          >
            <Plus className="mr-1.5 h-4 w-4" />
            Add another URL
          </Button>
        </div>
        <p className="text-xs text-[#6B7280]">
          Add up to {maxUrls} pages you want to audit. ({filledCount} / {maxUrls} pages added)
        </p>
      </div>

      <div className="space-y-2">
        <p className="text-sm font-semibold text-[#202124]">
          Pages list ({filledCount}/{maxUrls})
        </p>
        <div className="overflow-hidden rounded-md border border-[#E5E7EB] bg-white">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F9FAFB]">
                <th className="w-12 px-3 py-2.5 text-xs font-semibold text-[#6B7280]">#</th>
                <th className="px-3 py-2.5 text-xs font-semibold text-[#6B7280]">Page URL</th>
                <th className="w-20 px-3 py-2.5 text-right text-xs font-semibold text-[#6B7280]">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {filledCount === 0 ? (
                <tr>
                  <td colSpan={3} className="px-3 py-8 text-center text-sm text-[#9CA3AF]">
                    No URLs added yet
                  </td>
                </tr>
              ) : (
                filledUrls.map((url, index) => (
                  <tr
                    key={`${url}-${index}`}
                    className={cn(
                      "border-b border-[#F3F4F6] last:border-b-0",
                      index % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
                    )}
                  >
                    <td className="px-3 py-2.5 text-sm text-[#6B7280]">{index + 1}</td>
                    <td className="max-w-0 truncate px-3 py-2.5 text-sm text-[#374151]" title={url}>
                      {url}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleRemoveUrl(index)}
                        className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#9CA3AF] transition-colors hover:bg-[#FFEBEE] hover:text-[#C62828]"
                        aria-label={`Remove ${url}`}
                        title="Remove URL"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-end gap-2">
          {/* <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={filledCount === 0}
            onClick={() => setPreviewOpen(true)}
            className="h-8 rounded-md border-[#198754] px-3 text-xs font-medium text-[#198754] hover:bg-[#E9F8EF]"
          >
            <Eye className="mr-1.5 h-3.5 w-3.5" />
            Preview all
          </Button> */}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={filledCount === 0}
            onClick={handleClearAll}
            className="h-8 rounded-md border-[#198754] px-3 text-xs font-medium text-[#198754] hover:bg-[#E9F8EF]"
          >
            <Trash2 className="mr-1.5 h-3.5 w-3.5" />
            Clear all
          </Button>
        </div>
      </div>

      {errorMessage ? <p className="text-sm text-red-600">{errorMessage}</p> : null}

      <Dialog open={previewOpen} onOpenChange={setPreviewOpen}>
        <DialogContent className="max-h-[80vh] max-w-lg overflow-hidden rounded-md p-0">
          <DialogHeader className="border-b border-[#E5E7EB] px-5 py-4">
            <DialogTitle className="text-base font-semibold text-[#202124]">
              Pages list ({filledCount})
            </DialogTitle>
          </DialogHeader>
          <div className="max-h-[60vh] overflow-y-auto px-5 py-3">
            {filledUrls.length === 0 ? (
              <p className="py-6 text-center text-sm text-[#9CA3AF]">No URLs added yet</p>
            ) : (
              <ol className="list-decimal space-y-2 pl-5 text-sm text-[#374151]">
                {filledUrls.map((url, index) => (
                  <li key={`${url}-preview-${index}`} className="break-all">
                    {url}
                  </li>
                ))}
              </ol>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
