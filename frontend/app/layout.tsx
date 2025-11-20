import type React from "react"
import type { Metadata } from "next"
import Script from "next/script"
import { Inter } from "next/font/google"
import "./globals.css"
import { Toaster } from "@/components/ui/toaster"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import { ErrorOverlaySuppressor } from "@/components/error-overlay-suppressor"

const inter = Inter({ subsets: ["latin"] })

interface RootLayoutProps {
  readonly children: React.ReactNode;
}

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en" suppressHydrationWarning className="overflow-x-hidden overflow-y-hidden max-w-full h-full">
      <body className={`${inter.className} overflow-x-hidden overflow-y-hidden max-w-full h-full`} suppressHydrationWarning>
        {/* Disable Next.js error overlay at the earliest possible moment */}
        <Script
          id="suppress-error-overlay"
          strategy="beforeInteractive"
          dangerouslySetInnerHTML={{
            __html: `
              if (typeof window !== 'undefined') {
                // Disable Next.js error overlay
                window.__NEXT_DATA__ = window.__NEXT_DATA__ || {};
                window.__NEXT_DATA__.err = null;
                
                // Suppress error overlay initialization
                const originalError = window.onerror;
                window.onerror = function(msg, url, line, col, error) {
                  if (msg && (msg.includes('Application error') || msg.includes('client-side exception'))) {
                    return true; // Suppress error
                  }
                  if (originalError) {
                    return originalError.apply(this, arguments);
                  }
                  return false;
                };
              }
            `,
          }}
        />
        <ErrorOverlaySuppressor />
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