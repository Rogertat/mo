"use client"

import { useEffect, useMemo, useState } from "react"
import { Plus } from "lucide-react"
import { stripWrappingUnderscores } from "@/lib/safe-string"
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

export type InteractionCategoryOption = {
  key: string
  label: string
  sort_order: number
}

export type AddInteractionFilterInput = Omit<
  AuditInteractionFilterKeySpec,
  "sort_order" | "heal_issue_types"
>

type AddInteractionFilterDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  existingKeys: readonly string[]
  categoryOptions: readonly InteractionCategoryOption[]
  onConfirm: (interaction: AddInteractionFilterInput) => void
}>

const EXECUTION_PROFILES = ["light", "medium", "heavy"] as const

function emptyForm(): AddInteractionFilterInput {
  return {
    key: "",
    label: "",
    description: null,
    engine_gate: null,
    taxonomy_category_key: null,
    taxonomy_category_label: null,
    taxonomy_category_sort_order: 0,
    execution_profile: "light",
    is_active: true,
  }
}

function slugify(value: string): string {
  return stripWrappingUnderscores(
    value.trim().toLowerCase().replace(/[^a-z0-9]{1,50}/g, "_")
  )
}

export function AddInteractionFilterDialog({
  open,
  onOpenChange,
  existingKeys,
  categoryOptions,
  onConfirm,
}: AddInteractionFilterDialogProps) {
  const [form, setForm] = useState<AddInteractionFilterInput>(emptyForm())
  const [categoryMode, setCategoryMode] = useState<"existing" | "new">("existing")
  const [selectedCategoryKey, setSelectedCategoryKey] = useState<string>("")
  const [errors, setErrors] = useState<Record<string, string>>({})

  const sortedCategories = useMemo(
    () =>
      [...categoryOptions].sort(
        (a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label)
      ),
    [categoryOptions]
  )

  useEffect(() => {
    if (!open) return
    setForm(emptyForm())
    setErrors({})
    if (sortedCategories.length > 0) {
      setCategoryMode("existing")
      const first = sortedCategories[0]
      setSelectedCategoryKey(first.key)
      setForm((prev) => ({
        ...prev,
        taxonomy_category_key: first.key,
        taxonomy_category_label: first.label,
        taxonomy_category_sort_order: first.sort_order,
      }))
    } else {
      setCategoryMode("new")
      setSelectedCategoryKey("")
    }
  }, [open, sortedCategories])

  const updateForm = (patch: Partial<AddInteractionFilterInput>) => {
    setForm((prev) => ({ ...prev, ...patch }))
    setErrors((prev) => {
      const next = { ...prev }
      for (const field of Object.keys(patch)) {
        delete next[field]
      }
      return next
    })
  }

  const handleCategoryModeChange = (mode: "existing" | "new") => {
    setCategoryMode(mode)
    if (mode === "existing" && sortedCategories.length > 0) {
      const category = sortedCategories.find((item) => item.key === selectedCategoryKey) ?? sortedCategories[0]
      setSelectedCategoryKey(category.key)
      updateForm({
        taxonomy_category_key: category.key,
        taxonomy_category_label: category.label,
        taxonomy_category_sort_order: category.sort_order,
      })
      return
    }
    updateForm({
      taxonomy_category_key: "",
      taxonomy_category_label: "",
      taxonomy_category_sort_order: 0,
    })
  }

  const handleExistingCategoryChange = (categoryKey: string) => {
    setSelectedCategoryKey(categoryKey)
    const category = sortedCategories.find((item) => item.key === categoryKey)
    if (!category) return
    updateForm({
      taxonomy_category_key: category.key,
      taxonomy_category_label: category.label,
      taxonomy_category_sort_order: category.sort_order,
    })
  }

  const validate = (): boolean => {
    const nextErrors: Record<string, string> = {}
    const key = form.key.trim()
    const label = form.label.trim()

    if (!key) {
      nextErrors.key = "Key is required."
    } else if (!/^[a-z][a-z0-9_]*$/.test(key)) {
      nextErrors.key = "Use lowercase letters, numbers, and underscores (e.g. product_click)."
    } else if (existingKeys.includes(key)) {
      nextErrors.key = "This key already exists."
    }

    if (!label) {
      nextErrors.label = "Label is required."
    }

    if (categoryMode === "new") {
      const categoryLabel = (form.taxonomy_category_label || "").trim()
      const categoryKey = (form.taxonomy_category_key || "").trim()
      if (!categoryLabel) {
        nextErrors.taxonomy_category_label = "Category label is required."
      }
      if (!categoryKey) {
        nextErrors.taxonomy_category_key = "Category key is required."
      } else if (!/^[a-z][a-z0-9_]*$/.test(categoryKey)) {
        nextErrors.taxonomy_category_key = "Use lowercase letters, numbers, and underscores."
      }
    }

    setErrors(nextErrors)
    return Object.keys(nextErrors).length === 0
  }

  const handleConfirm = () => {
    if (!validate()) return

    const key = form.key.trim()
    const label = form.label.trim()
    const categoryLabel = (form.taxonomy_category_label || "").trim()
    const categoryKey = (form.taxonomy_category_key || "").trim()

    onConfirm({
      key,
      label,
      description: form.description?.trim() || null,
      engine_gate: form.engine_gate?.trim() || null,
      taxonomy_category_key: categoryKey || null,
      taxonomy_category_label: categoryLabel || null,
      taxonomy_category_sort_order: form.taxonomy_category_sort_order ?? 0,
      execution_profile: form.execution_profile?.trim() || "light",
      is_active: form.is_active,
    })
    onOpenChange(false)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <div className="rounded-lg bg-muted p-1.5">
              <Plus className="h-4 w-4" />
            </div>
            <DialogTitle>Add interaction</DialogTitle>
          </div>
          <DialogDescription>
            Define a new interaction filter key. Changes are added to the table and saved when you click
            &quot;Save filters&quot;.
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-4 py-1">
          <div className="grid gap-2">
            <Label htmlFor="interaction-key">Key</Label>
            <Input
              id="interaction-key"
              className="font-mono"
              placeholder="product_click"
              value={form.key}
              onChange={(e) => updateForm({ key: e.target.value })}
            />
            {errors.key ? <p className="text-xs text-destructive">{errors.key}</p> : null}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="interaction-label">Label</Label>
            <Input
              id="interaction-label"
              placeholder="Product click"
              value={form.label}
              onChange={(e) => updateForm({ label: e.target.value })}
            />
            {errors.label ? <p className="text-xs text-destructive">{errors.label}</p> : null}
          </div>

          <div className="grid gap-2">
            <Label>Category</Label>
            <Select
              value={categoryMode}
              onValueChange={(value: "existing" | "new") => handleCategoryModeChange(value)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="existing" disabled={sortedCategories.length === 0}>
                  Use existing category
                </SelectItem>
                <SelectItem value="new">Create new category</SelectItem>
              </SelectContent>
            </Select>

            {categoryMode === "existing" && sortedCategories.length > 0 ? (
              <Select value={selectedCategoryKey} onValueChange={handleExistingCategoryChange}>
                <SelectTrigger>
                  <SelectValue placeholder="Select category" />
                </SelectTrigger>
                <SelectContent>
                  {sortedCategories.map((category) => (
                    <SelectItem key={category.key} value={category.key}>
                      {category.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : null}

            {categoryMode === "new" ? (
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="grid gap-2">
                  <Label htmlFor="category-label">Category label</Label>
                  <Input
                    id="category-label"
                    placeholder="Click Interactions"
                    value={form.taxonomy_category_label || ""}
                    onChange={(e) => {
                      const label = e.target.value
                      const patch: Partial<AddInteractionFilterInput> = {
                        taxonomy_category_label: label,
                      }
                      if (!(form.taxonomy_category_key || "").trim()) {
                        patch.taxonomy_category_key = slugify(label)
                      }
                      updateForm(patch)
                    }}
                  />
                  {errors.taxonomy_category_label ? (
                    <p className="text-xs text-destructive">{errors.taxonomy_category_label}</p>
                  ) : null}
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="category-key">Category key</Label>
                  <Input
                    id="category-key"
                    className="font-mono"
                    placeholder="click"
                    value={form.taxonomy_category_key || ""}
                    onChange={(e) => updateForm({ taxonomy_category_key: e.target.value })}
                  />
                  {errors.taxonomy_category_key ? (
                    <p className="text-xs text-destructive">{errors.taxonomy_category_key}</p>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            <div className="grid gap-2">
              <Label htmlFor="engine-gate">Engine gate</Label>
              <Input
                id="engine-gate"
                className="font-mono"
                placeholder="cta_tracking"
                value={form.engine_gate || ""}
                onChange={(e) => updateForm({ engine_gate: e.target.value })}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="execution-profile">Execution profile</Label>
              <Select
                value={form.execution_profile || "light"}
                onValueChange={(value) => updateForm({ execution_profile: value })}
              >
                <SelectTrigger id="execution-profile">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {EXECUTION_PROFILES.map((profile) => (
                    <SelectItem key={profile} value={profile}>
                      {profile}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="grid gap-2">
            <Label htmlFor="interaction-description">Description (optional)</Label>
            <Textarea
              id="interaction-description"
              rows={2}
              placeholder="Short admin note for this interaction type"
              value={form.description || ""}
              onChange={(e) => updateForm({ description: e.target.value })}
            />
          </div>

          <div className="flex items-center gap-2">
            <Checkbox
              id="interaction-active"
              checked={form.is_active}
              onCheckedChange={(checked) => updateForm({ is_active: !!checked })}
            />
            <Label htmlFor="interaction-active" className="font-normal">
              Active (available in audit scope)
            </Label>
          </div>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="button" onClick={handleConfirm}>
            Add interaction
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
