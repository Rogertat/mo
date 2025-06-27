import { NextRequest, NextResponse } from 'next/server';
import { ApiClient } from '@/lib/api-config';
import fs from 'fs';
import path from 'path';

export async function POST(request: Request) {
  try {
    // Parse the request body
    const body = await request.json();
    
    // Extract the data
    const { credentials, xdr_config } = body;
    
    // Validate the data
    if (!credentials || !xdr_config) {
      return NextResponse.json(
        { detail: 'Missing required fields: credentials or xdr_config' },
        { status: 400 }
      );
    }

    // Try direct file writing first
    try {
      // Create the config file content
      const configContent = `# Configuration example for testing the FastAPI service
# Generated on: ${new Date().toISOString()}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = ${JSON.stringify(xdr_config, null, 4)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = ${JSON.stringify(credentials, null, 4)}
`;

      // Get the path to the config file
      const configPath = path.join(process.cwd(), '..', 'backend', 'config_example.py');
      
      // Write the file
      fs.writeFileSync(configPath, configContent, 'utf8');
      
      console.log('Config file updated directly');
      
      // Return success response for direct file writing
      return NextResponse.json(
        { 
          message: 'Config file updated successfully via direct file writing',
          timestamp: new Date().toISOString()
        },
        { status: 200 }
      );
    } catch (directWriteError) {
      console.error('Error with direct file writing, falling back to API:', directWriteError);
      
      // Fall back to API approach
      try {
        // Forward the request to the backend
        const response = await ApiClient.post('/api/config/save', {
          project_details: xdr_config,
          autotag_form: credentials
        });
        
        console.log('Config file updated via API');
        
        // Return the response
        return NextResponse.json(
          { 
            message: 'Config file updated successfully via API',
            data: response 
          },
          { status: 200 }
        );
      } catch (apiError) {
        throw new Error(`API fallback failed: ${apiError instanceof Error ? apiError.message : String(apiError)}`);
      }
    }
  } catch (error) {
    console.error('Error updating config file:', error);
    const errorMessage = error instanceof Error ? error.message : 'Unknown error';
    
    return NextResponse.json(
      { detail: `Failed to update config file: ${errorMessage}` },
      { status: 500 }
    );
  }
} 