import { ApiClient, ApiResponse, API_TIMEOUT_PROFILES } from '../api-config';

// Project types based on your backend structure
export interface Project {
  id: number;
  title: string;
  owner: string;
  created_date: string;
  xdr_status: number;
  tagxpert_status: number;
  validate_status: number;
  project_type: string;
  project_name: string;
  project_description?: string;
  project_industry?: string;
  project_industry_id?: number;
  project_platform: string;
  project_domain_url: string;  // Domain URL
  project_dev_url?: string;  // Dev URL
  project_qa_url?: string;  // QA URL
  project_environment: string;
  project_analytics_tool: string;
  project_detected_tools?: string;
  has_details?: boolean;
  industry_name?: string;
  name?: string; // For grid view compatibility
}

export interface CreateProjectData {
  projectName: string;
  platform: string;
  prodUrl: string;  // Domain URL (renamed from domainUrl)
  devUrl?: string;
  qaUrl?: string;
  analyticsTool?: string;
  detectedTools?: string;
  description?: string;
  industry?: string;
  industryId?: number;
}

export interface UpdateProjectData extends Partial<CreateProjectData> {
  id: number;
}

// Define the structure for the API response
export interface ProjectsApiResponse {
  count: number
  projects: Project[]
  page?: number
  page_size?: number
  total_pages?: number
}

export interface ProjectListParams {
  owner?: string
  q?: string
  industry?: string
  platform?: string
  analytics_tool?: string
  stage?: string
  exclude_stages?: string
  include_stages?: string
  xdr_goal_status?: string
  sort?: "newest" | "oldest" | string
  page?: number
  page_size?: number
  is_active?: boolean
  require_domain_url?: boolean
  require_analytics_tool?: boolean
}

export interface PaginatedProjects {
  projects: Project[]
  count: number
  page: number
  pageSize: number
  totalPages: number
}

export interface XdrDashboardCounts {
  total_projects: number
  /** Active projects with XDR goals complete (xdr_status === 100). */
  total_goals_mapped: number
  total_kpis_mapped: number
}

// Add this interface
export interface DashboardCounts {
  total_websites: number
  total_projects: number
  total_goals: number
  configurations_count?: number
}

