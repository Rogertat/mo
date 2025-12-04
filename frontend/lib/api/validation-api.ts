// Direct Python backend API calls for validation with environment detection
import { API_CONFIG, getEnvironmentInfo } from '../api-config';

export interface ValidationRequest {
  project_id?: number;
  website_url?: string;
  headless?: boolean;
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
    // Ensure we get fresh config on the client side
    const getDefaultUrl = (): string => {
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
    
    const apiConfig = typeof window !== 'undefined' ? 
      { ...API_CONFIG } : 
      { PYTHON_API_URL: getDefaultUrl(), ENVIRONMENT: 'local' };
    
    const url = apiConfig.PYTHON_API_URL;
    
    if (typeof window !== 'undefined') {
      console.log(`🐍 Using Python API URL: ${url} (${apiConfig.ENVIRONMENT} environment)`);
    }
    
    return url;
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
        'Content-Type': 'application/json',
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

  static post<T>(endpoint: string, data?: any): Promise<T> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  static delete<T>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }
}

export class ValidationApi {
  // Start synchronous validation - direct to Python
  static async validateSync(payload: ValidationRequest): Promise<ValidationResponse> {
    console.log(`🔍 Calling Python validation API (${API_CONFIG.ENVIRONMENT}) with payload:`, payload);
    const response = await PythonApiClient.post<ValidationResponse>('/api/validation/validate-sync', payload);
    console.log(' Python validation response:', response);
    return response;
  }

  // Get validation results - direct to Python
  static async getResults(): Promise<ValidationResults> {
    console.log(`📊 Fetching validation results from Python API (${API_CONFIG.ENVIRONMENT})`);
    const response = await PythonApiClient.get<ValidationResults>('/api/validation/results');
    console.log('📋 Python results response:', response);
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