"use client"

import { FileText, Settings, Tag, TestTube, Home, Menu } from "lucide-react" // Added Menu icon
import Link from "next/link"
import { usePathname } from "next/navigation"

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar, // Added useSidebar hook
} from "@/components/ui/sidebar"
import { Button } from "@/components/ui/button" // Added Button import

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
  // {
  //   title: "Settings",
  //   url: "/settings",
  //   icon: Settings,
  // },
  {
    title: "Settings",
    url: "http://10.100.21.224:8013/admin/login",
    icon: Settings,
  },
]

export function AppSidebar() {
  const pathname = usePathname()
  const { toggleSidebar } = useSidebar() // Get toggleSidebar from hook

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
            {/* <span className="text-primary">.ai</span> */}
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
    </Sidebar>
  )
}
