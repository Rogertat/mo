"use client"

import { useLocation } from "react-router-dom"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { TipsProvider } from "@/context/tips-context"
import { usePreventBackNavigation } from "@/hooks/usePreventBackNavigation"

interface LayoutWrapperProps {
  readonly children: React.ReactNode
}

export function LayoutWrapper({ children }: LayoutWrapperProps) {
  const pathname = useLocation().pathname
  const isLoginPage = pathname === "/login"

  // Prevent back navigation to login page for authenticated users
  // Hook is called unconditionally (React rules), but only active on non-login pages
  usePreventBackNavigation('/')

  // Login page: Return children immediately without heavy components
  // This significantly improves login page performance by skipping sidebar, tips, etc.
  if (isLoginPage) {
    return <>{children}</>
  }

  // Other pages: Full layout with sidebar and all features
  return (
    <TipsProvider>
      <SidebarProvider defaultOpen={false}>
        <AppSidebar />
        <main className="flex-1 overflow-x-hidden max-w-full h-screen overflow-y-auto">{children}</main>
      </SidebarProvider>
    </TipsProvider>
  )
}