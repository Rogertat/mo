// API configuration and base URL with environment-specific settings
type Environment = 'local' | 'development' | 'test' | 'production';

interface EnvironmentConfig {
  apiUrl: string;
  pythonApiUrl: string;
  adminUrl: string;
  name: string;
}

// Runtime config injected by nginx via /env.js
const getRuntimeApiUrl = (): string | undefined => {
  if (typeof window === 'undefined') {
    return undefined;
  }
  const runtimeEnv = (window as any).__ENV__;
  return runtimeEnv?.API_URL as string | undefined;
};

/** Normalize to `https://host/api` (no trailing slash). Handles `host/`, `host/api/`, etc. */
export function normalizeApiBaseUrl(raw: string): string {
  let url = String(raw || '').trim();
  if (!url) return '/api';
  url = url.replace(/\/+$/, '');
  if (!url.endsWith('/api')) {
    url = `${url}/api`;
  }
  return url;
}

/** Python/WebSocket root: scheme + host without `/api` suffix. */
export function normalizePythonApiRoot(apiBase: string): string {
  return normalizeApiBaseUrl(apiBase).replace(/\/api$/, '');
}

/** Per-operation timeouts — remote DB can exceed the default 10s client limit. */
export const API_TIMEOUT_PROFILES = {
  default: 10_000,
  projectRead: 60_000,
  projectWrite: 45_000,
} as const;

/** Join API base (`.../api`) with a path segment (`/projects` or `/public/...`). */
export function joinApiPath(apiBase: string, path: string): string {
  const base = normalizeApiBaseUrl(apiBase);
  const segment = String(path || '').trim();
  if (!segment) return base;
  return `${base}${segment.startsWith('/') ? segment : `/${segment}`}`;
}

// Helper function to get default local port from environment or use 8000 as fallback
const getDefaultLocalPort = (): string => {
  const apiUrl = import.meta.env.VITE_API_URL;
  if (apiUrl) {
    return String(apiUrl).replace(/\/api$/, '');
  }
  const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000';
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
  const envVar = (import.meta.env.VITE_APP_ENVIRONMENT as string)?.toLowerCase();
  if (envVar && envVar in ENVIRONMENT_CONFIGS) {
    console.log(`🏷️ Environment detected from VITE_APP_ENVIRONMENT: ${envVar}`);
    return envVar as Environment;
  }

  // If running on client side, detect from hostname
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname.toLowerCase();
    if (import.meta.env.DEV && import.meta.env.VITE_DEBUG_API) {
      console.log(`[api-config] Detecting environment from hostname: ${hostname}`);
    }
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
  
  if (typeof window !== 'undefined' && import.meta.env.DEV && import.meta.env.VITE_DEBUG_API) {
    console.log(`[api-config] Using ${config.name}: API=${config.apiUrl}`);
  }
  
  return config;
};

/** Resolve API base URL (`.../api`) for fetch clients and ApiClient. */
export const resolveApiBaseUrl = (): string => {
  const runtimeApiUrl = getRuntimeApiUrl();
  if (runtimeApiUrl) {
    return normalizeApiBaseUrl(runtimeApiUrl);
  }

  const envApiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (envApiUrl) {
    return normalizeApiBaseUrl(envApiUrl);
  }

  if (typeof window === 'undefined') {
    return normalizeApiBaseUrl(`${getDefaultLocalPort()}/api`);
  }
  const config = getEnvironmentConfig();
  return normalizeApiBaseUrl(config.apiUrl);
};

// Get base URL with environment-specific overrides and SSR safety
const getBaseUrl = (): string => resolveApiBaseUrl();

// Get Python API URL derived from API base (no separate Python env)
const getPythonApiUrl = (): string => {
  const pythonRoot = normalizePythonApiRoot(getBaseUrl());
  if (typeof window !== 'undefined' && import.meta.env.DEV && import.meta.env.VITE_DEBUG_API) {
    const source = getRuntimeApiUrl() ? 'env.js' : import.meta.env.VITE_API_URL ? 'VITE_API_URL' : 'environment config';
    console.log(`🐍 Python API URL (${source}): ${pythonRoot}`);
  }
  return pythonRoot;
};

