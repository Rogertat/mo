import { API_CONFIG } from '../api-config';
import { AdobeAuthRequest, AdobeAuthResponse } from './adobe-auth-api';

/**
 * Interface for autotag process status
 */
export interface AutotagProcessStatus {
  autotag_id: number;
  project_id: number;
  status: 'in_progress' | 'completed' | 'failed';
  progress: number;
  steps: {
    property_created: boolean;
    extension_created: boolean;
    data_element_created: boolean;
    rules_created: boolean;
  };
  logs: Array<{
    timestamp: string;
    level: string;
    message: string;
  }>;
  property_id: string;
  company_id: string;
  extension_id?: string;
}

/**
 * Interface for creating an autotag configuration
 */
export interface AutotagCreateRequest {
  project_id: number;
  ims: string;
  client_id: string;
  client_secret: string;
  scopes: string;
  company_id: string;
  property_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
  is_active?: boolean;
}

/**
 * Interface for creating an extension
 */
export interface ExtensionCreateRequest {
  property_id: string;
  access_token: string;
  client_id: string;
  organization_id: string;
  company_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
}

/**
 * Generate Adobe authentication token
 * @param authData Authentication data
 * @returns Promise with authentication response
 */
export async function generateAdobeToken(authData: AdobeAuthRequest): Promise<AdobeAuthResponse> {
  try {
    console.log("Authenticating with Adobe using:", authData);
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/adobe/auth`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(authData),
    });

    if (!response.ok) {
      let errorMessage = 'Failed to authenticate with Adobe';
      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`;
      } catch (parseError) {
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    return await response.json();
  } catch (error) {
    console.error('Error authenticating with Adobe:', error);
    throw error;
  }
}

/**
 * Create a new autotag configuration
 */
