"use client"

import React, { Suspense, useEffect, useState } from "react"
import { useLocation } from "react-router-dom"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"
import { Toaster } from "@/components/ui/toaster"
import { TipsProvider } from "@/context/tips-context"
import { ProgressProvider } from "@/context/progress-context"
import { deferToIdle } from "@/lib/performance-utils"

// Inline placeholder so server and client output identical JSX (no shared reference).
const getPlaceholder = () => (
  <div className="flex items-center justify-center min-h-screen" suppressHydrationWarning />
)

// Conditionally load heavy components only for non-login pages
const ConditionalProviders = ({ children }: { children: React.ReactNode }) => {
  const [mounted, setMounted] = useState(false)
  const pathname = useLocation().pathname

  useEffect(() => {
    // Defer showing real tree until after hydration (next tick) to avoid mismatch with LoadableComponent/Suspense.
    const t = requestAnimationFrame(() => setMounted(true))
    return () => cancelAnimationFrame(t)
  }, [])

  const isPublicAuthPage = pathname === "/login" || pathname === "/signup"

  useEffect(() => {
    if (!mounted || isPublicAuthPage) return
    return deferToIdle(() => {
      void import("@/lib/audit-interaction-filter-config").then((mod) => {
        mod.preloadAuditInteractionFilters()
      })
    })
  }, [mounted, isPublicAuthPage])

  // Before mount: same single div on server and client. No Suspense, no children.
  if (!mounted) {
    return getPlaceholder()
  }

  // Login page: minimal providers
  if (isPublicAuthPage) {
    return <>{children}</>
  }

  // Non-login: full component stack. ProgressProvider wraps routes that use useProgress (xdr/goals, auto-tag, xrapper).
  return (
    <Suspense fallback={getPlaceholder()}>
      <QueryProvider>
        <AuthGuard>
          <ProgressProvider>
            <TipsProvider>
              <LayoutWrapper>
                {children}
              </LayoutWrapper>
            </TipsProvider>
          </ProgressProvider>
        </AuthGuard>
        <Toaster />
      </QueryProvider>
    </Suspense>
  )
}

export default ConditionalProviders

