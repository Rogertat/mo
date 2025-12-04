'use client';

import { useState, useEffect } from 'react';
import { getEnvironmentInfo, API_CONFIG } from '@/lib/api-config';

interface ApiConfig {
  baseUrl: string;
  pythonApiUrl: string;
  environment: string;
  isReady: boolean;
}

// Helper to get default URLs from API_CONFIG
const getDefaultUrls = () => {
  try {
    const config = API_CONFIG;
    return {
      baseUrl: config.BASE_URL || 'http://localhost:8000/api',
      pythonApiUrl: config.PYTHON_API_URL || 'http://localhost:8000',
    };
  } catch {
    // Fallback if API_CONFIG not available
    // Check for explicit API URL first
    if (process.env.NEXT_PUBLIC_API_URL) {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL;
      const baseUrl = apiUrl.endsWith('/api') ? apiUrl : `${apiUrl}/api`;
      const pythonApiUrl = apiUrl.replace(/\/api$/, '');
      return {
        baseUrl,
        pythonApiUrl,
      };
    }
    
    // Fallback to port-based URL
    const port = process.env.NEXT_PUBLIC_API_PORT || process.env.NEXT_PUBLIC_BACKEND_PORT || process.env.BACKEND_PORT || '8000';
    return {
      baseUrl: `http://localhost:${port}/api`,
      pythonApiUrl: `http://localhost:${port}`,
    };
  }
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
        const envInfo = getEnvironmentInfo();
        
        setConfig({
          baseUrl: envInfo.config.apiUrl,
          pythonApiUrl: envInfo.config.pythonApiUrl,
          environment: envInfo.environment,
          isReady: true
        });
        
        console.log('🔧 API Config loaded:', {
          baseUrl: envInfo.config.apiUrl,
          pythonApiUrl: envInfo.config.pythonApiUrl,
          environment: envInfo.environment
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