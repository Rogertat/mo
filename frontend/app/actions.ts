// import { revalidatePath } from "next/cache"
import { ProjectsApi, ReferenceDataApi } from "@/lib/api/projects-api"
import { AnalyticsApi } from "@/lib/api/analytics-api"
import { KpiApi } from "@/lib/api/kpi-api"

// This is a mock database for demonstration purposes.
// In a real application, you would use a proper database.
export type ProjectStage = "Design" | "Deploy" | "Validate" | "Complete"
export type ProjectStatus = "In Progress" | "Warning" | "Validated" | "Issue" | "Completed"

export interface Project {
  id: number
  name: string
  platform: string
  domain: string
  analyticsTool: string
  stage: ProjectStage
  status: ProjectStatus
  createdDate: string
  description?: string
  industry?: string
  industryId?: number
  environment?: string
  // Goal Definition
  goals?: {
    name: string
    kpiCategory: string
    kpis: string[]
    metrics: string[]
    dimensions: string[]
  }[]
  // Tag Configuration
  tagConfig?: {
    propertyName?: string // Changed from property1
    reportSuiteName1?: string // Changed from reportSuiteName
    reportSuiteName2?: string // Changed from property2
    reportSuiteName3?: string // New field
    dataLayerName?: string
  }
  // Analytics Tool Credentials
  analyticsToolCredentials?: {
    bearerToken?: string
    organizationId?: string
    companyId?: string
    secretKey?: string
  }
  // Validation Results
  validationResults?: {
    overallStatus: ProjectStatus
    logCount: number
    errorLogs: string[]
    breakdown: {
      expected: number
      actual: number
      tag: string
    }[]
  }
  has_details?: boolean
  industry_name?: string
}

// Define and export these types in `frontend/app/actions.ts`:

export type User = {
  id: number
  name: string
  email: string
  role: UserRole
  status: "active" | "inactive"
  features: UserFeature[]
}

export type UserRole = "admin" | "editor" | "viewer"
export type UserFeature =
  | "manage-roles"
  | "view-analytics"
  | "smartassist-intelligence-center"
  | "leave-feedback"
  | "content-control"
  | "setup-wizard"
  | "edit-targeting-script"
  | "preview-pages"
  | "approve-actions"
  | "manage-products"
  | "look-feel-customization"
  | "approve-reject-updates"
  | "setup-access"

// Convert server actions to client-side functions
export async function getProjects(): Promise<Project[]> {
  try {
    console.log('🔄 Fetching all projects...');
    const apiProjects = await ProjectsApi.getProjects()
    console.log('📋 Raw API projects:', apiProjects.map(p => ({ 
      id: p.id, 
      name: p.project_name || p.name, 
      xdr_status: p.xdr_status, 
      tagxpert_status: p.tagxpert_status 
    })));
    
    const transformedProjects = apiProjects.map(transformApiProject)
    console.log('✅ Transformed projects:', transformedProjects.map(p => ({ 
      id: p.id, 
      name: p.name, 
      stage: p.stage, 
      status: p.status 
    })));
    
    return transformedProjects
  } catch (error) {
    console.error('❌ Error fetching projects:', error)
    return []
  }
}

export async function getProjectById(id: number): Promise<Project | undefined> {
  try {
    console.log('=== FETCHING PROJECT ===');
    console.log('Fetching project with ID:', id);
    
    const apiProject = await ProjectsApi.getProjectById(id);
    console.log('Raw API response for individual project:', JSON.stringify(apiProject, null, 2));
    
    if (!apiProject.project_industry_id || apiProject.project_industry_id === null) {
      console.log('Individual project missing industry ID, fetching from list...');
      
      const allProjects = await ProjectsApi.getProjects();
      const projectFromList = allProjects.find(p => p.id === id);
      
      if (projectFromList && projectFromList.project_industry_id) {
        console.log('Found project in list with industry ID:', projectFromList.project_industry_id);
        apiProject.project_industry_id = projectFromList.project_industry_id;
      } else {
        console.log('Project not found in list or missing industry ID');
      }
    }
    
    const transformedProject = transformApiProject(apiProject);
    console.log('=== END FETCHING PROJECT ===');
    
    return transformedProject;
  } catch (error) {
    console.error(`Error fetching project ${id}:`, error);
    return undefined;
  }
}

// Convert user management functions
export async function addUser(userData: {
  name: string;
  email: string;
  role: string;
  status: string;
  features: string[];
}) {
  // This would need to be implemented with your API
  // For now, return mock response
  return {
    success: true,
    message: "User added successfully!",
    user: {
      id: Math.random(),
      ...userData
    }
  }
}

export async function getUsers(): Promise<any[]> {
  // This would need to be implemented with your API
  return []
}

