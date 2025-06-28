import { NextRequest, NextResponse } from 'next/server';
import { API_CONFIG } from '@/lib/api-config';

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    
    console.log(`Proxying POST request to /api/autotag/property`);
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/property`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying property request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy property request' },
      { status: 500 }
    );
  }
} 