// Get Admin URL with environment-specific overrides and SSR safety
export const getAdminUrl = (): string => {
  const envAdminUrl = import.meta.env.VITE_ADMIN_URL as string | undefined;
  if (envAdminUrl) {
    return envAdminUrl;
  }
  
  if (typeof window === 'undefined') {
    return 'https://demoadmin.xerago.com/admin/';
  }
  const config = getEnvironmentConfig();
  return config.adminUrl;
};

// Create a function to get API config to avoid SSR issues
const getApiConfig = () => {
  const pythonRoot = getPythonApiUrl().replace(/\/$/, '');
  return {
    BASE_URL: getBaseUrl(),
    PYTHON_API_URL: getPythonApiUrl(),
    /**
     * FastAPI autotag routes live on the Python service at /api/autotag.
     * Use this instead of BASE_URL/autotag when BASE_URL points at a gateway that
     * does not forward newer paths (avoids 404 "Not Found" on e.g. gtm/list-accounts).
     */
    AUTOTAG_API_BASE: `${pythonRoot}/api/autotag`,
    ADMIN_URL: getAdminUrl(),
    ENVIRONMENT: detectEnvironment(),
    TIMEOUT: 10000,
    HEADERS: {
    'Content-Type': 'application/json',
  }
  };
};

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
      VITE_API_URL: import.meta.env.VITE_API_URL || 'not set',
      VITE_PYTHON_API_URL: import.meta.env.VITE_PYTHON_API_URL || 'not set',
      VITE_ADMIN_URL: import.meta.env.VITE_ADMIN_URL || 'not set',
      VITE_APP_ENVIRONMENT: import.meta.env.VITE_APP_ENVIRONMENT || 'not set'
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

type RequestOptions = RequestInit & { timeoutMs?: number };

// Turn FastAPI detail (string or validation array) into a single message string.
function httpErrorDetailToString(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first && typeof first === 'object' && typeof first.msg === 'string') return first.msg;
  }
  return '';
}

let authSessionRedirectScheduled = false;

// Same messages as backend jwt_auth.py for 401s that mean the stored JWT must be dropped.
function isSessionAuthFailureDetail(detail: string): boolean {
  const d = detail.trim();
  return (
    d === 'Invalid token' ||
    d === 'Invalid token subject' ||
    d === 'Missing bearer token' ||
    d === 'User not found' ||
    d === 'User is inactive'
  );
}

function tryClearAuthSessionAfter401(detail: string): boolean {
  if (!isSessionAuthFailureDetail(detail)) return false;
  if (typeof window === 'undefined') return false;
  try {
    localStorage.removeItem('authToken');
    localStorage.removeItem('user');
    sessionStorage.removeItem('authToken');
    sessionStorage.removeItem('user');
    sessionStorage.removeItem('sessionExpiry');
    sessionStorage.removeItem('loginTime');
    console.warn('[api] Cleared auth storage after session/auth failure. Detail:', detail);
    if (!authSessionRedirectScheduled) {
      const path = window.location.pathname;
      if (path !== '/login') {
        authSessionRedirectScheduled = true;
        window.location.assign('/login');
      }
    }
  } catch (e) {
    console.error('[api] Failed to clear auth storage after 401', e);
  }
  return true;
}

export function getAuthRequestHeaders(
  extra?: Record<string, string>
): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(extra || {}),
  }
  try {
    const raw =
      sessionStorage.getItem("authToken") ||
      localStorage.getItem("authToken") ||
      ""
    const token = raw.replace(/^Bearer\s+/i, "").trim()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  } catch {
    // ignore storage access errors
  }
  return headers
}

