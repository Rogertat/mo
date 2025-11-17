import dynamic from 'next/dynamic'
import { retryImport } from './retry-dynamic-import'
import type { ComponentType } from 'react'

/**
 * Creates a dynamic import with automatic retry for chunk loading errors
 * This is a permanent solution that handles chunk errors at the import level
 * 
 * @param importFn - Function that returns a dynamic import promise
 * @param options - Next.js dynamic import options (loading, ssr, etc.)
 * @returns A dynamically imported component with retry logic
 * 
 * @example
 * ```tsx
 * const MyComponent = dynamicWithRetry(
 *   () => import('@/components/MyComponent').then(m => ({ default: m.MyComponent })),
 *   { loading: () => <LoadingSpinner /> }
 * )
 * ```
 */
export function dynamicWithRetry<T extends ComponentType<any>>(
  importFn: () => Promise<{ default: T }>,
  options?: Parameters<typeof dynamic>[1]
) {
  return dynamic(
    () => retryImport(importFn, {
      maxRetries: 3,
      initialDelay: 100,
      maxDelay: 2000,
      onRetry: (attempt, error) => {
        console.warn(`[DynamicImport] Retrying chunk load (attempt ${attempt}):`, error.message)
      }
    }),
    {
      ssr: false, // Disable SSR for client-heavy components to avoid hydration issues
      ...options,
    }
  )
}

