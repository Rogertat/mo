import { NextResponse } from 'next/server';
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
    
    // Log the data for debugging
    console.log('Direct file writing - XDR config:', JSON.stringify(xdr_config, null, 2));
    console.log('Direct file writing - Credentials:', JSON.stringify(credentials, null, 2));
    
    // Ensure xdr_config has the required structure
    if (!xdr_config.goals || !Array.isArray(xdr_config.goals)) {
      console.warn('XDR config goals is missing or not an array, setting to empty array');
      xdr_config.goals = [];
    }
    
    // Create the config file content
    const configContent = `# Configuration example for testing the FastAPI service
# Generated on: ${new Date().toISOString()}
# Direct file writing method

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = ${JSON.stringify(xdr_config, null, 4)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = ${JSON.stringify(credentials, null, 4)}
`;

    // Get the path to the config file
    // Note: This is a relative path from the project root
    const configPath = path.join(process.cwd(), '..', 'backend', 'config_example.py');
    console.log('Writing to config file at:', configPath);
    
    // Write the file
    fs.writeFileSync(configPath, configContent, 'utf8');
    console.log('Config file written successfully');
    
    // Return success response
    return NextResponse.json(
      { 
        message: 'Config file updated successfully via direct file writing',
        timestamp: new Date().toISOString()
      },
      { status: 200 }
    );
    
  } catch (error) {
    console.error('Error updating config file via direct writing:', error);
    const errorMessage = error instanceof Error ? error.message : 'Unknown error';
    
    return NextResponse.json(
      { detail: `Failed to update config file: ${errorMessage}` },
      { status: 500 }
    );
  }
} 