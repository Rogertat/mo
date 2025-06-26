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
    const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/auth`, {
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
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag`, {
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
 * Get the status of an autotag process
 * @param autotagId Autotag configuration ID
 * @returns Promise with process status
 */
export async function getAutotagProcessStatus(autotagId: number): Promise<AutotagProcessStatus> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/${autotagId}/process`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      let errorMessage = 'Failed to get autotag process status';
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
    console.error('Error getting autotag process status:', error);
    throw error;
  }
}

/**
 * Start the autotag process
 * @param autotagId Autotag configuration ID
 * @returns Promise with start response
 */
export async function startAutotagProcess(autotagId: number): Promise<any> {
  try {
    console.log('🚀 Starting autotag process for ID:', autotagId);
    
    // Get required data from session storage
    const propertyId = sessionStorage.getItem('autotag_property_id');
    const reportSuiteDev = sessionStorage.getItem('autotag_report_suite_dev');
    const reportSuiteStaging = sessionStorage.getItem('autotag_report_suite_staging');
    const reportSuiteProd = sessionStorage.getItem('autotag_report_suite_prod');

    console.log('📊 Session data:', {
      autotagId,
      propertyId,
      reportSuiteDev,
      reportSuiteStaging,
      reportSuiteProd
    });

    if (!propertyId) {
      throw new Error('Property ID not found in session storage');
    }

    const requestData = {
      property_id: propertyId,
      report_suites: {
        development: reportSuiteDev || '',
        staging: reportSuiteStaging || '',
        production: reportSuiteProd || ''
      }
    };

    console.log('📡 Making API request to:', `${API_CONFIG.BASE_URL}/autotag/${autotagId}/process`);
    console.log('📋 Request data:', requestData);

    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/${autotagId}/process`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(requestData),
    });

    console.log('📡 Response status:', response.status, response.statusText);
    
    if (!response.ok) {
      let errorMessage = 'Failed to start autotag process';
      try {
        const errorData = await response.json();
        console.log('❌ Error response data:', errorData);
        errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`;
      } catch (parseError) {
        console.log('❌ Failed to parse error response as JSON');
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    const result = await response.json();
    console.log('✅ Success response:', result);
    return result;
  } catch (error) {
    console.error('Error starting autotag process:', error);
    
    // Handle error serialization to prevent [object Object] issues
    if (error instanceof Error) {
      throw error;
    } else if (typeof error === 'object' && error !== null) {
      const errorObj = error as any;
      const errorMessage = errorObj.detail || errorObj.message || errorObj.error || JSON.stringify(error);
      throw new Error(`Autotag process error: ${errorMessage}`);
    } else {
      throw new Error(`Autotag process error: ${String(error)}`);
    }
  }
}

/**
 * Get autotag configuration by project ID
 */
export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/by-project/${projectId}`);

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
 * Start the autotag process with background extension creation
 * @param autotagId Autotag configuration ID
 * @returns Promise with background task response
 */
export async function startAutotagProcessWithExtensions(autotagId: number): Promise<any> {
  try {
    console.log('🚀 Starting background autotag process for ID:', autotagId);
    
    // Get required data from session storage
    const propertyId = sessionStorage.getItem('autotag_property_id');
    const reportSuiteDev = sessionStorage.getItem('autotag_report_suite_dev');
    const reportSuiteStaging = sessionStorage.getItem('autotag_report_suite_staging');
    const reportSuiteProd = sessionStorage.getItem('autotag_report_suite_prod');
    const accessToken = sessionStorage.getItem('autotag_access_token');
    const clientId = sessionStorage.getItem('autotag_client_id');
    const organizationId = sessionStorage.getItem('autotag_organization_id');
    const companyId = sessionStorage.getItem('autotag_company_id');

    console.log('📊 Session data:', {
      autotagId,
      propertyId,
      reportSuiteDev,
      reportSuiteStaging,
      reportSuiteProd,
      accessToken: accessToken ? 'Present' : 'Missing',
      clientId,
      organizationId,
      companyId
    });

    if (!propertyId || !accessToken || !clientId || !organizationId || !companyId) {
      const missingFields = [];
      if (!propertyId) missingFields.push('property_id');
      if (!accessToken) missingFields.push('access_token');
      if (!clientId) missingFields.push('client_id');
      if (!organizationId) missingFields.push('organization_id');
      if (!companyId) missingFields.push('company_id');
      
      throw new Error(`Missing required session data: ${missingFields.join(', ')}`);
    }

    const requestData = {
      property_id: propertyId,
      access_token: accessToken,
      client_id: clientId,
      organization_id: organizationId,
      company_id: companyId,
      report_suite_dev: reportSuiteDev || '',
      report_suite_staging: reportSuiteStaging || '',
      report_suite_prod: reportSuiteProd || '',
      autotag_id: autotagId
    };

    console.log('📡 Making API request to:', `${API_CONFIG.BASE_URL}/autotag/extensions/create-background`);
    console.log('📋 Request data:', {
      ...requestData,
      access_token: 'REDACTED'
    });

    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/extensions/create-background`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(requestData),
    });

    console.log('📡 Response status:', response.status, response.statusText);
    
    if (!response.ok) {
      let errorMessage = 'Failed to start background extension creation';
      try {
        const errorData = await response.json();
        console.log('❌ Error response data:', errorData);
        errorMessage = errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`;
      } catch (parseError) {
        console.log('❌ Failed to parse error response as JSON');
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      throw new Error(errorMessage);
    }

    const result = await response.json();
    console.log('✅ Background task started:', result);
    return result;
  } catch (error) {
    console.error('Error starting background extension creation:', error);
    
    // Handle error serialization to prevent [object Object] issues
    if (error instanceof Error) {
      throw error;
    } else if (typeof error === 'object' && error !== null) {
      const errorObj = error as any;
      const errorMessage = errorObj.detail || errorObj.message || errorObj.error || JSON.stringify(error);
      throw new Error(`Background extension creation error: ${errorMessage}`);
    } else {
      throw new Error(`Background extension creation error: ${String(error)}`);
    }
  }
}

/**
 * Poll extension creation progress
 * @param taskId Background task ID
 * @returns Promise with progress data
 */
export async function pollExtensionCreationProgress(taskId: string): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/extensions/progress/${taskId}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      let errorMessage = 'Failed to get extension creation progress';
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
    console.error('Error polling extension creation progress:', error);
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
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/extension`, {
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