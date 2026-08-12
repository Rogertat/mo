"use client"

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import { ArrowRightLeft, ChevronDown, ChevronRight, Layers, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { toast } from "@/components/ui/use-toast"
import { ProjectPagination } from "@/components/project-pagination"
import { InteractionFormDialog } from "@/components/interaction-management/interaction-form-dialog"
import {
  createInteractionEntry,
  deleteInteractionEntry,
  disableInteractionEntry,
  enableInteractionEntry,
  fetchInteractionCatalog,
  groupInteractionsByCategory,
  moveCategoryToTier,
  moveInteractionToTier,
  patchInteractionEntry,
  type InteractionCategoryNode,
  type InteractionEntryInput,
  type InteractionManagementEntry,
  type InteractionProfileType,
} from "@/lib/interaction-management"

const FAMILY_PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const
const INTERACTION_PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const

function TierMoveMenu({
  tiers,
  currentTierKey,
  onSelectTier,
  trigger,
  menuLabel,
}: {
  tiers: { key: string; name: string }[]
  currentTierKey: string
  onSelectTier: (tierKey: string) => void
  trigger: ReactNode
  menuLabel: string
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">
          {menuLabel}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {tiers.map((tier) => (
          <DropdownMenuItem
            key={tier.key}
            disabled={tier.key === currentTierKey}
            onClick={() => onSelectTier(tier.key)}
          >
            {tier.name}
            {tier.key === currentTierKey ? (
              <span className="ml-auto text-xs text-muted-foreground">current</span>
            ) : null}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

type CategoryRowProps = Readonly<{
  category: InteractionCategoryNode
  expanded: boolean
  showTierSwitch: boolean
  currentTierKey: string
  tiers: { key: string; name: string }[]
  onToggle: () => void
  onToggleActive: (entry: InteractionManagementEntry) => void
  onMoveTier: (entry: InteractionManagementEntry, tierKey: string) => void
  onMoveCategoryTier: (category: InteractionCategoryNode, tierKey: string) => void
  onEdit: (entry: InteractionManagementEntry) => void
  onDelete: (entry: InteractionManagementEntry) => void
}>

function CategoryRow({
  category,
  expanded,
  showTierSwitch,
  currentTierKey,
  tiers,
  onToggle,
  onToggleActive,
  onMoveTier,
  onMoveCategoryTier,
  onEdit,
  onDelete,
}: CategoryRowProps) {
  const Chevron = expanded ? ChevronDown : ChevronRight
  const [interactionPage, setInteractionPage] = useState(1)
  const [interactionPageSize, setInteractionPageSize] = useState<number>(10)

  const interactionTotal = category.interactions.length
  const interactionTotalPages = Math.max(1, Math.ceil(interactionTotal / interactionPageSize) || 1)

  useEffect(() => {
    setInteractionPage(1)
  }, [category.category_key, interactionTotal, interactionPageSize, expanded])

  useEffect(() => {
    if (interactionPage > interactionTotalPages) {
      setInteractionPage(interactionTotalPages)
    }
  }, [interactionPage, interactionTotalPages])

  const pagedInteractions = useMemo(() => {
    const start = (interactionPage - 1) * interactionPageSize
    return category.interactions.slice(start, start + interactionPageSize)
  }, [category.interactions, interactionPage, interactionPageSize])

  return (
    <div className="border-b border-[#E5E7EB] last:border-b-0">
      <div className="flex w-full items-center gap-3 px-4 py-3.5">
        <button
          type="button"
          className="flex min-w-0 flex-1 items-center gap-3 text-left hover:opacity-90"
          onClick={onToggle}
          aria-expanded={expanded}
        >
          <Chevron className="h-4 w-4 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <div className="text-sm font-semibold text-foreground">{category.category}</div>
            <span className="mt-0.5 block text-xs text-muted-foreground">
              {category.interaction_count} total
            </span>
          </div>
        </button>
        <div className="flex shrink-0 items-center gap-2">
          {showTierSwitch ? (
            <TierMoveMenu
              tiers={tiers}
              currentTierKey={currentTierKey}
              onSelectTier={(value) => onMoveCategoryTier(category, value)}
              menuLabel="Move entire family to"
              trigger={
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-8 gap-1.5 border-dashed px-2.5 text-xs"
                  aria-label={`Move entire ${category.category} family to another tier`}
                  title="Move entire family to another tier"
                  onClick={(e) => e.stopPropagation()}
                >
                  <Layers className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>Move family</span>
                  <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                </Button>
              }
            />
          ) : null}
          <Badge
            variant="outline"
            size="sm"
            className="rounded-full border-green-600 text-green-700 bg-white"
          >
            {category.active_count} enabled
          </Badge>
        </div>
      </div>

      {expanded ? (
        <div className="border-t border-[#F3F4F6] bg-white">
          {interactionTotal === 0 ? (
            <p className="px-4 py-3 pl-11 text-sm text-muted-foreground">
              No interactions in this category.
            </p>
          ) : (
            <>
              {pagedInteractions.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center gap-3 border-b border-[#F3F4F6] px-4 py-3 pl-11 last:border-b-0"
                  >
                    <div className="min-w-0 flex-1 basis-[12rem]">
                      <div className="text-sm font-medium text-foreground">{item.name}</div>
                      <code className="mt-0.5 block text-[11px] font-mono text-muted-foreground">
                        {item.interaction_key}
                      </code>
                    </div>
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {showTierSwitch ? (
                        <TierMoveMenu
                          tiers={tiers}
                          currentTierKey={currentTierKey}
                          onSelectTier={(value) => onMoveTier(item, value)}
                          menuLabel="Move interaction to"
                          trigger={
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="h-8 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
                              aria-label={`Move ${item.name} to another tier`}
                              title="Move to another tier"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <ArrowRightLeft className="h-3.5 w-3.5" />
                              Move
                            </Button>
                          }
                        />
                      ) : null}
                      <span
                        className={[
                          "text-xs font-medium",
                          item.is_active ? "text-green-700" : "text-muted-foreground",
                        ].join(" ")}
                      >
                        {item.is_active ? "Enabled" : "Disabled"}
                      </span>
                      <Switch
                        checked={item.is_active}
                        onCheckedChange={() => onToggleActive(item)}
                        aria-label={`${item.is_active ? "Disable" : "Enable"} ${item.name}`}
                        className="data-[state=checked]:bg-green-600"
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        title="Edit"
                        onClick={() => onEdit(item)}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 text-destructive hover:text-destructive"
                        title="Delete"
                        onClick={() => onDelete(item)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
              ))}
              {interactionTotal > INTERACTION_PAGE_SIZE_OPTIONS[0] || interactionTotalPages > 1 ? (
                <div className="border-t border-[#F3F4F6] px-4 py-3 pl-11">
                  <ProjectPagination
                    currentPage={interactionPage}
                    totalPages={interactionTotalPages}
                    totalCount={interactionTotal}
                    pageSize={interactionPageSize}
                    onPageChange={setInteractionPage}
                    onPageSizeChange={(size) => {
                      setInteractionPageSize(size)
                      setInteractionPage(1)
                    }}
                    pageSizeOptions={INTERACTION_PAGE_SIZE_OPTIONS}
                  />
                </div>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </div>
  )
}

export function InteractionManagementPage() {
  const [profileType, setProfileType] = useState<InteractionProfileType>("default")
  const [tierKey, setTierKey] = useState("tier_1")
  const [tiers, setTiers] = useState<{ key: string; name: string }[]>([])
  const [profileLabel, setProfileLabel] = useState("Default")
  const [interactions, setInteractions] = useState<InteractionManagementEntry[]>([])
  const [catalogCategories, setCatalogCategories] = useState<InteractionCategoryNode[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [search, setSearch] = useState("")
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(() => new Set())
  const [formOpen, setFormOpen] = useState(false)
  const [formMode, setFormMode] = useState<"create" | "edit">("create")
  const [editing, setEditing] = useState<InteractionManagementEntry | null>(null)
  const [defaultCategory, setDefaultCategory] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<InteractionManagementEntry | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)
  const [familyPage, setFamilyPage] = useState(1)
  const [familyPageSize, setFamilyPageSize] = useState(10)

  const loadCatalog = useCallback(async () => {
    setIsLoading(true)
    try {
      const catalog = await fetchInteractionCatalog({
        profileType,
        tierKey: profileType === "domain" ? tierKey : undefined,
      })
      setTiers(catalog.tiers || [])
      setProfileLabel(catalog.selected?.profile_label || "Default")
      const rows = catalog.interactions || []
      setInteractions(rows)
      setCatalogCategories(
        catalog.categories?.length ? catalog.categories : groupInteractionsByCategory(rows)
      )
      if (catalog.tiers?.length) {
        setTierKey((current) =>
          catalog.tiers.some((t) => t.key === current) ? current : catalog.tiers[0].key
        )
      }
    } catch (error) {
      toast({
        title: "Failed to load interactions",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }, [profileType, tierKey])

  useEffect(() => {
    loadCatalog().catch(() => {})
  }, [loadCatalog])

  useEffect(() => {
    setExpandedKeys(new Set())
    setSearch("")
    setFamilyPage(1)
  }, [profileType, tierKey])

  useEffect(() => {
    setFamilyPage(1)
  }, [search, familyPageSize])

  const categoryOptions = useMemo(() => {
    const set = new Set<string>()
    for (const item of interactions) {
      if (item.category) set.add(item.category)
    }
    return [...set].sort((a, b) => a.localeCompare(b))
  }, [interactions])

  const hierarchyCategories = useMemo(() => {
    if (catalogCategories.length) return catalogCategories
    return groupInteractionsByCategory(interactions)
  }, [catalogCategories, interactions])

  const filteredCategories = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return hierarchyCategories

    return hierarchyCategories
      .map((category) => {
        const categoryMatch =
          category.category.toLowerCase().includes(q) ||
          category.category_key.toLowerCase().includes(q)
        const matchingInteractions = category.interactions.filter(
          (item) =>
            item.name.toLowerCase().includes(q) ||
            item.interaction_key.toLowerCase().includes(q)
        )
        if (!categoryMatch && matchingInteractions.length === 0) return null
        if (categoryMatch) return category
        return {
          ...category,
          interactions: matchingInteractions,
          interaction_count: matchingInteractions.length,
          active_count: matchingInteractions.filter((item) => item.is_active).length,
        }
      })
      .filter((item): item is InteractionCategoryNode => item != null)
  }, [hierarchyCategories, search])

  const familyTotalPages = Math.max(1, Math.ceil(filteredCategories.length / familyPageSize) || 1)

  useEffect(() => {
    if (familyPage > familyTotalPages) {
      setFamilyPage(familyTotalPages)
    }
  }, [familyPage, familyTotalPages])

  const pagedFamilies = useMemo(() => {
    const start = (familyPage - 1) * familyPageSize
    return filteredCategories.slice(start, start + familyPageSize)
  }, [filteredCategories, familyPage, familyPageSize])

  useEffect(() => {
    const q = search.trim().toLowerCase()
    if (!q) return
    const keys = hierarchyCategories
      .filter((category) => {
        if (category.category.toLowerCase().includes(q)) return true
        if (category.category_key.toLowerCase().includes(q)) return true
        return category.interactions.some(
          (item) =>
            item.name.toLowerCase().includes(q) ||
            item.interaction_key.toLowerCase().includes(q)
        )
      })
      .map((item) => item.category_key)
    setExpandedKeys(new Set(keys))
  }, [search, hierarchyCategories])

  const toggleCategory = (categoryKey: string) => {
    setExpandedKeys((prev) => {
      const next = new Set(prev)
      if (next.has(categoryKey)) next.delete(categoryKey)
      else next.add(categoryKey)
      return next
    })
  }

  const openCreate = (categoryName?: string | null) => {
    setFormMode("create")
    setEditing(null)
    setDefaultCategory(categoryName || null)
    setFormOpen(true)
  }

  const openEdit = (entry: InteractionManagementEntry) => {
    setFormMode("edit")
    setEditing(entry)
    setDefaultCategory(null)
    setFormOpen(true)
  }

  const handleSubmit = async (payload: InteractionEntryInput) => {
    try {
      if (formMode === "edit" && editing) {
        await patchInteractionEntry(editing.id, payload)
        toast({ title: "Interaction updated" })
      } else {
        await createInteractionEntry(payload)
        toast({ title: "Interaction added" })
      }
      await loadCatalog()
    } catch (error) {
      toast({
        title: formMode === "edit" ? "Failed to update interaction" : "Failed to add interaction",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
      throw error
    }
  }

  const toggleActive = async (entry: InteractionManagementEntry) => {
    try {
      if (entry.is_active) {
        await disableInteractionEntry(entry.id)
        toast({
          title: "Interaction disabled",
          description:
            entry.profile_type === "default"
              ? "Applies to Default audits only — Tier catalogs are unchanged."
              : "Applies to this tier only — Default audits are unchanged.",
        })
      } else {
        await enableInteractionEntry(entry.id)
        toast({
          title: "Interaction enabled",
          description:
            entry.profile_type === "default"
              ? "Applies to Default audits only — Tier catalogs are unchanged."
              : "Applies to this tier only — Default audits are unchanged.",
        })
      }
      await loadCatalog()
    } catch (error) {
      toast({
        title: "Failed to update status",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    }
  }

  const handleMoveTier = async (entry: InteractionManagementEntry, nextTierKey: string) => {
    const current =
      (profileType === "domain" ? tierKey : "") ||
      entry.tier_key ||
      entry.profile_key ||
      ""
    const nextLabel = tiers.find((t) => t.key === nextTierKey)?.name || nextTierKey
    if (current === nextTierKey) {
      toast({
        title: "Already in that tier",
        description: `${entry.name} is already in ${nextLabel}.`,
      })
      return
    }
    try {
      await moveInteractionToTier(entry.id, nextTierKey)
      toast({
        title: "Tier updated",
        description: `${entry.name} moved to ${nextLabel}. Default catalog is unchanged.`,
      })
      await loadCatalog()
    } catch (error) {
      toast({
        title: "Failed to switch tier",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    }
  }

  const handleMoveCategoryTier = async (
    category: InteractionCategoryNode,
    nextTierKey: string
  ) => {
    const nextLabel = tiers.find((t) => t.key === nextTierKey)?.name || nextTierKey
    if (tierKey === nextTierKey) {
      toast({
        title: "Already in that tier",
        description: `${category.category} is already in ${nextLabel}.`,
      })
      return
    }
    try {
      const result = await moveCategoryToTier({
        categoryKey: category.category_key,
        fromTierKey: tierKey,
        tierKey: nextTierKey,
      })
      toast({
        title: "Family tier updated",
        description:
          result.message ||
          `Moved ${result.moved} interaction(s) in ${category.category} to ${nextLabel}.`,
      })
      await loadCatalog()
    } catch (error) {
      toast({
        title: "Failed to switch family tier",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setIsDeleting(true)
    try {
      await deleteInteractionEntry(deleteTarget.id)
      toast({ title: "Interaction deleted" })
      setDeleteTarget(null)
      await loadCatalog()
    } catch (error) {
      toast({
        title: "Failed to delete interaction",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsDeleting(false)
    }
  }

  const hierarchySubtitle =
    profileType === "default"
      ? "Default profile — category / interaction hierarchy"
      : `${profileLabel} — category / interaction hierarchy`

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <p className="text-sm font-mono text-muted-foreground max-w-3xl">{hierarchySubtitle}</p>
        <Button
          type="button"
          className="bg-green-600 hover:bg-green-700 shrink-0"
          onClick={() => openCreate(null)}
        >
          <Plus className="h-4 w-4 mr-2" />
          Add interaction
        </Button>
      </div>

      <div className="rounded-lg border bg-card p-4 space-y-4">
        <div>
          <Label className="text-sm font-semibold">Profile Type</Label>
          <RadioGroup
            value={profileType}
            onValueChange={(value) => setProfileType(value as InteractionProfileType)}
            className="mt-3 grid gap-3 sm:grid-cols-2"
          >
            <label className="flex items-start gap-3 rounded-md border px-3 py-3 cursor-pointer hover:bg-muted/40">
              <RadioGroupItem value="default" id="profile-default" className="mt-0.5" />
              <div>
                <div className="text-sm font-medium">Default</div>
                <p className="text-xs text-muted-foreground">
                  Shared baseline for Default audits. Enable/disable here never changes Tier
                  catalogs.
                </p>
              </div>
            </label>
            <label className="flex items-start gap-3 rounded-md border px-3 py-3 cursor-pointer hover:bg-muted/40">
              <RadioGroupItem value="domain" id="profile-tier" className="mt-0.5" />
              <div>
                <div className="text-sm font-medium">Tier</div>
                <p className="text-xs text-muted-foreground">
                  Split interactions across Tier 1 / 2 / 3 / Not Applicable. Enable/disable and
                  tier switches here never change the Default catalog.
                </p>
              </div>
            </label>
          </RadioGroup>
        </div>

        {profileType === "domain" ? (
          <div className="space-y-3 max-w-md">
            <div className="space-y-2">
              <Label>Tier Classification</Label>
              <Select value={tierKey} onValueChange={setTierKey}>
                <SelectTrigger>
                  <SelectValue placeholder="Select tier" />
                </SelectTrigger>
                <SelectContent>
                  {tiers.map((tier) => (
                    <SelectItem key={tier.key} value={tier.key}>
                      {tier.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <p className="text-xs text-muted-foreground">
              Viewing{" "}
              <span className="font-medium text-foreground">
                {tiers.find((t) => t.key === tierKey)?.name || tierKey}
              </span>
              . Use <span className="font-medium text-foreground">Move family</span> on a category
              row to bulk-move interactions, or <span className="font-medium text-foreground">Move</span>{" "}
              on an individual interaction.
            </p>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground max-w-2xl">
            Enable/disable on Default only affects Default audits. Tier-based audits use their own
            catalogs.
          </p>
        )}
      </div>

      <div className="relative w-full max-w-xl">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          className="pl-9"
          placeholder="Search categories or interactions..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-12 text-sm text-muted-foreground shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading interactions...
        </div>
      ) : (
        <div className="space-y-3">
          <div className="overflow-hidden rounded-lg border border-[#D1D5DB] bg-white">
            {filteredCategories.length === 0 ? (
              <div className="px-4 py-12 text-center text-sm text-muted-foreground">
                {profileType === "default"
                  ? "No categories match your search."
                  : `No interactions configured for ${profileLabel} yet. Click Add interaction to get started.`}
              </div>
            ) : (
              pagedFamilies.map((category) => (
                <CategoryRow
                  key={category.category_key}
                  category={category}
                  expanded={expandedKeys.has(category.category_key)}
                  showTierSwitch={profileType === "domain"}
                  currentTierKey={tierKey}
                  tiers={tiers}
                  onToggle={() => toggleCategory(category.category_key)}
                  onToggleActive={(entry) => void toggleActive(entry)}
                  onMoveTier={(entry, next) => void handleMoveTier(entry, next)}
                  onMoveCategoryTier={(cat, next) => void handleMoveCategoryTier(cat, next)}
                  onEdit={openEdit}
                  onDelete={setDeleteTarget}
                />
              ))
            )}
          </div>
          {filteredCategories.length > 0 ? (
            <div className="rounded-lg border border-[#D1D5DB] bg-white px-4 py-3">
              <ProjectPagination
                currentPage={familyPage}
                totalPages={familyTotalPages}
                totalCount={filteredCategories.length}
                pageSize={familyPageSize}
                onPageChange={setFamilyPage}
                onPageSizeChange={(size) => {
                  setFamilyPageSize(size)
                  setFamilyPage(1)
                }}
                pageSizeOptions={FAMILY_PAGE_SIZE_OPTIONS}
              />
            </div>
          ) : null}
        </div>
      )}

      <InteractionFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        mode={formMode}
        profileType={profileType}
        tierKey={tierKey}
        existingKeys={interactions.map((item) => item.interaction_key)}
        initial={editing}
        categoryOptions={categoryOptions}
        defaultCategory={formMode === "create" ? defaultCategory : null}
        onSubmit={handleSubmit}
      />

      <AlertDialog
        open={!!deleteTarget}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete interaction?</AlertDialogTitle>
            <AlertDialogDescription>
              This permanently removes{" "}
              <span className="font-medium text-foreground">
                {deleteTarget?.name || "this interaction"}
              </span>{" "}
              from the {profileLabel} profile. You can add it again later if needed.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={isDeleting}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              disabled={isDeleting}
              onClick={(e) => {
                e.preventDefault()
                void confirmDelete()
              }}
            >
              {isDeleting ? "Deleting..." : "Delete"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
