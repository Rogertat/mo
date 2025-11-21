"use client"

import { usePathname } from 'next/navigation'
import { Toaster } from "@/components/ui/toaster"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"

// Conditionally load heavy components only for non-login pages
// This significantly reduces initial bundle size for login page
const ConditionalProviders = ({ children }: { children: React.ReactNode }) => {
  const pathname = usePathname()
  const isLoginPage = pathname === '/login'

  // Login page: Minimal components only (no heavy providers)
  if (isLoginPage) {
    return <>{children}</>
  }

  // Other pages: Full component stack with all providers
  return (
    <>
      <ChunkErrorHandler />
      <QueryProvider>
        <AuthGuard>
          <LayoutWrapper>
            {children}
          </LayoutWrapper>
        </AuthGuard>
        <Toaster />
      </QueryProvider>
    </>
  )
}

export default ConditionalProviders

