import type React from "react"
import type { Metadata } from "next"
import { Inter } from "next/font/google"
import "./globals.css"
import { Toaster } from "@/components/ui/toaster"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import { ErrorBoundary } from "@/components/error-boundary"
import { DevErrorHandler } from "@/components/dev-error-handler"

const inter = Inter({ subsets: ["latin"] })

interface RootLayoutProps {
  readonly children: React.ReactNode;
}

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={inter.className} suppressHydrationWarning>
        <ErrorBoundary>
          <QueryProvider>
            <LayoutWrapper>
              {children}
            </LayoutWrapper>
            <Toaster />
          </QueryProvider>
        </ErrorBoundary>
        <DevErrorHandler />
      </body>
    </html>
  )
}

export const metadata: Metadata = {
  title: "Quantix - Analytics Tag Manager",
  description: "Quantix - Web analytics and tag management platform",
  generator: 'v0.dev',
  icons: {
    icon: '/xerago-fav-icon.png',
  },
}