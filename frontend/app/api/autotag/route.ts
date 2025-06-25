import { NextRequest, NextResponse } from 'next/server';
import { API_CONFIG } from '@/lib/api-config';

export async function GET(request: NextRequest) {
  try {
    console.log('Proxying GET request to /autotag');
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying autotag GET request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy autotag request' },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    
    console.log('Proxying POST request to /autotag');
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying autotag POST request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy autotag request' },
      { status: 500 }
    );
  }
}

export async function PUT(request: NextRequest) {
  try {
    const body = await request.json();
    
    console.log('Proxying PUT request to /autotag');
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();
    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying autotag PUT request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy autotag request' },
      { status: 500 }
    );
  }
} 