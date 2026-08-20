"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { ChevronDown, ChevronRight, ChevronUp, Loader2, Search } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Switch } from "@/components/ui/switch"
import { toast } from "@/components/ui/use-toast"
import { ProjectPagination } from "@/components/project-pagination"
import { cn } from "@/lib/utils"
import { interactionCategoryIcon } from "@/lib/interaction-category-icon"
import { TierShieldIcon } from "@/components/ui/tier-shield-icon"
import {
  disableInteractionEntry,
  enableInteractionEntry,
  fetchInteractionCatalog,
  groupInteractionsByCategory,
  moveInteractionToTier,
  type InteractionCategoryNode,
  type InteractionManagementEntry,
  type InteractionProfileType,
} from "@/lib/interaction-management"

const INTERACTION_PAGE_SIZE_OPTIONS = [5, 10, 20, 50] as const
const INTERACTION_GRID_MAX_COLS = 5
const NON_RELEVANT_TIER_KEY = "not_applicable"

type MatrixTierMeta = {
  key: string
  name: string
  subtitle: string
  accent: string
  color: string
  chipBg: string
  chipBorder: string
  chipText: string
}

const MATRIX_TIER_META: MatrixTierMeta[] = [
  {
    key: "tier_1",
    name: "Tier 1",
    subtitle: "Critical",
    accent: "text-[#EF4444]",
    color: "#EF4444",
    chipBg: "bg-[#FEF2F2]",
    chipBorder: "border-[#FECACA]",
    chipText: "text-[#DC2626]",
  },
  {
    key: "tier_2",
    name: "Tier 2",
    subtitle: "Important",
    accent: "text-[#F59E0B]",
    color: "#F59E0B",
    chipBg: "bg-[#FFFBEB]",
    chipBorder: "border-[#FDE68A]",
    chipText: "text-[#D97706]",
  },
  {
    key: "tier_3",
    name: "Tier 3",
    subtitle: "Low",
    accent: "text-[#3B82F6]",
    color: "#3B82F6",
    chipBg: "bg-[#EFF6FF]",
    chipBorder: "border-[#BFDBFE]",
    chipText: "text-[#2563EB]",
  },
]

const MATRIX_GRID =
  "grid grid-cols-[minmax(0,1fr)_4.25rem_4.25rem_4.25rem] items-center gap-x-2 sm:grid-cols-[minmax(0,1fr)_5.25rem_5.25rem_5.25rem]"

function TierRadio({
  id,
  name,
  checked,
  color,
  label,
  onSelect,
}: {
  id: string
  name: string
  checked: boolean
  color: string
  label: string
  onSelect: () => void
}) {
  return (
    <label htmlFor={id} className="inline-flex cursor-pointer items-center justify-center">
      <input
        type="radio"
        id={id}
        name={name}
        checked={checked}
        onChange={onSelect}
        className="sr-only"
        aria-label={label}
      />
      <span
        aria-hidden
        className={cn(
          "flex h-4 w-4 items-center justify-center rounded-full border-2 bg-white transition-colors",
          checked ? "border-current" : "border-[#D1D5DB]"
        )}
        style={checked ? { color } : undefined}
      >
        {checked ? (
          <span className="h-2 w-2 rounded-full bg-current" />
        ) : null}
      </span>
    </label>
  )
}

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

function resolveEntryTierKey(entry: InteractionManagementEntry): string {
  return (entry.tier_key || entry.profile_key || "").trim().toLowerCase()
}

function matrixTierForCatalog(tiers: { key: string; name: string }[]): MatrixTierMeta[] {
  const byKey = new Map(tiers.map((tier) => [tier.key, tier.name]))
  return MATRIX_TIER_META.map((meta) => ({
    ...meta,
    name: byKey.get(meta.key) || meta.name,
  }))
}

type DefaultCategoryRowProps = Readonly<{
  category: InteractionCategoryNode
  expanded: boolean
  onToggle: () => void
  onToggleActive: (entry: InteractionManagementEntry) => void
}>

