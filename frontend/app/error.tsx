'use client'

import { useEffect } from 'react'

interface ErrorProps {
  error: Error & { digest?: string }
  reset: () => void
}

export default function AppError({ error, reset }: Readonly<ErrorProps>) {
  useEffect(() => {
    // Log error for debugging
    console.error('Application error:', error)
    
    // Check if it's a chunk loading error
    const isChunkError = 
      error?.message?.includes('Loading chunk') ||
      error?.message?.includes('ChunkLoadError') ||
      error?.message?.includes('Failed to fetch dynamically imported module') ||
      error?.stack?.includes('_next/static/chunks')
    
    if (isChunkError) {
      // For chunk errors, automatically reload after a short delay
      console.warn('Chunk error detected, reloading page...')
      setTimeout(() => {
        window.location.reload()
      }, 1000)
      return
    }
  }, [error])

  return (
    <div className="min-h-screen flex items-center justify-center bg-white">
      <div className="text-center p-8 max-w-md">
        <h2 className="text-2xl font-bold mb-4 text-gray-900">Something went wrong</h2>
        <p className="text-gray-600 mb-6">
          {error?.message?.includes('Loading chunk') || error?.message?.includes('ChunkLoadError')
            ? 'The application is updating. Please wait...'
            : 'An unexpected error occurred. Please try again.'}
        </p>
        <div className="space-y-3">
          <button
            onClick={() => reset()}
            className="px-4 py-2 bg-green-600 text-white rounded hover:bg-green-700 mr-3"
          >
            Try again
          </button>
          <button
            onClick={() => window.location.reload()}
            className="px-4 py-2 bg-gray-600 text-white rounded hover:bg-gray-700"
          >
            Reload page
          </button>
        </div>
        {process.env.NODE_ENV === 'development' && (
          <details className="mt-6 text-left">
            <summary className="cursor-pointer text-sm text-gray-500 mb-2">Error details</summary>
            <pre className="text-xs bg-gray-100 p-3 rounded overflow-auto">
              {error?.message}
              {error?.stack && `\n\n${error.stack}`}
            </pre>
          </details>
        )}
      </div>
    </div>
  )
}

