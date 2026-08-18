"use client"

import { Settings, Home, FileSearch, ClipboardCheck, Blocks, CalendarDays, LayoutDashboard } from "lucide-react"
import { Link, useLocation } from "react-router-dom"
import { useState, useEffect, useCallback } from "react"

import { listDeployRequests } from "@/lib/api/approvals-api"
import { approvalsNavForRole } from "@/lib/approvals-nav"
import { isApprovalEnabled, loadApprovalMode } from "@/lib/approval-mode"
import { canAccessWorkspaceAdminScreens, getStoredUserRole } from "@/lib/user-roles"
import { useVisibleInterval } from "@/hooks/use-visible-interval"

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarFooter,
} from "@/components/ui/sidebar"
import Logout from "@/components/logout"
import { TrueMeasureBrandLockup } from "@/components/true-measure-brand-lockup"

interface User {
  name: string
  email: string
  role: string
}

type SidebarNavItem = {
  title: string
  url: string
  icon: typeof Home
  matchPaths: string[]
  badgeCount?: number
}

export function AppSidebar() {
  const pathname = useLocation().pathname
  const [user, setUser] = useState<User | null>(null)

  useEffect(() => {
    const userData = sessionStorage.getItem("user") ?? localStorage.getItem("user")
    if (userData) {
      try {
        const parsedUser = JSON.parse(userData)
        setUser(parsedUser)
      } catch (error) {
        console.error("Error parsing user data:", error)
      }
    }
  }, [pathname])

  const normalizedRole = String(user?.role ?? "").trim().toLowerCase() || getStoredUserRole()
  const roleDisplayName = (() => {
    if (normalizedRole === "admin") return "Admin"
    if (normalizedRole === "editor") return "Editor"
    if (normalizedRole === "viewer") return "Viewer"
    return user?.role ?? "User"
  })()

  const isAdmin = canAccessWorkspaceAdminScreens(normalizedRole)
  const [pendingApprovals, setPendingApprovals] = useState(0)
  const [approvalGateOn, setApprovalGateOn] = useState(isApprovalEnabled)
  useEffect(() => {
    void loadApprovalMode().then((enabled) => setApprovalGateOn(enabled))
  }, [pathname])
  const refreshPendingApprovals = useCallback(async () => {
    if (!isAdmin || !approvalGateOn) return
    try {
      const rows = await listDeployRequests({ status: "pending" })
      setPendingApprovals(rows.length)
    } catch {
      // Badge is best-effort; the next tick retries.
    }
  }, [isAdmin, approvalGateOn])
  useVisibleInterval(refreshPendingApprovals, 30_000)

  const approvalsNav = approvalGateOn
    ? approvalsNavForRole(normalizedRole, pendingApprovals)
    : null

  const menuItems: SidebarNavItem[] = [
    {
      title: "Dashboard",
      url: "/dashboard",
      icon: LayoutDashboard,
      matchPaths: ["/dashboard"],
    },
    {
      title: "Inspect the Site",
      url: "/",
      icon: Home,
      matchPaths: ["/"],
    },
    {
      title: "Sites & findings",
      url: "/audit",
      icon: FileSearch,
      matchPaths: ["/audit"],
    },
    {
      title: "Schedule",
      url: "/schedule",
      icon: CalendarDays,
      matchPaths: ["/schedule"],
    },
    ...(approvalsNav
      ? [
          {
            title: approvalsNav.title,
            url: approvalsNav.url,
            icon: ClipboardCheck,
            matchPaths: ["/approvals"],
            badgeCount: approvalsNav.badgeCount,
          },
        ]
      : []),
    ...(isAdmin
      ? [
          {
            title: "Configuration",
            url: "/configuration/integrations",
            icon: Blocks,
            matchPaths: ["/configuration"],
          },
          {
            title: "Settings",
            url: "/settings",
            icon: Settings,
            matchPaths: ["/settings"],
          },
        ]
      : []),
  ]

  const isMenuItemActive = (item: SidebarNavItem) => {
    if (item.url === "/" && pathname === "/") {
      return true
    }
    // Keep Sites & findings inactive on Schedule (and other sibling routes).
    if (item.url === "/audit" && pathname.startsWith("/schedule")) {
      return false
    }
    return item.matchPaths.some((matchPath) => {
      if (matchPath === "/") {
        return pathname === "/"
      }
      return pathname.startsWith(matchPath)
    })
  }

  return (
    <Sidebar collapsible="none" className="border-r border-sidebar-border">
      <SidebarHeader>
        <div className="flex items-center gap-3 px-2 py-4 border-b border-border/40">
          <Link
            to="/"
            className="flex min-w-0 flex-1 items-center hover:opacity-80 transition-opacity cursor-pointer"
          >
            <TrueMeasureBrandLockup variant="sidebar-expanded" className="max-w-full" />
          </Link>
        </div>
      </SidebarHeader>

      <SidebarContent className="px-2 py-4">
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu className="space-y-1">
              {menuItems.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton
                    asChild
                    isActive={isMenuItemActive(item)}
                    className="hover:bg-transparent transition-colors duration-200 rounded-sm h-11 px-3 data-[active=true]:bg-primary data-[active=true]:text-white data-[active=true]:hover:bg-primary data-[active=true]:hover:text-white"
                  >
                    <Link to={item.url}>
                      <span className="inline-flex size-4 shrink-0 items-center justify-center">
                        <item.icon
                          className={`size-4 ${isMenuItemActive(item) ? "text-white" : ""}`}
                        />
                      </span>
                      <span
                        className={`text-sm font-medium ${
                          isMenuItemActive(item) ? "text-white" : ""
                        }`}
                      >
                        {item.title}
                      </span>
                      {typeof item.badgeCount === "number" && item.badgeCount > 0 ? (
                        <span className="ml-auto inline-flex min-w-5 items-center justify-center rounded-full bg-amber-500 px-1.5 text-[0.65rem] font-semibold text-white">
                          {item.badgeCount}
                        </span>
                      ) : null}
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <div className="border-t border-border/40 p-3">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0 border border-primary/20">
              <span className="text-primary font-semibold text-sm">
                {(user?.name ?? user?.email ?? "U").charAt(0).toUpperCase()}
              </span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium text-foreground truncate">
                {user?.name ?? user?.email ?? "User"}
              </div>
              <div className="text-xs text-muted-foreground truncate">{roleDisplayName}</div>
            </div>
            <div className="flex-shrink-0">
              <Logout />
            </div>
          </div>
        </div>
      </SidebarFooter>
    </Sidebar>
  )
}
