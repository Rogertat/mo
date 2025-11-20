/** @type {import('next').NextConfig} */
const nextConfig = {
  eslint: {
    ignoreDuringBuilds: true,
  },
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  // Disable dev tools UI (Speed Insights indicator/toolbar)
  devIndicators: false,
  
  // Disable Next.js error overlay in development
  // This prevents "Application error: a client-side exception has occurred" from showing
  onDemandEntries: {
    // Period (in ms) where the server will keep pages in the buffer
    maxInactiveAge: 25 * 1000,
    // Number of pages that should be kept simultaneously without being disposed
    pagesBufferLength: 2,
  },
  
  // Explicitly use webpack (Next.js 16 defaults to Turbopack)
  // Turbopack is disabled - we use webpack for advanced chunk optimization
  
  // Enhanced chunk optimization for production only
  // In development, use simpler chunking to avoid frequent rebuilds and page refreshes
  webpack: (config, { isServer, dev }) => {
    // Only apply aggressive chunking in production to avoid frequent dev rebuilds
    if (!isServer && !dev) {
      // Production: Apply aggressive chunk splitting for optimal bundle size
      config.optimization = {
        ...config.optimization,
        splitChunks: {
          chunks: 'all',
          cacheGroups: {
            default: {
              minChunks: 2,
              priority: -20,
              reuseExistingChunk: true,
            },
            vendor: {
              test: /[\\/]node_modules[\\/]/,
              name: 'vendors',
              priority: -10,
              chunks: 'all',
              enforce: true,
            },
            // Separate large UI libraries
            radix: {
              test: /[\\/]node_modules[\\/]@radix-ui[\\/]/,
              name: 'radix-ui',
              priority: 20,
              chunks: 'all',
              enforce: true,
            },
            // Separate chart libraries
            charts: {
              test: /[\\/]node_modules[\\/](recharts)[\\/]/,
              name: 'charts',
              priority: 20,
              chunks: 'all',
              enforce: true,
            },
            // Separate export libraries (large dependencies)
            exportLibs: {
              test: /[\\/]node_modules[\\/](xlsx|jspdf|docx|file-saver|html2canvas|jszip)[\\/]/,
              name: 'export-libs',
              priority: 20,
              chunks: 'all',
              enforce: true,
            },
            framework: {
              test: /[\\/]node_modules[\\/](react|react-dom|next)[\\/]/,
              name: 'framework',
              priority: 10,
              chunks: 'all',
              enforce: true,
            },
            // Audit components - separate chunk for better code splitting
            auditComponents: {
              test: /[\\/]components[\\/](audit-|project-|custom-url)/,
              name: 'audit-components',
              priority: 15,
              chunks: 'all',
              enforce: true,
            },
          },
        },
        // Add runtime chunk to isolate webpack runtime
        runtimeChunk: {
          name: 'runtime',
        },
      }
    } else if (!isServer && dev) {
      // Development: Use simpler configuration to reduce rebuilds and prevent frequent refreshes
      config.optimization = {
        ...config.optimization,
        // Use Next.js default chunking in development for faster rebuilds
        splitChunks: {
          chunks: 'all',
          cacheGroups: {
            default: false,
            vendors: false,
          },
        },
      }
      
      // Optimize watch options to reduce unnecessary rebuilds
      config.watchOptions = {
        ...config.watchOptions,
        ignored: ['**/node_modules/**', '**/.next/**'],
        aggregateTimeout: 300,
        poll: false,
      }
    }
    return config
  },

  async headers() {
    return [
      {
        // Prevent HTML/document caching - always serve fresh HTML
        // This ensures initial page loads always get latest chunk references
        source: '/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: 'no-store, no-cache, must-revalidate, proxy-revalidate, max-age=0',
          },
          {
            key: 'Pragma',
            value: 'no-cache',
          },
          {
            key: 'Expires',
            value: '0',
          },
        ],
        // Only apply to HTML pages (not static assets)
        has: [
          {
            type: 'header',
            key: 'accept',
            value: 'text/html',
          },
        ],
      },
      {
        // Static chunks - cache forever (immutable, content-based hashing)
        // These are safe to cache because filenames include content hash
        source: '/_next/static/chunks/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
        ],
      },
      {
        // Other static assets - cache aggressively
        source: '/_next/static/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
        ],
      },
      {
        // Build manifest - never cache (critical for chunk loading)
        // This ensures clients always get the latest chunk references
        source: '/_next/static/buildManifest.js',
        headers: [
          {
            key: 'Cache-Control',
            value: 'no-store, no-cache, must-revalidate',
          },
        ],
      },
    ]
  },
}

export default nextConfig
