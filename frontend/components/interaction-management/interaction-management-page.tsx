"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { ChevronDown, ChevronRight, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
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
import { InteractionFormDialog } from "@/components/interaction-management/interaction-form-dialog"
import {
  createInteractionDomain,
  createInteractionEntry,
  deleteInteractionEntry,
  disableInteractionEntry,
  enableInteractionEntry,
  fetchInteractionCatalog,
  groupInteractionsByCategory,
  patchInteractionEntry,
  type InteractionCategoryNode,
  type InteractionDomain,
  type InteractionEntryInput,
  type InteractionManagementEntry,
  type InteractionProfileType,
} from "@/lib/interaction-management"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

type CategoryRowProps = Readonly<{
  category: InteractionCategoryNode
  expanded: boolean
  onToggle: () => void
  onToggleActive: (entry: InteractionManagementEntry) => void
  onEdit: (entry: InteractionManagementEntry) => void
  onDelete: (entry: InteractionManagementEntry) => void
}>

function CategoryRow({
  category,
  expanded,
  onToggle,
  onToggleActive,
  onEdit,
  onDelete,
}: CategoryRowProps) {
  const Chevron = expanded ? ChevronDown : ChevronRight

  return (
    <div className="border-b border-[#E5E7EB] last:border-b-0">
      <button
        type="button"
        className="flex w-full items-center gap-3 px-4 py-3.5 text-left hover:bg-muted/30"
        onClick={onToggle}
        aria-expanded={expanded}
      >
        <Chevron className="h-4 w-4 shrink-0 text-muted-foreground" />
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold text-foreground">{category.category}</div>
          <code className="mt-0.5 block text-[11px] font-mono text-muted-foreground">
            {category.category_key}
          </code>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className="text-xs text-muted-foreground">{category.interaction_count} total</span>
          <Badge
            variant="outline"
            size="sm"
            className="rounded-full border-green-600 text-green-700 bg-white"
          >
            {category.active_count} enabled
          </Badge>
        </div>
      </button>

      {expanded ? (
        <div className="border-t border-[#F3F4F6] bg-white">
          {category.interactions.length === 0 ? (
            <p className="px-4 py-3 pl-11 text-sm text-muted-foreground">
              No interactions in this category.
            </p>
          ) : (
            category.interactions.map((item) => (
              <div
                key={item.id}
                className="flex items-center gap-3 border-b border-[#F3F4F6] px-4 py-3 pl-11 last:border-b-0"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-foreground">{item.name}</div>
                  <code className="mt-0.5 block text-[11px] font-mono text-muted-foreground">
                    {item.interaction_key}
                  </code>
                </div>
                <div className="flex shrink-0 items-center gap-2">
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
            ))
          )}
        </div>
      ) : null}
    </div>
  )
}

