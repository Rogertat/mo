import { API_CONFIG, getAuthRequestHeaders } from '../api-config';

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

export interface ReactorCompanyOption {
  id: string;
  name: string;
  org_id: string;
}

export interface ReactorCompaniesResponse {
  companies: ReactorCompanyOption[];
  organization_id: string;
  company_id: string;
}

export interface AepDatastreamsResponse {
  sandbox_name: string;
  datastreams: Array<{ id: string; name: string }>;
}

/**
 * Get Adobe authentication token using provided credentials
 */
export async function getAdobeAuthToken(authData: AdobeAuthRequest): Promise<AdobeAuthResponse> {
  const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/auth/token/dynamic`, {
    method: 'POST',
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(authData),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || 'Failed to authenticate with Adobe');
  }

  return response.json();
}

/** Discover Launch companies (and org id) after IMS token exchange. */
export async function listReactorCompanies(input: {
  access_token: string;
  api_key: string;
  ims_org?: string;
}): Promise<ReactorCompaniesResponse> {
  const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/reactor/companies/list`, {
    method: 'POST',
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      access_token: input.access_token,
      api_key: input.api_key,
      ims_org: input.ims_org || '',
    }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to list Adobe companies'
    );
  }
  return data as ReactorCompaniesResponse;
}

export interface AepSandboxesResponse {
  sandboxes: Array<{ name: string; title: string; state: string; type: string }>;
}

/** List org sandboxes for the AEP connect-form dropdown. */
export async function listAepSandboxes(input: {
  access_token: string;
  api_key: string;
  ims_org: string;
}): Promise<AepSandboxesResponse> {
  const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/aep/sandboxes/list`, {
    method: 'POST',
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(input),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to list AEP sandboxes'
    );
  }
  return data as AepSandboxesResponse;
}

/** List Reactor properties for a company. */
export async function listReactorProperties(input: {
  company_id: string;
  access_token: string;
  api_key: string;
  ims_org: string;
}): Promise<{ data?: unknown }> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/adobe/reactor/companies/${encodeURIComponent(input.company_id)}/properties/list`,
    {
      method: 'POST',
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        access_token: input.access_token,
        api_key: input.api_key,
        ims_org: input.ims_org,
      }),
    }
  );
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to list Adobe properties'
    );
  }
  return data;
}

/** Create a Launch property for the connect-form. */
export async function createReactorProperty(input: {
  company_id: string;
  access_token: string;
  api_key: string;
  ims_org: string;
  name: string;
  domains: string[];
  platform?: string;
}): Promise<{ property_id: string }> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/adobe/reactor/companies/${encodeURIComponent(input.company_id)}/properties/create`,
    {
      method: 'POST',
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        access_token: input.access_token,
        api_key: input.api_key,
        ims_org: input.ims_org,
        name: input.name,
        domains: input.domains,
        platform: input.platform || 'web',
      }),
    }
  );
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to create Adobe property'
    );
  }
  return { property_id: String(data?.property_id || '') };
}

/** Fetch property publish environments + Web SDK status. */
export async function fetchPropertyAepSetup(input: {
  property_id: string;
  access_token: string;
  api_key: string;
  ims_org: string;
}): Promise<unknown> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/adobe/reactor/properties/${encodeURIComponent(input.property_id)}/aep-setup`,
    {
      method: 'POST',
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        access_token: input.access_token,
        api_key: input.api_key,
        ims_org: input.ims_org,
      }),
    }
  );
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to load property setup'
    );
  }
  return data;
}

/** List sandbox datastreams for the AEP connect-form dropdown. */
export async function listAepDatastreams(input: {
  access_token: string;
  api_key: string;
  ims_org: string;
  sandbox_name: string;
}): Promise<AepDatastreamsResponse> {
  const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/aep/datastreams/list`, {
    method: 'POST',
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(input),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Failed to list AEP datastreams'
    );
  }
  return data as AepDatastreamsResponse;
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