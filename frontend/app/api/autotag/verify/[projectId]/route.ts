import { NextRequest, NextResponse } from 'next/server';
import { API_CONFIG } from '@/lib/api-config';

export async function GET(
  request: NextRequest,
  { params }: { params: { projectId: string } }
) {
  try {
    console.log(`Proxying GET request to /api/autotag/verify/${params.projectId}`);
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/verify/${params.projectId}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying verify request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy verify request' },
      { status: 500 }
    );
  }
} 