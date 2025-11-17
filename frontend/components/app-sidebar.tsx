"use client"

import { FileText, Settings, Tag, CheckCircle, Home, Menu, FileSearch } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useState, useEffect, useMemo } from "react"
import { useApiConfig } from "@/hooks/use-api-config"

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
import { getAdminUrl } from "@/lib/api-config"

interface User {
  name: string
  email: string
  role: string
}

export function AppSidebar() {
  const pathname = usePathname()
  const { toggleSidebar, state, setOpen } = useSidebar()
  const [user, setUser] = useState<User | null>(null)
  const [adminUrl, setAdminUrl] = useState<string>('https://demoadmin.xerago.com/admin/')
  
  // Check if sidebar is collapsed
  const collapsed = state === "collapsed"

  // Handle navigation item click - only expand if collapsed, don't auto-close
  const handleNavItemClick = (item: typeof menuItems[0]) => {
    // Skip sidebar behavior for external links (Settings)
    if (item.url.startsWith('http')) {
      return
    }

    // Only expand if sidebar is collapsed, don't close it when navigating
    if (collapsed) {
      setOpen(true)
    }
    // Removed the auto-close behavior - sidebar should stay open during navigation
  }

  // Get user data from localStorage
  useEffect(() => {
    const userData = localStorage.getItem('user')
    if (userData) {
      try {
        const parsedUser = JSON.parse(userData)
        setUser(parsedUser)
      } catch (error) {
        console.error('Error parsing user data:', error)
      }
    }
  }, [])

  // Get admin URL from environment config
  useEffect(() => {
    if (typeof window !== 'undefined') {
      try {
        const url = getAdminUrl()
        setAdminUrl(url)
      } catch (error) {
        console.error('Error loading admin URL:', error)
      }
    }
  }, [])

  // Define menu items with dynamic admin URL
  const menuItems = [
    {
      title: "Dashboard",
      url: "/",
      icon: Home,
      matchPaths: ["/"] // Exact match for dashboard
    },
    {
      title: "Design",
      url: "/xdr",
      icon: FileText,
      matchPaths: ["/xdr", "/xdr/goals"] // Match XDR and goals pages
    },
    {
      title: "Deploy",
      url: "/auto-tag",
      icon: Tag,
      matchPaths: ["/auto-tag"] // Match auto-tag pages
    },
    {
      title: "Validate",
      url: "/xrapper",
      icon: CheckCircle,
      matchPaths: ["/xrapper"] // Match xrapper pages
    },
    {
      title: "Audit",
      url: "/audit",
      icon: FileSearch,
      matchPaths: ["/audit"] // Match audit pages
    },
    {
      title: "Settings",
      url: adminUrl,
      icon: Settings,
      matchPaths: [adminUrl] // External admin settings page
    },
  ]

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
    <Sidebar collapsible="icon">
      <SidebarHeader>
        {collapsed ? (
          // Collapsed state - centered logo as toggle button
          <div className="flex items-center justify-center py-3 border-b border-border/40">
            <Button variant="ghost" size="icon" onClick={toggleSidebar} className="h-8 w-8 hover:bg-accent p-1">
              <img 
                src="/tagkpi_logo_mini.png" 
                alt="TagKPI Logo" 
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
            <Link href="/" className="flex items-center gap-2 hover:opacity-80 transition-opacity cursor-pointer">
              <img 
                src="/tagkpi_logo.png" 
                alt="TagKPI Logo" 
                className="rounded-lg object-contain"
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
                      href={item.url} 
                      onClick={() => handleNavItemClick(item)}
                      target={item.title === "Settings" ? "_blank" : undefined}
                      rel={item.title === "Settings" ? "noopener noreferrer" : undefined}
                    >
                      <item.icon className={`h-4 w-4 ${isMenuItemActive(item) ? 'text-green-600' : ''}`} />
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
                    {user?.role || 'Employee'}
                  </div>
                </div>
                <div className="flex-shrink-0">
                  <Logout />
                </div>
              </>
            )}
          </div>
        </div>
      </SidebarFooter>
    </Sidebar>
  )
}