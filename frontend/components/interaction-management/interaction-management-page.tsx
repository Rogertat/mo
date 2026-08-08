"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Loader2,
  Pencil,
  Plus,
  Power,
  Search,
  Trash2,
} from "lucide-react"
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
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
  createInteractionDomain,
  createInteractionEntry,
  deleteInteractionEntry,
  disableInteractionEntry,
  enableInteractionEntry,
  fetchInteractionCatalog,
  patchInteractionEntry,
  PLATFORM_LABELS,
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

function formatUpdatedAt(value: string | null): string {
  if (!value) return "—"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "—"
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function ScanTypeMarks({ entry }: Readonly<{ entry: InteractionManagementEntry }>) {
  const items = [
    { on: entry.scan_types.page_scan, label: "Page" },
    { on: entry.scan_types.deep_scan, label: "Deep" },
    { on: entry.scan_types.tag_scan, label: "Tag" },
  ]
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((item) => (
        <Badge
          key={item.label}
          variant={item.on ? "active" : "inactive"}
          size="sm"
          className="rounded-md"
        >
          {item.label} {item.on ? "✓" : "✗"}
        </Badge>
      ))}
    </div>
  )
}

type SortColumn = "name" | "category"
type SortDirection = "asc" | "desc"

function SortableHeader({
  label,
  column,
  sortColumn,
  sortDirection,
  onSort,
  className,
}: Readonly<{
  label: string
  column: SortColumn
  sortColumn: SortColumn | null
  sortDirection: SortDirection
  onSort: (column: SortColumn) => void
  className?: string
}>) {
  const active = sortColumn === column
  const Icon = (() => {
    if (!active) return ArrowUpDown
    return sortDirection === "asc" ? ArrowUp : ArrowDown
  })()
  return (
    <TableHead className={className}>
      <button
        type="button"
        className="inline-flex items-center gap-1 font-semibold hover:text-foreground"
        onClick={() => onSort(column)}
        title={`Sort by ${label} ${active && sortDirection === "asc" ? "descending" : "ascending"}`}
      >
        {label}
        <Icon className={["h-3.5 w-3.5", active ? "text-green-700" : "text-muted-foreground"].join(" ")} />
      </button>
    </TableHead>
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
  const [isLoading, setIsLoading] = useState(true)
  const [search, setSearch] = useState("")
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all")
  const [categoryFilter, setCategoryFilter] = useState("all")
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [formOpen, setFormOpen] = useState(false)
  const [formMode, setFormMode] = useState<"create" | "edit">("create")
  const [editing, setEditing] = useState<InteractionManagementEntry | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<InteractionManagementEntry | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)
  const [sortColumn, setSortColumn] = useState<SortColumn | null>(null)
  const [sortDirection, setSortDirection] = useState<SortDirection>("asc")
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

  const handleSort = (column: SortColumn) => {
    if (sortColumn === column) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setSortColumn(column)
    setSortDirection("asc")
  }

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
      setInteractions(catalog.interactions || [])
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

  const categoryOptions = useMemo(() => {
    const set = new Set<string>()
    for (const item of interactions) {
      if (item.category) set.add(item.category)
    }
    return [...set].sort((a, b) => a.localeCompare(b))
  }, [interactions])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const rows = interactions.filter((item) => {
      const matchesSearch =
        !q ||
        item.name.toLowerCase().includes(q) ||
        item.interaction_key.toLowerCase().includes(q) ||
        (item.category || "").toLowerCase().includes(q)
      const matchesCategory =
        categoryFilter === "all" || (item.category || "Uncategorized") === categoryFilter
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "active" ? item.is_active : !item.is_active)
      return matchesSearch && matchesCategory && matchesStatus
    })

    const direction = sortDirection === "asc" ? 1 : -1
    return rows.sort((a, b) => {
      if (sortColumn === "name") {
        const byName = a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
        if (byName !== 0) return byName * direction
        return a.sort_order - b.sort_order
      }
      if (sortColumn === "category") {
        const byCategory = (a.category || "").localeCompare(b.category || "", undefined, {
          sensitivity: "base",
        })
        if (byCategory !== 0) return byCategory * direction
        return a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
      }
      return a.sort_order - b.sort_order || a.name.localeCompare(b.name)
    })
  }, [interactions, search, categoryFilter, statusFilter, sortColumn, sortDirection])

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const paginated = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  useEffect(() => {
    setCurrentPage(1)
  }, [search, categoryFilter, statusFilter, pageSize, profileType, domainKey, tierKey, sortColumn, sortDirection])

  useEffect(() => {
    if (currentPage > totalPages) setCurrentPage(totalPages)
  }, [currentPage, totalPages])

  const openCreate = () => {
    setFormMode("create")
    setEditing(null)
    setFormOpen(true)
  }

  const openEdit = (entry: InteractionManagementEntry) => {
    setFormMode("edit")
    setEditing(entry)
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

  const industryNote = selectedDomain?.industry
    ? ` Industry type: ${selectedDomain.industry}.`
    : ""
  const futureNote =
    profileType === "domain"
      ? `Select a real domain (e.g. XeraBank), then Tier 1/2/3. Interactions inside each tier are grouped by Category.${industryNote}`
      : null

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

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <p className="text-sm text-muted-foreground max-w-3xl">
          Manage interactions for the Default profile, or for a real domain such as XeraBank with
          Tier 1/2/3 classification and categories inside each tier.
        </p>
        <Button type="button" className="bg-green-600 hover:bg-green-700 shrink-0" onClick={openCreate}>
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
                    · industry <span className="font-medium text-foreground">{selectedDomain.industry}</span>
                  </>
                ) : null}
                {" · "}
                {tiers.find((t) => t.key === tierKey)?.name || tierKey}
              </p>
            ) : null}
          </div>
        ) : null}

        {futureNote ? (
          <p className="text-xs text-muted-foreground rounded-md bg-muted/50 px-3 py-2">
            {futureNote}
          </p>
        ) : null}
      </div>

      <div className="flex flex-col gap-3 md:flex-row md:items-center">
        <div className="relative w-full md:flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search by name, key, or category..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <Select value={categoryFilter} onValueChange={setCategoryFilter}>
          <SelectTrigger className="w-full md:w-[220px]">
            <SelectValue placeholder="All categories" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All categories</SelectItem>
            {categoryOptions.map((category) => (
              <SelectItem key={category} value={category}>
                {category}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={statusFilter}
          onValueChange={(value: "all" | "active" | "inactive") => setStatusFilter(value)}
        >
          <SelectTrigger className="w-full md:w-[160px]">
            <SelectValue placeholder="All status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All status</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-12 text-sm text-muted-foreground shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading interactions...
        </div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
            <Table>
              <TableHeader>
                <TableRow className="website-list-table-head border-b border-[#D1D5DB] hover:bg-transparent">
                  <SortableHeader
                    label="Interaction Name"
                    column="name"
                    sortColumn={sortColumn}
                    sortDirection={sortDirection}
                    onSort={handleSort}
                    className="dashboard-table-head min-w-[160px] px-4 py-3.5 text-left"
                  />
                  <SortableHeader
                    label="Category"
                    column="category"
                    sortColumn={sortColumn}
                    sortDirection={sortDirection}
                    onSort={handleSort}
                    className="dashboard-table-head min-w-[140px] px-4 py-3.5 text-left"
                  />
                  <TableHead className="dashboard-table-head min-w-[140px] px-4 py-3.5 text-left font-semibold">
                    Domain · Tier
                  </TableHead>
                  <TableHead className="dashboard-table-head min-w-[180px] px-4 py-3.5 text-left font-semibold">
                    Scan Types
                  </TableHead>
                  <TableHead className="dashboard-table-head min-w-[160px] px-4 py-3.5 text-left font-semibold">
                    Platform
                  </TableHead>
                  <TableHead className="dashboard-table-head w-[100px] px-4 py-3.5 text-left font-semibold">
                    Status
                  </TableHead>
                  <TableHead className="dashboard-table-head min-w-[140px] px-4 py-3.5 text-left font-semibold">
                    Last Updated
                  </TableHead>
                  <TableHead className="dashboard-table-head w-[140px] px-4 py-3.5 text-right font-semibold">
                    Actions
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {paginated.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={8} className="h-28 text-center text-muted-foreground">
                      {profileType === "default"
                        ? "No interactions match your filters."
                        : `No interactions configured for ${profileLabel} yet. Click Add interaction to create one.`}
                    </TableCell>
                  </TableRow>
                ) : (
                  paginated.map((item, rowIndex) => (
                    <TableRow
                      key={item.id}
                      className={[
                        "border-b border-[#E5E7EB] hover:bg-muted/30",
                        rowIndex % 2 === 1 ? "bg-muted/10" : "",
                        !item.is_active ? "opacity-70" : "",
                      ].join(" ")}
                    >
                      <TableCell className="px-4 py-3 align-top">
                        <div className="font-medium text-sm">{item.name}</div>
                        <code className="mt-1 inline-block rounded bg-muted px-1.5 py-0.5 text-[11px] font-mono text-muted-foreground">
                          {item.interaction_key}
                        </code>
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top text-sm">
                        {item.category || "—"}
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top text-sm">
                        {profileLabel}
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top">
                        <ScanTypeMarks entry={item} />
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top">
                        <div className="flex flex-wrap gap-1">
                          {item.platforms.map((platform) => (
                            <Badge key={platform} variant="outline" size="sm" className="rounded-md">
                              {PLATFORM_LABELS[platform]}
                            </Badge>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top">
                        <Badge variant={item.is_active ? "active" : "inactive"} size="sm">
                          {item.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top text-sm text-muted-foreground">
                        {formatUpdatedAt(item.updated_at)}
                      </TableCell>
                      <TableCell className="px-4 py-3 align-top">
                        <div className="flex items-center justify-end gap-1">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8"
                            title="Edit"
                            onClick={() => openEdit(item)}
                          >
                            <Pencil className="h-4 w-4" />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8"
                            title={item.is_active ? "Disable" : "Enable"}
                            onClick={() => void toggleActive(item)}
                          >
                            <Power
                              className={[
                                "h-4 w-4",
                                item.is_active ? "text-green-700" : "text-muted-foreground",
                              ].join(" ")}
                            />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8 text-destructive hover:text-destructive"
                            title="Delete"
                            onClick={() => setDeleteTarget(item)}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>

          <ProjectPagination
            currentPage={currentPage}
            totalPages={totalPages}
            totalCount={filtered.length}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
            onPageSizeChange={setPageSize}
          />
        </>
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
