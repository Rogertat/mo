'use client';

import dynamic from 'next/dynamic';
import { Suspense } from 'react';

// Dynamic import with error handling for chunk loading issues in dev
const NewLogin = dynamic(
  () => import('@/components/new-login').catch((err) => {
    console.error('[LoginPage] Failed to load NewLogin component:', err);
    // Return a fallback component that retries on click
    return {
      default: () => (
        <div className="min-h-screen flex items-center justify-center bg-white">
          <div className="text-center p-8">
            <h2 className="text-xl font-semibold mb-4">Failed to load login page</h2>
            <p className="text-gray-600 mb-4">This is usually a temporary issue. Please try:</p>
            <ol className="text-left text-sm text-gray-600 mb-6 space-y-2 max-w-md mx-auto">
              <li>1. Hard refresh the page (Ctrl+Shift+R or Cmd+Shift+R)</li>
              <li>2. Clear browser cache</li>
              <li>3. Try again in a few seconds</li>
            </ol>
            <button
              onClick={() => window.location.reload()}
              className="px-4 py-2 bg-green-600 text-white rounded hover:bg-green-700"
            >
              Reload Page
            </button>
          </div>
        </div>
      ),
    };
  }),
  {
    ssr: false,
    loading: () => (
      <div className="min-h-screen flex items-center justify-center bg-white">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600 mx-auto mb-4"></div>
          <p className="text-gray-600">Loading login page...</p>
        </div>
      </div>
    ),
  }
);

export default function LoginPage() {
  // Preload is handled in login/layout.tsx to avoid duplicates
  // This reduces JavaScript execution on login page
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-white">
          <div className="text-center">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600 mx-auto mb-4"></div>
            <p className="text-gray-600">Loading...</p>
          </div>
        </div>
      }
    >
      <NewLogin />
    </Suspense>
  );
}
