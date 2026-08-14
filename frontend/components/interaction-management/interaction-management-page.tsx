"use client"

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import { ArrowRightLeft, ChevronDown, ChevronUp, Loader2, Search } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Switch } from "@/components/ui/switch"
import { toast } from "@/components/ui/use-toast"
import { ProjectPagination } from "@/components/project-pagination"
import { cn } from "@/lib/utils"
import {
  disableInteractionEntry,
  enableInteractionEntry,
  fetchInteractionCatalog,
  groupInteractionsByCategory,
  moveCategoryToTier,
  moveInteractionToTier,
  type InteractionCategoryNode,
  type InteractionManagementEntry,
  type InteractionProfileType,
} from "@/lib/interaction-management"

const FAMILY_PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const
const INTERACTION_PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const
const INTERACTION_GRID_MAX_COLS = 5

/** Prefer even rows; max columns capped (e.g. 6 → 3×2, 8 → 4×2, 10 → 5×2). */
function interactionGridColumnCount(count: number, maxCols = INTERACTION_GRID_MAX_COLS): number {
  if (count <= 1) return 1
  if (count <= maxCols) return count

  for (let cols = maxCols; cols >= 2; cols -= 1) {
    if (count % cols === 0) return cols
  }

  let bestCols = maxCols
  let bestEmpty = maxCols
  for (let cols = maxCols; cols >= 2; cols -= 1) {
    const remainder = count % cols
    const empty = remainder === 0 ? 0 : cols - remainder
    if (empty < bestEmpty) {
      bestEmpty = empty
      bestCols = cols
    }
  }
  return bestCols
}

