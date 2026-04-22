import type React from "react"
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Login - true measure',
  description: 'Sign in to true measure',
};

export default function LoginLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      {/* Preload logo image - critical for LCP optimization */}
      <link 
        rel="preload" 
        as="image" 
        href="/truemeasure-logo-v1.svg" 
        type="image/svg+xml"
      />
      {/* Preconnect to API early - reduces connection time */}
      <link rel="preconnect" href="https://tagkpitest-api.xerago.com" crossOrigin="anonymous" />
      <link rel="dns-prefetch" href="https://tagkpitest-api.xerago.com" />
      {children}
    </>
  );
}

