"use client"

import { FileText, Settings, Tag, TestTube, Home, Menu } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useState, useEffect } from "react"
import Image from "next/image"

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

interface User {
  name: string
  email: string
  role: string
}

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
    icon: TestTube,
    matchPaths: ["/xrapper"] // Match xrapper pages
  },
  {
    title: "Settings",
    url: "http://10.100.21.224:8013/admin/login",
    icon: Settings,
    matchPaths: [] // External link, no path matching
  },
]

export function AppSidebar() {
  const pathname = usePathname()
  const { toggleSidebar, state } = useSidebar()
  const [user, setUser] = useState<User | null>(null)
  
  // Check if sidebar is collapsed
  const collapsed = state === "collapsed"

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

  // Function to check if a menu item should be active
  const isMenuItemActive = (item: typeof menuItems[0]) => {
    // For external links, don't highlight
    if (item.url.startsWith('http')) {
      return false
    }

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
        <div className="flex items-center gap-2 px-2 py-2">
          <Button variant="ghost" size="icon" onClick={toggleSidebar} className="-ml-2">
            <Menu className="h-5 w-5" />
            <span className="sr-only">Toggle Sidebar</span>
          </Button>
          {!collapsed && (
            <div className="flex items-center gap-2">
              <Image
                src="/quantix_logo.png" // Change this to your actual logo filename
                alt="Company Logo"
                width={100}
                height={100}
                className="flex-shrink-0"
                onError={(e) => {
                  // Fallback to text if image fails to load
                  e.currentTarget.style.display = 'none'
                  const textFallback = e.currentTarget.nextElementSibling as HTMLElement
                  if (textFallback) textFallback.style.display = 'block'
                }}
              />
            </div>
          )}
        </div>
      </SidebarHeader>
      
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {menuItems.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton
                    asChild
                    isActive={isMenuItemActive(item)}
                    className="data-[active=true]:text-primary"
                  >
                    <Link 
                      href={item.url}
                      target={item.url.startsWith('http') ? '_blank' : undefined}
                      rel={item.url.startsWith('http') ? 'noopener noreferrer' : undefined}
                    >
                      <item.icon />
                      <span>{item.title}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <div className={`py-3 border-t border-[#d3d3d3] ${collapsed ? 'px-2' : 'px-4'}`}>
          <div className={`flex items-center ${collapsed ? 'justify-center' : 'space-x-3 p-2'}`}>
            <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center flex-shrink-0">
              <span className="text-gray-600 font-semibold text-sm">
                {user?.name ? user.name.charAt(0).toUpperCase() : 'A'}
              </span>
            </div>
            {!collapsed && (
              <>
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium text-gray-700 truncate">
                    {user?.name || 'Admin'}
                  </div>
                  <div className="text-xs text-gray-500 truncate">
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