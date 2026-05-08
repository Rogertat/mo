"use client"

import { FileText, Settings, Tag, CheckCircle, Home, Menu, FileSearch } from "lucide-react"
import { Link, useLocation } from "react-router-dom"
import { useState, useEffect } from "react"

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
  useSidebar,
} from "@/components/ui/sidebar"
import { Button } from "@/components/ui/button"
import Logout from "@/components/logout" // Import your Logout component
import { TRUE_MEASURE_LOGO_URL } from "@/lib/true-measure-logo"

interface User {
  name: string
  email: string
  role: string
}

export function AppSidebar() {
  const pathname = useLocation().pathname
  const { toggleSidebar, state, setOpen, isMobile } = useSidebar()
  const [user, setUser] = useState<User | null>(null)
  
  // Check if sidebar is collapsed
  const collapsed = state === "collapsed"

  // Handle navigation item click - only expand if collapsed, don't auto-close
  const handleNavItemClick = (item: { url: string }) => {
    // Only expand if sidebar is collapsed, don't close it when navigating
    if (collapsed) {
      setOpen(true)
    }
    // Removed the auto-close behavior - sidebar should stay open during navigation
  }

  const handleSidebarMouseEnter = () => {
    if (!isMobile && collapsed) {
      setOpen(true)
    }
  }

  const handleSidebarMouseLeave = () => {
    if (!isMobile) {
      setOpen(false)
    }
  }

  // Get user data from storage
  useEffect(() => {
    const userData = sessionStorage.getItem('user') || localStorage.getItem('user')
    if (userData) {
      try {
        const parsedUser = JSON.parse(userData)
        setUser(parsedUser)
      } catch (error) {
        console.error('Error parsing user data:', error)
      }
    }
  }, [pathname])

  // Define menu items with dynamic admin URL
  const isAdmin = (user?.role || "").toLowerCase() === "admin"
  const roleDisplayName = (() => {
    const role = String(user?.role || "").trim().toLowerCase()
    if (role === "viewer") return "Analyst"
    if (!role) return "Employee"
    return user?.role
  })()
  const menuItems = [
    {
      title: "Dashboard",
      url: "/",
      icon: Home,
      matchPaths: ["/"] // Exact match for dashboard
    },
    {
      title: "Audit",
      url: "/audit",
      icon: FileSearch,
      matchPaths: ["/audit"] // Match audit pages
    },
    ...(isAdmin
      ? [
          {
            title: "Define Goals",
            url: "/define-goal",
            icon: FileText,
            matchPaths: ["/define-goal", "/xdr"],
          },
        ]
      : []),
    {
      title: "Deploy",
      url: "/deploy",
      icon: Tag,
      matchPaths: ["/deploy", "/auto-tag"]
    },
    ...(isAdmin
      ? [
          {
            title: "Validate",
            url: "/validate",
            icon: CheckCircle,
            matchPaths: ["/validate", "/xrapper"],
          },
        ]
      : []),
  ]

  // Settings menu item – external admin URL (demoadmin)
  const settingsItem = {
    title: "Settings",
    url: "/settings",
    icon: Settings,
    matchPaths: ["/settings"]
  }

  // Per-icon optical alignment classes.
  // Keep these independent so each symbol can be tuned without affecting others.
  const iconAlignmentClasses: Record<string, string> = {
    Dashboard: "",
    Audit: "",
    Deploy: "",
    "Define Goals": "",
    Validate: "",
    Settings: "-translate-x-1.5",
  }

  // Function to check if a menu item should be active
  const isMenuItemActive = (item: typeof menuItems[0]) => {
    // For dashboard, exact match only
    if (item.url === "/" && pathname === "/") {
      return true
    }

    // For other items, check if pathname starts with any of the match paths
    return item.matchPaths.some(matchPath => {
      if (matchPath === "/") {
        return pathname === "/" // Exact match for root
      }
      return pathname.startsWith(matchPath)
    })
  }

  return (
    <Sidebar
      collapsible="icon"
      onMouseEnter={handleSidebarMouseEnter}
      onMouseLeave={handleSidebarMouseLeave}
    >
      <SidebarHeader>
        {collapsed ? (
          // Collapsed state - centered logo as toggle button
          <div className="flex items-center justify-center py-3 border-b border-border/40">
            <Button variant="ghost" size="icon" onClick={toggleSidebar} className="h-8 w-8 hover:bg-accent p-1">
              <img
                src={TRUE_MEASURE_LOGO_URL}
                alt="true measure logo"
                className="h-6 w-6 rounded object-contain"
              />
              <span className="sr-only">Toggle Sidebar</span>
            </Button>
          </div>
        ) : (
          // Expanded state - menu button and logo
          <div className="flex items-center gap-3 px-2 py-4 border-b border-border/40">
            <Button variant="ghost" size="icon" onClick={toggleSidebar} className="h-8 w-8 hover:bg-accent">
              <Menu className="h-4 w-4" />
              <span className="sr-only">Toggle Sidebar</span>
            </Button>
            <Link to="/" className="flex items-center gap-2 hover:opacity-80 transition-opacity cursor-pointer">
              <img
                src={TRUE_MEASURE_LOGO_URL}
                alt="true measure logo"
                className="w-[140px] h-auto rounded-lg object-contain object-left"
              />
            </Link>
          </div>
        )}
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
                    className="data-[active=true]:text-green-600 hover:bg-transparent transition-colors duration-200 rounded-lg h-11 px-3"
                  >
                    <Link 
                      to={item.url} 
                      onClick={() => handleNavItemClick(item)}
                    >
                      <span className="inline-flex h-4 w-4 items-center justify-center">
                        <item.icon className={`h-4 w-4 ${iconAlignmentClasses[item.title] || ""} ${isMenuItemActive(item) ? 'text-green-600' : ''}`} />
                      </span>
                      <span className={`text-sm font-medium ${isMenuItemActive(item) ? 'text-green-600' : ''}`}>{item.title}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <div className="border-t border-border/40">
          {/* Settings menu item */}
          <div className={`${collapsed ? 'px-2 py-2' : 'px-2 py-2'}`}>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  asChild
                  isActive={isMenuItemActive(settingsItem)}
                  className="data-[active=true]:text-green-600 hover:bg-transparent transition-colors duration-200 rounded-lg h-11 px-3"
                >
                  <Link to={settingsItem.url} onClick={() => handleNavItemClick(settingsItem)}>
                    <span className="inline-flex h-4 w-4 items-center justify-center">
                      <Settings className={`h-4 w-4 ${iconAlignmentClasses.Settings} ${isMenuItemActive(settingsItem) ? 'text-green-600' : ''}`} />
                    </span>
                    <span className={`text-sm font-medium ${isMenuItemActive(settingsItem) ? 'text-green-600' : ''}`}>{settingsItem.title}</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </div>
          
          {/* Admin profile section */}
          <div className={`border-t border-border/40 ${collapsed ? 'py-3 px-2' : 'p-3'}`}>
            <div className={`flex items-center ${collapsed ? 'justify-center' : 'gap-3'}`}>
              <div className={`${collapsed ? 'w-6 h-6' : 'w-8 h-8'} rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0 border border-primary/20`}>
                <span className={`text-primary font-semibold ${collapsed ? 'text-xs' : 'text-sm'}`}>
                  {user?.name ? user.name.charAt(0).toUpperCase() : 'A'}
                </span>
              </div>
              {!collapsed && (
                <>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-foreground truncate">
                      {user?.name || 'Admin'}
                    </div>
                    <div className="text-xs text-muted-foreground truncate">
                      {roleDisplayName}
                    </div>
                  </div>
                  <div className="flex-shrink-0">
                    <Logout />
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      </SidebarFooter>
    </Sidebar>
  )
}