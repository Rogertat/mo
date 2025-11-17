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
  
  // Enhanced chunk optimization for all environments (dev, test, production)
  webpack: (config, { isServer, dev }) => {
    // Optimize chunking for both dev and production
    if (!isServer) {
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
    }
    return config
  },

  async headers() {
    // Detect environment from build-time or runtime
    // Check for dev/test environments - these need less aggressive caching
    const envVar = process.env.NEXT_PUBLIC_APP_ENVIRONMENT
    const nodeEnv = process.env.NODE_ENV
    const isDev = envVar === 'development' || 
                  envVar === 'test' ||
                  nodeEnv === 'development'
    
    // Debug logging for environment detection (helps troubleshoot chunk errors)
    if (typeof console !== 'undefined') {
      console.log('[Next Config] Environment Detection:', {
        NEXT_PUBLIC_APP_ENVIRONMENT: envVar || 'not set',
        NODE_ENV: nodeEnv || 'not set',
        isDev: isDev,
        cacheStrategy: isDev ? 'NO-CACHE (dev/test)' : 'AGGRESSIVE (production)',
        timestamp: new Date().toISOString()
      })
    }
    
    // In dev/test: Less aggressive caching to prevent CDN from serving stale chunks
    // In production: Aggressive caching for performance
    const chunkCacheControl = isDev
      ? 'public, max-age=0, must-revalidate' // No caching in dev/test - always fetch fresh
      : 'public, max-age=31536000, immutable' // Cache forever in production
    
    const staticCacheControl = isDev
      ? 'public, max-age=0, must-revalidate' // No caching in dev/test
      : 'public, max-age=31536000, immutable' // Cache forever in production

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
          // Add CDN-specific headers to prevent caching
          {
            key: 'CDN-Cache-Control',
            value: 'no-store',
          },
          {
            key: 'Cloudflare-CDN-Cache-Control',
            value: 'no-store',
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
        // Static chunks - environment-aware caching
        // In dev/test: no caching to prevent stale chunks
        // In production: cache forever (immutable, content-based hashing)
        source: '/_next/static/chunks/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: chunkCacheControl,
          },
          // Add CDN cache control headers
          {
            key: 'CDN-Cache-Control',
            value: isDev ? 'no-store' : 'public, max-age=31536000',
          },
          {
            key: 'Cloudflare-CDN-Cache-Control',
            value: isDev ? 'no-store' : 'public, max-age=31536000',
          },
        ],
      },
      {
        // Runtime chunk - never cache (critical for chunk loading)
        // This is the webpack runtime that loads chunks
        source: '/_next/static/chunks/runtime.js',
        headers: [
          {
            key: 'Cache-Control',
            value: 'no-store, no-cache, must-revalidate',
          },
          {
            key: 'CDN-Cache-Control',
            value: 'no-store',
          },
          {
            key: 'Cloudflare-CDN-Cache-Control',
            value: 'no-store',
          },
        ],
      },
      {
        // Other static assets - environment-aware caching
        source: '/_next/static/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: staticCacheControl,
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
          {
            key: 'CDN-Cache-Control',
            value: 'no-store',
          },
          {
            key: 'Cloudflare-CDN-Cache-Control',
            value: 'no-store',
          },
        ],
      },
      {
        // Webpack manifest - never cache
        source: '/_next/static/webpack.js',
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
