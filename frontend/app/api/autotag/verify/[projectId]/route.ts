import { NextRequest, NextResponse } from 'next/server';

const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

export async function GET(
  request: NextRequest,
  { params }: { params: { projectId: string } }
) {
  try {
    const response = await fetch(`${BACKEND_URL}/api/autotag/verify/${params.projectId}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });
    
    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Verify proxy error:', error);
    return NextResponse.json(
      { error: 'Failed to proxy verify request' },
      { status: 500 }
    );
  }
} 