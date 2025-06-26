import type React from "react"
import type { Metadata } from "next"
import { Inter } from "next/font/google"
import "./globals.css"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/app-sidebar"
import { Toaster } from "@/components/ui/toaster"
import { QueryProvider } from "@/components/query-provider"

const inter = Inter({ subsets: ["latin"] })

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={inter.className} suppressHydrationWarning>
        <QueryProvider>
          <SidebarProvider>
            <AppSidebar />
            <main className="flex-1">{children}</main>
          </SidebarProvider>
          <Toaster />
        </QueryProvider>
      </body>
    </html>
  )
}

export const metadata: Metadata = {
  title: "Xelera - Analytics Tag Manager",
  description: "Xelera - Web analytics and tag management platform",
  generator: 'v0.dev',
  icons: {
    icon: '/xerago-fav-icon.png',
  },
}