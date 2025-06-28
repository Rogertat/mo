import { NextRequest, NextResponse } from 'next/server';

// Import API_CONFIG instead of defining BACKEND_URL
import { API_CONFIG } from '@/lib/api-config';

export async function GET(request: NextRequest, { params }: { params: { path: string[] } }) {
  try {
    const path = params.path.join('/');
    const searchParams = request.nextUrl.searchParams;
    const queryString = searchParams.toString() ? `?${searchParams.toString()}` : '';

    console.log(`🔄 [CATCH-ALL] Proxying GET request to /api/autotag/${path}${queryString}`);

    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/${path}${queryString}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    const data = await response.json();

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying GET request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy request' },
      { status: 500 }
    );
  }
}

export async function POST(request: NextRequest, { params }: { params: { path: string[] } }) {
  try {
    const path = params.path.join('/');
    const body = await request.json();

    console.log(`🔄 [CATCH-ALL] Proxying POST request to /api/autotag/${path}`);

    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying POST request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy request' },
      { status: 500 }
    );
  }
}

export async function PUT(request: NextRequest, { params }: { params: { path: string[] } }) {
  try {
    const path = params.path.join('/');
    const body = await request.json();

    console.log(`🔄 [CATCH-ALL] Proxying PUT request to /api/autotag/${path}`);

    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/${path}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying PUT request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy request' },
      { status: 500 }
    );
  }
}

export async function DELETE(request: NextRequest, { params }: { params: { path: string[] } }) {
  try {
    const path = params.path.join('/');

    console.log(`🔄 [CATCH-ALL] Proxying DELETE request to /api/autotag/${path}`);

    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/${path}`, {
      method: 'DELETE',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    const data = await response.json();

    return NextResponse.json(data, { status: response.status });
  } catch (error) {
    console.error('Error proxying DELETE request:', error);
    return NextResponse.json(
      { error: 'Failed to proxy request' },
      { status: 500 }
    );
  }
} 