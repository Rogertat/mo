import { NextRequest, NextResponse } from 'next/server';

// Helper to get backend URL dynamically
const getBackendUrl = (): string => {
  // Priority: BACKEND_URL > NEXT_PUBLIC_API_URL > NEXT_PUBLIC_PYTHON_API_URL > default with port
  if (process.env.BACKEND_URL) {
    return process.env.BACKEND_URL;
  }
  
  // Check for API URL (remove /api suffix if present for base URL)
  if (process.env.NEXT_PUBLIC_API_URL) {
    return process.env.NEXT_PUBLIC_API_URL.replace(/\/api$/, '');
  }
  
  if (process.env.NEXT_PUBLIC_PYTHON_API_URL) {
    return process.env.NEXT_PUBLIC_PYTHON_API_URL;
  }
  
  // Fallback to localhost with dynamic port
  const port = process.env.NEXT_PUBLIC_API_PORT || process.env.NEXT_PUBLIC_BACKEND_PORT || process.env.BACKEND_PORT || '8000';
  return `http://localhost:${port}`;
};

export async function GET(
  request: NextRequest,
  { params }: { params: { projectId: string } }
) {
  try {
    const projectId = parseInt(params.projectId, 10);
    
    if (isNaN(projectId)) {
      return NextResponse.json(
        { error: 'Invalid project ID' },
        { status: 400 }
      );
    }

    // Fetch project complete details from backend
    const backendUrl = getBackendUrl();
    const response = await fetch(`${backendUrl}/api/projects/${projectId}/complete-details`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      if (response.status === 404) {
        return NextResponse.json({
          project_title: '',
          project_platform: null,
          project_domain: null,
          goals: [],
        });
      }
      
      const errorData = await response.json();
      return NextResponse.json(
        { error: errorData.detail || 'Failed to fetch project complete details' },
        { status: response.status }
      );
    }

    const data = await response.json();
    
    // Transform the data to match the expected structure for autotag
    const transformedData = {
      project_title: data.project_title,
      project_platform: data.project_platform,
      project_domain: data.project_domain,
      goals: data.details?.goals || []
    };

    return NextResponse.json(transformedData);
    
  } catch (error) {
    console.error('Error fetching project complete details:', error);
    return NextResponse.json(
      { error: 'Internal server error' },
      { status: 500 }
    );
  }
} 