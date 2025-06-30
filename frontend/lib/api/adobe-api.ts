import { API_CONFIG, ApiClient } from "../api-config"

export interface AutotagFormData {
  project_id?: number
  ims: string
  client_id: string
  client_secret: string
  scopes: string
  company_id: string
  property_id: string
  report_suite_dev: string
  report_suite_staging: string
  report_suite_prod: string
  is_active?: boolean
}


export interface AdobeAuthResponse {
  status: string
  message: string
  data: {
    ims_endpoint: string
    scopes: string[]
    token_type: string
    access_token: string
    expires_in: number
  }
}

export interface AutotagResponse extends AutotagFormData {
  id: number
  created_date: string
  updated_date: string | null
}

export const autotagApi = {
  // Create new autotag configuration
  createAutotagConfig: async (data: AutotagFormData): Promise<AutotagResponse> => {
    return ApiClient.post("/autotag", data)
  },

  // Get autotag configuration by ID
  getAutotagConfig: async (id: number): Promise<AutotagResponse> => {
    return ApiClient.get(`/autotag/${id}`)
  },

  // Get autotag configurations by project ID
  getProjectAutotagConfigs: async (projectId: number): Promise<AutotagResponse[]> => {
    return ApiClient.get(`/autotag/project/${projectId}`)
  },

  // Update autotag configuration
  updateAutotagConfig: async (id: number, data: Partial<AutotagFormData>): Promise<AutotagResponse> => {
    return ApiClient.put(`/autotag/${id}`, data)
  },

  // Delete autotag configuration
  deleteAutotagConfig: async (id: number): Promise<void> => {
    return ApiClient.delete(`/autotag/${id}`)
  },

  // Generate Adobe auth token
  generateAdobeToken: async (data: {
    ims: string
    api_key: string
    client_secret: string
    scopes: string
  }): Promise<AdobeAuthResponse> => {
    return ApiClient.post("/adobe/auth/token/dynamic", data)
  },
} 