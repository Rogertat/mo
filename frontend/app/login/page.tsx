import NewLogin from '@/components/new-login';
import Script from 'next/script';

export default function LoginPage() {
  return (
    <>
      {/* Aggressively preload logo image before React hydration */}
      <Script
        id="preload-logo"
        strategy="beforeInteractive"
        dangerouslySetInnerHTML={{
          __html: `
            (function() {
              // Preload link for highest priority
              const link = document.createElement('link');
              link.rel = 'preload';
              link.as = 'image';
              link.href = '/tagkpi_logo.png';
              link.setAttribute('fetchPriority', 'high');
              document.head.appendChild(link);
              
              // Create and preload image object
              const img = new Image();
              img.src = '/tagkpi_logo.png';
              img.loading = 'eager';
              img.fetchPriority = 'high';
              
              // Also inject the image directly into the page if container exists
              // This ensures it loads even before React hydrates
              if (document.readyState === 'loading') {
                document.addEventListener('DOMContentLoaded', function() {
                  const container = document.querySelector('[data-logo-container]');
                  if (container && !container.querySelector('img[src="/tagkpi_logo.png"]')) {
                    const imgEl = document.createElement('img');
                    imgEl.src = '/tagkpi_logo.png';
                    imgEl.alt = 'TagKPI Logo';
                    imgEl.width = 250;
                    imgEl.height = 125;
                    imgEl.loading = 'eager';
                    imgEl.setAttribute('fetchPriority', 'high');
                    imgEl.setAttribute('decoding', 'sync');
                    imgEl.className = 'mx-auto';
                    imgEl.style.color = 'transparent';
                    imgEl.style.display = 'block';
                    imgEl.style.maxWidth = '100%';
                    imgEl.style.height = 'auto';
                    container.appendChild(imgEl);
                  }
                });
              }
            })();
          `,
        }}
      />
      <NewLogin />
    </>
  );
}