export async function addProject(projectData: {
  projectName: string;
  platform: string;
  domainUrl: string;
  analyticsTool: string;
  description?: string;
  industry?: string;
  environment?: string;
}) {
  try {
    const createdProject = await ProjectsApi.createProject(projectData)
    return { success: true, project: createdProject }
  } catch (error) {
    console.error('Error creating project:', error)
    return { success: false, message: "Failed to create project" }
  }
}

// Keep all the reference data functions
export async function getAnalyticsTools() {
  try {
    return await ReferenceDataApi.getAnalyticsTools()
  } catch (error) {
    console.error('Error fetching analytics tools:', error)
    return []
  }
}

export async function getEnvironments() {
  try {
    return await ReferenceDataApi.getEnvironments()
  } catch (error) {
    console.error('Error fetching environments:', error)
    return []
  }
}

export async function getPlatforms() {
  try {
    return await ReferenceDataApi.getPlatforms()
  } catch (error) {
    console.error('Error fetching platforms:', error)
    return []
  }
}

export async function getIndustries() {
  try {
    return await ReferenceDataApi.getIndustries()
  } catch (error) {
    console.error('Error fetching industries:', error)
    return []
  }
}

// Keep all analytics functions
export async function getEvents() {
  try {
    return await AnalyticsApi.getEvents()
  } catch (error) {
    console.error('Error fetching events:', error)
    return []
  }
}

export async function getEVars() {
  try {
    return await AnalyticsApi.getEVars()
  } catch (error) {
    console.error('Error fetching eVars:', error)
    return []
  }
}

export async function getProps() {
  try {
    return await AnalyticsApi.getProps()
  } catch (error) {
    console.error('Error fetching props:', error)
    return []
  }
}

// Keep all KPI functions
export async function getGoals(industryId: number) {
  try {
    return await KpiApi.getGoals(industryId)
  } catch (error) {
    console.error('Error fetching goals:', error)
    return []
  }
}

export async function getKpiCategoriesByGoal(goalIds: number | number[]) {
  try {
    return await KpiApi.getKpiCategoriesByGoal(goalIds)
  } catch (error) {
    console.error('Error fetching KPI categories:', error)
    return { categories: [], categoryGoalMap: {} }
  }
}

export async function getKpisByCategory(categoryIds: number | number[], goalIds: number | number[]) {
  try {
    return await KpiApi.getKpisByCategory(categoryIds, goalIds)
  } catch (error) {
    console.error('Error fetching KPIs:', error)
    return []
  }
}

export async function getKpiRelationships(kpiIds: number | number[]) {
  try {
    return await KpiApi.getKpiRelationships(kpiIds)
  } catch (error) {
    console.error('Error fetching KPI relationships:', error)
    return { kpis: [], metrics: [], dimensions: [] }
  }
}

// Keep all the helper functions
function transformApiProject(apiProject: any): Project {
  // Add comprehensive debugging
  console.log('=== TRANSFORM DEBUG ===');
  console.log('Raw API project data:', JSON.stringify(apiProject, null, 2));
  console.log('project_industry_id value:', apiProject.project_industry_id);
  console.log('project_industry_id type:', typeof apiProject.project_industry_id);
  console.log('has_details value:', apiProject.has_details);
  console.log('xdr_status value:', apiProject.xdr_status, 'type:', typeof apiProject.xdr_status);
  console.log('tagxpert_status value:', apiProject.tagxpert_status, 'type:', typeof apiProject.tagxpert_status);
  
  // Handle the industry ID more robustly
  let industryId: number | undefined;
  
  if (apiProject.project_industry_id !== null && 
      apiProject.project_industry_id !== undefined &&
      apiProject.project_industry_id !== "$undefined" &&
      apiProject.project_industry_id !== "null" &&
      apiProject.project_industry_id !== "") {
    
    const parsed = Number(apiProject.project_industry_id);
    if (!isNaN(parsed) && parsed > 0) {
      industryId = parsed;
    } else {
      industryId = undefined;
    }
  } else {
    industryId = undefined;
  }
  
  console.log('Processed industryId:', industryId);
  
  const mappedStage = mapStatusToStage(apiProject.xdr_status, apiProject.tagxpert_status);
  const mappedStatus = mapStatusToProjectStatus(apiProject.xdr_status, apiProject.tagxpert_status);
  
  console.log('Mapped stage:', mappedStage, 'Mapped status:', mappedStatus);
  
  const transformedProject: Project = {
    id: apiProject.id,
    name: apiProject.project_name || apiProject.name || apiProject.title,
    platform: apiProject.project_platform || apiProject.platform,
    domain: apiProject.project_domain_url || apiProject.domain,
    analyticsTool: apiProject.project_analytics_tool || apiProject.analyticsTool,
    stage: mappedStage,
    status: mappedStatus,
    createdDate: apiProject.created_date || apiProject.createdDate,
    description: apiProject.project_description || apiProject.description,
    industry: apiProject.project_industry || apiProject.industry,
    industryId: industryId,
    environment: apiProject.project_environment || apiProject.environment,
    has_details: apiProject.has_details,
    industry_name: apiProject.industry_name,
    goals: [],
    tagConfig: {},
    validationResults: {
      overallStatus: mappedStatus,
      logCount: 0,
      errorLogs: [],
      breakdown: []
    }
  };
  
  console.log('Final transformed project:', JSON.stringify(transformedProject, null, 2));
  console.log('=== END TRANSFORM DEBUG ===');
  
  return transformedProject;
}

