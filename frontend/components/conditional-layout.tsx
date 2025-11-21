"use client"

import { usePathname } from 'next/navigation'
import dynamic from 'next/dynamic'
import { Suspense } from 'react'

// Dynamic imports with error handling for chunk loading issues in dev
const ChunkErrorHandler = dynamic(
  () => import("@/components/chunk-error-handler").then(mod => ({ default: mod.ChunkErrorHandler })).catch((err) => {
    console.error('[ConditionalProviders] Failed to load ChunkErrorHandler:', err);
    return { default: () => null };
  }),
  { ssr: false }
);

const QueryProvider = dynamic(
  () => import("@/components/query-provider").then(mod => ({ default: mod.QueryProvider })).catch((err) => {
    console.error('[ConditionalProviders] Failed to load QueryProvider:', err);
    // Return a fallback that just renders children
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false }
);

const LayoutWrapper = dynamic(
  () => import("@/components/layout-wrapper").then(mod => ({ default: mod.LayoutWrapper })).catch((err) => {
    console.error('[ConditionalProviders] Failed to load LayoutWrapper:', err);
    // Return a fallback that just renders children
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false }
);

const AuthGuard = dynamic(
  () => import("@/components/AuthGuard").catch((err) => {
    console.error('[ConditionalProviders] Failed to load AuthGuard:', err);
    // Return a fallback that just renders children (no auth protection)
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false }
);

const Toaster = dynamic(
  () => import("@/components/ui/toaster").then(mod => ({ default: mod.Toaster })).catch((err) => {
    console.error('[ConditionalProviders] Failed to load Toaster:', err);
    return { default: () => null };
  }),
  { ssr: false }
);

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
  // Wrap in Suspense to handle loading states gracefully
  return (
    <Suspense fallback={<>{children}</>}>
      <ChunkErrorHandler />
      <QueryProvider>
        <AuthGuard>
          <LayoutWrapper>
            {children}
          </LayoutWrapper>
        </AuthGuard>
        <Toaster />
      </QueryProvider>
    </Suspense>
  )
}

export default ConditionalProviders

