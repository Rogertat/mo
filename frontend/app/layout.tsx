import type React from "react"
import type { Metadata } from "next"
import { Inter } from "next/font/google"
import "./globals.css"
import dynamic from "next/dynamic"

// Defer non-critical components to reduce initial JS bundle
const Toaster = dynamic(() => import("@/components/ui/toaster").then(mod => ({ default: mod.Toaster })), {
  ssr: false,
})

const ChunkErrorHandler = dynamic(() => import("@/components/chunk-error-handler").then(mod => ({ default: mod.ChunkErrorHandler })), {
  ssr: false,
})

// Keep critical components for SSR
import { QueryProvider } from "@/components/query-provider"

// Defer non-critical layout components
const LayoutWrapper = dynamic(() => import("@/components/layout-wrapper").then(mod => ({ default: mod.LayoutWrapper })), {
  ssr: true, // Keep SSR for layout wrapper
});

const AuthGuard = dynamic(() => import("@/components/AuthGuard"), {
  ssr: true, // Keep SSR for auth guard
});

const inter = Inter({ 
  subsets: ["latin"],
  display: 'swap', // Prevent FOIT (Flash of Invisible Text)
  preload: true,
  fallback: ['system-ui', 'arial'],
  variable: '--font-inter',
})

interface RootLayoutProps {
  readonly children: React.ReactNode;
}

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en" suppressHydrationWarning className="overflow-x-hidden overflow-y-hidden max-w-full h-full">
      <head>
        {/* Preconnect to API for faster requests */}
        <link rel="preconnect" href="https://tagkpitest-api.xerago.com" />
        <link rel="dns-prefetch" href="https://tagkpitest-api.xerago.com" />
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