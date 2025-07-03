// API configuration and base URL
const getBaseUrl = (): string => {
  // Always prioritize the environment variable
  const envApiUrl = process.env.NEXT_PUBLIC_API_URL;
  
  if (envApiUrl) {
    return envApiUrl;
  }
  
  // Get port from environment variable or default to 8000
  const apiPort = process.env.NEXT_PUBLIC_API_PORT || '8000';
  
  // Only run fallback detection on client side
  if (typeof window === 'undefined') {
    // Server-side: return default fallback
    return process.env.NEXT_PUBLIC_API_URL || `http://localhost:${apiPort}/api`;
  }
  
  // Client-side fallback: detect from current hostname
  const isLocalhost = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
  
  if (isLocalhost) {
    return process.env.NEXT_PUBLIC_API_URL || `http://localhost:${apiPort}/api`;
  } else {
    // Production fallback: same server, configured port
    return `${window.location.protocol}//${window.location.hostname}:${apiPort}/api`;
  }
};

export const API_CONFIG = {
  BASE_URL: getBaseUrl(),
  TIMEOUT: 10000,
  HEADERS: {
    'Content-Type': 'application/json',
  }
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
    
    console.log(`🌐 Making API request to: ${url}`);
    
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