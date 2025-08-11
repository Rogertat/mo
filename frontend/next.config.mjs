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
  // Development-specific optimizations
  webpack: (config, { dev, isServer }) => {
    if (dev) {
      // Disable chunk splitting in development to prevent chunk loading issues
      config.optimization = {
        ...config.optimization,
        splitChunks: false,
      };
      
      // Ensure chunks are properly served in development
      config.output = {
        ...config.output,
        chunkFilename: dev ? 'static/chunks/[name].js' : 'static/chunks/[name].[chunkhash].js',
      };
    }
    
    return config;
  },
  // Development server configuration
  experimental: {
    // Disable experimental features that might cause chunk issues in dev
    optimizeCss: false,
    optimizePackageImports: [],
  },
}

export default nextConfig
