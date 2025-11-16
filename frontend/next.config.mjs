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
  
  // Optimize chunk loading and reduce chunk errors
  webpack: (config, { isServer, dev }) => {
    // Only optimize in production builds
    if (!dev && !isServer) {
      config.optimization = {
        ...config.optimization,
        // Better chunk splitting to reduce loading errors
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
            },
            framework: {
              test: /[\\/]node_modules[\\/](react|react-dom|next)[\\/]/,
              name: 'framework',
              priority: 10,
              chunks: 'all',
              enforce: true,
            },
          },
        },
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
    ]
  },
}

export default nextConfig
