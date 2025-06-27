import { NextRequest, NextResponse } from 'next/server';
import { ApiClient } from '@/lib/api-config';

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
    const response = await fetch(`${process.env.BACKEND_URL || 'http://localhost:8000'}/api/projects/${projectId}/complete-details`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!response.ok) {
      if (response.status === 404) {
        return NextResponse.json(
          { error: 'Project complete details not found' },
          { status: 404 }
        );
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