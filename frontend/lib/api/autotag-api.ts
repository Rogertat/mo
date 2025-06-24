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
    data_element_created: boolean;
    extension_created: boolean;
    rules_created: boolean;
  };
  logs: Array<{
    timestamp: string;
    level: string;
    message: string;
  }>;
  property_id: string;
  company_id: string;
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
 * Create an autotag configuration
 * @param autotagData Autotag configuration data
 * @returns Promise with created autotag configuration
 */
export async function createAutotagConfig(autotagData: AutotagCreateRequest): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(autotagData),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to create autotag configuration');
    }

    return await response.json();
  } catch (error) {
    console.error('Error creating autotag configuration:', error);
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
 * @param projectId Project ID
 * @returns Promise with autotag configuration
 */
export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/project/${projectId}?is_active=true`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to get autotag configuration');
    }

    const configs = await response.json();
    return configs.length > 0 ? configs[0] : null;
  } catch (error) {
    console.error('Error getting autotag configuration:', error);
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
}; 