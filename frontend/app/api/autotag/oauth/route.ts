import { NextRequest, NextResponse } from 'next/server';
import { API_CONFIG } from '@/lib/api-config';

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const { client_id, client_secret, scope } = body;
    
    // Validate required fields
    if (!client_id || !client_secret || !scope) {
      return NextResponse.json(
        { error: 'Missing required fields: client_id, client_secret, scope' },
        { status: 400 }
      );
    }
    
    console.log('Handling Adobe OAuth token request');
    
    // Create form data for Adobe API
    const formData = new URLSearchParams();
    formData.append('grant_type', 'client_credentials');
    formData.append('client_id', client_id);
    formData.append('client_secret', client_secret);
    formData.append('scope', scope);
    
    // Call Adobe API from the server to avoid CORS issues
    const tokenResponse = await fetch('https://ims-na1.adobelogin.com/ims/token/v3', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: formData.toString(),
    });
    
    if (!tokenResponse.ok) {
      const errorData = await tokenResponse.json();
      console.error('Adobe OAuth error:', errorData);
      
      return NextResponse.json(
        { 
          error: 'Adobe authentication failed', 
          detail: errorData.error_description || tokenResponse.statusText 
        },
        { status: tokenResponse.status }
      );
    }
    
    const tokenData = await tokenResponse.json();
    console.log('Successfully obtained Adobe access token');
    
    // Return the token data to the client
    return NextResponse.json(tokenData);
  } catch (error) {
    console.error('Error handling OAuth request:', error);
    return NextResponse.json(
      { error: 'Failed to handle OAuth request', detail: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 }
    );
  }
} 