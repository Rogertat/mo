"use client"

import { usePathname } from "next/navigation"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { TipsProvider } from "@/context/tips-context"
import { usePreventBackNavigation } from "@/hooks/usePreventBackNavigation"

interface LayoutWrapperProps {
  readonly children: React.ReactNode
}

export function LayoutWrapper({ children }: LayoutWrapperProps) {
  const pathname = usePathname()
  const isLoginPage = pathname === "/login"

  // Prevent back navigation to login page for authenticated users
  usePreventBackNavigation('/')

  if (isLoginPage) {
    return <>{children}</>
  }

  return (
    <TipsProvider>
      <SidebarProvider>
        <AppSidebar />
        <main className="flex-1 overflow-x-hidden max-w-full h-screen overflow-y-auto">{children}</main>
      </SidebarProvider>
    </TipsProvider>
  )
}