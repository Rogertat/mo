"use server"

import { revalidatePath } from "next/cache"
import { ProjectsApi, ReferenceDataApi } from "@/lib/api/projects-api"
import { AnalyticsApi } from "@/lib/api/analytics-api"
import { KpiApi } from "@/lib/api/kpi-api"

// This is a mock database for demonstration purposes.
// In a real application, you would use a proper database.
export type ProjectStage = "XDR" | "Auto-Tag" | "Xrapper" | "Complete"
export type ProjectStatus = "In Progress" | "Warning" | "Validated" | "Issue"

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

const mockProjects: Project[] = [
  {
    id: 1,
    name: "E-commerce Website",
    platform: "Web",
    domain: "shop.example.com",
    analyticsTool: "GA4",
    stage: "XDR", // Changed to XDR for demonstration
    status: "In Progress",
    createdDate: "2024-01-15",
    description: "Tracking sales and user behavior on an e-commerce platform.",
    industry: "Retail",
    environment: "production",
    goals: [
      {
        name: "Purchase Completion",
        kpiCategory: "Revenue",
        kpis: ["Total Revenue", "Transactions"],
        metrics: ["purchase_revenue", "transactions"],
        dimensions: ["item_category", "payment_type"],
      },
    ],
    analyticsToolCredentials: {
      bearerToken: "mock-ga4-token-123",
    },
    tagConfig: {
      propertyName: "UA-12345-A",
      reportSuiteName2: "G-ABCDEFG",
      dataLayerName: "dataLayer",
    },
  },
  {
    id: 2,
    name: "Mobile App Analytics",
    platform: "Mobile",
    domain: "app.example.com",
    analyticsTool: "Adobe",
    stage: "Auto-Tag", // Changed to Auto-Tag
    status: "In Progress",
    createdDate: "2024-02-01",
    description: "Analyzing user engagement and feature usage in a mobile application.",
    industry: "Technology",
    environment: "staging",
    goals: [
      {
        name: "Session Duration",
        kpiCategory: "Engagement",
        kpis: ["Average Session Duration"],
        metrics: ["session_duration"],
        dimensions: ["device_type"],
      },
    ],
    tagConfig: {
      propertyName: "MobileAppProd",
      reportSuiteName2: "MobileAppDev",
      reportSuiteName1: "RS_MobileApp",
      dataLayerName: "appDataLayer",
    },
    analyticsToolCredentials: {
      organizationId: "adobe-org-id-abc",
      companyId: "adobe-comp-id-xyz",
      secretKey: "mock-adobe-secret-key",
    },
  },
  {
    id: 3,
    name: "Blog Platform",
    platform: "Web",
    domain: "blog.example.com",
    analyticsTool: "Matomo",
    stage: "Xrapper", // Changed to Xrapper
    status: "Issue",
    createdDate: "2024-03-10",
    description: "Tracking content consumption and user interactions on a blog.",
    industry: "Media",
    environment: "production",
    goals: [
      {
        name: "Article Views",
        kpiCategory: "Content",
        kpis: ["Page Views", "Scroll Depth"],
        metrics: ["page_views", "scroll_depth"],
        dimensions: ["article_category", "author"],
      },
    ],
    tagConfig: {
      propertyName: "BlogProd",
      reportSuiteName2: "BlogDev",
      reportSuiteName1: "RS_Blog",
      dataLayerName: "matomoDataLayer",
    },
    validationResults: {
      overallStatus: "Issue",
      logCount: 5,
      errorLogs: ["Tag 'article_view' not firing on category pages.", "Data mismatch for 'author' dimension."],
      breakdown: [
        { tag: "page_view", expected: 100, actual: 100 },
        { tag: "article_view", expected: 50, actual: 30 },
        { tag: "scroll_depth", expected: 50, actual: 50 },
      ],
    },
  },
  {
    id: 4,
    name: "Marketing Landing Page",
    platform: "Web",
    domain: "promo.example.com",
    analyticsTool: "GA4",
    stage: "Complete",
    status: "Validated",
    createdDate: "2024-04-20",
    description: "Tracking conversions and lead generation from a marketing campaign.",
    industry: "Marketing",
    environment: "production",
    goals: [
      {
        name: "Form Submissions",
        kpiCategory: "Conversion",
        kpis: ["Form Submissions", "Conversion Rate"],
        metrics: ["form_submit", "conversions"],
        dimensions: ["campaign_source"],
      },
    ],
    tagConfig: {
      propertyName: "LandingPageGA4",
      reportSuiteName2: "LandingPageGA4Test",
      dataLayerName: "dataLayer",
    },
    validationResults: {
      overallStatus: "Validated",
      logCount: 0,
      errorLogs: [],
      breakdown: [
        { tag: "page_view", expected: 200, actual: 200 },
        { tag: "form_submit", expected: 10, actual: 10 },
      ],
    },
  },
]