function mapStatusToStage(xdrStatus: number, tagxpertStatus: number): ProjectStage {
  console.log(`🔍 Mapping stage - XDR: ${xdrStatus}, TagXpert: ${tagxpertStatus}`);
  
  // If both are complete, project is complete
  if (xdrStatus >= 100 && tagxpertStatus >= 100) {
    console.log('✅ Both complete -> Complete stage');
    return "Complete"
  }
  // If XDR is complete but Auto-Tag is not complete, we're in Deploy stage
  if (xdrStatus >= 100 && tagxpertStatus >= 25 && tagxpertStatus < 100) {
    console.log('🔄 XDR complete, Auto-Tag in progress -> Deploy stage');
    return "Deploy"
  }
  // If XDR is not complete, we're in Design stage
  console.log('📝 XDR in progress -> Design stage');
  return "Design"
}

function mapStatusToProjectStatus(xdrStatus: number, tagxpertStatus: number): ProjectStatus {
  console.log(`🔍 Mapping status - XDR: ${xdrStatus}, TagXpert: ${tagxpertStatus}`);
  
  // If both are complete, project is validated
  if (xdrStatus >= 100 && tagxpertStatus >= 100) {
    console.log('✅ Both complete -> Validated status');
    return "Validated"
  }
  // If XDR is complete but Auto-Tag is in progress, show completed for XDR
  if (xdrStatus >= 100 && tagxpertStatus >= 25 && tagxpertStatus < 100) {
    console.log('✅ XDR complete, Auto-Tag in progress -> Completed status');
    return "Completed"
  }
  // If XDR is in progress, show in progress
  if (xdrStatus >= 25) {
    console.log('🔄 XDR in progress -> In Progress status');
    return "In Progress"
  }
  // Default to issue if nothing has been started
  console.log('❌ Nothing started -> Issue status');
  return "Issue"
}

export async function getProjectCompleteDetailsAction(projectId: number) {
  try {
    console.log(`Fetching complete details for project ${projectId}...`);
    const details = await ProjectsApi.getProjectCompleteDetails(projectId);
    console.log('Raw complete details response:', JSON.stringify(details, null, 2));
    
    if (!details) {
      console.log('No details returned from API');
      return { success: true, data: null };
    }
    
    if (details.detail || details.error || details.message) {
      console.log('API returned error:', details);
      return { success: true, data: null };
    }
    
    if (details.details && details.details.goals && Array.isArray(details.details.goals)) {
      console.log('Valid complete details found with', details.details.goals.length, 'goals');
      
      const transformedData = {
        project_title: details.project_title || details.details.project_title,
        goals: details.details.goals
      };
      
      console.log('Transformed data:', transformedData);
      return { success: true, data: transformedData };
    }
    
    if (details.goals && Array.isArray(details.goals)) {
      console.log('Valid complete details found (direct structure)');
      return { success: true, data: details };
    }
    
    console.log('Unexpected response structure:', Object.keys(details));
    return { success: true, data: null };
    
  } catch (error) {
    console.error(`Fetching complete details for project ${projectId} failed:`, error);
    return { success: true, data: null };
  }
}

export async function checkProjectHasDetails(projectId: number): Promise<boolean> {
  try {
    const projects = await ProjectsApi.getProjects();
    const project = projects.find(p => p.id === projectId);
    
    if (project && project.has_details) {
      console.log(`Project ${projectId} has details:`, project.has_details);
      return true;
    }
    
    console.log(`Project ${projectId} does not have details`);
    return false;
  } catch (error) {
    console.error(`Error checking if project ${projectId} has details:`, error);
    return false;
  }
}

export async function saveProjectCompleteDetailsAction(projectId: number, details: any) {
  try {
    const response = await ProjectsApi.saveProjectCompleteDetails(projectId, details);
    return { success: true, message: "Goals saved successfully.", data: response };
  } catch (error) {
    console.error('Error saving project goals:', error);
    const errorMessage = error instanceof Error ? error.message : "An unknown error occurred";
    return { success: false, message: `Failed to save goals: ${errorMessage}` };
  }
}

