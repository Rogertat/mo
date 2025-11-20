import type React from "react"
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Login - AutoAnalytics',
  description: 'Sign in to AutoAnalytics',
};

export default function LoginLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      {/* Aggressive preloading for critical resources - multiple strategies */}
      <link 
        rel="preload" 
        as="image" 
        href="/tagkpi_logo.png" 
        fetchPriority="high"
        type="image/png"
        crossOrigin="anonymous"
      />
      {/* Additional preload with different attributes for browser compatibility */}
      <link 
        rel="prefetch" 
        as="image" 
        href="/tagkpi_logo.png"
      />
      <link rel="preconnect" href="https://tagkpitest-api.xerago.com" />
      <link rel="dns-prefetch" href="https://tagkpitest-api.xerago.com" />
      {children}
    </>
  );
}