// Projects API service
export class ProjectsApi {
  // Fetch projects (optionally paginated)
  static async getProjects(ownerOrParams?: string | ProjectListParams): Promise<Project[]> {
    const params: Record<string, string | number | boolean | undefined> =
      typeof ownerOrParams === "string"
        ? { owner: ownerOrParams }
        : { ...(ownerOrParams ?? {}) }

    const response = await ApiClient.get<ProjectsApiResponse>(
      '/projects',
      params,
      { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
    );
    return response.projects ?? [];
  }

  static async getProjectsPaginated(params: ProjectListParams = {}): Promise<PaginatedProjects> {
    const page = params.page ?? 1
    const pageSize = params.page_size ?? 10
    const response = await ApiClient.get<ProjectsApiResponse>(
      "/projects",
      { ...params, page, page_size: pageSize },
      { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
    )
    const count = Number(response.count ?? 0)
    const resolvedPageSize = Number(response.page_size ?? pageSize) || pageSize
    return {
      projects: response.projects ?? [],
      count,
      page: Number(response.page ?? page) || page,
      pageSize: resolvedPageSize,
      totalPages: Number(response.total_pages) || Math.max(1, Math.ceil(count / resolvedPageSize)),
    }
  }

  // Fetch single project by ID
  static async getProjectById(id: number): Promise<Project> {
    const response = await ApiClient.get<Project>(`/projects/${id}`, undefined, {
      timeoutMs: API_TIMEOUT_PROFILES.projectRead,
    });
    return response;
  }

  // Create new project
  static async createProject(projectData: CreateProjectData): Promise<Project> {
    const getStoredUser = (): { email?: string; name?: string } | null => {
      try {
        const raw = sessionStorage.getItem("user") ?? localStorage.getItem("user");
        if (!raw) return null;
        return JSON.parse(raw);
      } catch {
        return null;
      }
    };

    const currentUser = getStoredUser();
    const ownerValue = (currentUser?.email ?? currentUser?.name ?? "Admin").trim();

    // Helper to convert empty strings to undefined
    const cleanUrl = (url: string | undefined): string | undefined => {
      if (!url || url.trim() === '') return undefined
      return url.trim()
    }
    
    const formattedData: any = {
      title: projectData.projectName,
      owner: ownerValue,
      created_date: new Date().toISOString(),
      xdr_status: 40,
      tagxpert_status: 40,
      project_type: projectData.platform ?? "Web",
      project_name: projectData.projectName,
      project_description: projectData.description,
      project_industry: projectData.industry,
      project_industry_id: projectData.industryId,
      project_platform: projectData.platform,
      project_domain_url: cleanUrl(projectData.prodUrl),
      // Dev and QA URLs are now added via the dashboard dialog, not during project creation
      project_dev_url: undefined,
      project_qa_url: undefined
    };

    // Only send analytics tool if it is explicitly known.
    // New projects created via smart scan should not default to Adobe while detection is in progress.
    if (projectData.analyticsTool && projectData.analyticsTool.trim() !== '') {
      formattedData.project_analytics_tool = projectData.analyticsTool
    }
    
    const response = await ApiClient.post<Project>('/projects', formattedData, {
      timeoutMs: API_TIMEOUT_PROFILES.projectWrite,
    });
    return response;
  }

  // Update project
  static async updateProject(id: number, projectData: Partial<CreateProjectData>): Promise<Project> {
    // Build update payload - only include fields that are provided
    const formattedData: any = {}
    
    if (projectData.projectName !== undefined) {
      formattedData.project_name = projectData.projectName
      formattedData.title = projectData.projectName
    }
    if (projectData.platform !== undefined) {
      formattedData.project_platform = projectData.platform
      formattedData.project_type = projectData.platform
    }
    // Empty string clears optional URL fields (backend normalizes "" → null).
    // Omitted / undefined leaves the existing value unchanged.
    if (projectData.prodUrl !== undefined) {
      formattedData.project_domain_url = projectData.prodUrl.trim()
    }
    if (projectData.devUrl !== undefined) {
      formattedData.project_dev_url = projectData.devUrl.trim()
    }
    if (projectData.qaUrl !== undefined) {
      formattedData.project_qa_url = projectData.qaUrl.trim()
    }
    if (projectData.analyticsTool !== undefined) {
      formattedData.project_analytics_tool = projectData.analyticsTool
    }
    if (projectData.detectedTools !== undefined) {
      formattedData.project_detected_tools = projectData.detectedTools
    }
    if (projectData.description !== undefined) {
      formattedData.project_description = projectData.description
    }
    if (projectData.industry !== undefined) {
      formattedData.project_industry = projectData.industry
    }

    const response = await ApiClient.put<Project>(`/projects/${id}`, formattedData, {
      timeoutMs: API_TIMEOUT_PROFILES.projectWrite,
    });
    return {
      ...response,
      id: response.id || id,
      name: response.name ?? response.project_name ?? projectData.projectName ?? '',
      title: response.title ?? response.project_name ?? projectData.projectName ?? ''
    };
  }

  // Delete project
  static async deleteProject(id: number): Promise<{ success: boolean; id: number }> {
    const response = await ApiClient.delete<{ message?: string; success?: boolean }>(
      `/projects/${id}`,
      {
        timeoutMs: API_TIMEOUT_PROFILES.projectWrite,
      }
    );
    return {
      success: response.success ?? Boolean(response.message),
      id,
    };
  }

  // Get project complete details
  static async getProjectCompleteDetails(projectId: number): Promise<any> {
    try {
      const response = await ApiClient.get(`/projects/${projectId}/complete-details`);
      return response;
    } catch (error: any) {
      if (
        error?.status === 404 ||
        error?.message?.includes('No complete details found') ||
        error?.message?.includes('not found')
      ) {
        return {
          project_id: projectId,
          details: { goals: [] },
          goals: [],
        };
      }
      throw error;
    }
  }

  // Save project complete details
  static async saveProjectCompleteDetails(projectId: number, completeDetailsData: any): Promise<any> {
    const response = await ApiClient.post(`/projects/${projectId}/complete-details`, completeDetailsData);
    return response;
  }

  /** Save Tag Scan draft blueprint (observed container inventory) as Define Goals. */
  static async saveTagScanDraftBlueprint(
    projectId: number,
    options: {
      auditId?: number | null
      draftBlueprint?: Record<string, unknown> | null
      replaceExisting?: boolean
    } = {}
  ): Promise<any> {
    const response = await ApiClient.post(
      `/projects/${projectId}/complete-details/from-tag-scan-draft`,
      {
        audit_id: options.auditId ?? undefined,
        draft_blueprint: options.draftBlueprint ?? undefined,
        replace_existing: options.replaceExisting !== false,
      }
    )
    return response
  }

  // Save data to config file
  static async saveToConfigFile(projectDetails: any, autotagForm: any): Promise<any> {
    try {
      console.log('Sending to config file - Project Details:', JSON.stringify(projectDetails, null, 2));
      console.log('Sending to config file - Autotag Form:', JSON.stringify(autotagForm, null, 2));
      
      const payload = {
        project_details: projectDetails,
        autotag_form: autotagForm
      };
      
      const response = await ApiClient.post('/api/config/save', payload);
      return response;
    } catch (error) {
      console.error('Error saving to config file:', error);
      throw error;
    }
  }

  // Reset project - clear all goal definitions and details
  static async resetProject(projectId: number): Promise<{ success: boolean; message: string }> {
    try {
      await ApiClient.delete(`/projects/${projectId}/complete-details`);
      return { success: true, message: "Project reset successfully" };
    } catch (error) {
      console.error('Error resetting project:', error);
      return { success: false, message: "Failed to reset project" };
    }
  }

  static async getXdrDashboardCounts(): Promise<XdrDashboardCounts> {
    const response = await ApiClient.get<XdrDashboardCounts>('/xdr-dashboard-counts', undefined, {
      timeoutMs: API_TIMEOUT_PROFILES.projectRead,
    });
    return response;
  }

  // Add this method to ProjectsApi
  static async getDashboardCounts(): Promise<DashboardCounts> {
    const response = await ApiClient.get<DashboardCounts>('/dashboard-counts', undefined, {
      timeoutMs: API_TIMEOUT_PROFILES.projectRead,
    });
    return response;
  }

  // Get deploy status configurations count
  static async getDeployStatusConfigurationsCount(): Promise<{ configurations_count: number }> {
    const response = await ApiClient.get<{ configurations_count: number }>(
      '/dashboard/deploy-status/configurations',
      undefined,
      { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
    );
    return response;
  }

  static async getAutotagStats(): Promise<{
    auto_tags_initiated: number;
    successful_integrations: number;
    integration_errors: number;
  }> {
    const response = await ApiClient.get<{
      auto_tags_initiated: number;
      successful_integrations: number;
      integration_errors: number;
    }>('/dashboard/autotag-stats', undefined, {
      timeoutMs: API_TIMEOUT_PROFILES.projectRead,
    });
    return response;
  }

  // Xrapper API - Get project data for xrapper processing
  static async getXrapperData(): Promise<{ 
    project_id: number; 
    website_url: string; 
    xdr_excel_json?: any; 
    datalayer_json?: any; 
  }> {
    const response = await ApiClient.get<{ 
      project_id: number; 
      website_url: string; 
      xdr_excel_json?: any; 
      datalayer_json?: any; 
    }>('/xrapper');
    return response;
  }

  // Xrapper API - Update project with JSON data
  static async updateXrapperData(
    projectId: number, 
    xdrExcelJson: any, 
    datalayerJson: any
  ): Promise<{ status: string; message: string; project_id: number }> {
    const payload = {
      project_id: projectId,
      xdr_excel_json: xdrExcelJson,
      datalayer_json: datalayerJson
    };
    
    const response = await ApiClient.put<{ status: string; message: string; project_id: number }>('/xrapper', payload);
    return response;
  }

  static async getXrapperValidatedProjectsCount(): Promise<{ validated_projects_count: number; validation_initiated_count: number }> {
    const response = await ApiClient.get<{ validated_projects_count: number; validation_initiated_count: number }>(
      '/dashboard/xrapper/validated-projects',
      undefined,
      { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
    );
    return response;
  }
}

// Reference data APIs
export class ReferenceDataApi {
  // Fetch analytics tools
  static async getAnalyticsTools(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/analytics-tools');
    return response.data ?? [];
  }

  // Fetch environments
  static async getEnvironments(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/environments');
    return response.data ?? [];
  }

  // Fetch platforms
  static async getPlatforms(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/platforms');
    return response.data ?? [];
  }

  // Fetch industries
  static async getIndustries(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/industries');
    return response.data ?? [];
  }
}

export async function getDashboardCounts() {
  try {
    return await ProjectsApi.getDashboardCounts();
  } catch (error) {
    console.error('Error fetching dashboard counts:', error);
    return {
      total_websites: 0,
      total_projects: 0,
      total_goals: 0,
    };
  }
}