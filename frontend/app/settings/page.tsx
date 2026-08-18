"use client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Shield, Pencil, Trash2, Check, Search, Save, ChevronLeft, ChevronDown, ChevronUp, Network, Filter, RotateCcw, Globe, User as UserIcon, Mail, Plus, Lock } from "lucide-react"
import { Checkbox } from "@/components/ui/checkbox"
import { useState, useEffect, useCallback } from "react"
import { useSearchParams } from "react-router-dom"
import { cn } from "@/lib/utils"
import {
  addUser,
  changeOwnPassword,
  deleteUser,
  getUsers,
  setUserStatus,
  updateUser,
  getWebProxyIntegrationSettings,
  updateWebProxyIntegrationSettings,
  getInactivePixelArchiveSettings,
  updateInactivePixelArchiveSettings,
  type User,
  type UserRole,
} from "@/app/actions"
import { toast } from "@/components/ui/use-toast"
import { Badge } from "@/components/ui/badge"
import { SettingsActivityLog } from "@/components/settings-activity-log"
import { RegionalSettings } from "@/components/settings/regional-settings"
import { useRegionalTime } from "@/context/regional-time-context"
// import { HealInteractionMappingsSettings } from "@/components/heal-interaction-mappings-settings"
import { InteractionManagementPage } from "@/components/interaction-management/interaction-management-page"
import { WhiteLabelingSettings } from "@/components/white-label/white-labeling"
import { ProjectPagination } from "@/components/project-pagination"

type SettingsTab =
  | "users"
  | "integrations"
  | "activity"
  | "password"
  | "regional"
  | "heal_mappings"
  | "white_labeling"
  | "interactions"

const SETTINGS_TABS = new Set<SettingsTab>([
  "users",
  "integrations",
  "activity",
  "password",
  "regional",
  // "heal_mappings",
  "white_labeling",
  "interactions",
])

function parseSettingsTab(value: string | null): SettingsTab | null {
  if (!value || !SETTINGS_TABS.has(value as SettingsTab)) return null
  return value as SettingsTab
}

const ROLE_CARDS: ReadonlyArray<{ value: UserRole; title: string; description: string }> = [
  {
    value: "viewer",
    title: "Viewer",
    description: "Can run audits and view results",
  },
  {
    value: "editor",
    title: "Editor",
    description: "Can run audits, apply Heal, and rollback",
  },
  {
    value: "admin",
    title: "Admin",
    description: "Full access to all configurations and functionalities",
  },
]

type RolePermissionKey =
  | "run_audits"
  | "view_results"
  | "apply_heal"
  | "rollback"
  | "view_reports"
  | "manage_config"
  | "user_management"

const ROLE_PERMISSIONS: Record<UserRole, RolePermissionKey[]> = {
  viewer: ["run_audits", "view_results"],
  editor: ["run_audits", "view_results", "apply_heal", "rollback", "view_reports"],
  admin: [
    "run_audits",
    "view_results",
    "apply_heal",
    "rollback",
    "view_reports",
    "manage_config",
    "user_management",
  ],
}

const PERMISSION_ITEMS: ReadonlyArray<{ key: RolePermissionKey; label: string }> = [
  { key: "run_audits", label: "Run Audits" },
  { key: "view_results", label: "View Audit Results" },
  { key: "apply_heal", label: "Apply Heal" },
  { key: "rollback", label: "Rollback Changes" },
  { key: "view_reports", label: "View Reports" },
  { key: "manage_config", label: "Manage Configurations" },
  { key: "user_management", label: "User Management" },
]

function RoleCapabilityPicker({
  value,
  onChange,
  idPrefix,
}: {
  value: UserRole
  onChange: (role: UserRole) => void
  idPrefix: string
}) {
  const granted = new Set(ROLE_PERMISSIONS[value])
  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <Label className="text-sm font-medium text-[#202124]">
          Role <span className="text-red-500">*</span>
        </Label>
        <RadioGroup
          value={value}
          onValueChange={(next) => onChange(next as UserRole)}
          className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        >
          {ROLE_CARDS.map((role) => {
            const selected = value === role.value
            return (
              <label
                key={role.value}
                htmlFor={`${idPrefix}-${role.value}`}
                className={cn(
                  "flex cursor-pointer flex-col gap-2 rounded-lg border p-3.5 transition-colors",
                  selected
                    ? "border-[#198754] bg-[#E9F8EF]"
                    : "border-[#E5E7EB] bg-white hover:border-[#198754]/40",
                )}
              >
                <div className="flex items-center gap-2">
                  <RadioGroupItem value={role.value} id={`${idPrefix}-${role.value}`} />
                  <span className="text-sm font-semibold text-[#202124]">{role.title}</span>
                </div>
                <p className="text-xs leading-relaxed text-[#5F6368]">{role.description}</p>
              </label>
            )
          })}
        </RadioGroup>
      </div>

      <div className="rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] p-4">
        <p className="text-sm font-semibold text-[#202124]">Permissions</p>
        <p className="mt-0.5 text-xs text-[#5F6368]">Included with this role</p>
        <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          {PERMISSION_ITEMS.map((item) => (
            <label
              key={item.key}
              className="flex cursor-default items-center gap-2.5 text-sm text-[#374151]"
            >
              <Checkbox
                checked={granted.has(item.key)}
                disabled
                className="rounded-[3px] disabled:opacity-100"
              />
              {item.label}
            </label>
          ))}
        </div>
      </div>
    </div>
  )
}

