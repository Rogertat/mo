"use client"

import { usePathname } from 'next/navigation'
import dynamic from 'next/dynamic'
import { Suspense } from 'react'

// Dynamic imports with error handling for chunk loading issues in dev
const ChunkErrorHandler = dynamic(
  () => import("@/components/chunk-error-handler").then(mod => {
    if (!mod || typeof mod.ChunkErrorHandler !== 'function') {
      console.warn('[ConditionalProviders] ChunkErrorHandler not available, using fallback');
      return { default: () => null };
    }
    return { default: mod.ChunkErrorHandler };
  }).catch((err) => {
    console.error('[ConditionalProviders] Failed to load ChunkErrorHandler:', err);
    return { default: () => null };
  }),
  { ssr: false, loading: () => null }
);

const QueryProvider = dynamic(
  () => import("@/components/query-provider").then(mod => {
    if (!mod || typeof mod.QueryProvider !== 'function') {
      console.warn('[ConditionalProviders] QueryProvider not available, using fallback');
      return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
    }
    return { default: mod.QueryProvider };
  }).catch((err) => {
    console.error('[ConditionalProviders] Failed to load QueryProvider:', err);
    // Return a fallback that just renders children
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false, loading: () => null }
);

const LayoutWrapper = dynamic(
  () => import("@/components/layout-wrapper").then(mod => {
    if (!mod || typeof mod.LayoutWrapper !== 'function') {
      console.warn('[ConditionalProviders] LayoutWrapper not available, using fallback');
      return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
    }
    return { default: mod.LayoutWrapper };
  }).catch((err) => {
    console.error('[ConditionalProviders] Failed to load LayoutWrapper:', err);
    // Return a fallback that just renders children
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false, loading: () => null }
);

const AuthGuard = dynamic(
  () => import("@/components/AuthGuard").then(mod => {
    if (!mod || typeof mod.default !== 'function') {
      console.warn('[ConditionalProviders] AuthGuard not available, using fallback');
      return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
    }
    return { default: mod.default };
  }).catch((err) => {
    console.error('[ConditionalProviders] Failed to load AuthGuard:', err);
    // Return a fallback that just renders children (no auth protection)
    return { default: ({ children }: { children: React.ReactNode }) => <>{children}</> };
  }),
  { ssr: false, loading: () => null }
);

const Toaster = dynamic(
  () => import("@/components/ui/toaster").then(mod => {
    // Safety check: Ensure module and Toaster export exist before accessing
    if (!mod || typeof mod.Toaster !== 'function') {
      console.warn('[ConditionalProviders] Toaster not available, using fallback');
      return { default: () => null };
    }
    return { default: mod.Toaster };
  }).catch((err) => {
    console.error('[ConditionalProviders] Failed to load Toaster:', err);
    return { default: () => null };
  }),
  { 
    ssr: false,
    loading: () => null  // Prevent rendering issues during load
  }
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

