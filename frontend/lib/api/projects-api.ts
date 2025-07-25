import { ApiClient, ApiResponse } from '../api-config';

// Project types based on your backend structure
export interface Project {
  id: number;
  title: string;
  owner: string;
  created_date: string;
  xdr_status: number;
  tagxpert_status: number;
  project_type: string;
  project_name: string;
  project_description?: string;
  project_industry?: string;
  project_industry_id?: number;
  project_platform: string;
  project_domain_url: string;
  project_environment: string;
  project_analytics_tool: string;
  has_details?: boolean;
  industry_name?: string;
  name?: string; // For grid view compatibility
}

export interface CreateProjectData {
  projectName: string;
  platform: string;
  domainUrl: string;
  analyticsTool: string;
  description?: string;
  industry?: string;
  industryId?: number;
  environment?: string;
}

export interface UpdateProjectData extends Partial<CreateProjectData> {
  id: number;
}

// Define the structure for the API response
interface ProjectsApiResponse {
  count: number;
  projects: Project[];
}

export interface XdrDashboardCounts {
  total_projects: number;
  total_goals_mapped: number;
  total_kpis_mapped: number;
}

// Add this interface
export interface DashboardCounts {
  total_websites: number;
  total_projects: number;
  total_goals: number;
  configurations_count?: number;
}

// Projects API service
export class ProjectsApi {
  // Fetch all projects
  static async getProjects(): Promise<Project[]> {
    const response = await ApiClient.get<ProjectsApiResponse>('/projects');
    return response.projects || [];
  }

  // Fetch single project by ID
  static async getProjectById(id: number): Promise<Project> {
    const response = await ApiClient.get<Project>(`/projects/${id}`);
    return response;
  }

  // Create new project
  static async createProject(projectData: CreateProjectData): Promise<Project> {
    const formattedData = {
      title: projectData.projectName,
      owner: "Admin",
      created_date: new Date().toISOString(),
      xdr_status: 40,
      tagxpert_status: 40,
      project_type: projectData.platform || "Web",
      project_name: projectData.projectName,
      project_description: projectData.description,
      project_industry: projectData.industry,
      project_industry_id: projectData.industryId,
      project_platform: projectData.platform,
      project_domain_url: projectData.domainUrl,
      project_environment: projectData.environment,
      project_analytics_tool: projectData.analyticsTool
    };

    console.log('Creating project with data:', formattedData);
    const response = await ApiClient.post<Project>('/projects', formattedData);
    return response;
  }

  // Update project
  static async updateProject(id: number, projectData: Partial<CreateProjectData>): Promise<Project> {
    const formattedData = {
      title: projectData.projectName,
      owner: "Admin",
      created_date: new Date().toISOString(),
      xdr_status: 40,
      tagxpert_status: 40,
      project_type: projectData.platform ?? "Web",
      project_name: projectData.projectName,
      project_description: projectData.description,
      project_industry: projectData.industry,
      project_platform: projectData.platform,
      project_domain_url: projectData.domainUrl,
      project_environment: projectData.environment,
      project_analytics_tool: projectData.analyticsTool,
      name: projectData.projectName
    };

    const response = await ApiClient.post<Project>(`/projects/${id}`, formattedData);
    return {
      ...response,
      id: response.id || id,
      name: response.name ?? response.project_name ?? projectData.projectName ?? '',
      title: response.title ?? response.project_name ?? projectData.projectName ?? ''
    };
  }

  // Delete project
  static async deleteProject(id: number): Promise<{ success: boolean; id: number }> {
    try {
      const response = await ApiClient.delete<{ success: boolean }>(`/projects/${id}`);
      return { success: response.success, id };
    } catch (error) {
      return { success: false, id };
    }
  }

  // Get project complete details
  static async getProjectCompleteDetails(projectId: number): Promise<any> {
    const response = await ApiClient.get(`/projects/${projectId}/complete-details`);
    return response;
  }

  // Save project complete details
  static async saveProjectCompleteDetails(projectId: number, completeDetailsData: any): Promise<any> {
    const response = await ApiClient.post(`/projects/${projectId}/complete-details`, completeDetailsData);
    return response;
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
    const response = await ApiClient.get<XdrDashboardCounts>('/xdr-dashboard-counts');
    return response;
  }

  // Add this method to ProjectsApi
  static async getDashboardCounts(): Promise<DashboardCounts> {
    const response = await ApiClient.get<DashboardCounts>('/dashboard-counts');
    return response;
  }

  // Get deploy status configurations count
  static async getDeployStatusConfigurationsCount(): Promise<{ configurations_count: number }> {
    const response = await ApiClient.get<{ configurations_count: number }>('/dashboard/deploy-status/configurations');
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
    }>('/dashboard/autotag-stats');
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

  static async getXrapperValidatedProjectsCount(): Promise<{ validated_projects_count: number }> {
    const response = await ApiClient.get<{ validated_projects_count: number }>(
      '/dashboard/xrapper/validated-projects'
    );
    return response;
  }
}

// Reference data APIs
export class ReferenceDataApi {
  // Fetch analytics tools
  static async getAnalyticsTools(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/analytics-tools');
    return response.data || [];
  }

  // Fetch environments
  static async getEnvironments(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/environments');
    return response.data || [];
  }

  // Fetch platforms
  static async getPlatforms(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/platforms');
    return response.data || [];
  }

  // Fetch industries
  static async getIndustries(): Promise<any[]> {
    const response = await ApiClient.get<ApiResponse<any[]>>('/industries');
    return response.data || [];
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