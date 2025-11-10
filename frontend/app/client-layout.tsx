"use client"

import type React from "react"
import { usePathname } from "next/navigation"
// import { SidebarProvider } from "@/components/ui/sidebar"
// import { AppSidebar } from "@/components/app-sidebar"
import { ProgressProvider } from "@/context/progress-context"
import { GlobalStatusBar } from "@/components/global-status-bar"


interface ClientLayoutProps {
  readonly children: React.ReactNode
}

export default function ClientLayout({ children }: ClientLayoutProps) {
  const pathname = usePathname()

  // Define paths where the status bar should be displayed
  const showStatusBar =
    pathname.startsWith("/xdr") || 
    pathname.startsWith("/auto-tag") || 
    pathname.startsWith("/xrapper")

  return (
    // <SidebarProvider>
      // <AppSidebar />
      <ProgressProvider>
        <main className="flex-1 overflow-x-hidden max-w-full">
          {showStatusBar && <GlobalStatusBar />}
          {children}
        </main>
      </ProgressProvider>
    // </SidebarProvider>
  )
}