// Direct Python backend API calls for validation with environment detection
import { API_CONFIG, getAuthRequestHeaders, getEnvironmentInfo } from '../api-config';

export interface ValidationRequest {
  project_id?: number;
  website_url?: string;
  headless?: boolean;
  validation_type?: "adobe" | "gtm";
}

export interface ValidationResponse {
  events: any[];
  project_title: string;
  project_domain_url?: string;
  validation_summary: {
    status: string;
    message: string;
    total_pages: number;
    scanned_pages: number;
    failed_pages: number;
    passed_pages: number;
    execution_time: string;
    results_files: string[];
  };
}

export interface ValidationResults {
  summary: any[];
  errors: any;
}

export interface ValidationLogs {
  status: string;
  total_logs: number;
  logs: string[];
}

export interface ValidationStatus {
  service: string;
  status: string;
  features: {
    sync_validation: boolean;
    headless_mode: boolean;
    real_time_logs: boolean;
    adobe_analytics: boolean;
    form_validation: boolean;
    button_interaction: boolean;
  };
  endpoints: {
    validate: string;
    abort?: string;
    results: string;
    logs: string;
    status: string;
  };
  output_files: string[];
  timestamp: string;
}

// Direct API client for Python backend with environment awareness
class PythonApiClient {
  private static getPythonApiUrl(): string {
    // Strictly derive Python API URL from VITE_API_URL via shared API_CONFIG.
    const baseUrl = API_CONFIG.PYTHON_API_URL.replace(/\/$/, '');

    if (typeof window !== 'undefined') {
      console.log(`🐍 Using Python API URL: ${baseUrl} (${API_CONFIG.ENVIRONMENT} environment)`);
    }

    return baseUrl;
  }

  private static async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const baseUrl = this.getPythonApiUrl();
    const url = `${baseUrl}${endpoint}`;
    
    if (typeof window !== 'undefined') {
      console.log(`🐍 Making direct Python API request to: ${url}`);
      console.log(`🔧 Environment: ${API_CONFIG.ENVIRONMENT}`);
    }
    
    const config: RequestInit = {
      headers: {
        ...getAuthRequestHeaders(),
        ...options.headers,
      },
      ...options,
    };

    try {
      const response = await fetch(url, config);
      
      console.log(`📡 Python API Response: ${response.status} ${response.statusText}`);
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        
        // Enhanced error message with environment context
        const errorMessage = errorData.detail || errorData.message || `HTTP error! status: ${response.status}`;
        const enhancedMessage = `Python Validation Service Error (${API_CONFIG.ENVIRONMENT}): ${errorMessage}`;
        
        console.error('❌ Python API Error:', {
          status: response.status,
          message: errorMessage,
          environment: API_CONFIG.ENVIRONMENT,
          url: url,
          errorData
        });
        
        throw new Error(enhancedMessage);
      }

      return await response.json();
    } catch (error) {
      console.error('❌ Python API Request failed:', {
        error,
        environment: API_CONFIG.ENVIRONMENT,
        url: url,
        endpoint
      });
      
      // If it's a network error, provide environment-specific guidance
      if (error instanceof TypeError && error.message.includes('fetch')) {
        const envInfo = getEnvironmentInfo();
        console.error('🔧 Environment Debug Info:', envInfo);
        
        const getPortFromUrl = (url: string): string => {
          try {
            const regex = /:(\d+)/;
            const match = regex.exec(url);
            return match ? match[1] : '8000';
          } catch {
            return '8000';
          }
        };
        
        const port = getPortFromUrl(API_CONFIG.PYTHON_API_URL);
        const guidance = API_CONFIG.ENVIRONMENT === 'local' 
          ? `Make sure the backend server is running locally on port ${port}`
          : `Check if the ${API_CONFIG.ENVIRONMENT} backend server is accessible`;
          
        throw new Error(`Network error connecting to Python validation service (${API_CONFIG.ENVIRONMENT}): ${guidance}`);
      }
      
      throw error;
    }
  }

  static get<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'GET' });
  }

  static post<T>(endpoint: string, data?: any, init?: RequestInit): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: data !== undefined ? JSON.stringify(data) : undefined,
      ...init,
    });
  }

  static delete<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }
}

const VALIDATION_HTTP_IN_FLIGHT_MSG =
  "A validation run is already in progress. Wait for it to finish before starting another.";

const WINDOW_FLIGHT_KEY = "__acceleratorXdrValidateSyncFlight_v1";
const WINDOW_ABORT_KEY = "__acceleratorXdrValidateSyncAbort_v1";

type ValidateSyncFlightState = { inFlight: boolean };

const moduleFlightFallback: ValidateSyncFlightState = { inFlight: false };

/** One flag per browser tab on window (avoids duplicate chunk/module copies each with its own closure). */
function getValidateSyncFlightState(): ValidateSyncFlightState {
  if (typeof window !== "undefined") {
    const w = window as unknown as Window & Record<string, unknown>;
    if (!w[WINDOW_FLIGHT_KEY]) {
      w[WINDOW_FLIGHT_KEY] = { inFlight: false };
    }
    return w[WINDOW_FLIGHT_KEY] as ValidateSyncFlightState;
  }
  return moduleFlightFallback;
}

/** Abort the browser fetch for validate-sync (same tab as beginValidateSyncRequest). */
export function abortInflightValidateSyncFetch(): void {
  if (typeof window === "undefined") return;
  const w = window as unknown as Window & Record<string, AbortController | undefined>;
  const ac = w[WINDOW_ABORT_KEY];
  if (ac) {
    ac.abort();
  }
}

