'use client';

import { useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { getEnvironmentInfo } from '@/lib/api-config';
import { ValidationApi } from '@/lib/api/validation-api';
import { useValidationApi } from '@/hooks/use-api-config';

export default function EnvironmentDebug() {
  const [envInfo, setEnvInfo] = useState<ReturnType<typeof getEnvironmentInfo> | null>(null);
  const [connectionTest, setConnectionTest] = useState<boolean | null>(null);
  const [testing, setTesting] = useState(false);
  const validationApi = useValidationApi();

  const loadEnvironmentInfo = () => {
    const info = getEnvironmentInfo();
    setEnvInfo(info);
  };

  const testConnection = async () => {
    setTesting(true);
    try {
      const result = await validationApi.testConnection();
      setConnectionTest(result);
    } catch (error) {
      console.error('Connection test failed:', error);
      setConnectionTest(false);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            🔧 Environment Configuration Debug
            <Button 
              variant="outline" 
              size="sm" 
              onClick={loadEnvironmentInfo}
            >
              Refresh Info
            </Button>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!envInfo ? (
            <p className="text-muted-foreground">
              Click "Refresh Info" to load environment configuration
            </p>
          ) : (
            <div className="space-y-4">
              {/* Environment Detection */}
              <div>
                <h4 className="font-medium mb-2">Environment Detection</h4>
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-muted-foreground">Environment:</span>
                    <Badge variant="outline" className="ml-2">
                      {envInfo.environment}
                    </Badge>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Detected From:</span>
                    <span className="ml-2">{envInfo.detectedFrom}</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Hostname:</span>
                    <span className="ml-2 font-mono">{envInfo.hostname}</span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Config Name:</span>
                    <span className="ml-2">{envInfo.config.name}</span>
                  </div>
                </div>
              </div>

              {/* API URLs */}
              <div>
                <h4 className="font-medium mb-2">API Configuration</h4>
                <div className="space-y-2 text-sm">
                  <div>
                    <span className="text-muted-foreground">API URL:</span>
                    <code className="ml-2 bg-muted px-2 py-1 rounded text-xs">
                      {envInfo.config.apiUrl}
                    </code>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Python API URL:</span>
                    <code className="ml-2 bg-muted px-2 py-1 rounded text-xs">
                      {envInfo.config.pythonApiUrl}
                    </code>
                  </div>
                </div>
              </div>

              {/* Environment Variables */}
              <div>
                <h4 className="font-medium mb-2">Environment Variables</h4>
                <div className="space-y-1 text-sm">
                                     {Object.entries(envInfo.envVars).map(([key, value]) => (
                     <div key={key} className="flex justify-between">
                       <span className="text-muted-foreground font-mono">{key}:</span>
                       <span className={`font-mono ${value === 'not set' ? 'text-yellow-600' : 'text-green-600'}`}>
                         {String(value)}
                       </span>
                     </div>
                   ))}
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Connection Test */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            🔗 Python Validation Service Test
            <Button 
              variant="outline" 
              size="sm" 
              onClick={testConnection}
              disabled={testing}
            >
              {testing ? 'Testing...' : 'Test Connection'}
            </Button>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {connectionTest === null ? (
            <p className="text-muted-foreground">
              Click "Test Connection" to check Python validation service
            </p>
          ) : connectionTest ? (
            <div className="flex items-center gap-2 text-green-600">
              ✅ Python validation service is reachable
            </div>
          ) : (
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-red-600">
                ❌ Python validation service is not reachable
              </div>
              <div className="text-sm text-muted-foreground">
                Check the browser console for detailed error information.
                {envInfo?.environment === 'local' && (
                  <div className="mt-2 p-2 bg-yellow-50 border border-yellow-200 rounded">
                    <strong>Local Development:</strong> Make sure to start the backend server:
                    <br />
                    <code className="text-xs">cd backend && python start_backend.py</code>
                  </div>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
} 