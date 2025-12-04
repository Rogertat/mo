// API configuration and base URL with environment-specific settings
type Environment = 'local' | 'development' | 'test' | 'production';

interface EnvironmentConfig {
  apiUrl: string;
  pythonApiUrl: string;
  adminUrl: string;
  name: string;
}

// Helper function to get default local port from environment or use 8000 as fallback
const getDefaultLocalPort = (): string => {
  // Check for explicit API URL first
  if (process.env.NEXT_PUBLIC_API_URL) {
    // If API URL is provided, extract base URL (remove /api suffix if present)
    const baseUrl = process.env.NEXT_PUBLIC_API_URL.replace(/\/api$/, '');
    return baseUrl;
  }
  
  // Check for explicit port in environment variables
  const port = process.env.NEXT_PUBLIC_API_PORT || process.env.NEXT_PUBLIC_BACKEND_PORT || process.env.BACKEND_PORT || '8000';
  return `http://localhost:${port}`;
};

// Environment-specific API endpoints
const ENVIRONMENT_CONFIGS: Record<Environment, EnvironmentConfig> = {
  local: {
    apiUrl: `${getDefaultLocalPort()}/api`,
    pythonApiUrl: getDefaultLocalPort(),
    adminUrl: 'https://demoadmin.xerago.com/admin/',
    name: 'Local Development'
  },
  development: {
    apiUrl: 'https://tagkpidev-api.xerago.com/api',
    pythonApiUrl: 'https://tagkpidev-api.xerago.com',
    adminUrl: 'https://demoadmin.xerago.com/admin/',
    name: 'Development'
  },
  test: {
    apiUrl: 'https://tagkpitest-api.xerago.com/api',
    pythonApiUrl: 'https://tagkpitest-api.xerago.com',
    adminUrl: 'https://demoadmin.xerago.com/admin/',
    name: 'Test'
  },
  production: {
    apiUrl: 'https://xelera-api.xerago.com/api',
    pythonApiUrl: 'https://xelera-api.xerago.com',
    adminUrl: 'https://demoadmin.xerago.com/admin/',
    name: 'Production'
  }
};

// Auto-detect environment based on hostname and environment variables
const detectEnvironment = (): Environment => {
  // First check explicit environment variable
  const envVar = process.env.NEXT_PUBLIC_APP_ENVIRONMENT?.toLowerCase();
  if (envVar && envVar in ENVIRONMENT_CONFIGS) {
    console.log(`🏷️ Environment detected from NEXT_PUBLIC_APP_ENVIRONMENT: ${envVar}`);
    return envVar as Environment;
  }

  // If running on client side, detect from hostname
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname.toLowerCase();
    
    console.log(`🌐 Detecting environment from hostname: ${hostname}`);
    
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      return 'local';
    } else if (hostname.includes('tagkpidev') || hostname.includes('devxelera') || hostname.includes('dev-xelera')) {
      return 'development';
    } else if (hostname.includes('tagkpitest') || hostname.includes('testxelera') || hostname.includes('test-xelera')) {
      return 'test';
    } else if (hostname.includes('xelera') && !hostname.includes('dev') && !hostname.includes('test')) {
      return 'production';
    }
  }

  // Default fallback to local for development
  return 'local';
};

// Get environment configuration with safe fallbacks
const getEnvironmentConfig = (): EnvironmentConfig => {
  const environment = detectEnvironment();
  const config = ENVIRONMENT_CONFIGS[environment];
  
  if (typeof window !== 'undefined') {
    console.log(`🔧 Using ${config.name} environment configuration`);
    console.log(`📡 API URL: ${config.apiUrl}`);
    console.log(`🐍 Python API URL: ${config.pythonApiUrl}`);
    console.log(`⚙️ Admin URL: ${config.adminUrl}`);
  }
  
  return config;
};

// Get base URL with environment-specific overrides and SSR safety
const getBaseUrl = (): string => {
  // Always prioritize explicit environment variable
  const envApiUrl = process.env.NEXT_PUBLIC_API_URL;
  if (envApiUrl) {
    if (typeof window !== 'undefined') {
      console.log(`🔧 Using explicit API URL from environment: ${envApiUrl}`);
    }
    return envApiUrl;
  }
  
  // For server-side rendering, default to local development
  if (typeof window === 'undefined') {
    return `${getDefaultLocalPort()}/api`;
  }
  
  // Use environment-specific configuration for client-side
  const config = getEnvironmentConfig();
  return config.apiUrl;
};

// Get Python API URL with environment-specific overrides and SSR safety
const getPythonApiUrl = (): string => {
  // Always prioritize explicit environment variable
  const envPythonApiUrl = process.env.NEXT_PUBLIC_PYTHON_API_URL;
  if (envPythonApiUrl) {
    if (typeof window !== 'undefined') {
      console.log(`🐍 Using explicit Python API URL from environment: ${envPythonApiUrl}`);
    }
    return envPythonApiUrl;
  }
  
  // For server-side rendering, default to local development
  if (typeof window === 'undefined') {
    return getDefaultLocalPort();
  }
  
  // Use environment-specific configuration for client-side
  const config = getEnvironmentConfig();
  return config.pythonApiUrl;
};