export function InteractionManagementPage() {
  const [profileType, setProfileType] = useState<InteractionProfileType>("default")
  const [domainKey, setDomainKey] = useState("xerabank")
  const [tierKey, setTierKey] = useState("tier_1")
  const [domains, setDomains] = useState<InteractionDomain[]>([])
  const [tiers, setTiers] = useState<{ key: string; name: string }[]>([])
  const [industries, setIndustries] = useState<{ key: string; name: string }[]>([])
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
  const [domainDialogOpen, setDomainDialogOpen] = useState(false)
  const [newDomainName, setNewDomainName] = useState("")
  const [newDomainKey, setNewDomainKey] = useState("")
  const [newDomainIndustry, setNewDomainIndustry] = useState("banking")
  const [isCreatingDomain, setIsCreatingDomain] = useState(false)
  const [domainKeyManual, setDomainKeyManual] = useState(false)

  const selectedDomain = useMemo(
    () => domains.find((item) => item.key === domainKey) || null,
    [domains, domainKey]
  )

  const loadCatalog = useCallback(async () => {
    setIsLoading(true)
    try {
      const catalog = await fetchInteractionCatalog({
        profileType,
        domainKey: profileType === "domain" ? domainKey : undefined,
        tierKey: profileType === "domain" ? tierKey : undefined,
      })
      setDomains(catalog.domains || [])
      setTiers(catalog.tiers || [])
      setIndustries(catalog.industries || [])
      setProfileLabel(catalog.selected?.profile_label || "Default")
      const rows = catalog.interactions || []
      setInteractions(rows)
      setCatalogCategories(
        catalog.categories?.length ? catalog.categories : groupInteractionsByCategory(rows)
      )
      if (catalog.domains?.length) {
        setDomainKey((current) =>
          catalog.domains.some((d) => d.key === current) ? current : catalog.domains[0].key
        )
      }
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
  }, [profileType, domainKey, tierKey])

  useEffect(() => {
    loadCatalog().catch(() => {})
  }, [loadCatalog])

  useEffect(() => {
    setExpandedKeys(new Set())
    setSearch("")
  }, [profileType, domainKey, tierKey])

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
        toast({ title: "Interaction disabled" })
      } else {
        await enableInteractionEntry(entry.id)
        toast({ title: "Interaction enabled" })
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

  const slugifyDomain = (value: string) =>
    value
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/(?:^_+|_+$)/g, "")

  const handleCreateDomain = async () => {
    const key = (domainKeyManual ? newDomainKey : slugifyDomain(newDomainName)).trim()
    if (!newDomainName.trim() || !key) {
      toast({
        title: "Domain name required",
        description: "Enter a domain name such as XeraBank.",
        variant: "destructive",
      })
      return
    }
    setIsCreatingDomain(true)
    try {
      const created = await createInteractionDomain({
        key,
        name: newDomainName.trim(),
        industry: newDomainIndustry || null,
      })
      toast({ title: "Domain created", description: `${created.name} is ready.` })
      setDomainDialogOpen(false)
      setNewDomainName("")
      setNewDomainKey("")
      setDomainKeyManual(false)
      setDomainKey(created.key)
      setProfileType("domain")
      await loadCatalog()
    } catch (error) {
      toast({
        title: "Failed to create domain",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsCreatingDomain(false)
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
                  Shared baseline for every website and project.
                </p>
              </div>
            </label>
            <label className="flex items-start gap-3 rounded-md border px-3 py-3 cursor-pointer hover:bg-muted/40">
              <RadioGroupItem value="domain" id="profile-domain" className="mt-0.5" />
              <div>
                <div className="text-sm font-medium">Domain + Tier</div>
                <p className="text-xs text-muted-foreground">
                  Real domains (XeraBank, …) with Tier 1/2/3 and categorized interactions.
                </p>
              </div>
            </label>
          </RadioGroup>
        </div>

        {profileType === "domain" ? (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] max-w-3xl items-end">
              <div className="space-y-2">
                <Label>Select Domain</Label>
                <Select value={domainKey} onValueChange={setDomainKey}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select domain" />
                  </SelectTrigger>
                  <SelectContent>
                    {domains.map((domain) => (
                      <SelectItem key={domain.key} value={domain.key}>
                        {domain.name}
                        {domain.industry ? ` (${domain.industry})` : ""}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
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
              <Button type="button" variant="outline" onClick={() => setDomainDialogOpen(true)}>
                <Plus className="h-4 w-4 mr-2" />
                Add domain
              </Button>
            </div>
            {selectedDomain ? (
              <p className="text-xs text-muted-foreground">
                Managing <span className="font-medium text-foreground">{selectedDomain.name}</span>
                {selectedDomain.industry ? (
                  <>
                    {" "}
                    · industry{" "}
                    <span className="font-medium text-foreground">{selectedDomain.industry}</span>
                  </>
                ) : null}
                {" · "}
                {tiers.find((t) => t.key === tierKey)?.name || tierKey}
              </p>
            ) : null}
          </div>
        ) : null}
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
        <div className="overflow-hidden rounded-lg border border-[#D1D5DB] bg-white">
          {filteredCategories.length === 0 ? (
            <div className="px-4 py-12 text-center text-sm text-muted-foreground">
              {profileType === "default"
                ? "No categories match your search."
                : `No interactions configured for ${profileLabel} yet. Click Add interaction to create one.`}
            </div>
          ) : (
            filteredCategories.map((category) => (
              <CategoryRow
                key={category.category_key}
                category={category}
                expanded={expandedKeys.has(category.category_key)}
                onToggle={() => toggleCategory(category.category_key)}
                onToggleActive={(entry) => void toggleActive(entry)}
                onEdit={openEdit}
                onDelete={setDeleteTarget}
              />
            ))
          )}
        </div>
      )}

      <InteractionFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        mode={formMode}
        profileType={profileType}
        domainKey={domainKey}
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

      <Dialog
        open={domainDialogOpen}
        onOpenChange={(open) => {
          setDomainDialogOpen(open)
          if (!open) {
            setNewDomainName("")
            setNewDomainKey("")
            setDomainKeyManual(false)
          }
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Add Domain</DialogTitle>
            <DialogDescription>
              Create a real domain (e.g. XeraBank). Then manage Tier 1/2/3 interaction sets under it.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-2">
            <div className="space-y-2">
              <Label htmlFor="domain-name">Domain Name</Label>
              <Input
                id="domain-name"
                value={newDomainName}
                placeholder="XeraBank"
                onChange={(e) => {
                  const name = e.target.value
                  setNewDomainName(name)
                  if (!domainKeyManual) setNewDomainKey(slugifyDomain(name))
                }}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="domain-key">Domain Key</Label>
              <Input
                id="domain-key"
                value={newDomainKey}
                className="font-mono text-sm"
                placeholder="xerabank"
                onChange={(e) => {
                  setDomainKeyManual(true)
                  setNewDomainKey(slugifyDomain(e.target.value))
                }}
              />
            </div>
            <div className="space-y-2">
              <Label>Industry Type (optional)</Label>
              <Select value={newDomainIndustry} onValueChange={setNewDomainIndustry}>
                <SelectTrigger>
                  <SelectValue placeholder="Select industry" />
                </SelectTrigger>
                <SelectContent>
                  {industries.map((industry) => (
                    <SelectItem key={industry.key} value={industry.key}>
                      {industry.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setDomainDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              className="bg-green-600 hover:bg-green-700"
              disabled={isCreatingDomain}
              onClick={() => void handleCreateDomain()}
            >
              {isCreatingDomain ? "Creating..." : "Create domain"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