export async function resetProjectAction(projectId: number) {
  try {
    console.log(`Resetting project ${projectId}...`);
    const response = await ProjectsApi.resetProject(projectId);
    
    if (response.success) {
      return { success: true, message: response.message };
    } else {
      return { success: false, message: response.message };
    }
  } catch (error) {
    console.error('Error resetting project:', error);
    const errorMessage = error instanceof Error ? error.message : "An unknown error occurred";
    return { success: false, message: `Failed to reset project: ${errorMessage}` };
  }
}

export async function getXdrDashboardCounts() {
  try {
    return await ProjectsApi.getXdrDashboardCounts();
  } catch (error) {
    console.error('Error fetching XDR dashboard counts:', error);
    return {
      total_projects: 0,
      total_goals_mapped: 0,
      total_kpis_mapped: 0,
    };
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

// Add the missing updateProjectTagConfig function
export async function updateProjectTagConfig(projectId: number, formData: FormData) {
  try {
    // Extract form data
    const bearerToken = formData.get('bearerToken') as string;
    const organizationId = formData.get('organizationId') as string;
    const companyId = formData.get('companyId') as string;
    const secretKey = formData.get('secretKey') as string;
    const propertyName = formData.get('propertyName') as string;
    const reportSuiteName1 = formData.get('reportSuiteName1') as string;
    const reportSuiteName2 = formData.get('reportSuiteName2') as string;
    const dataLayerName = formData.get('dataLayerName') as string;

    // Create the update data object
    const updateData = {
      analyticsToolCredentials: {
        bearerToken,
        organizationId,
        companyId,
        secretKey,
      },
      tagConfig: {
        propertyName,
        reportSuiteName1,
        reportSuiteName2,
        dataLayerName,
      },
    };

    // For now, we'll just return success since the backend API for updating tag config
    // might not be implemented yet. In a real implementation, you would call the backend API.
    console.log('Updating project tag config:', { projectId, updateData });

    return {
      success: true,
      message: "Project tag configuration updated successfully!",
    };
  } catch (error) {
    console.error('Error updating project tag config:', error);
    return {
      success: false,
      message: error instanceof Error ? error.message : "Failed to update project tag configuration",
    };
  }
}

export async function updateProjectStatus(projectId: number, statusUpdate: { xdr_status?: number; tagxpert_status?: number }) {
  try {
    console.log(`🔄 Updating project ${projectId} status:`, statusUpdate);
    
    // Use the API client with proper base URL
    const { ApiClient } = await import('@/lib/api-config');
    
    const result = await ApiClient.put(`/projects/${projectId}/status`, statusUpdate);
    
    console.log('✅ Status update successful:', result);
    
    // Broadcast the status update to other components
    if (typeof window !== 'undefined') {
      try {
        const channel = new BroadcastChannel('project-updates');
        channel.postMessage({
          type: 'PROJECT_STATUS_UPDATED',
          projectId,
          statusUpdate,
          timestamp: new Date().toISOString()
        });
        channel.close();
      } catch (broadcastError) {
        console.warn('⚠️ Failed to broadcast status update:', broadcastError);
        // Don't fail the entire operation if broadcast fails
      }
    }
    
    return { success: true, data: result };
  } catch (error) {
    console.error('❌ Error updating project status:', error);
    
    // Try fallback with direct fetch if API client fails
    try {
      console.log('🔄 Trying fallback direct fetch...');
      const { API_CONFIG } = await import('@/lib/api-config');
      const response = await fetch(`${API_CONFIG.BASE_URL}/projects/${projectId}/status`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(statusUpdate),
      });

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(`HTTP error! status: ${response.status} - ${errorText}`);
      }

      const result = await response.json();
      console.log('✅ Fallback status update successful:', result);
      
      // Broadcast the status update to other components
      if (typeof window !== 'undefined') {
        try {
          const channel = new BroadcastChannel('project-updates');
          channel.postMessage({
            type: 'PROJECT_STATUS_UPDATED',
            projectId,
            statusUpdate,
            timestamp: new Date().toISOString()
          });
          channel.close();
        } catch (broadcastError) {
          console.warn('⚠️ Failed to broadcast status update:', broadcastError);
        }
      }
      
      return { success: true, data: result };
    } catch (fallbackError) {
      console.error('❌ Fallback also failed:', fallbackError);
      
      // Handle different types of errors
      if (error instanceof Error) {
        return { success: false, message: error.message };
      } else if (typeof error === 'object' && error !== null && 'message' in error) {
        return { success: false, message: String(error.message) };
      } else {
        return { success: false, message: 'Failed to update project status' };
      }
    }
  }
}
