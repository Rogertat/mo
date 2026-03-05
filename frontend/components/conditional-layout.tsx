"use client"

import React, { Suspense, useEffect, useState } from "react"
import { usePathname } from "next/navigation"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"
import { Toaster } from "@/components/ui/toaster"
import { TipsProvider } from "@/context/tips-context"

// Inline placeholder so server and client output identical JSX (no shared reference).
const getPlaceholder = () => (
  <div className="flex items-center justify-center min-h-screen" suppressHydrationWarning />
)

// Conditionally load heavy components only for non-login pages
const ConditionalProviders = ({ children }: { children: React.ReactNode }) => {
  const [mounted, setMounted] = useState(false)
  const pathname = usePathname()

  useEffect(() => {
    // Defer showing real tree until after hydration (next tick) to avoid mismatch with LoadableComponent/Suspense.
    const t = requestAnimationFrame(() => setMounted(true))
    return () => cancelAnimationFrame(t)
  }, [])

  // Before mount: same single div on server and client. No Suspense, no children.
  if (!mounted) {
    return getPlaceholder()
  }

  const isLoginPage = pathname === "/login"

  // Login page: minimal providers
  if (isLoginPage) {
    return <>{children}</>
  }

  // Non-login: full component stack. TipsProvider wraps early so Dashboard/useTips work even if LayoutWrapper fails.
  return (
    <Suspense fallback={getPlaceholder()}>
      <ChunkErrorHandler />
      <QueryProvider>
        <AuthGuard>
          <TipsProvider>
            <LayoutWrapper>
              {children}
            </LayoutWrapper>
          </TipsProvider>
        </AuthGuard>
        <Toaster />
      </QueryProvider>
    </Suspense>
  )
}

export default ConditionalProviders