export async function getProjects(): Promise<Project[]> {
  try {
    const apiProjects = await ProjectsApi.getProjects()
    return apiProjects.map(transformApiProject)
  } catch (error) {
    console.error('Error fetching projects:', error)
    return []
  }
}

export async function getProjectById(id: number): Promise<Project | undefined> {
  try {
    console.log('=== FETCHING PROJECT ===');
    console.log('Fetching project with ID:', id);
    
    // First, try to get the individual project
    const apiProject = await ProjectsApi.getProjectById(id);
    console.log('Raw API response for individual project:', JSON.stringify(apiProject, null, 2));
    
    // Check if the individual project has the industry ID
    if (!apiProject.project_industry_id || apiProject.project_industry_id === null) {
      console.log('Individual project missing industry ID, fetching from list...');
      
      // Fetch all projects to get the industry ID
      const allProjects = await ProjectsApi.getProjects();
      const projectFromList = allProjects.find(p => p.id === id);
      
      if (projectFromList && projectFromList.project_industry_id) {
        console.log('Found project in list with industry ID:', projectFromList.project_industry_id);
        // Merge the industry ID from the list into the individual project data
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

export async function updateProjectTagConfig(projectId: number, formData: FormData | null | undefined) {
  if (!formData) {
    return { success: false, message: "No form data provided" }
  }

  try {
    const tagConfigData = {
      propertyName: formData.get("propertyName") as string,
      reportSuiteName1: formData.get("reportSuiteName1") as string,
      reportSuiteName2: formData.get("reportSuiteName2") as string,
      dataLayerName: formData.get("dataLayerName") as string,
    }

    // This would need to be implemented based on your API structure
    // await ProjectsApi.updateProjectTagConfig(projectId, tagConfigData)
    
    revalidatePath("/auto-tag/configure/[id]")
    return { success: true }
  } catch (error) {
    console.error('Error updating tag config:', error)
    return { success: false, message: "Failed to update tag configuration" }
  }
}

// --- User Management Actions ---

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

export interface User {
  id: number
  name: string
  email: string
  role: UserRole
  features: UserFeature[]
  status: "active" | "inactive" // Added status field
}

const mockUsers: User[] = [
  {
    id: 1,
    name: "Alice Smith",
    email: "alice@example.com",
    role: "admin",
    features: [
      "manage-roles",
      "view-analytics",
      "smartassist-intelligence-center",
      "leave-feedback",
      "content-control",
      "setup-wizard",
      "edit-targeting-script",
      "preview-pages",
      "approve-actions",
      "manage-products",
      "look-feel-customization",
      "approve-reject-updates",
      "setup-access",
    ],
    status: "active",
  },
  {
    id: 2,
    name: "Bob Johnson",
    email: "bob@example.com",
    role: "editor",
    features: ["view-analytics", "smartassist-intelligence-center", "edit-targeting-script", "preview-pages"],
    status: "active",
  },
  {
    id: 3,
    name: "Charlie Brown",
    email: "charlie@example.com",
    role: "viewer",
    features: ["view-analytics"],
    status: "active",
  },
]

export async function addUser(formData: FormData | null | undefined) {
  if (!formData) {
    return {
      success: false,
      message: "Form data not received.",
    }
  }

  await new Promise((resolve) => setTimeout(resolve, 500))

  const name = formData.get("name") as string
  const email = formData.get("email") as string
  const role = formData.get("role") as UserRole
  const status = formData.get("status") as "active" | "inactive" // Get status from form data
  const featuresString = formData.get("features") as string

  const features: UserFeature[] = featuresString ? (featuresString.split(",") as UserFeature[]) : []

  const newUser: User = {
    id: mockUsers.length + 1,
    name,
    email,
    role,
    features,
    status, // Assign status
  }

  mockUsers.push(newUser)

  revalidatePath("/settings")

  return { success: true, message: "User added successfully!", user: newUser }
}

export async function getUsers(): Promise<User[]> {
  await new Promise((resolve) => setTimeout(resolve, 100))
  return mockUsers
}

export async function addProject(formData: FormData | null | undefined) {
  if (!formData) {
    return { success: false, message: "No form data provided" }
  }

  try {
    const projectData = {
      projectName: formData.get("projectName") as string,
      platform: formData.get("platform") as string,
      domainUrl: formData.get("domainUrl") as string,
      analyticsTool: formData.get("analyticsTool") as string,
      description: formData.get("description") as string,
      industry: formData.get("industry") as string,
      environment: formData.get("environment") as string,
    }

    const createdProject = await ProjectsApi.createProject(projectData)
    
    revalidatePath("/")
    return { success: true, project: createdProject }
  } catch (error) {
    console.error('Error creating project:', error)
    return { success: false, message: "Failed to create project" }
  }
}

// Reference data functions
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

// Analytics functions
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

// KPI functions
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

// Transform API project to internal format
function transformApiProject(apiProject: any): Project {
  // Add comprehensive debugging
  console.log('=== TRANSFORM DEBUG ===');
  console.log('Raw API project data:', JSON.stringify(apiProject, null, 2));
  console.log('project_industry_id value:', apiProject.project_industry_id);
  console.log('project_industry_id type:', typeof apiProject.project_industry_id);
  console.log('has_details value:', apiProject.has_details);
  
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
  
  const transformedProject: Project = {
    id: apiProject.id,
    name: apiProject.project_name || apiProject.name || apiProject.title,
    platform: apiProject.project_platform || apiProject.platform,
    domain: apiProject.project_domain_url || apiProject.domain,
    analyticsTool: apiProject.project_analytics_tool || apiProject.analyticsTool,
    stage: mapStatusToStage(apiProject.xdr_status, apiProject.tagxpert_status),
    status: mapStatusToProjectStatus(apiProject.xdr_status, apiProject.tagxpert_status),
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
      overallStatus: mapStatusToProjectStatus(apiProject.xdr_status, apiProject.tagxpert_status),
      logCount: 0,
      errorLogs: [],
      breakdown: []
    }
  };
  
  console.log('Final transformed project:', JSON.stringify(transformedProject, null, 2));
  console.log('=== END TRANSFORM DEBUG ===');
  
  return transformedProject;
}

// Helper functions to map API status to internal format
function mapStatusToStage(xdrStatus: number, tagxpertStatus: number): ProjectStage {
  if (xdrStatus === 100 && tagxpertStatus === 100) return "Complete"
  if (xdrStatus < 100) return "XDR"
  if (tagxpertStatus < 100) return "Auto-Tag"
  return "Xrapper"
}

function mapStatusToProjectStatus(xdrStatus: number, tagxpertStatus: number): ProjectStatus {
  if (xdrStatus === 100 && tagxpertStatus === 100) return "Validated"
  if (xdrStatus >= 80 || tagxpertStatus >= 80) return "Warning"
  if (xdrStatus >= 40 || tagxpertStatus >= 40) return "In Progress"
  return "Issue"
}

export async function getProjectCompleteDetailsAction(projectId: number) {
  try {
    console.log(`Fetching complete details for project ${projectId}...`);
    const details = await ProjectsApi.getProjectCompleteDetails(projectId);
    console.log('Raw complete details response:', JSON.stringify(details, null, 2));
    
    // Handle different possible response structures
    if (!details) {
      console.log('No details returned from API');
      return { success: true, data: null };
    }
    
    // Check if it's an error response
    if (details.detail || details.error || details.message) {
      console.log('API returned error:', details);
      return { success: true, data: null };
    }
    
    // The API returns data nested under 'details.goals'
    if (details.details && details.details.goals && Array.isArray(details.details.goals)) {
      console.log('Valid complete details found with', details.details.goals.length, 'goals');
      
      // Transform the response to match our expected structure
      const transformedData = {
        project_title: details.project_title || details.details.project_title,
        goals: details.details.goals
      };
      
      console.log('Transformed data:', transformedData);
      return { success: true, data: transformedData };
    }
    
    // Fallback: check if the response has the expected structure directly
    if (details.goals && Array.isArray(details.goals)) {
      console.log('Valid complete details found (direct structure)');
      return { success: true, data: details };
    }
    
    // If the structure is different, log it
    console.log('Unexpected response structure:', Object.keys(details));
    return { success: true, data: null };
    
  } catch (error) {
    console.error(`Fetching complete details for project ${projectId} failed:`, error);
    return { success: true, data: null };
  }
}

// Add a new function to check if project has details
export async function checkProjectHasDetails(projectId: number): Promise<boolean> {
  try {
    // First, get the project from the projects list to check has_details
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
    revalidatePath(`/xdr/goals/${projectId}`);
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
      revalidatePath(`/xdr/goals/${projectId}`);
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
