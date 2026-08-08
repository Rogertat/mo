"use client"

import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import type {
  InteractionEntryInput,
  InteractionManagementEntry,
  InteractionPlatform,
  InteractionProfileType,
  InteractionScanTypes,
} from "@/lib/interaction-management"
import {
  DEFAULT_PLATFORMS,
  DEFAULT_SCAN_TYPES,
  PLATFORM_LABELS,
} from "@/lib/interaction-management"

type InteractionFormDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  mode: "create" | "edit"
  profileType: InteractionProfileType
  domainKey: string
  tierKey: string
  existingKeys: readonly string[]
  initial?: InteractionManagementEntry | null
  categoryOptions: readonly string[]
  onSubmit: (payload: InteractionEntryInput) => Promise<void>
}>

function slugify(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/(?:^_+|_+$)/g, "")
}

type FormState = {
  interaction_key: string
  name: string
  category: string
  description: string
  scan_types: InteractionScanTypes
  platforms: InteractionPlatform[]
  is_active: boolean
}

function emptyForm(): FormState {
  return {
    interaction_key: "",
    name: "",
    category: "",
    description: "",
    scan_types: { ...DEFAULT_SCAN_TYPES },
    platforms: [...DEFAULT_PLATFORMS],
    is_active: true,
  }
}

function fromEntry(entry: InteractionManagementEntry): FormState {
  return {
    interaction_key: entry.interaction_key,
    name: entry.name,
    category: entry.category ?? "",
    description: entry.description ?? "",
    scan_types: { ...entry.scan_types },
    platforms: [...entry.platforms],
    is_active: entry.is_active,
  }
}

export function InteractionFormDialog({
  open,
  onOpenChange,
  mode,
  profileType,
  domainKey,
  tierKey,
  existingKeys,
  initial,
  categoryOptions,
  onSubmit,
}: InteractionFormDialogProps) {
  const [form, setForm] = useState<FormState>(emptyForm())
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [keyManual, setKeyManual] = useState(false)

  useEffect(() => {
    if (!open) return
    if (mode === "edit" && initial) {
      setForm(fromEntry(initial))
      setKeyManual(true)
    } else {
      setForm(emptyForm())
      setKeyManual(false)
    }
    setErrors({})
  }, [open, mode, initial])

  const title = mode === "edit" ? "Edit Interaction" : "Add Interaction"

  const sortedCategories = useMemo(
    () => [...categoryOptions].sort((a, b) => a.localeCompare(b)),
    [categoryOptions]
  )

  const togglePlatform = (platform: InteractionPlatform, checked: boolean) => {
    setForm((prev) => {
      const next = checked
        ? [...new Set([...prev.platforms, platform])]
        : prev.platforms.filter((item) => item !== platform)
      return { ...prev, platforms: next as InteractionPlatform[] }
    })
  }

  const validate = (): boolean => {
    const next: Record<string, string> = {}
    if (!form.name.trim()) next.name = "Name is required"
    if (mode === "create") {
      const key = form.interaction_key.trim() ?? slugify(form.name)
      if (!key) next.interaction_key = "Key is required"
      else if (existingKeys.includes(key)) next.interaction_key = "Key already exists"
    }
    if (form.platforms.length === 0) next.platforms = "Select at least one platform"
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const handleSubmit = async () => {
    if (!validate()) return
    setIsSubmitting(true)
    try {
      const key =
        mode === "edit"
          ? form.interaction_key
          : form.interaction_key.trim() ?? slugify(form.name)
      await onSubmit({
        interaction_key: key,
        name: form.name.trim(),
        category: form.category.trim() || null,
        category_key: form.category.trim() ? slugify(form.category) : null,
        scan_types: form.scan_types,
        platforms: form.platforms,
        is_active: form.is_active,
        description: form.description.trim() || null,
        profile_type: profileType,
        domain_key: profileType === "domain" ? domainKey : undefined,
        tier_key: profileType === "domain" ? tierKey : undefined,
      })
      onOpenChange(false)
    } catch {
      // Parent surfaces toast; keep dialog open for correction.
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            Configure how this interaction applies across Page Scan, Deep Scan, and Tag Scan.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-2">
            <Label htmlFor="interaction-name">Interaction Name</Label>
            <Input
              id="interaction-name"
              value={form.name}
              onChange={(e) => {
                const name = e.target.value
                setForm((prev) => ({
                  ...prev,
                  name,
                  interaction_key:
                    mode === "create" && !keyManual ? slugify(name) : prev.interaction_key,
                }))
              }}
              placeholder="e.g. Button Click"
            />
            {errors.name ? <p className="text-xs text-destructive">{errors.name}</p> : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="interaction-key">Key</Label>
            <Input
              id="interaction-key"
              value={form.interaction_key}
              disabled={mode === "edit"}
              className="font-mono text-sm"
              onChange={(e) => {
                setKeyManual(true)
                setForm((prev) => ({ ...prev, interaction_key: slugify(e.target.value) }))
              }}
              placeholder="button_click"
            />
            {errors.interaction_key ? (
              <p className="text-xs text-destructive">{errors.interaction_key}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="interaction-category">Category</Label>
            <Input
              id="interaction-category"
              list="interaction-category-options"
              value={form.category}
              onChange={(e) => setForm((prev) => ({ ...prev, category: e.target.value }))}
              placeholder="e.g. Click Interactions"
            />
            <datalist id="interaction-category-options">
              {sortedCategories.map((category) => (
                <option key={category} value={category} />
              ))}
            </datalist>
          </div>

          <div className="space-y-2">
            <Label>Scan Types</Label>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {(
                [
                  ["page_scan", "Page Scan"],
                  ["deep_scan", "Deep Scan"],
                  ["tag_scan", "Tag Scan"],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
                >
                  <Checkbox
                    checked={form.scan_types[key]}
                    onCheckedChange={(checked) =>
                      setForm((prev) => ({
                        ...prev,
                        scan_types: { ...prev.scan_types, [key]: !!checked },
                      }))
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <Label>Platforms</Label>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {(Object.keys(PLATFORM_LABELS) as InteractionPlatform[]).map((platform) => (
                <label
                  key={platform}
                  className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
                >
                  <Checkbox
                    checked={form.platforms.includes(platform)}
                    onCheckedChange={(checked) => togglePlatform(platform, !!checked)}
                  />
                  {PLATFORM_LABELS[platform]}
                </label>
              ))}
            </div>
            {errors.platforms ? (
              <p className="text-xs text-destructive">{errors.platforms}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="interaction-description">Description</Label>
            <Textarea
              id="interaction-description"
              value={form.description}
              onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
              placeholder="Optional notes for admins"
              rows={3}
            />
          </div>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={form.is_active}
              onCheckedChange={(checked) =>
                setForm((prev) => ({ ...prev, is_active: !!checked }))
              }
            />
            Active
          </label>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            type="button"
            className="bg-green-600 hover:bg-green-700"
            disabled={isSubmitting}
            onClick={() => void handleSubmit()}
          >
            {(() => {
              if (isSubmitting) return "Saving..."
              if (mode === "edit") return "Save changes"
              return "Add interaction"
            })()}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
