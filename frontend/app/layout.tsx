import type React from "react"
import type { Metadata } from "next"
import { Inter } from "next/font/google"
import "./globals.css"

// Import components directly - layout is a server component
// Client-only components will be handled by their own "use client" directives
import { Toaster } from "@/components/ui/toaster"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"

const inter = Inter({ 
  subsets: ["latin"],
  display: 'swap', // Prevent FOIT (Flash of Invisible Text)
  preload: true,
  fallback: ['system-ui', 'arial'],
  variable: '--font-inter',
  // Optimize font loading - reduce layout shift
  adjustFontFallback: true,
  // Preload critical font weights
  weight: ['400', '500', '600', '700'],
})

interface RootLayoutProps {
  readonly children: React.ReactNode;
}

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en" suppressHydrationWarning className="overflow-x-hidden overflow-y-hidden max-w-full h-full">
      <head>
        {/* Preconnect to API for faster requests - Critical for LCP */}
        <link rel="preconnect" href="https://tagkpitest-api.xerago.com" />
        <link rel="dns-prefetch" href="https://tagkpitest-api.xerago.com" />
        
        {/* Resource hints for fonts - Optimize font loading */}
        <link rel="preconnect" href="https://fonts.googleapis.com" crossOrigin="anonymous" />
        <link rel="dns-prefetch" href="https://fonts.gstatic.com" />
        
        {/* Preload critical resources for faster initial load */}
        <link rel="preload" href="/tagkpi_logo.png" as="image" fetchPriority="high" />
        
        {/* DNS prefetch for external resources */}
        <link rel="dns-prefetch" href="https://fonts.googleapis.com" />
      </head>
      <body className={`${inter.variable} font-sans overflow-x-hidden overflow-y-hidden max-w-full h-full`} suppressHydrationWarning>
        <ChunkErrorHandler />
        <QueryProvider>
          <AuthGuard>
            <LayoutWrapper>
              {children}
            </LayoutWrapper>
          </AuthGuard>
          <Toaster />
        </QueryProvider>
      </body>
    </html>
  )
}

export const metadata: Metadata = {
  title: "AutoAnalytics - Analytics Tag Manager",
  description: "AutoAnalytics - Web analytics and tag management platform",
  generator: 'v0.dev',
  icons: {
    icon: '/xerago-fav-icon.png',
  },
}