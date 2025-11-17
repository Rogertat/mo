import type React from "react"
import type { Metadata } from "next"
import { Inter } from "next/font/google"
import Script from "next/script"
import "./globals.css"
import { Toaster } from "@/components/ui/toaster"
import { QueryProvider } from "@/components/query-provider"
import { LayoutWrapper } from "@/components/layout-wrapper"
import AuthGuard from "@/components/AuthGuard"
import { ChunkErrorHandler } from "@/components/chunk-error-handler"
import "@/utils/chunk-diagnostics" // Load diagnostics utility

const inter = Inter({ subsets: ["latin"] })

interface RootLayoutProps {
  readonly children: React.ReactNode;
}

export default function RootLayout({ children }: RootLayoutProps) {
  return (
    <html lang="en" suppressHydrationWarning className="overflow-x-hidden overflow-y-hidden max-w-full h-full">
      <body className={`${inter.className} overflow-x-hidden overflow-y-hidden max-w-full h-full`} suppressHydrationWarning>
        <Script
          id="webpack-chunk-interceptor"
          strategy="beforeInteractive"
          dangerouslySetInnerHTML={{
            __html: `
              (function() {
                if (typeof window === 'undefined') return;
                const setupWebpackInterceptor = function() {
                  const webpackRequire = window.__webpack_require__;
                  if (!webpackRequire || !webpackRequire.e) return false;
                  if (webpackRequire.e.__chunkRetryIntercepted) return true;
                  
                  const originalChunkLoader = webpackRequire.e;
                  const MAX_CHUNK_RETRIES = 3;
                  
                  webpackRequire.e = function(chunkId) {
                    var lastError = null;
                    var attemptLoad = function(attempt) {
                      attempt = attempt || 0;
                      try {
                        return originalChunkLoader.call(this, chunkId);
                      } catch (error) {
                        lastError = error;
                        var isChunkError = 
                          (error && error.name === 'ChunkLoadError') ||
                          (error && error.message && /Loading chunk|Failed to fetch|_next\\/static\\/chunks/.test(error.message));
                        
                        if (!isChunkError || attempt >= MAX_CHUNK_RETRIES) {
                          throw error;
                        }
                        
                        console.warn('[WebpackInterceptor] Retrying chunk load (attempt ' + (attempt + 1) + '/' + MAX_CHUNK_RETRIES + '):', chunkId);
                        
                        if (attempt > 0 && 'caches' in window) {
                          caches.keys().then(function(names) {
                            return Promise.all(names.map(function(name) { return caches.delete(name); }));
                          }).catch(function() {});
                        }
                        
                        var delay = Math.min(100 * Math.pow(2, attempt), 2000);
                        return new Promise(function(resolve) {
                          setTimeout(function() {
                            resolve(attemptLoad(attempt + 1));
                          }, delay);
                        });
                      }
                    };
                    return attemptLoad();
                  };
                  
                  webpackRequire.e.__chunkRetryIntercepted = true;
                  console.log('[WebpackInterceptor] Webpack chunk loader intercepted');
                  return true;
                };
                
                if (!setupWebpackInterceptor()) {
                  var attempts = 0;
                  var maxAttempts = 20;
                  var interval = setInterval(function() {
                    attempts++;
                    if (setupWebpackInterceptor() || attempts >= maxAttempts) {
                      clearInterval(interval);
                    }
                  }, 100);
                }
              })();
            `,
          }}
        />
        <ChunkErrorHandler />
        <QueryProvider>
          <AuthGuard>
            <LayoutWrapper>
              {children}
            </LayoutWrapper>
          </AuthGuard>
          <Toaster />
        </QueryProvider>
      </body>
    </html>
  )
}

export const metadata: Metadata = {
  title: "TagKPI - Analytics Tag Manager",
  description: "TagKPI - Web analytics and tag management platform",
  generator: 'v0.dev',
  icons: {
    icon: '/xerago-fav-icon.png',
  },
}