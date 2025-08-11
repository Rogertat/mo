// Chunk loading retry utility
export const chunkRetry = {
  // Clear all caches and reload
  clearCacheAndReload: () => {
    // Clear service worker cache
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.getRegistrations().then((registrations) => {
        registrations.forEach((registration) => {
          registration.unregister();
        });
      });
    }

    // Clear browser cache
    if ('caches' in window) {
      caches.keys().then((cacheNames) => {
        cacheNames.forEach((cacheName) => {
          caches.delete(cacheName);
        });
      });
    }

    // Clear localStorage and sessionStorage
    localStorage.clear();
    sessionStorage.clear();

    // Force reload
    window.location.reload();
  },

  // Retry chunk loading with exponential backoff
  retryChunkLoad: async (chunkName: string, maxRetries = 3): Promise<void> => {
    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        console.log(`🔄 Attempting to load chunk: ${chunkName} (attempt ${attempt}/${maxRetries})`);
        
        // Force reload the chunk
        const script = document.createElement('script');
        script.src = `/_next/static/chunks/${chunkName}.js`;
        script.async = true;
        
        await new Promise((resolve, reject) => {
          script.onload = resolve;
          script.onerror = reject;
          document.head.appendChild(script);
        });
        
        console.log(`✅ Successfully loaded chunk: ${chunkName}`);
        return;
      } catch (error) {
        console.error(`❌ Failed to load chunk ${chunkName} (attempt ${attempt}):`, error);
        
        if (attempt === maxRetries) {
          console.error(`💥 All retry attempts failed for chunk: ${chunkName}`);
          throw error;
        }
        
        // Exponential backoff
        const delay = Math.pow(2, attempt) * 1000;
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
  },

  // Check if chunk loading error is recoverable
  isRecoverableError: (error: Error): boolean => {
    const errorMessage = error.message.toLowerCase();
    return errorMessage.includes('chunkloaderror') || 
           errorMessage.includes('loading chunk') ||
           errorMessage.includes('failed to fetch');
  }
};
