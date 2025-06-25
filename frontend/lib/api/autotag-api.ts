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
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/${autotagId}/process/start`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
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
      if (response.status === 404) {
        // If not found, return null instead of throwing
        return null;
      }
      const errorData = await response.json();
      throw new Error(`Error fetching autotag configuration: ${errorData.detail || response.statusText}`);
    }
    
    const data = await response.json();
    
    // Handle potential schema mismatches by ensuring we have a consistent structure
    return {
      id: data.id,
      project_id: data.project_id,
      property_id: data.property_id,
      company_id: data.company_id,
      extension_id: data.extension_id,
      name: data.name || `Auto-Tag Configuration for Project ${data.project_id}`,
      description: data.description || '',
      is_active: data.is_active !== undefined ? data.is_active : true,
      // Handle both created_at and created_date
      created_at: data.created_at || data.created_date || new Date().toISOString()
    };
  } catch (error) {
    console.error('Error in getAutotagByProject:', error);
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