export async function createAutotagConfig(data: {
  project_id: number;
  company_id: string;
  property_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
}): Promise<any> {
  try {
    // Add name field to match the updated schema
    const configData = {
      ...data,
      name: `Auto-Tag Configuration for Project ${data.project_id}`,
      description: `Auto-Tag configuration created for property ${data.property_id}`
    };
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(configData),
    });

    if (!response.ok) {
      let errorMessage = 'Error creating/updating autotag configuration';
      try {
        const errorData = await response.json();
        errorMessage = `Error creating/updating autotag configuration: ${errorData.detail || errorData.message || response.statusText}`;
      } catch (parseError) {
        errorMessage = `Error creating/updating autotag configuration: HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    return response.json();
  } catch (error) {
    console.error('Error in createAutotagConfig:', error);
    
    // Handle error serialization to prevent [object Object] issues
    if (error instanceof Error) {
      throw error;
    } else if (typeof error === 'object' && error !== null) {
      const errorObj = error as any;
      const errorMessage = errorObj.detail || errorObj.message || errorObj.error || JSON.stringify(error);
      throw new Error(`Autotag config error: ${errorMessage}`);
    } else {
      throw new Error(`Autotag config error: ${String(error)}`);
    }
  }
}

/**
 * Get session data for autotag configuration
 * @returns Session data object or null if not found
 */
export function getAutotagSessionData(): any {
  try {
    const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
    return sessionDataStr ? JSON.parse(sessionDataStr) : null;
  } catch (error) {
    console.error('Error parsing session data:', error);
    return null;
  }
}

/**
 * Clear all autotag session data
 */
export function clearAutotagSessionData(): void {
  const keys = [
    'autotag_complete_session_data',
    'autotag_step1_clientId',
    'autotag_step1_clientSecret',
    'autotag_step1_scope',
    'autotag_step1_token',
    'autotag_property_id',
    'autotag_report_suite_dev',
    'autotag_report_suite_staging',
    'autotag_report_suite_prod',
    'autotag_project_id',
    'autotag_config_id',
    'autotag_access_token',
    'autotag_client_id',
    'autotag_organization_id',
    'autotag_company_id'
  ];
  
  keys.forEach(key => sessionStorage.removeItem(key));
  console.log('✅ All autotag session data cleared');
}

/**
 * Get the status of an autotag process (session-only mode)
 * @param autotagId Autotag configuration ID (not used in session mode)
 * @returns Promise with process status
 */
export async function getAutotagProcessStatus(autotagId: number): Promise<AutotagProcessStatus> {
  // In session-only mode, return mock status
  const sessionData = getAutotagSessionData();
  
  if (!sessionData) {
    throw new Error('No autotag session data found');
  }

  // Return mock completed status
  return {
    autotag_id: autotagId,
    project_id: sessionData.project_id,
    status: 'completed',
    progress: 100,
    steps: {
      property_created: true,
      extension_created: true,
      data_element_created: true,
      rules_created: true
    },
    logs: [
      {
        timestamp: new Date().toLocaleTimeString(),
        level: 'SUCCESS',
        message: 'Auto-Tag process completed (session mode)'
      }
    ],
    property_id: sessionData.property_id,
    company_id: sessionData.company_id,
    extension_id: 'mock_extension_id'
  };
}

/**
 * Start the autotag process (session-only mode)
 * @param autotagId Autotag configuration ID (not used in session mode)
 * @returns Promise with start response
 */
export async function startAutotagProcess(autotagId: number): Promise<any> {
  console.log('🚀 Starting autotag process (session mode) for ID:', autotagId);
  
  const sessionData = getAutotagSessionData();
  if (!sessionData) {
    throw new Error('No autotag session data found. Please complete configuration first.');
  }

  // Return mock response
  return {
    message: 'Auto-Tag process started (session mode)',
    autotag_id: autotagId,
    status: 'started',
    session_data: sessionData
  };
}

/**
 * Start the autotag process with extensions (session-only mode)
 * @param autotagId Autotag configuration ID (not used in session mode)
 * @returns Promise with start response
 */
export async function startAutotagProcessWithExtensions(autotagId: number): Promise<any> {
  console.log('🚀 Starting autotag process with extensions (session mode) for ID:', autotagId);
  
  const sessionData = getAutotagSessionData();
  if (!sessionData) {
    throw new Error('No autotag session data found. Please complete configuration first.');
  }

  // Return mock response with task ID
  return {
    task_id: `mock_task_${Date.now()}`,
    message: 'Background extension creation started (session mode)',
    autotag_id: autotagId,
    status: 'started',
    session_data: sessionData
  };
}

/**
 * Poll extension creation progress (session-only mode)
 * @param taskId Task ID (not used in session mode)
 * @returns Promise with progress data
 */
export async function pollExtensionCreationProgress(taskId: string): Promise<any> {
  console.log('📊 Polling extension creation progress (session mode) for task:', taskId);
  
  const sessionData = getAutotagSessionData();
  if (!sessionData) {
    throw new Error('No autotag session data found');
  }

  // Return mock completed progress
  return {
    task_id: taskId,
    current_step: 3,
    total_steps: 3,
    current_extension: 'All Extensions',
    status: 'completed',
    analytics_extension_id: 'mock_analytics_ext_123',
    plugins_extension_id: 'mock_plugins_ext_456',
    datalayer_extension_id: 'mock_datalayer_ext_789',
    error_message: null
  };
}

/**
 * Get autotag configuration by project ID
 */
export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/by-project/${projectId}`);

    if (!response.ok) {
      let errorMessage = 'Failed to get autotag configuration';
      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`;
      } catch (parseError) {
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    const configs = await response.json();
    
    // Return the active configuration if it exists
    if (Array.isArray(configs)) {
      const activeConfig = configs.find(config => config.is_active);
      if (activeConfig) {
        return activeConfig;
      }
    }
    
    // If no active configuration found, return the first one
    return Array.isArray(configs) ? configs[0] : configs;
  } catch (error) {
    console.error('Error getting autotag configuration:', error);
    throw error;
  }
}

/**
 * Create an extension for a property
 * @param extensionData Extension configuration data
 * @returns Promise with created extension
 */
export async function createExtension(extensionData: ExtensionCreateRequest): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/extension`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(extensionData),
    });

    if (!response.ok) {
      let errorMessage = 'Failed to create extension';
      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`;
      } catch (parseError) {
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    return await response.json();
  } catch (error) {
    console.error('Error creating extension:', error);
    throw error;
  }
}

// Export the API functions as an object for easier imports
export const autotagApi = {
  generateAdobeToken,
  createAutotagConfig,
  getAutotagProcessStatus,
  startAutotagProcess,
  startAutotagProcessWithExtensions,
  pollExtensionCreationProgress,
  getAutotagByProject,
  createExtension,
}; 