// Base API client
export class ApiClient {
  private static async request<T>(
    endpoint: string,
    options: RequestOptions = {}
  ): Promise<T> {
    // Ensure this only runs on the client side
    if (typeof window === 'undefined') {
      throw new ApiError('API calls are not available on the server side', 0);
    }
    
    // Get fresh config for each request
    const config = getApiConfig();
    const url = joinApiPath(config.BASE_URL, endpoint);
    const timeoutMs = options.timeoutMs ?? config.TIMEOUT;
    const { timeoutMs: _omitTimeout, ...fetchOptions } = options;
    
    if (import.meta.env.DEV && import.meta.env.VITE_DEBUG_API) {
      console.log(`[api] ${endpoint}`);
    }
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
    const requestConfig: RequestInit = {
      headers: {
        ...config.HEADERS,
        ...fetchOptions.headers,
      },
      ...fetchOptions,
      signal: controller.signal,
    };

    // Attach auth token automatically when available.
    try {
      const raw =
        sessionStorage.getItem("authToken") ||
        localStorage.getItem("authToken") ||
        ""
      const token = raw.replace(/^Bearer\s+/i, "").trim() || undefined
      if (token) {
        ;(requestConfig.headers as Record<string, string>)["Authorization"] = `Bearer ${token}`
      }
    } catch {
      // ignore storage access errors
    }

    try {
      const response = await fetch(url, requestConfig);
      
      if (import.meta.env.DEV && import.meta.env.VITE_DEBUG_API && response.status !== 404) {
        console.log(`[api] ${response.status} ${endpoint}`);
      }
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        const detailStr =
          httpErrorDetailToString(errorData.detail) ||
          httpErrorDetailToString(errorData.message) ||
          '';
        let sessionCleared = false;
        if (response.status === 401 && detailStr) {
          sessionCleared = tryClearAuthSessionAfter401(detailStr);
        }
        const errorMessage = sessionCleared
          ? 'Your session expired or is invalid. Please sign in again.'
          : detailStr || `HTTP error! status: ${response.status}`;
        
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
          console.error(`[api] Error ${response.status}:`, errorMessage);
        }
        
        throw new ApiError(
          errorMessage,
          response.status,
          errorData
        );
      }

      authSessionRedirectScheduled = false;
      return await response.json();
    } catch (error) {
      // Only log non-ApiError exceptions (network errors, etc.)
      // ApiErrors are already logged above if needed
      if (!(error instanceof ApiError)) {
        console.error('[api] Request failed:', error);
      }
      
      if (error instanceof ApiError) {
        throw error;
      }
      if (error instanceof Error && error.name === 'AbortError') {
        throw new ApiError('Request timed out', 408);
      }
      throw new ApiError(
        error instanceof Error ? error.message : 'Network error',
        0
      );
    } finally {
      window.clearTimeout(timeoutId);
    }
  }

  static get<T>(
    endpoint: string,
    params?: Record<string, any>,
    fetchOptions?: { timeoutMs?: number }
  ): Promise<T> {
    const cleanedParams: Record<string, string> | undefined = params
      ? Object.fromEntries(
          Object.entries(params)
            .filter(([, v]) => v !== undefined && v !== null && v !== "undefined")
            .map(([k, v]) => [k, String(v)])
        )
      : undefined
    const url = cleanedParams
      ? `${endpoint}?${new URLSearchParams(cleanedParams).toString()}`
      : endpoint;
    return this.request<T>(url, { method: 'GET', ...fetchOptions });
  }

  static post<T>(
    endpoint: string,
    data?: any,
    fetchOptions?: { timeoutMs?: number }
  ): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
      ...fetchOptions,
    });
  }

  static put<T>(
    endpoint: string,
    data?: any,
    fetchOptions?: { timeoutMs?: number }
  ): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
      ...fetchOptions,
    });
  }

  static delete<T>(endpoint: string, fetchOptions?: { timeoutMs?: number }): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE', ...fetchOptions });
  }
} 