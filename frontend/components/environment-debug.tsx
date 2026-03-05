"use client";

import { useEffect, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { ValidationApi } from '@/lib/api/validation-api';

export function EnvironmentDebug() {
  const [envInfo, setEnvInfo] = useState<any>(null);
  const [validationPayload, setValidationPayload] = useState<any>(null);
  const [backendHealth, setBackendHealth] = useState<any>(null);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    // Get environment info
    const info = ValidationApi.getEnvironmentInfo();
    setEnvInfo(info);

    // Get current validation payload from session storage
    const projectId = sessionStorage.getItem("xrapper_project_id");
    const projectName = sessionStorage.getItem("xrapper_project_name");
    const projectDomain = sessionStorage.getItem("xrapper_project_domain");
    
    if (projectId) {
      const payload = {
        project_id: Number(projectId),
        website_url: projectDomain ?? projectName,
        headless: true
      };
      setValidationPayload(payload);
    }
  }, []);

  const testBackendHealth = async () => {
    setTesting(true);
    try {
      const health = await ValidationApi.healthCheck();
      setBackendHealth(health);
    } catch (error) {
      setBackendHealth({ error: error instanceof Error ? error.message : 'Unknown error' });
    } finally {
      setTesting(false);
    }
  };

  const testValidationResults = async () => {
    setTesting(true);
    try {
      const results = await ValidationApi.getResults();
      console.log('🔍 Validation Results Debug:', results);
      alert(`Validation Results:\n${JSON.stringify(results, null, 2)}`);
    } catch (error) {
      console.error('❌ Failed to get validation results:', error);
      alert(`Error getting validation results: ${error instanceof Error ? error.message : 'Unknown error'}`);
    } finally {
      setTesting(false);
    }
  };

  const testValidationSync = async () => {
    if (!validationPayload) {
      alert('No validation payload available. Please start a validation first.');
      return;
    }

    setTesting(true);
    try {
      console.log('🧪 Testing validation sync with payload:', validationPayload);
      const response = await ValidationApi.validateSync(validationPayload);
      console.log('🔍 Validation Sync Response:', response);
      alert(`Validation Sync Response:\n${JSON.stringify(response, null, 2)}`);
    } catch (error) {
      console.error('❌ Failed to test validation sync:', error);
      alert(`Error testing validation sync: ${error instanceof Error ? error.message : 'Unknown error'}`);
    } finally {
      setTesting(false);
    }
  };

  if (!envInfo) return null;

  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          🔧 Environment Debug Info
          <Badge variant="outline">{envInfo.environment}</Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <h4 className="font-semibold mb-2">Environment Configuration</h4>
            <div className="space-y-1 text-sm">
              <div><strong>Environment:</strong> {envInfo.environment}</div>
              <div><strong>Python API URL:</strong> {envInfo.pythonApiUrl}</div>
              <div><strong>API URL:</strong> {envInfo.apiUrl}</div>
              <div><strong>Hostname:</strong> {typeof window !== 'undefined' ? window.location.hostname : 'server'}</div>
              <div><strong>Port:</strong> {typeof window !== 'undefined' ? window.location.port : 'server'}</div>
              <div><strong>Full URL:</strong> {typeof window !== 'undefined' ? window.location.href : 'server'}</div>
            </div>
          </div>
          
          {validationPayload && (
            <div>
              <h4 className="font-semibold mb-2">Validation Payload</h4>
              <div className="space-y-1 text-sm">
                <div><strong>Project ID:</strong> {validationPayload.project_id}</div>
                <div><strong>Website URL:</strong> {validationPayload.website_url}</div>
                <div><strong>Headless:</strong> 
                  <Badge variant={validationPayload.headless ? "default" : "destructive"} className="ml-2">
                    {validationPayload.headless ? "true" : "false"}
                  </Badge>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Backend Health Check */}
        <div>
          <h4 className="font-semibold mb-2">Backend Health Check</h4>
          <div className="flex gap-2 mb-2">
            <Button 
              onClick={testBackendHealth} 
              disabled={testing}
              size="sm"
            >
              {testing ? 'Testing...' : 'Test Backend Health'}
            </Button>
            <Button 
              onClick={testValidationResults} 
              disabled={testing}
              size="sm"
              variant="outline"
            >
              {testing ? 'Testing...' : 'Get Validation Results'}
            </Button>
            <Button 
              onClick={testValidationSync} 
              disabled={testing}
              size="sm"
              variant="outline"
            >
              {testing ? 'Testing...' : 'Test Validation Sync'}
            </Button>
          </div>
          {backendHealth && (
            <div className="text-sm">
              {backendHealth.error ? (
                <div className="text-red-600">❌ {backendHealth.error}</div>
              ) : (
                <div className="text-green-600">
                   Backend Health: {backendHealth.status}
                  <br />
                  Service: {backendHealth.service}
                  <br />
                  Timestamp: {backendHealth.timestamp}
                </div>
              )}
            </div>
          )}
        </div>
        
        <div>
          <h4 className="font-semibold mb-2">Debug Info</h4>
          <pre className="text-xs bg-gray-100 p-2 rounded overflow-auto">
            {JSON.stringify(envInfo.debugInfo, null, 2)}
          </pre>
        </div>

        {/* Instructions */}
        <div className="bg-yellow-50 border border-yellow-200 rounded p-3">
          <h4 className="font-semibold mb-2">🔍 Debugging Steps:</h4>
          <ol className="text-sm space-y-1">
            <li>1. Check if both environments show the same <strong>Python API URL</strong></li>
            <li>2. Test <strong>Backend Health</strong> to ensure the backend is reachable</li>
            <li>3. Check <strong>Validation Results</strong> to see what the backend actually returns</li>
            <li>4. Test <strong>Validation Sync</strong> to see the actual validation response</li>
            <li>5. Compare the <strong>Environment</strong> and <strong>Hostname</strong> between IP and domain</li>
            <li>6. Look for any differences in the <strong>Debug Info</strong> section</li>
          </ol>
        </div>

        {/* Environment Comparison */}
        <div className="bg-blue-50 border border-blue-200 rounded p-3">
          <h4 className="font-semibold mb-2">🔍 Environment Comparison:</h4>
          <div className="text-sm space-y-1">
            <div><strong>Expected IP Environment:</strong></div>
            <div>• Python API URL: {envInfo?.config?.pythonApiUrl || (import.meta.env.VITE_API_URL as string)?.replace(/\/api$/, '') || 'http://localhost:8000'}</div>
            <div>• Environment: local</div>
            <div>• Failed Pages: 4</div>
            <div>• Headless: true</div>
            <br />
            <div><strong>Current Domain Environment:</strong></div>
            <div>• Python API URL: {envInfo.pythonApiUrl}</div>
            <div>• Environment: {envInfo.environment}</div>
            <div>• Failed Pages: Check validation results above</div>
            <div>• Headless: {validationPayload?.headless ? 'true' : 'false'}</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
} 