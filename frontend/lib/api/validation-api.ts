// Direct Python backend API calls for validation
const PYTHON_API_BASE_URL = process.env.NEXT_PUBLIC_PYTHON_API_URL || 'http://localhost:8000';

export interface ValidationRequest {
  project_id?: number;
  website_url?: string;
  headless?: boolean;
}

export interface ValidationResponse {
  status: string;
  message: string;
  total_pages: number;
  scanned_pages: number;
  failed_pages: number;
  passed_pages: number;
  execution_time: string;
  results_files: string[];
}

export interface ValidationResults {
  status: string;
  results: {
    summary?: any;
    errors?: any;
  };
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

// Direct API client for Python backend
class PythonApiClient {
  private static async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${PYTHON_API_BASE_URL}${endpoint}`;
    
    console.log(`🐍 Making direct Python API request to: ${url}`);
    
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
        throw new Error(
          errorData.detail || errorData.message || `HTTP error! status: ${response.status}`
        );
      }

      return await response.json();
    } catch (error) {
      console.error('❌ Python API Request failed:', error);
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
    console.log('🔍 Calling Python validation API directly with payload:', payload);
    const response = await PythonApiClient.post<ValidationResponse>('/api/validation/validate-sync', payload);
    console.log('✅ Python validation response:', response);
    return response;
  }

  // Get validation results - direct to Python
  static async getResults(): Promise<ValidationResults> {
    console.log('📊 Fetching validation results from Python API');
    const response = await PythonApiClient.get<ValidationResults>('/api/validation/results');
    console.log('📋 Python results response:', response);
    return response;
  }

  // Get validation logs - direct to Python
  static async getLogs(): Promise<ValidationLogs> {
    console.log('📝 Fetching validation logs from Python API');
    const response = await PythonApiClient.get<ValidationLogs>('/api/validation/logs');
    console.log('📄 Python logs response:', response);
    return response;
  }

  // Get validation status - direct to Python
  static async getStatus(): Promise<ValidationStatus> {
    console.log('🔍 Fetching validation status from Python API');
    const response = await PythonApiClient.get<ValidationStatus>('/api/validation/status');
    console.log('📊 Python status response:', response);
    return response;
  }

  // Clear logs - direct to Python
  static async clearLogs(): Promise<{ status: string; message: string }> {
    console.log('🧹 Clearing logs via Python API');
    const response = await PythonApiClient.delete<{ status: string; message: string }>('/api/validation/logs');
    console.log('✅ Python clear logs response:', response);
    return response;
  }

  // Health check - direct to Python
  static async healthCheck(): Promise<{ status: string; service: string; timestamp: string }> {
    console.log('🏥 Checking Python validation service health');
    const response = await PythonApiClient.get<{ status: string; service: string; timestamp: string }>('/api/validation/health');
    console.log('💚 Python health check response:', response);
    return response;
  }

  // Download result file - direct to Python
  static async downloadFile(filename: string): Promise<Blob> {
    console.log(`📥 Downloading file ${filename} from Python API`);
    const response = await fetch(`${PYTHON_API_BASE_URL}/api/validation/download/${filename}`);
    if (!response.ok) {
      throw new Error(`Failed to download file: ${response.statusText}`);
    }
    console.log(`✅ File ${filename} downloaded successfully`);
    return response.blob();
  }

  // Test connection to Python backend
  static async testConnection(): Promise<boolean> {
    try {
      console.log('🔗 Testing connection to Python validation service...');
      const health = await this.healthCheck();
      console.log('✅ Python validation service is reachable:', health);
      return true;
    } catch (error) {
      console.error('❌ Python validation service is not reachable:', error);
      return false;
    }
  }
} 