function CatalogTierRadios({
  name,
  tiers,
  value,
  onChange,
}: {
  name: string
  tiers: { key: string; name: string }[]
  value: string
  onChange: (tierKey: string) => void
}) {
  return (
    <div className="space-y-1.5">
      <p className="text-xs font-medium text-[#374151]">Select tier</p>
      <div
        className="flex flex-wrap gap-x-4 gap-y-1.5"
        role="radiogroup"
        aria-label="Select tier"
      >
        {tiers.map((tier) => {
          const id = `${name}-${tier.key}`
          return (
            <label
              key={tier.key}
              htmlFor={id}
              className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[#374151]"
            >
              <input
                type="radio"
                id={id}
                name={name}
                value={tier.key}
                checked={value === tier.key}
                onChange={() => onChange(tier.key)}
                className="h-3.5 w-3.5 border-gray-300 text-[#198754] accent-[#198754]"
              />
              {tier.name}
            </label>
          )
        })}
      </div>
    </div>
  )
}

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
}: CategoryRowProps) {
  const [interactionPage, setInteractionPage] = useState(1)
  const [interactionPageSize, setInteractionPageSize] = useState<number>(20)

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

  const gridColumnCount = interactionGridColumnCount(pagedInteractions.length)

  return (
    <div className="border-b border-[#E5E7EB] last:border-b-0">
      <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5">
        <button
          type="button"
          className="min-w-0 flex-1 text-left hover:opacity-90"
          onClick={onToggle}
          aria-expanded={expanded}
        >
          <div className="text-sm font-semibold text-[#202124]">{category.category}</div>
        </button>

        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
          {showTierSwitch ? (
            <div
              className="flex flex-wrap items-center gap-x-3 gap-y-1.5"
              onClick={(e) => e.stopPropagation()}
              onKeyDown={(e) => e.stopPropagation()}
            >
              <span className="shrink-0 text-xs font-medium text-[#5F6368]">
                Move family to:
              </span>
              <div
                className="flex flex-wrap items-center gap-x-3 gap-y-1.5"
                role="group"
                aria-label={`Move ${category.category} family to a tier`}
              >
                {tiers.map((tier) => {
                  const checked = tier.key === currentTierKey
                  return (
                    <label
                      key={tier.key}
                      className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[#374151]"
                    >
                      <Checkbox
                        checked={checked}
                        onCheckedChange={(value) => {
                          if (value === true && !checked) {
                            onMoveCategoryTier(category, tier.key)
                          }
                        }}
                        className="h-4 w-4 rounded-[3px] border-[#D1D5DB] data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754] data-[state=checked]:text-white"
                        aria-label={`Move family to ${tier.name}`}
                      />
                      {tier.name}
                    </label>
                  )
                })}
              </div>
            </div>
          ) : null}

          <Badge
            variant="outline"
            size="sm"
            className="rounded-full border-green-600 bg-white text-green-700"
          >
            {category.active_count} enabled
          </Badge>

          <button
            type="button"
            onClick={onToggle}
            aria-label={expanded ? "Collapse category" : "Expand category"}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[#5F6368] hover:bg-[#F3F4F6] hover:text-[#202124]"
          >
            {expanded ? (
              <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
            ) : (
              <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
            )}
          </button>
        </div>
      </div>

      {expanded ? (
        <div className="border-t border-[#F3F4F6] bg-[#FAFBFC]">
          {interactionTotal === 0 ? (
            <p className="px-4 py-3 pl-11 text-sm text-muted-foreground">
              No interactions in this category.
            </p>
          ) : (
            <>
              <div
                className="grid gap-px border-b border-[#E5E7EB] bg-[#E5E7EB]"
                style={{
                  gridTemplateColumns: `repeat(${gridColumnCount}, minmax(0, 1fr))`,
                }}
              >
                {pagedInteractions.map((item) => (
                  <div
                    key={item.id}
                    className="flex min-w-0 items-center gap-2 bg-white px-3 py-3"
                  >
                    <div className="min-w-0 flex-1 truncate text-sm font-medium text-[#202124]">
                      {item.name}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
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
                              className="h-7 w-7 shrink-0 p-0 text-muted-foreground hover:text-foreground"
                              aria-label={`Move ${item.name} to another tier`}
                              title="Move to another tier"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <ArrowRightLeft className="h-3.5 w-3.5" />
                            </Button>
                          }
                        />
                      ) : null}
                      <Badge
                        variant="outline"
                        size="sm"
                        className={cn(
                          "rounded-full bg-white px-2",
                          item.is_active
                            ? "border-green-600 text-green-700"
                            : "border-[#D1D5DB] text-[#6B7280]"
                        )}
                      >
                        {item.is_active ? "Enabled" : "Disabled"}
                      </Badge>
                      <Switch
                        checked={item.is_active}
                        onCheckedChange={() => onToggleActive(item)}
                        aria-label={`${item.is_active ? "Disable" : "Enable"} ${item.name}`}
                        className="data-[state=checked]:bg-green-600"
                      />
                    </div>
                  </div>
                ))}
              </div>
              {interactionTotal > interactionPageSize ? (
                <div className="border-t border-[#E5E7EB] bg-white px-4 py-3">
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
  const [tiers, setTiers] = useState<{ key: string; name: string }[]>([
    { key: "tier_1", name: "Tier 1" },
    { key: "tier_2", name: "Tier 2" },
    { key: "tier_3", name: "Tier 3" },
    { key: "not_applicable", name: "Non Relevant" },
  ])
  const [profileLabel, setProfileLabel] = useState("Default")
  const [interactions, setInteractions] = useState<InteractionManagementEntry[]>([])
  const [catalogCategories, setCatalogCategories] = useState<InteractionCategoryNode[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [search, setSearch] = useState("")
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(() => new Set())
  const [familyPage, setFamilyPage] = useState(1)
  const [familyPageSize, setFamilyPageSize] = useState(10)

  const loadCatalog = useCallback(async () => {
    setIsLoading(true)
    try {
      const catalog = await fetchInteractionCatalog({
        profileType,
        tierKey: profileType === "domain" ? tierKey : undefined,
      })
      if (catalog.tiers?.length) setTiers(catalog.tiers)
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
          result.message
            ? result.message
            : `Moved ${result.moved} interaction(s) in ${category.category} to ${nextLabel}.`,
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

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-base font-semibold text-[#202124]">Interaction catalog</p>
            <p className="mt-0.5 text-sm text-[#6B7280]">
              Choose which catalog to manage.
            </p>
          </div>
          <div className="relative w-full sm:max-w-xs sm:shrink-0">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
            <Input
              className="h-10 rounded-md border-[#E5E7EB] pl-9 text-sm"
              placeholder="Search categories or interactions..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
        <RadioGroup
          value={profileType}
          onValueChange={(value) => setProfileType(value as InteractionProfileType)}
          className="grid grid-cols-1 gap-3 sm:grid-cols-2"
        >
          <label
            htmlFor="profile-default"
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
              profileType === "default"
                ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                : "border-[#E5E7EB] hover:border-[#198754]/40"
            )}
          >
            <RadioGroupItem
              value="default"
              id="profile-default"
              className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
            />
            <div className="min-w-0 text-left">
              <div className="text-sm font-semibold text-[#202124]">Default</div>
              <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                Shared baseline for Default audits. Enable/disable here never changes Tier
                catalogs.
              </p>
            </div>
          </label>
          <div
            role="button"
            tabIndex={0}
            onClick={() => {
              if (profileType !== "domain") setProfileType("domain")
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault()
                if (profileType !== "domain") setProfileType("domain")
              }
            }}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 text-left transition-all",
              profileType === "domain"
                ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                : "border-[#E5E7EB] hover:border-[#198754]/40"
            )}
          >
            <RadioGroupItem
              value="domain"
              id="profile-tier"
              className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
              onClick={(e) => e.stopPropagation()}
            />
            <div className="min-w-0 flex-1 space-y-3">
              <div>
                <div className="text-sm font-semibold text-[#202124]">Tier-based</div>
                <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                  Split interactions across tiers. Enable/disable and tier switches here never
                  change the Default catalog.
                </p>
              </div>
              {profileType === "domain" ? (
                <div
                  onClick={(e) => e.stopPropagation()}
                  onKeyDown={(e) => e.stopPropagation()}
                >
                  <CatalogTierRadios
                    name="settings-catalog-tier"
                    tiers={tiers}
                    value={tierKey}
                    onChange={setTierKey}
                  />
                </div>
              ) : null}
            </div>
          </div>
        </RadioGroup>
        {profileType === "domain" ? (
          <p className="text-xs text-[#6B7280]">
            Viewing{" "}
            <span className="font-medium text-[#202124]">
              {tiers.find((t) => t.key === tierKey)?.name || tierKey}
            </span>
            . Use <span className="font-medium text-[#202124]">Move family</span> on a category
            row to bulk-move interactions, or <span className="font-medium text-[#202124]">Move</span>{" "}
            on an individual interaction.
          </p>
        ) : (
          <p className="text-xs text-[#6B7280]">
            Enable/disable on Default only affects Default audits. Tier-based audits use their own
            catalogs.
          </p>
        )}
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
                  : `No interactions configured for ${profileLabel} yet.`}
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
                />
              ))
            )}
          </div>
          {filteredCategories.length > familyPageSize ? (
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
    </div>
  )
}
