import { API_CONFIG } from '../api-config';

/**
 * Interface for Adobe authentication request
 */
export interface AdobeAuthRequest {
  ims: string;
  api_key: string;
  client_secret: string;
  scopes: string;
}

/**
 * Interface for Adobe authentication response
 */
export interface AdobeAuthResponse {
  access_token: string;
  token_type: string;
  message: string;
  final_api_url: string;
  parameters_used: {
    ims: string;
    api_key: string;
    scopes: string;
    client_secret: string;
  };
}

/**
 * Interface for Adobe property creation request
 */
export interface AdobePropertyRequest {
  name: string;
  domains: string[];
  platform: string;
}

/**
 * Interface for Adobe property creation response
 */
export interface AdobePropertyResponse {
  data: {
    id: string;
    type: string;
    attributes: {
      name: string;
      domains: string[];
      platform: string;
      [key: string]: any;
    };
    relationships: any;
    links: any;
    meta: any;
  };
}

/**
 * Get Adobe authentication token using provided credentials
 * @param authData Authentication data
 * @returns Promise with authentication response
 */
export async function getAdobeAuthToken(authData: AdobeAuthRequest): Promise<AdobeAuthResponse> {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/adobe/auth/token/dynamic`, {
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
 * Create Adobe Launch property
 * @param companyId Adobe company ID
 * @param propertyData Property data
 * @param token Bearer token from authentication
 * @param apiKey API key
 * @param orgId Organization ID
 * @returns Promise with created property
 */
export async function createAdobeProperty(
  companyId: string,
  propertyData: AdobePropertyRequest,
  token?: string,
  apiKey?: string,
  orgId?: string
): Promise<AdobePropertyResponse> {
  try {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
    };

    // Add optional authentication headers if provided
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    if (apiKey) {
      headers['X-Api-Key'] = apiKey;
    }
    if (orgId) {
      headers['X-Gw-Ims-Org-Id'] = orgId;
    }

    const response = await fetch(`${API_CONFIG.BASE_URL}/api/adobe/companies/${companyId}/properties/dynamic`, {
      method: 'POST',
      headers,
      body: JSON.stringify(propertyData),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to create Adobe property');
    }

    return await response.json();
  } catch (error) {
    console.error('Error creating Adobe property:', error);
    throw error;
  }
}

/**
 * Save autotag configuration with Adobe credentials
 * @param projectId Project ID
 * @param configData Configuration data
 * @returns Promise with saved configuration
 */
export async function saveAutotagConfig(projectId: number, configData: any) {
  try {
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        project_id: projectId,
        ...configData
      }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to save autotag configuration');
    }

    return await response.json();
  } catch (error) {
    console.error('Error saving autotag configuration:', error);
    throw error;
  }
} 