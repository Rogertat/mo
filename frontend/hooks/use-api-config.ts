'use client';

import { useState, useEffect } from 'react';
import { getEnvironmentInfo, API_CONFIG, normalizeApiBaseUrl, normalizePythonApiRoot } from '@/lib/api-config';

interface ApiConfig {
  baseUrl: string;
  pythonApiUrl: string;
  environment: string;
  isReady: boolean;
}

// Helper to get default URLs strictly from environment variables
// Requires VITE_API_URL to be set; no localhost or hostname-based fallbacks.
const getDefaultUrls = () => {
  const apiUrl = import.meta.env.VITE_API_URL as string | undefined;

  if (!apiUrl) {
    throw new Error('VITE_API_URL is not set. Please configure it in the frontend .env file.');
  }

  const baseUrl = normalizeApiBaseUrl(apiUrl);
  const pythonApiUrl = normalizePythonApiRoot(apiUrl);

  return {
    baseUrl,
    pythonApiUrl,
  };
};

export function useApiConfig(): ApiConfig {
  const defaultUrls = getDefaultUrls();
  const [config, setConfig] = useState<ApiConfig>({
    baseUrl: defaultUrls.baseUrl,
    pythonApiUrl: defaultUrls.pythonApiUrl,
    environment: 'local',
    isReady: false
  });

  useEffect(() => {
    // Only run on client side
    if (typeof window !== 'undefined') {
      try {
        setConfig({
          baseUrl: API_CONFIG.BASE_URL,
          pythonApiUrl: API_CONFIG.PYTHON_API_URL,
          environment: API_CONFIG.ENVIRONMENT,
          isReady: true
        });
        console.log('🔧 API Config loaded:', {
          baseUrl: API_CONFIG.BASE_URL,
          pythonApiUrl: API_CONFIG.PYTHON_API_URL,
          environment: API_CONFIG.ENVIRONMENT
        });
      } catch (error) {
        console.error('❌ Failed to load API config:', error);
        // Keep default localhost config
        setConfig(prev => ({ ...prev, isReady: true }));
      }
    }
  }, []);

  return config;
}

export function useValidationApi() {
  const config = useApiConfig();
  
  const testConnection = async (): Promise<boolean> => {
    if (!config.isReady) {
      console.warn('⚠️ API config not ready yet');
      return false;
    }
    
    try {
      console.log(`🔗 Testing connection to: ${config.pythonApiUrl}/api/validation/health`);
      
      const response = await fetch(`${config.pythonApiUrl}/api/validation/health`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json',
        },
      });
      
      if (response.ok) {
        const data = await response.json();
        console.log(' Validation service connection successful:', data);
        return true;
      } else {
        console.error('❌ Validation service connection failed:', response.status, response.statusText);
        return false;
      }
    } catch (error) {
      console.error('❌ Validation service connection error:', error);
      return false;
    }
  };
  
  return {
    ...config,
    testConnection
  };
} 