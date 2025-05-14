// Mock API functions for projects
// Replace these with actual API calls in production

// Fetch all projects
export const fetchProjects = async () => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 500));
    
    return [
        { id: 1, name: 'Aircraft Traffic Analytics', description: 'Collect and analyze ADS-B data to monitor air traffic patterns and density.', industry: 'Aviation', createdAt: '2025-05-12' },
        { id: 2, name: 'Maritime Vessel Tracking', description: 'Use AIS signal analysis to track ships and analyze maritime logistics.', industry: 'Logistics', createdAt: '2025-05-11' },
        { id: 3, name: 'Spectrum Occupancy Analysis', description: 'Analyze spectrum usage over time to detect high-usage bands and interference.', industry: 'Telecom', createdAt: '2025-05-10' },
        { id: 4, name: 'Weather Satellite Imaging', description: 'Capture and decode NOAA satellite images; analyze cloud cover trends.', industry: 'Meteorology', createdAt: '2025-05-09' },
        { id: 5, name: 'RF Signal Fingerprinting', description: 'Identify and classify RF sources using machine learning on I/Q samples.', industry: 'Security', createdAt: '2025-05-08' },
        { id: 6, name: 'Public Safety Scanner', description: 'Analyze radio traffic (e.g., police, fire) to identify incident frequency trends.', industry: 'Emergency Services', createdAt: '2025-05-07' },
        { id: 7, name: 'Broadcast Monitoring', description: 'Monitor and log radio/TV broadcasts for compliance and content analysis.', industry: 'Media', createdAt: '2025-05-06' },
        { id: 8, name: 'Cell Tower Location Mapping', description: 'Triangulate and analyze LTE/4G tower signals for coverage mapping.', industry: 'Telecom', createdAt: '2025-05-05' },
        { id: 9, name: 'Drone Detection System', description: 'Detect and classify drone RF signatures in restricted areas.', industry: 'Security', createdAt: '2025-05-04' },
        { id: 10, name: 'Amateur Radio Trend Analysis', description: 'Monitor ham radio bands to study usage trends and global communication.', industry: 'Hobbyist', createdAt: '2025-05-03' },
      ];
      
  };
  
  // Create a new project
  export const createProject = async (project) => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 800));
    console.log('Creating project:', project);
    return { ...project, id: Math.floor(Math.random() * 1000), createdAt: new Date().toISOString().split('T')[0] };
  };
  
  // Update project
  export const updateProject = async (id, projectData) => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 600));
    console.log('Updating project:', id, projectData);
    return { ...projectData, id, updatedAt: new Date().toISOString().split('T')[0] };
  };
  
  // Delete project
  export const deleteProject = async (id) => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 500));
    console.log('Deleting project:', id);
    return { success: true };
  };
  
  // Change password API call
  export const changePassword = async (passwordData) => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 700));
    console.log('Changing password:', passwordData);
    return { success: true, message: 'Password changed successfully' };
  };