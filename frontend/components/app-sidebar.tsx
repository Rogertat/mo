"use client"

import { FileText, Settings, Tag, TestTube, Home, Menu } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"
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
  },
  {
    title: "XDR",
    url: "/xdr",
    icon: FileText,
  },
  {
    title: "Auto-Tag",
    url: "/auto-tag",
    icon: Tag,
  },
  {
    title: "Xrapper",
    url: "/xrapper",
    icon: TestTube,
  },
  {
    title: "Settings",
    url: "http://10.100.21.224:8013/admin/login",
    icon: Settings,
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

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="flex items-center gap-2 px-2 py-2">
          <Button variant="ghost" size="icon" onClick={toggleSidebar} className="-ml-2">
            <Menu className="h-5 w-5" />
            <span className="sr-only">Toggle Sidebar</span>
          </Button>
          <span className="font-bold text-2xl group-data-[state=collapsed]:hidden">
            <span className="text-secondary">Xelera</span>
          </span>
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
                    isActive={pathname === item.url}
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