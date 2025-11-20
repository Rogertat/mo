"use client"

import { useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { AlertCircle, RefreshCw, Home } from 'lucide-react'

interface ErrorProps {
  error: Error & { digest?: string }
  reset: () => void
}

export default function Error({ error, reset }: ErrorProps) {
  useEffect(() => {
    // Log error to console for debugging (but don't show to user)
    console.error('Application error:', {
      message: error.message,
      stack: error.stack,
      digest: error.digest,
      name: error.name
    })
  }, [error])

  const isChunkError = 
    error.message?.includes('chunk') ||
    error.message?.includes('Loading chunk') ||
    error.message?.includes('Failed to fetch dynamically imported module') ||
    error.stack?.includes('_next/static/chunks')

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md rounded-lg bg-white p-8 shadow-lg">
        <div className="flex flex-col items-center text-center">
          <div className="mb-4 rounded-full bg-red-100 p-3">
            <AlertCircle className="h-8 w-8 text-red-600" />
          </div>
          
          <h1 className="mb-2 text-2xl font-bold text-gray-900">
            {isChunkError ? 'Loading Error' : 'Something went wrong'}
          </h1>
          
          <p className="mb-6 text-gray-600">
            {isChunkError 
              ? 'Failed to load application resources. This usually happens after a deployment.'
              : 'An unexpected error occurred. Please try again.'}
          </p>

          {process.env.NODE_ENV === 'development' && (
            <div className="mb-6 w-full rounded-md bg-gray-100 p-4 text-left">
              <p className="mb-2 text-sm font-semibold text-gray-700">Error Details:</p>
              <p className="text-xs text-gray-600 font-mono break-all">
                {error.message || 'Unknown error'}
              </p>
              {error.digest && (
                <p className="mt-2 text-xs text-gray-500">
                  Error ID: {error.digest}
                </p>
              )}
            </div>
          )}

          <div className="flex w-full gap-3">
            <Button
              onClick={reset}
              className="flex-1"
              variant="default"
            >
              <RefreshCw className="mr-2 h-4 w-4" />
              Try Again
            </Button>
            <Button
              onClick={() => {
                window.location.href = '/'
              }}
              className="flex-1"
              variant="outline"
            >
              <Home className="mr-2 h-4 w-4" />
              Go Home
            </Button>
          </div>

          {isChunkError && (
            <p className="mt-4 text-xs text-gray-500">
              Tip: Try clearing your browser cache or doing a hard refresh (Ctrl+Shift+R)
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