// Get Admin URL with environment-specific overrides and SSR safety
export const getAdminUrl = (): string => {
  // Always prioritize explicit environment variable
  const envAdminUrl = process.env.NEXT_PUBLIC_ADMIN_URL;
  if (envAdminUrl) {
    if (typeof window !== 'undefined') {
      console.log(`⚙️ Using explicit Admin URL from environment: ${envAdminUrl}`);
    }
    return envAdminUrl;
  }
  
  // For server-side rendering, default to production admin URL
  if (typeof window === 'undefined') {
    return 'https://demoadmin.xerago.com/admin/';
  }
  
  // Use environment-specific configuration for client-side
  const config = getEnvironmentConfig();
  return config.adminUrl;
};

// Create a function to get API config to avoid SSR issues
const getApiConfig = () => ({
  BASE_URL: getBaseUrl(),
  PYTHON_API_URL: getPythonApiUrl(),
  ADMIN_URL: getAdminUrl(),
  ENVIRONMENT: detectEnvironment(),
  TIMEOUT: 10000,
  HEADERS: {
    'Content-Type': 'application/json',
  }
});

// Export API_CONFIG as a getter to ensure it's always fresh
export const API_CONFIG = getApiConfig();

// Export environment info for debugging
export const getEnvironmentInfo = () => {
  const environment = detectEnvironment();
  const config = ENVIRONMENT_CONFIGS[environment];
  
  return {
    environment,
    config,
    detectedFrom: typeof window !== 'undefined' ? 'hostname' : 'server-side',
    hostname: typeof window !== 'undefined' ? window.location.hostname : 'N/A',
    envVars: {
      NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || 'not set',
      NEXT_PUBLIC_PYTHON_API_URL: process.env.NEXT_PUBLIC_PYTHON_API_URL || 'not set',
      NEXT_PUBLIC_ADMIN_URL: process.env.NEXT_PUBLIC_ADMIN_URL || 'not set',
      NEXT_PUBLIC_APP_ENVIRONMENT: process.env.NEXT_PUBLIC_APP_ENVIRONMENT || 'not set'
    }
  };
};

// API response types
export interface ApiResponse<T = any> {
  success: boolean;
  data?: T;
  message?: string;
  error?: string;
}

// Base API error class
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public data?: any
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

// Base API client
export class ApiClient {
  private static async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    // Ensure this only runs on the client side
    if (typeof window === 'undefined') {
      throw new ApiError('API calls are not available on the server side', 0);
    }
    
    // Get fresh config for each request
    const config = getApiConfig();
    const url = `${config.BASE_URL}${endpoint}`;
    
    console.log(`🌐 Making API request to: ${url} (${config.ENVIRONMENT} environment)`);
    
    const requestConfig: RequestInit = {
      headers: {
        ...config.HEADERS,
        ...options.headers,
      },
      ...options,
    };

    try {
      const response = await fetch(url, requestConfig);
      
      // Only log non-404 responses to reduce noise
      if (response.status !== 404) {
        console.log(`📡 API Response: ${response.status} ${response.statusText}`);
      }
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const errorMessage = errorData.detail || errorData.message || `HTTP error! status: ${response.status}`;
        
        // Don't log expected 404 errors (like scan session not found, complete details not found, autotag config not found, etc.)
        const errorMessageLower = errorMessage.toLowerCase();
        const isExpected404 = 
          response.status === 404 && 
          (errorMessageLower.includes('scan session not found') ||
           errorMessageLower.includes('no complete details found') ||
           errorMessageLower.includes('complete details not found') ||
           errorMessageLower.includes('no autotag configuration found') ||
           errorMessageLower.includes('autotag configuration not found') ||
           errorMessageLower.includes('not found'))
        
        if (!isExpected404) {
          console.error(`❌ API Error (${response.status}):`, errorMessage);
        }
        
        throw new ApiError(
          errorMessage,
          response.status,
          errorData
        );
      }

      return await response.json();
    } catch (error) {
      // Only log non-ApiError exceptions (network errors, etc.)
      // ApiErrors are already logged above if needed
      if (!(error instanceof ApiError)) {
        console.error('❌ API Request failed:', error);
      }
      
      if (error instanceof ApiError) {
        throw error;
      }
      throw new ApiError(
        error instanceof Error ? error.message : 'Network error',
        0
      );
    }
  }

  static get<T>(endpoint: string, params?: Record<string, any>): Promise<T> {
    const url = params 
      ? `${endpoint}?${new URLSearchParams(params).toString()}`
      : endpoint;
    return this.request<T>(url, { method: 'GET' });
  }

  static post<T>(endpoint: string, data?: any): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  static put<T>(endpoint: string, data?: any): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  }

  static delete<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }
} 