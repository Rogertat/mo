// API functions for projects
// This file contains functions for interacting with the projects API

// Get API base URL from environment variables or fallback to localhost
const API_BASE_URL = import.meta.env.VITE_API_URL;

/**
 * Fetch all projects
 * @returns {Promise<Array>} Array of project objects
 */
export const fetchProjects = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/projects`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.projects || data; // Handle different API response formats
  } catch (error) {
    console.error('Error fetching projects:', error);
    throw error; // Re-throw to allow React Query to handle the error
  }
};

/**
 * Create a new project
 * @param {Object} projectData - Project data
 * @returns {Promise<Object>} Created project
 */
export const createProject = async (projectData) => {
  try {
    // Format project data for API
    const formattedData = {
      title: projectData.projectName,
      owner: "Admin", // This could be dynamic based on logged-in user
      created_date: new Date().toISOString(),
      xdr_status: 40,
      tagxpert_status: 40,
      project_type: projectData.platform || "Web",
      project_name: projectData.projectName,
      project_description: projectData.description,
      project_industry: projectData.industry,
      project_industry_id: projectData.industryId, // Ensure industry ID is included
      project_platform: projectData.platform,
      project_domain_url: projectData.domainUrl,
      project_environment: projectData.environment,
      project_analytics_tool: projectData.analyticsTool
    };
    
    const response = await fetch(`${API_BASE_URL}/projects`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        // Add any authentication headers here if needed
      },
      body: JSON.stringify(formattedData),
    });
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    
    return response.json();
  } catch (error) {
    console.error('Error creating project:', error);
    throw error;
  }
};

/**
 * Update an existing project
 * @param {string|number} id - Project ID
 * @param {Object} projectData - Updated project data
 * @returns {Promise<Object>} Updated project
 */
export const updateProject = async (id, projectData) => {
  try {
    // Format the project data for the API to match the expected structure
    const formattedData = {
      title: projectData.projectName,
      owner: "Admin", // Keep existing owner or make it dynamic
      created_date: new Date().toLocaleDateString('en-US', { 
        year: 'numeric', 
        month: 'short', 
        day: 'numeric' 
      }),
      xdr_status: 40, // Keep existing values or update as needed
      tagxpert_status: 40, // Keep existing values or update as needed
      project_type: projectData.platform || "Web",
      project_name: projectData.projectName,
      project_description: projectData.description,
      project_industry: projectData.industry,
      project_platform: projectData.platform,
      project_domain_url: projectData.domainUrl,
      project_environment: projectData.environment,
      project_analytics_tool: projectData.analyticsTool,
      // Include the name field for grid view display
      name: projectData.projectName
    };
    
    const response = await fetch(`${API_BASE_URL}/projects/${id}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        // Add any authentication headers here if needed
      },
      body: JSON.stringify(formattedData),
    });
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    
    const updatedProject = await response.json();
    
    // Ensure the response has the expected structure
    return {
      ...updatedProject,
      // Make sure all required fields are present
      id: updatedProject.id || id,
      name: updatedProject.name || updatedProject.project_name || projectData.projectName,
      title: updatedProject.title || updatedProject.project_name || projectData.projectName
    };
  } catch (error) {
    console.error('Error updating project:', error);
    throw error;
  }
};

/**
 * Delete a project
 * @param {string|number} id - Project ID
 * @returns {Promise<Object>} Response object indicating success
 */
export const deleteProject = async (id) => {
  try {
    const response = await fetch(`${API_BASE_URL}/projects/${id}`, {
      method: 'DELETE',
      headers: {
        // Add any authentication headers here if needed
      },
    });
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    
    return { success: true, id };
  } catch (error) {
    console.error('Error deleting project:', error);
    throw error;
  }
};

/**
 * Fetch a single project by ID
 * @param {string|number} id - Project ID
 * @returns {Promise<Object>} Project object
 */
export const fetchProjectById = async (id) => {
  try {
    const response = await fetch(`${API_BASE_URL}/projects/${id}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    return response.json();
  } catch (error) {
    console.error(`Error fetching project with ID ${id}:`, error);
    throw error;
  }
};

export const fetchProjectCompleteDetails = async (projectId) => {
  try {
    const response = await fetch(`${API_BASE_URL}/projects/${projectId}/complete-details`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data;
  } catch (error) {
    console.error(`Error fetching complete details for project ${projectId}:`, error);
    throw error;
  }
};

/**
 * Fetch all available analytics tools
 * @returns {Promise<Array>} Array of analytics tools objects
 */
export const fetchAnalyticsTools = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/analytics-tools`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data || []; // Return the data array from the response
  } catch (error) {
    console.error('Error fetching analytics tools:', error);
    throw error;
  }
};

/**
 * Fetch all available environments
 * @returns {Promise<Array>} Array of environments objects
 */
export const fetchEnvironments = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/environments`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data || []; // Return the data array from the response
  } catch (error) {
    console.error('Error fetching environments:', error);
    throw error;
  }
};

/**
 * Fetch all available platforms
 * @returns {Promise<Array>} Array of platforms objects
 */
export const fetchPlatforms = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/platforms`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data || []; // Return the data array from the response
  } catch (error) {
    console.error('Error fetching platforms:', error);
    throw error;
  }
};

/**
 * Fetch all available industries
 * @returns {Promise<Array>} Array of industries objects
 */
export const fetchIndustries = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/industries`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data || []; // Return the data array from the response
  } catch (error) {
    console.error('Error fetching industries:', error);
    throw error;
  }
};

export const saveProjectCompleteDetails = async (projectId, completeDetailsData) => {
  try {
    
    const response = await fetch(
      `${API_BASE_URL}/projects/${projectId}/complete-details`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(completeDetailsData),
      }
    );
    
    let data;
    try {
      data = await response.json();
    } catch (parseError) {
      console.error('Failed to parse response as JSON:', parseError);
      data = { message: 'Invalid JSON response from server' };
    }
    
    if (!response.ok) {
      console.error('❌ API Error Response:', {
        status: response.status,
        statusText: response.statusText,
        data: data
      });
      
      // For 422 errors, provide more specific information
      if (response.status === 422) {
        console.error('🔍 Validation Error Details:', data.detail || data.errors || data);
        
        // If it's an array of validation errors, log each one individually
        if (Array.isArray(data.detail)) {
          data.detail.forEach((error, index) => {
            console.error(`Validation Error ${index + 1}:`, {
              type: error.type,
              location: error.loc,
              message: error.msg,
              input: error.input
            });
          });
        }
        
        const errorMessage = Array.isArray(data.detail) 
          ? `Validation errors: ${data.detail.map(e => e.msg).join(', ')}`
          : data.message || data.detail || 'Validation error';
        throw new Error(`Validation Error: ${errorMessage}`);
      }
      
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    return data;
  } catch (error) {
    console.error(`Error saving project complete details:`, error);
    throw error;
  }
};

export const resetProject = async (projectId) => {
  try {
    const response = await fetch(
      `${API_BASE_URL}/projects/${projectId}/status`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          is_active: false,
        }),
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    return data;
  } catch (error) {
    console.error(`Error resetting project:`, error);
    throw error;
  }
};