"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { API_CONFIG } from "@/lib/api-config";
import EnvironmentDebug from '@/components/environment-debug';

export default function DebugPage() {
  const [sessionData, setSessionData] = useState<Record<string, any>>({});
  const [localData, setLocalData] = useState<Record<string, any>>({});
  const [activeTab, setActiveTab] = useState("session");
  const [debugInfo, setDebugInfo] = useState<any>({});

  useEffect(() => {
    loadStorageData();
    loadDebugInfo();
  }, []);

  const loadDebugInfo = () => {
    if (typeof window !== 'undefined') {
      setDebugInfo({
        apiBaseUrl: API_CONFIG.BASE_URL,
        windowLocation: window.location.href,
        hostname: window.location.hostname,
        protocol: window.location.protocol,
        port: window.location.port,
        nodeEnv: process.env.NODE_ENV,
        nextPublicApiUrl: process.env.NEXT_PUBLIC_API_URL,
        isLocalhost: window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1',
        timestamp: new Date().toISOString()
      });
    }
  };

  const testApiConnection = async () => {
    if (typeof window === 'undefined') return;
    
    try {
      console.log('🧪 Testing API connection...');
      const response = await fetch(`${API_CONFIG.BASE_URL}/health`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json',
        },
      });
      
      console.log(`📡 Health check response: ${response.status} ${response.statusText}`);
      
      if (response.ok) {
        const data = await response.json();
        console.log('✅ API connection successful:', data);
        alert('✅ API connection successful!');
      } else {
        console.error('❌ API connection failed:', response.status, response.statusText);
        alert(`❌ API connection failed: ${response.status} ${response.statusText}`);
      }
    } catch (error) {
      console.error('❌ API connection error:', error);
      alert(`❌ API connection error: ${error}`);
    }
  };

  const loadStorageData = () => {
    // Get session storage data
    const sessionItems: Record<string, any> = {};
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i);
      if (key) {
        try {
          const value = sessionStorage.getItem(key);
          sessionItems[key] = value ? JSON.parse(value) : value;
        } catch (e) {
          sessionItems[key] = sessionStorage.getItem(key);
        }
      }
    }
    setSessionData(sessionItems);

    // Get local storage data
    const localItems: Record<string, any> = {};
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key) {
        try {
          const value = localStorage.getItem(key);
          localItems[key] = value ? JSON.parse(value) : value;
        } catch (e) {
          localItems[key] = localStorage.getItem(key);
        }
      }
    }
    setLocalData(localItems);
  };

  const clearStorage = (type: "session" | "local") => {
    if (type === "session") {
      sessionStorage.clear();
      setSessionData({});
    } else {
      localStorage.clear();
      setLocalData({});
    }
  };

  const removeItem = (type: "session" | "local", key: string) => {
    if (type === "session") {
      sessionStorage.removeItem(key);
      const newData = { ...sessionData };
      delete newData[key];
      setSessionData(newData);
    } else {
      localStorage.removeItem(key);
      const newData = { ...localData };
      delete newData[key];
      setLocalData(newData);
    }
  };

  const formatValue = (value: any): string => {
    if (typeof value === "object" && value !== null) {
      return JSON.stringify(value, null, 2);
    }
    return String(value);
  };

  return (
    <div className="container mx-auto py-8 space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold">🔧 Debug & Troubleshooting</h1>
        <p className="text-muted-foreground">
          Use this page to debug environment configuration and API connectivity issues.
        </p>
      </div>
      
      <EnvironmentDebug />
      
      <div className="bg-muted/50 border rounded-lg p-6 space-y-4">
        <h2 className="text-xl font-semibold">💡 Quick Troubleshooting Guide</h2>
        
        <div className="space-y-4 text-sm">
          <div>
            <h3 className="font-medium text-base mb-2">🚨 "Python Validation Service Unavailable" Error</h3>
            <ol className="list-decimal list-inside space-y-1 ml-4">
              <li>Check that the backend server is running (see Environment Debug above)</li>
              <li>Verify the correct API URLs are configured for your environment</li>
              <li>For local development: run <code className="bg-muted px-1 rounded">cd backend && python start_backend.py</code></li>
              <li>Check browser console for detailed error messages</li>
            </ol>
          </div>
          
          <div>
            <h3 className="font-medium text-base mb-2">🌐 Environment Configuration</h3>
            <ul className="list-disc list-inside space-y-1 ml-4">
              <li><strong>Local:</strong> Copy <code className="bg-muted px-1 rounded">frontend/env.example</code> to <code className="bg-muted px-1 rounded">.env.local</code></li>
              <li><strong>Development:</strong> Set <code className="bg-muted px-1 rounded">NEXT_PUBLIC_APP_ENVIRONMENT=development</code></li>
              <li><strong>Test:</strong> Set <code className="bg-muted px-1 rounded">NEXT_PUBLIC_APP_ENVIRONMENT=test</code></li>
              <li><strong>Production:</strong> Set <code className="bg-muted px-1 rounded">NEXT_PUBLIC_APP_ENVIRONMENT=production</code></li>
            </ul>
          </div>
          
          <div>
            <h3 className="font-medium text-base mb-2">🔧 Backend Server Commands</h3>
            <div className="space-y-2">
              <div>
                <span className="font-medium">Start server:</span>
                <code className="ml-2 bg-muted px-2 py-1 rounded text-xs">python start_backend.py</code>
              </div>
              <div>
                <span className="font-medium">Check configuration:</span>
                <code className="ml-2 bg-muted px-2 py-1 rounded text-xs">python start_backend.py --check-only</code>
              </div>
              <div>
                <span className="font-medium">Custom port:</span>
                <code className="ml-2 bg-muted px-2 py-1 rounded text-xs">python start_backend.py --port 8001</code>
              </div>
            </div>
          </div>
          
          <div>
            <h3 className="font-medium text-base mb-2">🧪 Test All Environments</h3>
            <p>Run the environment test script from the project root:</p>
            <code className="block bg-muted px-3 py-2 rounded mt-2">node test-environments.js</code>
          </div>
        </div>
      </div>
      
      <Card className="w-full">
        <CardHeader>
          <CardTitle>API Debug Information</CardTitle>
          <CardDescription>
            Debug information for API configuration and environment
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <strong>Environment:</strong>
              <Badge variant={debugInfo.nodeEnv === 'development' ? 'default' : 'secondary'}>
                {debugInfo.nodeEnv}
              </Badge>
            </div>
            
            <div>
              <strong>Client Side:</strong>
              <Badge variant="default">✅ Yes</Badge>
            </div>
            
            <div className="col-span-2">
              <strong>API Base URL:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs">
                {debugInfo.apiBaseUrl}
              </code>
            </div>
            
            <div className="col-span-2">
              <strong>Current Page URL:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs break-all">
                {debugInfo.windowLocation}
              </code>
            </div>
            
            <div>
              <strong>Hostname:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs">
                {debugInfo.hostname}
              </code>
            </div>
            
            <div>
              <strong>Protocol:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs">
                {debugInfo.protocol}
              </code>
            </div>
            
            <div>
              <strong>Is Localhost:</strong>
              <Badge variant={debugInfo.isLocalhost ? 'default' : 'secondary'}>
                {debugInfo.isLocalhost ? 'Yes' : 'No'}
              </Badge>
            </div>
            
            <div>
              <strong>Port:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs">
                {debugInfo.port || 'default'}
              </code>
            </div>
            
            <div className="col-span-2">
              <strong>NEXT_PUBLIC_API_URL:</strong>
              <code className="ml-2 px-2 py-1 bg-gray-100 rounded text-xs">
                {debugInfo.nextPublicApiUrl || 'Not set'}
              </code>
            </div>
          </div>
          
          <div className="pt-4 border-t">
            <Button onClick={testApiConnection} variant="outline" className="w-full">
              🧪 Test API Connection
            </Button>
          </div>
          
          <div className="text-xs text-gray-500">
            <strong>Generated at:</strong> {debugInfo.timestamp}
          </div>
        </CardContent>
      </Card>
      
      <div className="mb-4">
        <Button onClick={loadStorageData} className="mr-2">
          Refresh Storage Data
        </Button>
      </div>

      <Tabs defaultValue="session" value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="session">Session Storage ({Object.keys(sessionData).length})</TabsTrigger>
          <TabsTrigger value="local">Local Storage ({Object.keys(localData).length})</TabsTrigger>
        </TabsList>

        <TabsContent value="session">
          <div className="mb-4">
            <Button variant="destructive" onClick={() => clearStorage("session")}>
              Clear All Session Storage
            </Button>
          </div>

          {Object.keys(sessionData).length === 0 ? (
            <p>No session storage data found.</p>
          ) : (
            <div className="space-y-4">
              {Object.entries(sessionData).map(([key, value]) => (
                <Card key={key}>
                  <CardHeader className="pb-2">
                    <div className="flex justify-between items-start">
                      <CardTitle className="text-lg font-semibold break-all">{key}</CardTitle>
                      <Button 
                        variant="outline" 
                        size="sm" 
                        onClick={() => removeItem("session", key)}
                        className="ml-2"
                      >
                        Remove
                      </Button>
                    </div>
                    <CardDescription>
                      {typeof value === "object" && value !== null 
                        ? `Object with ${Object.keys(value).length} properties` 
                        : typeof value}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <pre className="bg-gray-100 dark:bg-gray-800 p-3 rounded-md overflow-auto max-h-96 text-sm">
                      {formatValue(value)}
                    </pre>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="local">
          <div className="mb-4">
            <Button variant="destructive" onClick={() => clearStorage("local")}>
              Clear All Local Storage
            </Button>
          </div>

          {Object.keys(localData).length === 0 ? (
            <p>No local storage data found.</p>
          ) : (
            <div className="space-y-4">
              {Object.entries(localData).map(([key, value]) => (
                <Card key={key}>
                  <CardHeader className="pb-2">
                    <div className="flex justify-between items-start">
                      <CardTitle className="text-lg font-semibold break-all">{key}</CardTitle>
                      <Button 
                        variant="outline" 
                        size="sm" 
                        onClick={() => removeItem("local", key)}
                        className="ml-2"
                      >
                        Remove
                      </Button>
                    </div>
                    <CardDescription>
                      {typeof value === "object" && value !== null 
                        ? `Object with ${Object.keys(value).length} properties` 
                        : typeof value}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <pre className="bg-gray-100 dark:bg-gray-800 p-3 rounded-md overflow-auto max-h-96 text-sm">
                      {formatValue(value)}
                    </pre>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
} 