export default function SettingsPage() {
  const { formatDateTime } = useRegionalTime()
  const [searchParams, setSearchParams] = useSearchParams()
  const [settingsTab, setSettingsTab] = useState<SettingsTab>(
    () => parseSettingsTab(searchParams.get("tab")) ?? "integrations",
  )
  const [currentUserRole, setCurrentUserRole] = useState<string>("")
  const [currentUserId, setCurrentUserId] = useState<string | number | null>(null)
  const [users, setUsers] = useState<User[]>([])
  const [addUserState, setAddUserState] = useState<{ success?: boolean; message?: string } | null>(null)
  const [isAddingUser, setIsAddingUser] = useState(false)
  const [search, setSearch] = useState("")
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all")
  const [roleFilter, setRoleFilter] = useState<"all" | UserRole>("all")
  const [createOpen, setCreateOpen] = useState(false)
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({})
  const [newUserPassword, setNewUserPassword] = useState("")
  const [newUserPasswordConfirm, setNewUserPasswordConfirm] = useState("")
  const [usersCurrentPage, setUsersCurrentPage] = useState(1)
  const [usersPageSize, setUsersPageSize] = useState(10)
  const [usersTotalCount, setUsersTotalCount] = useState(0)
  const [usersTotalPages, setUsersTotalPages] = useState(1)
  const [debouncedUserSearch, setDebouncedUserSearch] = useState("")
  const [editOpen, setEditOpen] = useState(false)
  const [editingUser, setEditingUser] = useState<User | null>(null)
  const [editName, setEditName] = useState("")
  const [editEmail, setEditEmail] = useState("")
  const [editStatus, setEditStatus] = useState<"active" | "inactive">("active")
  const [editRole, setEditRole] = useState<UserRole>("admin")
  const [editPassword, setEditPassword] = useState("")
  const [editPasswordConfirm, setEditPasswordConfirm] = useState("")
  const [isEditingUser, setIsEditingUser] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deletingUser, setDeletingUser] = useState<User | null>(null)
  const [isDeletingUser, setIsDeletingUser] = useState(false)
  const [bulkDeleteOpen, setBulkDeleteOpen] = useState(false)
  const [isBulkDeleting, setIsBulkDeleting] = useState(false)

  const [activeIntegration, setActiveIntegration] = useState<"sso" | "web_proxy" | null>(null)
  const [ssoBasicOpen, setSsoBasicOpen] = useState(true)
  const [ssoEnabled, setSsoEnabled] = useState(true)
  const [ssoEntryPointUrl, setSsoEntryPointUrl] = useState("")
  const [ssoIssuerEntityId, setSsoIssuerEntityId] = useState("")
  const [ssoAcsUrl, setSsoAcsUrl] = useState("")
  const [ssoSloUrl, setSsoSloUrl] = useState("")
  const [webProxyEnabled, setWebProxyEnabled] = useState(false)
  const [webProxyEntries, setWebProxyEntries] = useState("")
  const [webProxySource, setWebProxySource] = useState<"database" | null>(null)
  const [webProxyUpdatedAt, setWebProxyUpdatedAt] = useState<string | null>(null)
  const [webProxyUpdatedBy, setWebProxyUpdatedBy] = useState<string | null>(null)
  const [isWebProxyLoading, setIsWebProxyLoading] = useState(false)
  const [isWebProxySaving, setIsWebProxySaving] = useState(false)
  const [inactivePixelArchiveEnabled, setInactivePixelArchiveEnabled] = useState(false)
  const [inactivePixelDays, setInactivePixelDays] = useState<number>(7)
  const [inactivePixelSource, setInactivePixelSource] = useState<"database" | null>(null)
  const [inactivePixelUpdatedAt, setInactivePixelUpdatedAt] = useState<string | null>(null)
  const [inactivePixelUpdatedBy, setInactivePixelUpdatedBy] = useState<string | null>(null)
  const [isInactivePixelLoading, setIsInactivePixelLoading] = useState(false)
  const [isInactivePixelSaving, setIsInactivePixelSaving] = useState(false)
  const [currentPasswordInput, setCurrentPasswordInput] = useState("")
  const [newPasswordInput, setNewPasswordInput] = useState("")
  const [confirmNewPasswordInput, setConfirmNewPasswordInput] = useState("")
  const [isChangingPassword, setIsChangingPassword] = useState(false)

  useEffect(() => {
    const rawUser = sessionStorage.getItem("user") ?? localStorage.getItem("user")
    if (!rawUser) return
    try {
      const parsed = JSON.parse(rawUser)
      setCurrentUserRole(String(parsed?.role ?? "").toLowerCase())
      setCurrentUserId(parsed?.id != null ? parsed.id : null)
    } catch {
      setCurrentUserRole("")
      setCurrentUserId(null)
    }
  }, [])

  const isAdmin = currentUserRole === "admin"

  const selectSettingsTab = (tab: SettingsTab) => {
    setSettingsTab(tab)
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (tab === "integrations") next.delete("tab")
        else next.set("tab", tab)
        return next
      },
      { replace: true },
    )
  }

  useEffect(() => {
    const fromUrl = parseSettingsTab(searchParams.get("tab")) ?? "integrations"
    setSettingsTab((current) => (current === fromUrl ? current : fromUrl))
  }, [searchParams])

  useEffect(() => {
    // Wait until role is known so we don't bounce admin deep-links during initial load.
    if (!currentUserRole) return
    if (
      !isAdmin &&
      (settingsTab === "users" ||
        settingsTab === "heal_mappings" ||
        settingsTab === "white_labeling" ||
        settingsTab === "interactions")
    ) {
      setSettingsTab("integrations")
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          next.delete("tab")
          return next
        },
        { replace: true },
      )
    }
  }, [currentUserRole, isAdmin, settingsTab, setSearchParams])

  const handleAddUser = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const formData = new FormData(form)
    const userData = {
      name: (formData.get("name") as string)?.trim() ?? newUserName,
      email: (formData.get("email") as string)?.trim() ?? newUserEmail,
      role: newUserRole,
      status: newUserStatus,
      features: [],
    }
    setIsAddingUser(true)
    setAddUserState(null)
    const result = await addUser({ ...(userData as any), password: newUserPassword })
    setAddUserState(result)
    setIsAddingUser(false)
  }

  const [newUserName, setNewUserName] = useState("")
  const [newUserEmail, setNewUserEmail] = useState("")
  const [newUserRole, setNewUserRole] = useState<UserRole>("viewer")
  const [newUserStatus, setNewUserStatus] = useState<"active" | "inactive">("active") // New state for status

  const openEdit = (u: User) => {
    setEditingUser(u)
    setEditName(u.name ?? "")
    setEditEmail(u.email ?? "")
    setEditStatus(u.status ?? "active")
    setEditRole(u.role ?? "admin")
    setEditPassword("")
    setEditPasswordConfirm("")
    setEditOpen(true)
  }

  const openDelete = (u: User) => {
    setDeletingUser(u)
    setDeleteOpen(true)
  }

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedUserSearch(search.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [search])

  useEffect(() => {
    setUsersCurrentPage(1)
  }, [debouncedUserSearch, statusFilter, roleFilter, usersPageSize])

  const loadUsersPage = useCallback(async () => {
    if (!isAdmin) return
    const result = await getUsers({
      q: debouncedUserSearch ?? undefined,
      role: roleFilter,
      status: statusFilter,
      page: usersCurrentPage,
      pageSize: usersPageSize,
    })
    setUsers(result.users)
    setUsersTotalCount(result.count)
    setUsersTotalPages(result.totalPages)
  }, [isAdmin, debouncedUserSearch, roleFilter, statusFilter, usersCurrentPage, usersPageSize])

  useEffect(() => {
    loadUsersPage().catch(() => {})
  }, [loadUsersPage])

  useEffect(() => {
    if (addUserState?.success) {
      toast({
        title: "User Added!",
        description: addUserState.message,
        variant: "default",
      })
      // Clear form fields
      setNewUserName("")
      setNewUserEmail("")
      setNewUserRole("viewer")
      setNewUserStatus("active") // Reset status
      setNewUserPassword("")
      setNewUserPasswordConfirm("")
      loadUsersPage().catch(() => {})
    } else if (addUserState?.message && !addUserState.success) {
      toast({
        title: "Error",
        description: addUserState.message,
        variant: "destructive",
      })
    }
  }, [addUserState, loadUsersPage])

  const loadWebProxySettings = async () => {
    setIsWebProxyLoading(true)
    const result = await getWebProxyIntegrationSettings()
    setIsWebProxyLoading(false)
    if (!result.success || !result.data) {
      toast({
        title: "Error",
        description: result.message ?? "Failed to load Web Proxy settings.",
        variant: "destructive",
      })
      return
    }
    setWebProxyEnabled(!!result.data.enabled)
    setWebProxyEntries(String(result.data.proxy_entries ?? ""))
    setWebProxySource(result.data.source ?? null)
    setWebProxyUpdatedAt(result.data.updated_at ?? null)
    setWebProxyUpdatedBy(result.data.updated_by_email ?? null)
  }

  const saveWebProxySettings = async (enabled: boolean) => {
    setIsWebProxySaving(true)
    const result = await updateWebProxyIntegrationSettings(enabled, webProxyEntries)
    setIsWebProxySaving(false)
    if (!result.success || !result.data) {
      toast({
        title: "Error",
        description: result.message ?? "Failed to save Web Proxy settings.",
        variant: "destructive",
      })
      return false
    }
    setWebProxyEnabled(!!result.data.enabled)
    setWebProxyEntries(String(result.data.proxy_entries ?? ""))
    setWebProxySource(result.data.source ?? null)
    setWebProxyUpdatedAt(result.data.updated_at ?? null)
    setWebProxyUpdatedBy(result.data.updated_by_email ?? null)
    toast({
      title: "Saved",
      description: `Web Proxy has been ${result.data.enabled ? "enabled" : "disabled"}.`,
      variant: "default",
    })
    return true
  }

  const loadInactivePixelArchiveSettings = async () => {
    setIsInactivePixelLoading(true)
    const result = await getInactivePixelArchiveSettings()
    setIsInactivePixelLoading(false)
    if (!result.success || !result.data) {
      toast({
        title: "Error",
        description: result.message ?? "Failed to load Inactive Pixel Archive settings.",
        variant: "destructive",
      })
      return
    }
    setInactivePixelArchiveEnabled(!!result.data.enabled)
    setInactivePixelDays(Number(result.data.inactive_days ?? 7) || 7)
    setInactivePixelSource(result.data.source ?? null)
    setInactivePixelUpdatedAt(result.data.updated_at ?? null)
    setInactivePixelUpdatedBy(result.data.updated_by_email ?? null)
  }

  const saveInactivePixelArchiveSettings = async (enabled: boolean, days: number) => {
    setIsInactivePixelSaving(true)
    const clampedDays = Math.max(1, Math.min(Number(days || 7), 365))
    const result = await updateInactivePixelArchiveSettings(enabled, clampedDays)
    setIsInactivePixelSaving(false)
    if (!result.success || !result.data) {
      toast({
        title: "Error",
        description: result.message ?? "Failed to save Inactive Pixel Archive settings.",
        variant: "destructive",
      })
      return false
    }
    setInactivePixelArchiveEnabled(!!result.data.enabled)
    setInactivePixelDays(Number(result.data.inactive_days ?? clampedDays) || clampedDays)
    setInactivePixelSource(result.data.source ?? null)
    setInactivePixelUpdatedAt(result.data.updated_at ?? null)
    setInactivePixelUpdatedBy(result.data.updated_by_email ?? null)
    toast({
      title: "Saved",
      description: `Inactive Pixel Archive has been ${result.data.enabled ? "enabled" : "disabled"}.`,
      variant: "default",
    })
    return true
  }

  const handleSelfPasswordChange = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!currentPasswordInput.trim()) {
      toast({ title: "Missing current password", description: "Please enter your current password.", variant: "destructive" })
      return
    }
    if (newPasswordInput.trim().length < 8) {
      toast({ title: "Invalid password", description: "New password must be at least 8 characters.", variant: "destructive" })
      return
    }
    if (newPasswordInput !== confirmNewPasswordInput) {
      toast({ title: "Passwords do not match", description: "Confirm password should match new password.", variant: "destructive" })
      return
    }
    setIsChangingPassword(true)
    const result = await changeOwnPassword(currentPasswordInput, newPasswordInput)
    setIsChangingPassword(false)
    if (!result.success) {
      toast({ title: "Unable to change password", description: result.message ?? "Please try again.", variant: "destructive" })
      return
    }
    setCurrentPasswordInput("")
    setNewPasswordInput("")
    setConfirmNewPasswordInput("")
    toast({ title: "Password changed", description: result.message ?? "Password changed successfully.", variant: "default" })
  }

  const normalizeId = (id: User["id"]) => String(id)

  const getInitials = (name: string) => {
    const parts = name.trim().split(/\s+/).filter(Boolean)
    if (parts.length === 0) return "?"
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
  }

  const formatCreated = (u: User) => {
    const anyU = u as any
    const candidate: string | undefined =
      (typeof anyU.created_date === "string" ? anyU.created_date : undefined) ??
      (typeof anyU.created_date?.toString === "function" ? String(anyU.created_date) : undefined) ??
      (typeof anyU.createdAt === "string" ? anyU.createdAt : undefined)
    if (!candidate) return "—"
    return formatDateTime(candidate) || "—"
  }

  const paginatedUsers = users

  const allVisibleSelected =
    paginatedUsers.length > 0 && paginatedUsers.every((u) => selectedIds[normalizeId(u.id)])

  const toggleSelectAllVisible = (checked: boolean) => {
    const next = { ...selectedIds }
    for (const u of paginatedUsers) {
      next[normalizeId(u.id)] = checked
    }
    setSelectedIds(next)
  }

  const selectedIdList = Object.entries(selectedIds)
    .filter(([, v]) => v)
    .map(([id]) => id)
  const selectedCount = selectedIdList.length
  const selfIdNormalized = currentUserId != null ? String(currentUserId) : null
  const bulkDeletableIds = selfIdNormalized
    ? selectedIdList.filter((id) => id !== selfIdNormalized)
    : selectedIdList
  const bulkDeleteSkipsSelf = selectedCount > bulkDeletableIds.length

  const clearUserSelection = () => setSelectedIds({})

  return (
    <div className="flex min-h-full min-w-0 flex-1 flex-col bg-white">
      <div className="max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">Settings</h2>
          <p className="text-sm text-[#5F6368]">
            Manage users, integrations, and account preferences.
          </p>
        </div>

        <div className="overflow-x-auto">
          <div className="inline-flex min-w-0 items-center gap-0.5 border-b border-[#E5E7EB]">
            {isAdmin && (
              <button
                type="button"
                onClick={() => selectSettingsTab("users")}
                className={cn(
                  "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                  settingsTab === "users"
                    ? "border-[#198754] text-[#198754]"
                    : "border-transparent text-[#5F6368] hover:text-[#202124]"
                )}
              >
                User Management
              </button>
            )}

            <button
              type="button"
              onClick={() => selectSettingsTab("integrations")}
              className={cn(
                "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                settingsTab === "integrations"
                  ? "border-[#198754] text-[#198754]"
                  : "border-transparent text-[#5F6368] hover:text-[#202124]"
              )}
            >
              Integrations
            </button>

            {/* {isAdmin && (
              <button
                type="button"
                onClick={() => selectSettingsTab("heal_mappings")}
                className={cn(
                  "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                  settingsTab === "heal_mappings"
                    ? "border-[#198754] text-[#198754]"
                    : "border-transparent text-[#5F6368] hover:text-[#202124]"
                )}
              >
                Heal Mappings
              </button>
            )} */}

            {isAdmin && (
              <button
                type="button"
                onClick={() => selectSettingsTab("white_labeling")}
                className={cn(
                  "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                  settingsTab === "white_labeling"
                    ? "border-[#198754] text-[#198754]"
                    : "border-transparent text-[#5F6368] hover:text-[#202124]"
                )}
              >
                White Labeling
              </button>
            )}

            {isAdmin && (
              <button
                type="button"
                onClick={() => selectSettingsTab("interactions")}
                className={cn(
                  "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                  settingsTab === "interactions"
                    ? "border-[#198754] text-[#198754]"
                    : "border-transparent text-[#5F6368] hover:text-[#202124]"
                )}
              >
                Interaction Management
              </button>
            )}

            <button
              type="button"
              onClick={() => selectSettingsTab("activity")}
              className={cn(
                "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                settingsTab === "activity"
                  ? "border-[#198754] text-[#198754]"
                  : "border-transparent text-[#5F6368] hover:text-[#202124]"
              )}
            >
              Activity
            </button>

            <button
              type="button"
              onClick={() => selectSettingsTab("regional")}
              className={[
                "inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md transition-colors whitespace-nowrap shrink-0",
                settingsTab === "regional"
                  ? "bg-green-600 text-white shadow"
                  : "text-muted-foreground hover:text-foreground",
              ].join(" ")}
            >
              <Globe className="h-4 w-4" />
              Regional
            </button>

            {!isAdmin && (
              <button
                type="button"
                onClick={() => selectSettingsTab("password")}
                className={cn(
                  "inline-flex shrink-0 items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors -mb-px",
                  settingsTab === "password"
                    ? "border-[#198754] text-[#198754]"
                    : "border-transparent text-[#5F6368] hover:text-[#202124]"
                )}
              >
                Password Change
              </button>
            )}
          </div>
        </div>
      </div>

      {isAdmin && settingsTab === "users" && (
        <>
          <div className="space-y-4">
            <div className="relative z-20 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-semibold text-[#202124]">All Users</h3>
                <p className="text-sm text-[#5F6368]">
                  Manage existing user accounts and their permissions.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative min-w-[200px] flex-1 sm:w-[280px] sm:flex-none">
                  <Search
                    className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                    strokeWidth={1.5}
                  />
                  <Input
                    type="search"
                    className="h-10 w-full rounded-md border-[#E5E7EB] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                    placeholder="Search by name or email..."
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value)
                      setUsersCurrentPage(1)
                    }}
                  />
                </div>

                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setFiltersOpen((open) => !open)}
                  className={cn(
                    "h-10 shrink-0 gap-2 rounded-md border-[#E5E7EB] bg-white px-3 text-sm font-medium text-[#374151] shadow-none hover:bg-[#F9FAFB]",
                    filtersOpen && "border-[#198754]/40 bg-[#F7FBF9] text-[#198754]"
                  )}
                >
                  <Filter className="h-4 w-4" strokeWidth={1.5} />
                  Filter
                  {(roleFilter !== "all" || statusFilter !== "all") && (
                    <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-[#198754] px-1.5 text-[10px] font-semibold text-white">
                      !
                    </span>
                  )}
                  {filtersOpen ? (
                    <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                  ) : (
                    <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
                  )}
                </Button>

                <Button
                  type="button"
                  className="h-10 gap-1.5 bg-[#198754] px-4 text-sm font-semibold text-white shadow-none hover:bg-[#157347]"
                  onClick={() => setCreateOpen(true)}
                >
                  <Plus className="h-4 w-4" strokeWidth={2} />
                  Add User
                </Button>

                {filtersOpen ? (
                  <div className="absolute right-0 top-[calc(100%+8px)] z-30 w-[min(100vw-2rem,420px)] rounded-md border border-[#E5E7EB] bg-white p-4 shadow-lg">
                    <div className="mb-4 flex items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => {
                          setRoleFilter("all")
                          setStatusFilter("all")
                          setUsersCurrentPage(1)
                        }}
                        disabled={roleFilter === "all" && statusFilter === "all"}
                        className="inline-flex items-center gap-1.5 text-sm font-medium text-[#9AA0A6] transition-colors hover:text-[#5F6368] disabled:opacity-40"
                      >
                        <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} />
                        Clear Filters
                      </button>
                      <button
                        type="button"
                        onClick={() => setFiltersOpen(false)}
                        className="rounded-md p-1 text-[#9AA0A6] hover:bg-[#F3F4F6] hover:text-[#5F6368]"
                        aria-label="Collapse filters"
                      >
                        <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-3 border-r border-[#E5E7EB] pr-4">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Role
                        </p>
                        {(
                          [
                            { value: "all", label: "All" },
                            { value: "admin", label: "Admin" },
                            { value: "editor", label: "Editor" },
                            { value: "viewer", label: "Viewer" },
                          ] as const
                        ).map((option) => (
                          <label
                            key={option.value}
                            className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                          >
                            <Checkbox
                              checked={roleFilter === option.value}
                              onCheckedChange={() => {
                                setRoleFilter(option.value)
                                setUsersCurrentPage(1)
                              }}
                              className="rounded-md"
                            />
                            {option.label}
                          </label>
                        ))}
                      </div>
                      <div className="space-y-3 pl-1">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Status
                        </p>
                        {(
                          [
                            { value: "all", label: "All" },
                            { value: "active", label: "Active" },
                            { value: "inactive", label: "Deactivated" },
                          ] as const
                        ).map((option) => (
                          <label
                            key={option.value}
                            className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                          >
                            <Checkbox
                              checked={statusFilter === option.value}
                              onCheckedChange={() => {
                                setStatusFilter(option.value)
                                setUsersCurrentPage(1)
                              }}
                              className="rounded-md"
                            />
                            {option.label}
                          </label>
                        ))}
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="space-y-4">
                {selectedCount > 0 && (
                  <div className="flex flex-col gap-3 rounded-lg border border-[#E5E7EB] bg-[#F9FAFB] px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <p className="text-sm font-medium text-[#202124]">
                      {selectedCount} user{selectedCount === 1 ? "" : "s"} selected
                    </p>
                    <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                      <Button type="button" variant="link" className="h-auto p-0 text-[#202124]" onClick={clearUserSelection}>
                        Clear selection
                      </Button>
                      <Button
                        type="button"
                        variant="destructive"
                        size="sm"
                        className="gap-2"
                        onClick={() => setBulkDeleteOpen(true)}
                      >
                        <Trash2 className="h-4 w-4" />
                        Delete selected
                      </Button>
                    </div>
                  </div>
                )}

                <div className="relative z-0 w-full overflow-x-auto rounded-lg border border-[#E5E7EB] bg-white">
                  <table className="w-full min-w-[720px] border-collapse">
                    <thead>
                      <tr className="bg-[#F3F4F6]">
                        <th className="w-[44px] border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                          <Checkbox checked={allVisibleSelected} onCheckedChange={(v) => toggleSelectAllVisible(!!v)} />
                        </th>
                        <th className="border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                          User
                        </th>
                        <th className="border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                          Role
                        </th>
                        <th className="border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                          Status
                        </th>
                        <th className="border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                          Created
                        </th>
                        <th className="w-[140px] border-b border-[#E5E7EB] px-4 py-3.5 text-right align-middle text-[14px] font-bold text-black">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {paginatedUsers.length === 0 ? (
                        <tr className="bg-white">
                          <td
                            colSpan={6}
                            className="border-b border-[#E5E7EB] px-4 py-8 text-center align-middle text-sm text-[#5F6368]"
                          >
                            No users match your filters.
                          </td>
                        </tr>
                      ) : (
                        paginatedUsers.map((user, rowIndex) => (
                          <tr
                            key={user.id}
                            className={cn(
                              "group h-12 transition-colors hover:bg-[#F3F4F6]",
                              rowIndex % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
                            )}
                          >
                            <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                              <Checkbox
                                checked={!!selectedIds[normalizeId(user.id)]}
                                onCheckedChange={(v) =>
                                  setSelectedIds((prev) => ({ ...prev, [normalizeId(user.id)]: !!v }))
                                }
                              />
                            </td>
                            <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                              <div className="flex items-center gap-3">
                                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#198754]/20 bg-[#198754]/10 text-[14px] font-semibold text-[#157347]">
                                  {getInitials(user.name)}
                                </div>
                                <div className="flex min-w-0 flex-col">
                                  <span className="truncate font-medium text-[#202124]">{user.name}</span>
                                  <span className="truncate text-[14px] text-[#5F6368]">{user.email}</span>
                                </div>
                              </div>
                            </td>
                            <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                              <Badge variant="outline" className="rounded-md text-[14px] font-medium">
                                {user.role.charAt(0).toUpperCase() + user.role.slice(1)}
                              </Badge>
                            </td>
                            <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                              <Badge
                                className={
                                  user.status === "active"
                                    ? "rounded-md border border-[#198754]/20 bg-[#198754]/10 text-[14px] text-[#157347] hover:bg-[#198754]/10"
                                    : "rounded-md border border-red-600/20 bg-red-600/10 text-[14px] text-red-700 hover:bg-red-600/10"
                                }
                                variant="outline"
                              >
                                {user.status === "active" ? "Active" : "Deactivated"}
                              </Badge>
                            </td>
                            <td className="whitespace-nowrap border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px] text-[#5F6368]">
                              {formatCreated(user)}
                            </td>
                            <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                              <div className="flex items-center justify-end gap-1.5">
                                <Button
                                  variant="outline"
                                  size="icon"
                                  className="h-8 w-8 rounded-md border-[#E5E7EB] shadow-none"
                                  onClick={() => openEdit(user)}
                                >
                                  <Pencil className="h-4 w-4" />
                                  <span className="sr-only">Edit user</span>
                                </Button>
                                <Button
                                  variant="outline"
                                  size="icon"
                                  className="h-8 w-8 rounded-md border-[#E5E7EB] text-red-600 shadow-none hover:border-red-200 hover:text-red-700"
                                  onClick={() => openDelete(user)}
                                >
                                  <Trash2 className="h-4 w-4" />
                                  <span className="sr-only">Delete user</span>
                                </Button>
                              </div>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
                <ProjectPagination
                  currentPage={usersCurrentPage}
                  totalPages={usersTotalPages}
                  totalCount={usersTotalCount}
                  pageSize={usersPageSize}
                  onPageChange={setUsersCurrentPage}
                  onPageSizeChange={(size) => {
                    setUsersPageSize(size)
                    setUsersCurrentPage(1)
                  }}
                />
              </div>
          </div>

          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogContent className="max-h-[90vh] overflow-y-auto rounded-lg border-[#E5E7EB] p-6 sm:max-w-[720px]">
              <DialogHeader className="space-y-1 text-left">
                <DialogTitle className="text-xl font-bold tracking-tight text-[#202124]">
                  Create User
                </DialogTitle>
                <DialogDescription className="text-sm text-[#5F6368]">
                  Add a new user and assign a role with specific permissions
                </DialogDescription>
              </DialogHeader>

              <form
                onSubmit={async (e) => {
                  if (newUserPassword !== newUserPasswordConfirm) {
                    e.preventDefault()
                    toast({
                      title: "Error",
                      description: "Passwords do not match",
                      variant: "destructive",
                    })
                    return
                  }
                  await handleAddUser(e)
                  setCreateOpen(false)
                }}
                className="space-y-5"
              >
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="newUserName" className="text-sm font-medium text-[#202124]">
                      Full Name <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <UserIcon
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="newUserName"
                        name="name"
                        placeholder="e.g. John Doe"
                        required
                        value={newUserName}
                        onChange={(e) => setNewUserName(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="newUserEmail" className="text-sm font-medium text-[#202124]">
                      Email Address <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <Mail
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="newUserEmail"
                        name="email"
                        type="email"
                        placeholder="e.g. john.doe@example.com"
                        required
                        value={newUserEmail}
                        onChange={(e) => setNewUserEmail(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                </div>

                <RoleCapabilityPicker
                  value={newUserRole}
                  onChange={setNewUserRole}
                  idPrefix="create-role"
                />

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="newUserPassword" className="text-sm font-medium text-[#202124]">
                      Password <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <Lock
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="newUserPassword"
                        type="password"
                        placeholder="Minimum 8 characters"
                        required
                        value={newUserPassword}
                        onChange={(e) => setNewUserPassword(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="newUserPasswordConfirm" className="text-sm font-medium text-[#202124]">
                      Confirm Password <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <Lock
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="newUserPasswordConfirm"
                        type="password"
                        placeholder="Re-enter password"
                        required
                        value={newUserPasswordConfirm}
                        onChange={(e) => setNewUserPasswordConfirm(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="newUserStatus" className="text-sm font-medium text-[#202124]">
                    Status
                  </Label>
                  <Select
                    value={newUserStatus}
                    onValueChange={(value: "active" | "inactive") => setNewUserStatus(value)}
                    required
                  >
                    <SelectTrigger className="h-10 rounded-md border-[#E5E7EB] shadow-none">
                      <SelectValue placeholder="Select status" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="active">Active</SelectItem>
                      <SelectItem value="inactive">Deactivated</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <DialogFooter className="gap-2 sm:gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setCreateOpen(false)}
                    className="h-10 rounded-md border-[#E5E7EB] bg-white px-4 text-sm font-medium text-[#202124] shadow-none hover:bg-[#F9FAFB]"
                  >
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    disabled={isAddingUser}
                    className="h-10 rounded-md bg-[#198754] px-4 text-sm font-semibold text-white shadow-none hover:bg-[#157347]"
                  >
                    {isAddingUser ? "Creating..." : "Create User"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>

          <Dialog
            open={editOpen}
            onOpenChange={(open) => {
              setEditOpen(open)
              if (!open) {
                setEditingUser(null)
                setEditPassword("")
                setEditPasswordConfirm("")
              }
            }}
          >
            <DialogContent className="max-h-[90vh] overflow-y-auto rounded-lg border-[#E5E7EB] p-6 sm:max-w-[720px]">
              <DialogHeader className="space-y-1 text-left">
                <DialogTitle className="text-xl font-bold tracking-tight text-[#202124]">
                  Edit User
                </DialogTitle>
                <DialogDescription className="text-sm text-[#5F6368]">
                  Update this user and review the permissions for their role
                </DialogDescription>
              </DialogHeader>

              <form
                onSubmit={async (e) => {
                  e.preventDefault()
                  if (!editingUser) return

                  if (editPassword !== editPasswordConfirm) {
                    toast({
                      title: "Error",
                      description: "Passwords do not match",
                      variant: "destructive",
                    })
                    return
                  }

                  setIsEditingUser(true)
                  const res = await updateUser(editingUser.id, {
                    name: editName,
                    email: editEmail,
                    role: editRole,
                    password: editPassword.trim().length ? editPassword : undefined,
                  })

                  if (!res.success) {
                    setIsEditingUser(false)
                    toast({
                      title: "Error",
                      description: res.message ?? "Failed to update user",
                      variant: "destructive",
                    })
                    return
                  }

                  const desiredActive = editStatus === "active"
                  if (desiredActive !== (editingUser.status === "active")) {
                    const statusRes = await setUserStatus(editingUser.id, desiredActive)
                    if (!statusRes.success) {
                      setIsEditingUser(false)
                      toast({
                        title: "Error",
                        description: statusRes.message ?? "Failed to update user status",
                        variant: "destructive",
                      })
                      return
                    }
                  }

                  await loadUsersPage()
                  setIsEditingUser(false)
                  setEditOpen(false)
                  toast({
                    title: "Updated",
                    description: "User updated successfully",
                    variant: "default",
                  })
                }}
                className="space-y-5"
              >
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="editUserName" className="text-sm font-medium text-[#202124]">
                      Full Name <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <UserIcon
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="editUserName"
                        placeholder="e.g. John Doe"
                        required
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="editUserEmail" className="text-sm font-medium text-[#202124]">
                      Email Address <span className="text-red-500">*</span>
                    </Label>
                    <div className="relative">
                      <Mail
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="editUserEmail"
                        type="email"
                        placeholder="e.g. john.doe@example.com"
                        required
                        value={editEmail}
                        onChange={(e) => setEditEmail(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                </div>

                <RoleCapabilityPicker
                  value={editRole}
                  onChange={setEditRole}
                  idPrefix="edit-role"
                />

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="editUserStatus" className="text-sm font-medium text-[#202124]">
                      Status
                    </Label>
                    <Select value={editStatus} onValueChange={(v: "active" | "inactive") => setEditStatus(v)}>
                      <SelectTrigger className="h-10 rounded-md border-[#E5E7EB] shadow-none">
                        <SelectValue placeholder="Select status" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="active">Active</SelectItem>
                        <SelectItem value="inactive">Deactivated</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="editUserPassword" className="text-sm font-medium text-[#202124]">
                      New Password
                    </Label>
                    <div className="relative">
                      <Lock
                        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                        strokeWidth={1.75}
                      />
                      <Input
                        id="editUserPassword"
                        type="password"
                        placeholder="Leave blank to keep existing"
                        value={editPassword}
                        onChange={(e) => setEditPassword(e.target.value)}
                        className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                      />
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="editUserPasswordConfirm" className="text-sm font-medium text-[#202124]">
                    Confirm Password
                  </Label>
                  <div className="relative">
                    <Lock
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                      strokeWidth={1.75}
                    />
                    <Input
                      id="editUserPasswordConfirm"
                      type="password"
                      placeholder="Re-enter new password"
                      value={editPasswordConfirm}
                      onChange={(e) => setEditPasswordConfirm(e.target.value)}
                      className="h-10 rounded-md border-[#E5E7EB] pl-9 shadow-none"
                    />
                  </div>
                </div>

                <DialogFooter className="gap-2 sm:gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setEditOpen(false)}
                    className="h-10 rounded-md border-[#E5E7EB] bg-white px-4 text-sm font-medium text-[#202124] shadow-none hover:bg-[#F9FAFB]"
                  >
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    disabled={isEditingUser}
                    className="h-10 rounded-md bg-[#198754] px-4 text-sm font-semibold text-white shadow-none hover:bg-[#157347]"
                  >
                    {isEditingUser ? "Saving..." : "Save Changes"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>

          <Dialog
            open={deleteOpen}
            onOpenChange={(open) => {
              setDeleteOpen(open)
              if (!open) setDeletingUser(null)
            }}
          >
            <DialogContent className="sm:max-w-md">
              <DialogHeader>
                <DialogTitle>Delete User</DialogTitle>
                <DialogDescription>
                  {deletingUser
                    ? `Are you sure you want to delete ${deletingUser.name} (${deletingUser.email})? This action cannot be undone.`
                    : "Are you sure you want to delete this user? This action cannot be undone."}
                </DialogDescription>
              </DialogHeader>

              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setDeleteOpen(false)}>
                  Cancel
                </Button>
                <Button
                  type="button"
                  variant="destructive"
                  disabled={!deletingUser || isDeletingUser}
                  onClick={async () => {
                    if (!deletingUser) return
                    setIsDeletingUser(true)
                    const res = await deleteUser(deletingUser.id)
                    if (!res.success) {
                      setIsDeletingUser(false)
                      toast({
                        title: "Error",
                        description: res.message ?? "Failed to delete user",
                        variant: "destructive",
                      })
                      return
                    }

                    await loadUsersPage()
                    setIsDeletingUser(false)
                    setDeleteOpen(false)
                    toast({
                      title: "Deleted",
                      description: "User deleted successfully",
                      variant: "default",
                    })
                  }}
                >
                  {isDeletingUser ? "Deleting..." : "Delete"}
                </Button>
                </DialogFooter>
            </DialogContent>
          </Dialog>

          <Dialog
            open={bulkDeleteOpen}
            onOpenChange={(open) => {
              setBulkDeleteOpen(open)
            }}
          >
            <DialogContent className="sm:max-w-md">
              <DialogHeader>
                <DialogTitle>Delete selected users</DialogTitle>
                <DialogDescription>
                  {bulkDeletableIds.length === 0 ? (
                    <>You cannot delete your own account. Clear selection or choose other users.</>
                  ) : (
                    <>
                      Permanently delete {bulkDeletableIds.length} user
                      {bulkDeletableIds.length === 1 ? "" : "s"}? This cannot be undone.
                      {bulkDeleteSkipsSelf ? (
                        <span className="mt-2 block text-muted-foreground">
                          Your account will be skipped and remain active.
                        </span>
                      ) : null}
                    </>
                  )}
                </DialogDescription>
              </DialogHeader>

              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setBulkDeleteOpen(false)}>
                  Cancel
                </Button>
                <Button
                  type="button"
                  variant="destructive"
                  disabled={bulkDeletableIds.length === 0 || isBulkDeleting}
                  onClick={async () => {
                    if (bulkDeletableIds.length === 0) {
                      toast({
                        title: "Nothing to delete",
                        description: "You cannot delete your own account.",
                        variant: "destructive",
                      })
                      return
                    }
                    setIsBulkDeleting(true)
                    try {
                      for (const idStr of bulkDeletableIds) {
                        const res = await deleteUser(idStr)
                        if (!res.success) {
                          toast({
                            title: "Error",
                            description: res.message ?? `Failed to delete user ${idStr}`,
                            variant: "destructive",
                          })
                          setIsBulkDeleting(false)
                          return
                        }
                      }
                      await loadUsersPage()
                      clearUserSelection()
                      setBulkDeleteOpen(false)
                      toast({
                        title: "Deleted",
                        description:
                          bulkDeletableIds.length === 1
                            ? "1 user deleted successfully."
                            : `${bulkDeletableIds.length} users deleted successfully.`,
                        variant: "default",
                      })
                    } finally {
                      setIsBulkDeleting(false)
                    }
                  }}
                >
                  {isBulkDeleting ? "Deleting..." : "Delete selected"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}

      {settingsTab === "activity" && (
        <div className="space-y-6">
          <SettingsActivityLog />
        </div>
      )}

      {settingsTab === "regional" && <RegionalSettings />}

      {/* {isAdmin && settingsTab === "heal_mappings" && (
        <HealInteractionMappingsSettings />
      )} */}

      {isAdmin && settingsTab === "white_labeling" && (
        <WhiteLabelingSettings embedded />
      )}

      {isAdmin && settingsTab === "interactions" && (
        <InteractionManagementPage />
      )}

      {settingsTab === "integrations" && (
        <div className="space-y-6">
          {activeIntegration === null ? (
            <>
              <div className="space-y-1">
                <h3 className="text-base font-semibold text-[#202124]">Integrations</h3>
                <p className="text-sm text-[#5F6368]">
                  Configure integrations and authentication for secure user access.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <button
                  type="button"
                  onClick={() => setActiveIntegration("sso")}
                  className="text-left rounded-lg border border-[#E5E7EB] bg-white transition-all hover:shadow-sm p-8 min-h-[200px] md:col-span-2 xl:col-span-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <div className="flex flex-col items-center text-center gap-5 h-full justify-center">
                    <div className="h-14 w-14 rounded-full bg-green-600/10 border border-green-600/20 flex items-center justify-center">
                      <Shield className="h-7 w-7 text-green-700" />
                    </div>
                    <div className="space-y-1">
                      <div className="text-xl font-semibold tracking-tight">SSO</div>
                      <div className="text-base text-muted-foreground max-w-[44ch]">
                        Configure Single Sign-On (SAML/OIDC) authentication for secure user access.
                      </div>
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={async () => {
                    setActiveIntegration("web_proxy")
                    await loadWebProxySettings()
                    await loadInactivePixelArchiveSettings()
                  }}
                  className="text-left rounded-lg border border-[#E5E7EB] bg-white transition-all hover:shadow-sm p-8 min-h-[200px] md:col-span-2 xl:col-span-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <div className="flex flex-col items-center text-center gap-5 h-full justify-center">
                    <div className="h-14 w-14 rounded-full bg-green-600/10 border border-green-600/20 flex items-center justify-center">
                      <Network className="h-7 w-7 text-green-700" />
                    </div>
                    <div className="space-y-1">
                      <div className="text-xl font-semibold tracking-tight">Web Proxy</div>
                      <div className="text-base text-muted-foreground max-w-[44ch]">
                        Configure and enable/disable proxy usage for web scanning and tracking analysis.
                      </div>
                    </div>
                  </div>
                </button>

                {/* {isAdmin ? (
                  <button
                    type="button"
                    onClick={() => setSettingsTab("heal_mappings")}
                    className="text-left rounded-lg border border-[#E5E7EB] bg-white transition-all hover:shadow-sm p-8 min-h-[200px] md:col-span-2 xl:col-span-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <div className="flex flex-col items-center text-center gap-5 h-full justify-center">
                      <div className="h-14 w-14 rounded-full bg-green-600/10 border border-green-600/20 flex items-center justify-center">
                        <GitBranch className="h-7 w-7 text-green-700" />
                      </div>
                      <div className="space-y-1">
                        <div className="text-xl font-semibold tracking-tight">Heal Mappings</div>
                        <div className="text-base text-muted-foreground max-w-[44ch]">
                          Configure Auto-Heal interaction triggers, scenario mappings, and path roots in the database.
                        </div>
                      </div>
                    </div>
                  </button>
                ) : null} */}
              </div>
            </>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div className="flex items-center gap-3">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setActiveIntegration(null)}
                    className="h-10 px-3"
                  >
                    <ChevronLeft className="h-4 w-4 mr-1" />
                    Back
                  </Button>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-2xl font-semibold tracking-tight">
                      {activeIntegration === "sso" ? "SSO Details" : "Web Proxy Details"}
                    </h3>
                    {activeIntegration === "web_proxy" && !isWebProxyLoading ? (
                      <Badge variant={webProxyEnabled ? "active" : "inactive"} size="sm">
                        {webProxyEnabled ? "Connected" : "Disconnected"}
                      </Badge>
                    ) : null}
                  </div>
                </div>

                <div className="flex items-center gap-3 flex-wrap justify-end">
                  {activeIntegration === "sso" ? (
                    <>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setSsoBasicOpen((v) => !v)}
                        className="h-10"
                      >
                        {ssoBasicOpen ? <ChevronUp className="h-4 w-4 mr-2" /> : <ChevronDown className="h-4 w-4 mr-2" />}
                        Collapse All
                      </Button>

                      <Button
                        type="button"
                        variant="destructive"
                        onClick={() => {
                          setSsoEnabled(false)
                          setSsoEntryPointUrl("")
                          setSsoIssuerEntityId("")
                          setSsoAcsUrl("")
                          setSsoSloUrl("")
                          toast({
                            title: "SSO Disabled",
                            description: "SSO configuration has been disabled.",
                            variant: "default",
                          })
                        }}
                        className="h-10"
                      >
                        <Trash2 className="h-4 w-4 mr-2" />
                        Disable SSO
                      </Button>

                      <Button
                        type="button"
                        onClick={() => {
                          if (ssoEnabled) {
                            const missing: string[] = []
                            if (!ssoEntryPointUrl.trim()) missing.push("Entry Point URL")
                            if (!ssoIssuerEntityId.trim()) missing.push("Issuer/Entity ID")
                            if (!ssoAcsUrl.trim()) missing.push("Callback URL")

                            if (missing.length) {
                              toast({
                                title: "Missing required fields",
                                description: `Please fill: ${missing.join(", ")}`,
                                variant: "destructive",
                              })
                              return
                            }
                          }

                          toast({
                            title: "Saved",
                            description: "SSO configuration saved successfully.",
                            variant: "default",
                          })
                        }}
                        className="h-10 bg-green-600 hover:bg-green-700"
                      >
                        <Save className="h-4 w-4 mr-2" />
                        Save
                      </Button>
                    </>
                  ) : (
                    <>
                      {webProxyEnabled ? (
                        <Button
                          type="button"
                          variant="destructive"
                          className="h-10 min-w-[11rem]"
                          disabled={isWebProxySaving}
                          onClick={async () => {
                            const ok = await saveWebProxySettings(false)
                            if (!ok) return
                          }}
                        >
                          <Trash2 className="h-4 w-4 mr-2" />
                          {isWebProxySaving ? "Disabling..." : "Disable Web Proxy"}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          className="h-10 min-w-[11rem] bg-green-600 hover:bg-green-700"
                          disabled={isWebProxySaving}
                          onClick={async () => {
                            if (!webProxyEntries.trim()) {
                              toast({
                                title: "Missing proxy details",
                                description: "Enter proxy entries before enabling Web Proxy.",
                                variant: "destructive",
                              })
                              return
                            }
                            const ok = await saveWebProxySettings(true)
                            if (!ok) return
                          }}
                        >
                          <Check className="h-4 w-4 mr-2" />
                          {isWebProxySaving ? "Enabling..." : "Enable Web Proxy"}
                        </Button>
                      )}
                      <Button
                        type="button"
                        className="h-10 bg-green-600 hover:bg-green-700"
                        disabled={isWebProxySaving}
                        onClick={async () => {
                          if (webProxyEnabled && !webProxyEntries.trim()) {
                            toast({
                              title: "Missing proxy details",
                              description: "Enter proxy entries before enabling Web Proxy.",
                              variant: "destructive",
                            })
                            return
                          }
                          await saveWebProxySettings(webProxyEnabled)
                        }}
                      >
                        <Save className="h-4 w-4 mr-2" />
                        {isWebProxySaving ? "Saving..." : "Save"}
                      </Button>
                    </>
                  )}
                </div>
              </div>

              {activeIntegration === "sso" ? (
                <div className="rounded-lg border border-[#E5E7EB] bg-white shadow-sm overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setSsoBasicOpen((v) => !v)}
                    className="w-full text-left px-6 py-4 flex items-center justify-between hover:bg-white transition-colors"
                  >
                    <div className="text-base font-semibold">Basic Configuration</div>
                    {ssoBasicOpen ? (
                      <ChevronUp className="h-5 w-5 text-muted-foreground" />
                    ) : (
                      <ChevronDown className="h-5 w-5 text-muted-foreground" />
                    )}
                  </button>

                  {ssoBasicOpen && (
                    <div className="px-6 pb-6 space-y-6">
                      <div className="flex items-center gap-3 pt-2">
                        <Checkbox
                          id="ssoEnabled"
                          checked={ssoEnabled}
                          onCheckedChange={(v) => setSsoEnabled(Boolean(v))}
                        />
                        <Label htmlFor="ssoEnabled" className="cursor-pointer">
                          Enable SSO Authentication
                        </Label>
                      </div>

                      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                        <div className="space-y-2">
                          <Label htmlFor="ssoEntryPointUrl">
                            Entry Point URL (IdP SSO URL) <span className="text-red-500">*</span>
                          </Label>
                          <Input
                            id="ssoEntryPointUrl"
                            value={ssoEntryPointUrl}
                            onChange={(e) => setSsoEntryPointUrl(e.target.value)}
                            placeholder=""
                            disabled={!ssoEnabled}
                          />
                        </div>

                        <div className="space-y-2">
                          <Label htmlFor="ssoIssuerEntityId">
                            Issuer/Entity ID (SP Entity ID) <span className="text-red-500">*</span>
                          </Label>
                          <Input
                            id="ssoIssuerEntityId"
                            value={ssoIssuerEntityId}
                            onChange={(e) => setSsoIssuerEntityId(e.target.value)}
                            placeholder=""
                            disabled={!ssoEnabled}
                          />
                        </div>

                        <div className="space-y-2">
                          <Label htmlFor="ssoAcsUrl">
                            Callback URL (ACS URL) <span className="text-red-500">*</span>
                          </Label>
                          <Input
                            id="ssoAcsUrl"
                            value={ssoAcsUrl}
                            onChange={(e) => setSsoAcsUrl(e.target.value)}
                            placeholder=""
                            disabled={!ssoEnabled}
                          />
                        </div>

                        <div className="space-y-2">
                          <div className="flex items-baseline gap-2">
                            <Label htmlFor="ssoSloUrl">Logout URL (SLO URL)</Label>
                            <span className="text-xs text-muted-foreground">(optional)</span>
                          </div>
                          <Input
                            id="ssoSloUrl"
                            value={ssoSloUrl}
                            onChange={(e) => setSsoSloUrl(e.target.value)}
                            placeholder=""
                            disabled={!ssoEnabled}
                          />
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="rounded-lg border border-[#E5E7EB] bg-white shadow-sm p-6 space-y-5">
                  {isWebProxyLoading ? (
                    <p className="text-sm text-muted-foreground">Loading Web Proxy settings...</p>
                  ) : (
                    <>
                      <p className="text-sm text-muted-foreground">
                        Configure proxy entries in format:
                        {" "}
                        <span className="font-mono text-xs">host:port:user:pass</span>
                        {" "}
                        (comma-separated for multiple entries).
                      </p>
                      <div className="space-y-2">
                        <Label htmlFor="webProxyEntries">Proxy Entries</Label>
                        <Textarea
                          id="webProxyEntries"
                          value={webProxyEntries}
                          onChange={(e) => setWebProxyEntries(e.target.value)}
                          placeholder="31.59.20.176:6754:user:pass,23.95.150.145:6114:user:pass"
                          rows={5}
                        />
                      </div>
                      <p className="text-sm text-muted-foreground">
                        When enabled and saved, Web Proxy is used for quick analytics scan and CTA tracking analysis.
                        When disabled, those flows run without proxy.
                      </p>
                      <div className="text-xs text-muted-foreground space-y-1">
                        <p>Source: {webProxySource === "database" ? "Saved in Settings" : "Not configured"}</p>
                        {webProxyUpdatedAt ? (
                          <p>Last updated: {formatDateTime(webProxyUpdatedAt) || "—"}</p>
                        ) : null}
                        {webProxyUpdatedBy ? <p>Updated by: {webProxyUpdatedBy}</p> : null}
                      </div>
                    </>
                  )}
                  </div>

                  <div className="rounded-lg border border-[#E5E7EB] bg-white shadow-sm p-6 space-y-5">
                    <div>
                      <h4 className="text-lg font-semibold tracking-tight">Inactive Pixel Archive</h4>
                      <p className="text-sm text-muted-foreground">
                        Archive pixels with no impressions, clicks, or conversions after the threshold below.
                      </p>
                    </div>

                    {isInactivePixelLoading ? (
                      <p className="text-sm text-muted-foreground">Loading Inactive Pixel Archive settings...</p>
                    ) : (
                      <>
                        <div className="flex items-center justify-between rounded-lg border border-[#E5E7EB] bg-white px-4 py-3">
                          <div>
                            <div className="font-medium">Auto-archive</div>
                            <div className="text-sm text-muted-foreground">Automatically move inactive pixels to the archive</div>
                          </div>
                          <Checkbox
                            checked={inactivePixelArchiveEnabled}
                            onCheckedChange={(v) => setInactivePixelArchiveEnabled(!!v)}
                          />
                        </div>

                        <div className="space-y-2">
                          <Label htmlFor="inactivePixelDays">Inactive for (days)</Label>
                          <Input
                            id="inactivePixelDays"
                            type="number"
                            min={1}
                            max={365}
                            value={inactivePixelDays}
                            onChange={(e) => setInactivePixelDays(Math.max(1, Math.min(Number(e.target.value || 7), 365)))}
                          />
                          <p className="text-sm text-muted-foreground">
                            Pixels with no performance activity for {inactivePixelDays} days will be archived automatically.
                          </p>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            className="bg-green-600 hover:bg-green-700"
                            disabled={isInactivePixelSaving}
                            onClick={async () => {
                              await saveInactivePixelArchiveSettings(inactivePixelArchiveEnabled, inactivePixelDays)
                            }}
                          >
                            {isInactivePixelSaving ? "Saving..." : "Save"}
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            disabled={isInactivePixelLoading || isInactivePixelSaving}
                            onClick={loadInactivePixelArchiveSettings}
                          >
                            Refresh
                          </Button>
                        </div>

                        <div className="text-xs text-muted-foreground space-y-1">
                          <p>Source: {inactivePixelSource === "database" ? "Saved in Settings" : "Not configured"}</p>
                          {inactivePixelUpdatedAt ? <p>Last updated: {formatDateTime(inactivePixelUpdatedAt) || "—"}</p> : null}
                          {inactivePixelUpdatedBy ? <p>Updated by: {inactivePixelUpdatedBy}</p> : null}
                        </div>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {!isAdmin && settingsTab === "password" && (
        <div className="space-y-6">
          <div className="rounded-lg border border-[#E5E7EB] bg-white shadow-sm p-6 space-y-4">
            <div>
              <h3 className="text-xl font-semibold tracking-tight">Change Password</h3>
              <p className="text-sm text-muted-foreground">Update your password using your current password.</p>
            </div>
            <form className="grid grid-cols-1 md:grid-cols-2 gap-4" onSubmit={handleSelfPasswordChange}>
              <div className="space-y-2 md:col-span-2">
                <Label htmlFor="currentPasswordInput">Current Password</Label>
                <Input
                  id="currentPasswordInput"
                  type="password"
                  value={currentPasswordInput}
                  onChange={(e) => setCurrentPasswordInput(e.target.value)}
                  placeholder="Enter current password"
                  autoComplete="current-password"
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="newPasswordInput">New Password</Label>
                <Input
                  id="newPasswordInput"
                  type="password"
                  value={newPasswordInput}
                  onChange={(e) => setNewPasswordInput(e.target.value)}
                  placeholder="Enter new password"
                  autoComplete="new-password"
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="confirmNewPasswordInput">Confirm New Password</Label>
                <Input
                  id="confirmNewPasswordInput"
                  type="password"
                  value={confirmNewPasswordInput}
                  onChange={(e) => setConfirmNewPasswordInput(e.target.value)}
                  placeholder="Confirm new password"
                  autoComplete="new-password"
                  required
                />
              </div>
              <div className="md:col-span-2 flex justify-end">
                <Button type="submit" className="bg-green-600 hover:bg-green-700" disabled={isChangingPassword}>
                  {isChangingPassword ? "Updating..." : "Change Password"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