function DefaultCategoryRow({
  category,
  expanded,
  onToggle,
  onToggleActive,
}: DefaultCategoryRowProps) {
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
              <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
            ) : (
              <ChevronRight className="h-4 w-4" strokeWidth={1.75} />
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

type TierMatrixCategoryRowProps = Readonly<{
  category: InteractionCategoryNode
  expanded: boolean
  matrixTiers: MatrixTierMeta[]
  onToggle: () => void
  onMoveTier: (entry: InteractionManagementEntry, tierKey: string) => void
}>

function TierMatrixCategoryRow({
  category,
  expanded,
  matrixTiers,
  onToggle,
  onMoveTier,
}: TierMatrixCategoryRowProps) {
  const Icon = interactionCategoryIcon(category.category_key, category.category)
  const tierCounts = useMemo(() => {
    const counts: Record<string, number> = Object.fromEntries(
      matrixTiers.map((tier) => [tier.key, 0])
    )
    for (const item of category.interactions) {
      const key = resolveEntryTierKey(item)
      if (key in counts) counts[key] += 1
    }
    return counts
  }, [category.interactions, matrixTiers])

  return (
    <div className="border-b border-[#E5E7EB] last:border-b-0">
      <div className={cn(MATRIX_GRID, "px-4 py-3.5 hover:bg-[#FAFBFC]")}>
        <button
          type="button"
          className="flex min-w-0 items-center gap-2.5 text-left"
          onClick={onToggle}
          aria-expanded={expanded}
        >
          {expanded ? (
            <ChevronUp className="h-4 w-4 shrink-0 text-[#9CA3AF]" strokeWidth={1.75} />
          ) : (
            <ChevronDown className="h-4 w-4 shrink-0 text-[#9CA3AF]" strokeWidth={1.75} />
          )}
          <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#ECFDF5] text-[#198754]">
            <Icon className="h-4 w-4" strokeWidth={1.75} />
          </span>
          <span className="min-w-0 truncate text-sm font-semibold text-[#202124]">
            {category.category}
          </span>
          <Badge
            variant="outline"
            size="sm"
            className="shrink-0 rounded-full border-[#E5E7EB] bg-[#F9FAFB] font-normal text-[#6B7280]"
          >
            {category.interaction_count}{" "}
            {category.interaction_count === 1 ? "interaction" : "interactions"}
          </Badge>
        </button>

        {matrixTiers.map((tier) => (
          <div key={tier.key} className="flex justify-center">
            <span
              className={cn(
                "inline-flex min-w-[1.75rem] items-center justify-center rounded-md border px-2 py-0.5 text-xs font-semibold tabular-nums",
                tier.chipBg,
                tier.chipBorder,
                tier.chipText
              )}
            >
              {tierCounts[tier.key] ?? 0}
            </span>
          </div>
        ))}
      </div>

      {expanded ? (
        <div className="border-t border-[#F3F4F6] bg-white">
          {category.interactions.length === 0 ? (
            <p className="px-4 py-3 pl-14 text-sm text-muted-foreground">
              No interactions in this category.
            </p>
          ) : (
            category.interactions.map((item) => {
              const currentTier = resolveEntryTierKey(item)
              return (
                <div
                  key={item.id}
                  className={cn(
                    MATRIX_GRID,
                    "border-t border-[#F3F4F6] px-4 py-3.5 first:border-t-0"
                  )}
                >
                  <div className="min-w-0 pl-6 sm:pl-8">
                    <div className="truncate text-sm font-medium text-[#202124]">{item.name}</div>
                    {item.description ? (
                      <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-[#6B7280]">
                        {item.description}
                      </p>
                    ) : null}
                  </div>
                  {matrixTiers.map((tier) => (
                    <div key={tier.key} className="flex justify-center">
                      <TierRadio
                        id={`interaction-${item.id}-${tier.key}`}
                        name={`interaction-tier-${item.id}`}
                        checked={currentTier === tier.key}
                        color={tier.color}
                        label={`Assign ${item.name} to ${tier.name}`}
                        onSelect={() => onMoveTier(item, tier.key)}
                      />
                    </div>
                  ))}
                </div>
              )
            })
          )}
        </div>
      ) : null}
    </div>
  )
}

export function InteractionManagementPage() {
  const [profileType, setProfileType] = useState<InteractionProfileType>("default")
  const [tiers, setTiers] = useState<{ key: string; name: string }[]>([
    { key: "tier_1", name: "Tier 1" },
    { key: "tier_2", name: "Tier 2" },
    { key: "tier_3", name: "Tier 3" },
    { key: NON_RELEVANT_TIER_KEY, name: "Non Relevant" },
  ])
  const [profileLabel, setProfileLabel] = useState("Default")
  const [interactions, setInteractions] = useState<InteractionManagementEntry[]>([])
  const [catalogCategories, setCatalogCategories] = useState<InteractionCategoryNode[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [search, setSearch] = useState("")
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(() => new Set())

  const matrixTiers = useMemo(() => matrixTierForCatalog(tiers), [tiers])

  const loadCatalog = useCallback(async () => {
    setIsLoading(true)
    try {
      if (profileType === "default") {
        const catalog = await fetchInteractionCatalog({ profileType: "default" })
        if (catalog.tiers?.length) setTiers(catalog.tiers)
        setProfileLabel(catalog.selected?.profile_label || "Default")
        const rows = catalog.interactions || []
        setInteractions(rows)
        setCatalogCategories(
          catalog.categories?.length ? catalog.categories : groupInteractionsByCategory(rows)
        )
        return
      }

      const seed = await fetchInteractionCatalog({
        profileType: "domain",
        tierKey: "tier_1",
      })
      const nextTiers =
        seed.tiers?.length > 0
          ? seed.tiers
          : [
              { key: "tier_1", name: "Tier 1" },
              { key: "tier_2", name: "Tier 2" },
              { key: "tier_3", name: "Tier 3" },
              { key: NON_RELEVANT_TIER_KEY, name: "Non Relevant" },
            ]
      setTiers(nextTiers)
      setProfileLabel(seed.selected?.profile_label || "Tier-based")

      const catalogs = await Promise.all(
        nextTiers.map((tier) =>
          fetchInteractionCatalog({ profileType: "domain", tierKey: tier.key })
        )
      )
      const byId = new Map<number, InteractionManagementEntry>()
      for (const catalog of catalogs) {
        for (const row of catalog.interactions || []) {
          byId.set(row.id, row)
        }
      }
      const rows = [...byId.values()]
      setInteractions(rows)
      setCatalogCategories(groupInteractionsByCategory(rows))
    } catch (error) {
      toast({
        title: "Failed to load interactions",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }, [profileType])

  useEffect(() => {
    loadCatalog().catch(() => {})
  }, [loadCatalog])

  useEffect(() => {
    setExpandedKeys(new Set())
    setSearch("")
  }, [profileType])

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
            item.interaction_key.toLowerCase().includes(q) ||
            (item.description || "").toLowerCase().includes(q)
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
            item.interaction_key.toLowerCase().includes(q) ||
            (item.description || "").toLowerCase().includes(q)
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
    const current = resolveEntryTierKey(entry)
    const nextLabel =
      matrixTiers.find((t) => t.key === nextTierKey)?.name ||
      tiers.find((t) => t.key === nextTierKey)?.name ||
      nextTierKey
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

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-base font-semibold text-[#202124]">Interaction catalog</p>
            <p className="mt-0.5 text-sm text-[#6B7280]">Choose which catalog to manage.</p>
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
              <div className="text-sm font-semibold text-[#202124]">Default catalog</div>
              <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                One baseline for all audits. Changes apply everywhere.
              </p>
            </div>
          </label>
          <label
            htmlFor="profile-tier"
            className={cn(
              "relative flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
              profileType === "domain"
                ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                : "border-[#E5E7EB] hover:border-[#198754]/40"
            )}
          >
            <RadioGroupItem
              value="domain"
              id="profile-tier"
              className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
            />
            <div className="min-w-0 flex-1 pr-20 text-left">
              <div className="text-sm font-semibold text-[#202124]">Tier-based catalog</div>
              <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                Customize importance tiers across Tier 1, Tier 2, and Tier 3.
              </p>
            </div>
            <span className="absolute right-3 top-3 rounded-full bg-[#198754] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
              Recommended
            </span>
          </label>
        </RadioGroup>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-12 text-sm text-muted-foreground shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading interactions...
        </div>
      ) : profileType === "domain" ? (
        <div className="space-y-3">
          <div className="min-w-0">
            <p className="text-base font-semibold text-[#202124]">
              Interaction categories &amp; interactions
            </p>
            <p className="mt-0.5 text-sm text-[#6B7280]">
              Set importance tier for each interaction.
            </p>
          </div>

          <div className="overflow-hidden rounded-lg border border-[#D1D5DB] bg-white">
            <div className={cn(MATRIX_GRID, "border-b border-[#E5E7EB] bg-[#F9FAFB] px-4 py-3")}>
              <div className="text-xs font-medium text-[#6B7280]">Category</div>
              {matrixTiers.map((tier) => (
                <div key={tier.key} className="flex flex-col items-center gap-0.5 text-center">
                  <TierShieldIcon tierKey={tier.key} className={cn("h-4 w-4", tier.accent)} />
                  <span className="text-xs font-semibold text-[#202124]">{tier.name}</span>
                  <span className="text-[10px] font-medium text-[#6B7280]">{tier.subtitle}</span>
                </div>
              ))}
            </div>

            {filteredCategories.length === 0 ? (
              <div className="px-4 py-12 text-center text-sm text-muted-foreground">
                {`No interactions configured for ${profileLabel} yet.`}
              </div>
            ) : (
              filteredCategories.map((category) => (
                <TierMatrixCategoryRow
                  key={category.category_key}
                  category={category}
                  expanded={expandedKeys.has(category.category_key)}
                  matrixTiers={matrixTiers}
                  onToggle={() => toggleCategory(category.category_key)}
                  onMoveTier={(entry, next) => void handleMoveTier(entry, next)}
                />
              ))
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="overflow-hidden rounded-lg border border-[#D1D5DB] bg-white">
            {filteredCategories.length === 0 ? (
              <div className="px-4 py-12 text-center text-sm text-muted-foreground">
                No categories match your search.
              </div>
            ) : (
              filteredCategories.map((category) => (
                <DefaultCategoryRow
                  key={category.category_key}
                  category={category}
                  expanded={expandedKeys.has(category.category_key)}
                  onToggle={() => toggleCategory(category.category_key)}
                  onToggleActive={(entry) => void toggleActive(entry)}
                />
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
