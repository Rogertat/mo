"use client"

import { usePathname } from "next/navigation"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { TipsProvider } from "@/context/tips-context"
import { ProgressProvider } from "@/context/progress-context"

interface LayoutWrapperProps {
  readonly children: React.ReactNode
}

export function LayoutWrapper({ children }: LayoutWrapperProps) {
  const pathname = usePathname()
  const isLoginPage = pathname === "/login"

  if (isLoginPage) {
    return <>{children}</>
  }

  return (
    <ProgressProvider>
      <TipsProvider>
        <SidebarProvider>
          <AppSidebar />
          <main className="flex-1">{children}</main>
        </SidebarProvider>
      </TipsProvider>
    </ProgressProvider>
  )
}