/** Single in-flight validate-sync per tab; survives React remounts. Returns null if one is already active. */
export function beginValidateSyncRequest(
  payload: ValidationRequest,
): Promise<ValidationResponse> | null {
  const flight = getValidateSyncFlightState();
  if (flight.inFlight) {
    return null;
  }
  flight.inFlight = true;
  const ac = new AbortController();
  if (typeof window !== "undefined") {
    const w = window as unknown as Window & Record<string, AbortController>;
    w[WINDOW_ABORT_KEY] = ac;
  }

  // Option A: For GTM, hit the dedicated endpoint so the backend uses GTM services end-to-end.
  const endpoint =
    (payload.validation_type || "adobe").toLowerCase() === "gtm"
      ? "/api/validation/validate-gtm"
      : "/api/validation/validate-sync";

  return PythonApiClient.post<ValidationResponse>(
    endpoint,
    payload,
    { signal: ac.signal },
  ).finally(() => {
    flight.inFlight = false;
    if (typeof window !== "undefined") {
      const w = window as unknown as Window & Record<string, AbortController | undefined>;
      delete w[WINDOW_ABORT_KEY];
    }
  });
}

export class ValidationApi {
  // Start synchronous validation - direct to Python (rejects if another validate-sync is in flight)
  static validateSync(payload: ValidationRequest): Promise<ValidationResponse> {
    console.log(`Calling Python validation validate-sync (${API_CONFIG.ENVIRONMENT})`, payload);
    const pending = beginValidateSyncRequest(payload);
    if (pending === null) {
      return Promise.reject(new Error(VALIDATION_HTTP_IN_FLIGHT_MSG));
    }
    return pending.then((response) => {
      console.log("Python validation response:", response);
      return response;
    });
  }

  // Get validation results - pass project context to avoid wrong-domain auto-validation
  static async getResults(params?: { project_id?: number; website_url?: string }): Promise<ValidationResults> {
    const q = new URLSearchParams();
    if (params?.project_id != null) q.set('project_id', String(params.project_id));
    if (params?.website_url) q.set('website_url', params.website_url);
    const query = q.toString();
    const endpoint = query ? `/api/validation/results?${query}` : '/api/validation/results';
    const response = await PythonApiClient.get<ValidationResults>(endpoint);
    return response;
  }

  // Get validation logs - direct to Python
  static async getLogs(): Promise<ValidationLogs> {
    console.log(`📝 Fetching validation logs from Python API (${API_CONFIG.ENVIRONMENT})`);
    const response = await PythonApiClient.get<ValidationLogs>('/api/validation/logs');
    console.log('📄 Python logs response:', response);
    return response;
  }

  // Get validation status - direct to Python
  static async getStatus(): Promise<ValidationStatus> {
    console.log(`🔍 Fetching validation status from Python API (${API_CONFIG.ENVIRONMENT})`);
    const response = await PythonApiClient.get<ValidationStatus>('/api/validation/status');
    console.log('📊 Python status response:', response);
    return response;
  }

  /** Ask backend to stop the current validate-sync run (cooperative; may finish current page). */
  static async requestAbort(): Promise<{ status: string; run_active: boolean }> {
    return PythonApiClient.post<{ status: string; run_active: boolean }>(
      "/api/validation/abort",
      {},
    );
  }

  // Clear logs - direct to Python
  static async clearLogs(): Promise<{ status: string; message: string }> {
    console.log(`🧹 Clearing logs via Python API (${API_CONFIG.ENVIRONMENT})`);
    const response = await PythonApiClient.delete<{ status: string; message: string }>('/api/validation/logs');
    console.log(' Python clear logs response:', response);
    return response;
  }

  // Health check - direct to Python
  static async healthCheck(): Promise<{ status: string; service: string; timestamp: string }> {
    console.log(`🏥 Checking Python validation service health (${API_CONFIG.ENVIRONMENT})`);
    const response = await PythonApiClient.get<{ status: string; service: string; timestamp: string }>('/api/validation/health');
    console.log('💚 Python health check response:', response);
    return response;
  }

  // Download result file - direct to Python
  static async downloadFile(filename: string): Promise<Blob> {
    console.log(`📥 Downloading file ${filename} from Python API (${API_CONFIG.ENVIRONMENT})`);
    const baseUrl = API_CONFIG.PYTHON_API_URL;
    const response = await fetch(`${baseUrl}/api/validation/download/${filename}`);
    if (!response.ok) {
      throw new Error(`Failed to download file from ${API_CONFIG.ENVIRONMENT} environment: ${response.statusText}`);
    }
    console.log(` File ${filename} downloaded successfully from ${API_CONFIG.ENVIRONMENT}`);
    return response.blob();
  }

  // Test connection to Python backend
  static async testConnection(): Promise<boolean> {
    try {
      console.log(`🔗 Testing connection to Python validation service (${API_CONFIG.ENVIRONMENT})...`);
      const health = await this.healthCheck();
      console.log(` Python validation service is reachable in ${API_CONFIG.ENVIRONMENT}:`, health);
      return true;
    } catch (error) {
      console.error(`❌ Python validation service is not reachable in ${API_CONFIG.ENVIRONMENT}:`, error);
      
      // Provide environment-specific troubleshooting
      const envInfo = getEnvironmentInfo();
      console.error('🔧 Environment Debug Info:', envInfo);
      
      return false;
    }
  }

  // Get current environment info for debugging
  static getEnvironmentInfo() {
    return {
      environment: API_CONFIG.ENVIRONMENT,
      pythonApiUrl: API_CONFIG.PYTHON_API_URL,
      apiUrl: API_CONFIG.BASE_URL,
      debugInfo: getEnvironmentInfo()
    };
  }
} 