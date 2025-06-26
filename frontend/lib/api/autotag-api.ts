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
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to authenticate with Adobe');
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
      const errorData = await response.json();
      throw new Error(`Error creating/updating autotag configuration: ${errorData.detail || response.statusText}`);
    }

    return response.json();
  } catch (error) {
    console.error('Error in createAutotagConfig:', error);
    throw error;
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
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to get autotag process status');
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
    // Get required data from session storage
    const propertyId = sessionStorage.getItem('autotag_property_id');
    const reportSuiteDev = sessionStorage.getItem('autotag_report_suite_dev');
    const reportSuiteStaging = sessionStorage.getItem('autotag_report_suite_staging');
    const reportSuiteProd = sessionStorage.getItem('autotag_report_suite_prod');

    if (!propertyId) {
      throw new Error('Property ID not found in session storage');
    }

    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/${autotagId}/process`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        property_id: propertyId,
        report_suites: {
          development: reportSuiteDev || '',
          staging: reportSuiteStaging || '',
          production: reportSuiteProd || ''
        }
      }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to start autotag process');
    }

    return await response.json();
  } catch (error) {
    console.error('Error starting autotag process:', error);
    throw error;
  }
}

/**
 * Get autotag configuration by project ID
 */
export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/by-project/${projectId}`);

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to get autotag configuration');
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
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/extension`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(extensionData),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to create extension');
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
  getAutotagByProject,
  createExtension,
}; 