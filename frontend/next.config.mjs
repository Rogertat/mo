/** @type {import('next').NextConfig} */
const nextConfig = {
  // Disable ETags in production to prevent stale chunk issues
  // Keep ETags enabled in dev for better HMR performance
  generateEtags: process.env.NODE_ENV === 'production' ? false : true,
  
  eslint: {
    ignoreDuringBuilds: true,
  },
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: false, // Enable Next.js image optimization
    formats: ['image/avif', 'image/webp'],
    deviceSizes: [640, 750, 828, 1080, 1200, 1920],
    imageSizes: [16, 32, 48, 64, 96, 128, 256, 384],
    minimumCacheTTL: 31536000, // Cache optimized images for 1 year (immutable)
  },
  // Disable dev tools UI (Speed Insights indicator/toolbar)
  devIndicators: false,
  
  // Explicitly use webpack (Next.js 16 defaults to Turbopack)
  // Turbopack is disabled - we use webpack for advanced chunk optimization
  
  // Enhanced chunk optimization for production only
  // In development, use simpler chunking to avoid frequent rebuilds and page refreshes
  webpack: (config, { isServer, dev }) => {
    // Configure for modern browsers - disable legacy transforms
    if (!isServer) {
      // Target modern browsers - no IE11, no legacy polyfills
      config.target = ['web', 'es2020'];
    }
    
    // Only apply aggressive chunking in production to avoid frequent dev rebuilds
    if (!isServer && !dev) {
      // Production: Apply aggressive chunk splitting for optimal bundle size
      config.optimization = {
        ...config.optimization,
        // Ensure minification is enabled for ALL chunks including runtime
        minimize: true,
        minimizer: [
          // Use SWC minifier (faster than Terser)
          // This ensures webpack runtime chunk is also minified
          ...(config.optimization.minimizer || []),
        ],
        splitChunks: {
          chunks: 'all',
          // Don't set global maxSize - let cacheGroups control it
          minSize: 20000, // 20KB min - prevents too many tiny chunks
          cacheGroups: {
            default: {
              minChunks: 2,
              priority: -20,
              reuseExistingChunk: true,
              maxSize: 200000,
            },
            vendor: {
              test: /[\\/]node_modules[\\/]/,
              name: 'vendors',
              priority: -10,
              chunks: 'all',
              enforce: true,
              maxSize: 200000, // 200KB max per vendor chunk
            },
            // Separate lucide-react into its own chunk and ensure tree-shaking
            // This prevents it from being split into multiple chunks
            // Note: Login page uses inline SVGs, so lucide-react won't load there
            lucide: {
              test: /[\\/]node_modules[\\/]lucide-react[\\/]/,
              name: 'lucide-icons',
              priority: 25,
              chunks: 'all',
              enforce: true,
              reuseExistingChunk: true,
              // Prevent splitting - keep all lucide icons in one chunk
              // Remove maxSize constraint to allow single chunk
            },
            // Separate large UI libraries
            radix: {
              test: /[\\/]node_modules[\\/]@radix-ui[\\/]/,
              name: 'radix-ui',
              priority: 20,
              chunks: 'all',
              enforce: true,
              maxSize: 300000, // 300KB max for Radix UI
            },
            // Separate chart libraries
            charts: {
              test: /[\\/]node_modules[\\/](recharts)[\\/]/,
              name: 'charts',
              priority: 20,
              chunks: 'all',
              enforce: true,
              maxSize: 300000, // 300KB max for charts
            },
            // Separate export libraries (large dependencies)
            exportLibs: {
              test: /[\\/]node_modules[\\/](xlsx|jspdf|docx|file-saver|html2canvas|jszip)[\\/]/,
              name: 'export-libs',
              priority: 20,
              chunks: 'all',
              enforce: true,
              maxSize: 500000, // 500KB max for export libraries (they're large)
            },
            framework: {
              test: /[\\/]node_modules[\\/](react|react-dom|next)[\\/]/,
              name: 'framework',
              priority: 10,
              chunks: 'all',
              enforce: true,
              maxSize: 500000, // 500KB max for framework chunk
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
        // Add runtime chunk to isolate webpack runtime (will be minified)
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
      
      // Improve module resolution for dynamic imports in dev mode
      config.resolve = {
        ...config.resolve,
        // Ensure proper module resolution for dynamic imports
        fullySpecified: false,
      }
      
      // Ensure proper public path for chunks in dev
      if (!config.output) {
        config.output = {}
      }
      config.output.publicPath = '/_next/'
    }
    return config
  },

  async headers() {
    // In production: use no-store to prevent stale chunks
    // In development: allow short cache for HMR to work properly
    const isProduction = process.env.NODE_ENV === 'production'
    const chunkCacheControl = isProduction 
      ? 'no-store' 
      : 'public, max-age=0, must-revalidate' // Short cache in dev for HMR
    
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
        // Strict Content Security Policy for login page
        // Note: connect-src allows calls to the known backend API domains
        source: '/login',
        headers: [
          {
            key: 'Content-Security-Policy',
            value:
              "default-src 'self'; " +
              "script-src 'self'; " +
              "style-src 'self'; " +
              "img-src 'self' data:; " +
              "font-src 'self'; " +
              "connect-src 'self' https://tagkpidev-api.xerago.com https://tagkpitest-api.xerago.com https://xelera-api.xerago.com; " +
              "frame-ancestors 'none';",
          },
        ],
      },
      {
        // All _next/* files - environment-aware caching
        // Production: no-store to prevent stale chunks
        // Development: short cache for HMR compatibility
        source: '/_next/:path*',
        headers: [
          {
            key: 'Cache-Control',
            value: chunkCacheControl,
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
      {
        // Cache images aggressively
        source: '/:path*.{png,jpg,jpeg,gif,webp,svg,ico}',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
        ],
      },
      {
        // Cache fonts aggressively
        source: '/:path*.{woff,woff2,ttf,otf,eot}',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
        ],
      },
      {
        // Cache CSS files aggressively
        source: '/:path*.css',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
          {
            key: 'Content-Type',
            value: 'text/css; charset=utf-8',
          },
        ],
      },
      {
        // Cache JavaScript files aggressively
        source: '/:path*.js',
        headers: [
          {
            key: 'Cache-Control',
            value: 'public, max-age=31536000, immutable',
          },
          {
            key: 'Content-Type',
            value: 'application/javascript; charset=utf-8',
          },
        ],
      },
      {
        // Add security headers for better performance and security
        source: '/:path*',
        headers: [
          {
            key: 'X-Content-Type-Options',
            value: 'nosniff',
          },
          {
            key: 'X-Frame-Options',
            value: 'DENY',
          },
          {
            key: 'X-XSS-Protection',
            value: '1; mode=block',
          },
          {
            key: 'Referrer-Policy',
            value: 'strict-origin-when-cross-origin',
          },
        ],
      },
    ]
  },
  
  // Enable SWC minification for better performance
  // SWC automatically targets modern browsers and avoids legacy transforms
  swcMinify: true,
  
  // Compiler options for better minification and modern JavaScript
  compiler: {
    // Remove console.log in production
    removeConsole: process.env.NODE_ENV === 'production' ? {
      exclude: ['error', 'warn'],
    } : false,
  },
  
  // Experimental optimizations
  experimental: {
    // Enable CSS optimization - removes unused CSS and inlines critical CSS
    // This uses critters (already in devDependencies) to optimize CSS
    optimizeCss: true,
    optimizePackageImports: [
      'lucide-react', 
      '@radix-ui/react-icons',
      '@radix-ui/react-accordion',
      '@radix-ui/react-dialog',
      '@radix-ui/react-dropdown-menu',
      '@radix-ui/react-select',
      '@radix-ui/react-tabs',
      '@radix-ui/react-toast',
    ], // Tree-shake icon and UI libraries
  },
  
  // Production optimizations
  productionBrowserSourceMaps: false, // Disable source maps in production for smaller bundles
  
  // Optimize font loading
  optimizeFonts: true,
  
  // Compress responses
  compress: true,
  
  // Explicit distDir for CDN compatibility
  distDir: '.next',
  
  // PoweredByHeader removal for security and performance
  poweredByHeader: false,
}

export default nextConfig
