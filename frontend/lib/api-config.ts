// Import the comprehensive environment configuration
import { 
  Environment, 
  EnvironmentConfig, 
  ENVIRONMENT_CONFIGS, 
  detectEnvironment, 
  getEnvironmentConfig, 
  getApiUrl, 
  getPythonApiUrl,
  validateEnvironmentConfig
} from './environment-config';

// Use imported functions from environment-config.ts

// Create a function to get API config to avoid SSR issues
const getApiConfig = () => ({
  BASE_URL: getApiUrl(),
  PYTHON_API_URL: getPythonApiUrl(),
  ENVIRONMENT: detectEnvironment(),
  TIMEOUT: 10000,
  HEADERS: {
    'Content-Type': 'application/json',
  }
});

// Export API_CONFIG as a getter to ensure it's always fresh
export const API_CONFIG = typeof window !== 'undefined' ? getApiConfig() : {
  BASE_URL: 'http://localhost:8000/api',
  PYTHON_API_URL: 'http://localhost:8000',
  ENVIRONMENT: 'local' as Environment,
  TIMEOUT: 10000,
  HEADERS: {
    'Content-Type': 'application/json',
  }
};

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
    
    const url = `${API_CONFIG.BASE_URL}${endpoint}`;
    
    console.log(`🌐 Making API request to: ${url} (${API_CONFIG.ENVIRONMENT} environment)`);
    
    const config: RequestInit = {
      headers: {
        ...API_CONFIG.HEADERS,
        ...options.headers,
      },
      ...options,
    };

    try {
      const response = await fetch(url, config);
      
      console.log(`📡 API Response: ${response.status} ${response.statusText}`);
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new ApiError(
          errorData.detail || errorData.message || `HTTP error! status: ${response.status}`,
          response.status,
          errorData
        );
      }

      return await response.json();
    } catch (error) {
      console.error('❌ API Request failed:', error);
      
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