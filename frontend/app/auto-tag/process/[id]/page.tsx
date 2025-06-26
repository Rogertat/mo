"use client"

import { useEffect, useState } from "react"
import { useParams } from "next/navigation"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Button } from "@/components/ui/button"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { startAutotagProcessWithExtensions, pollExtensionCreationProgress, getAutotagProcessStatus, getAutotagByProject } from "@/lib/api/autotag-api"
import { API_CONFIG } from "@/lib/api-config"

interface Log {
  timestamp: string;
  level: 'INFO' | 'DEBUG' | 'SUCCESS' | 'ERROR' | string;
  message: string;
}

interface ProcessStatus {
  status: 'pending' | 'running' | 'completed' | 'failed' | 'in_progress';
  progress: number;
  steps: {
    property_created: boolean;
    extension_created: boolean;
    data_element_created: boolean;
    rules_created: boolean;
  };
  logs: Log[];
}

export default function AutoTagProcessPage() {
  const { id } = useParams()
  const [status, setStatus] = useState<ProcessStatus | null>(null)
  const [logs, setLogs] = useState<Log[]>([])
  const [error, setError] = useState<string | null>(null)
  const [isStarting, setIsStarting] = useState(false)
  const [isPolling, setIsPolling] = useState(false)
  const [connectionStatus, setConnectionStatus] = useState<'checking' | 'connected' | 'disconnected'>('checking')
  const [retryCount, setRetryCount] = useState(0)
  const [pollingInterval, setPollingInterval] = useState<NodeJS.Timeout | null>(null)

  const maxRetries = 3
  const pollingIntervalMs = 5000 // Increased from 2 seconds to 5 seconds

  // Test backend connectivity
  const testBackendConnection = async (): Promise<boolean> => {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 10000); // Increased timeout
      
      // Test the root backend server endpoint first
      const baseUrl = API_CONFIG.BASE_URL.replace('/api', '');
      console.log('🔍 Testing backend connection to:', `${baseUrl}/`);
      
      let response = await fetch(`${baseUrl}/`, {
        method: 'GET',
        signal: controller.signal,
        mode: 'cors',
        headers: {
          'Accept': 'application/json',
        }
      });
      
      clearTimeout(timeoutId);
      
      console.log('🌐 Backend response status:', response.status, response.statusText);
      
      if (response.ok) {
        console.log('✅ Backend root endpoint is accessible');
        
        // Also test a specific autotag endpoint to ensure the API routes are working
        try {
          const apiResponse = await fetch(`${API_CONFIG.BASE_URL}/autotag/stats/summary`, {
            method: 'GET',
            signal: AbortSignal.timeout(5000),
            mode: 'cors',
            headers: {
              'Accept': 'application/json',
            }
          });
          console.log('🔧 Autotag API test response:', apiResponse.status);
          
          if (apiResponse.ok) {
            console.log('✅ Autotag API is accessible');
          } else {
            console.warn('⚠️ Autotag API returned non-ok status:', apiResponse.status);
          }
        } catch (apiError) {
          console.warn('⚠️ Autotag API test failed (non-critical):', apiError);
        }
        
        return true;
      } else {
        console.error('❌ Backend returned non-ok status:', response.status, response.statusText);
        return false;
      }
      
    } catch (error) {
      console.error('💥 Backend connectivity test failed:', error);
      if (error instanceof Error) {
        console.error('💥 Error details:', {
          name: error.name,
          message: error.message,
          stack: error.stack
        });
      }
      return false;
    }
  };

  // Add log entry with timestamp
  const addLog = (level: string, message: string) => {
    const timestamp = new Date().toLocaleTimeString('en-US', {
      hour12: false,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    });

    setLogs(prev => [...prev, {
      timestamp,
      level,
      message
    }]);
  };

  // Stop polling
  const stopPolling = () => {
    if (pollingInterval) {
      clearInterval(pollingInterval);
      setPollingInterval(null);
    }
    setIsPolling(false);
  };

  // Start polling with retry logic
  const startPolling = async (autotagConfigId: number) => {
    // Stop any existing polling
    stopPolling();
    
    setIsPolling(true);
    addLog('INFO', `🔄 Starting status polling (interval: ${pollingIntervalMs}ms)`);

    const interval = setInterval(async () => {
      try {
        const status = await getAutotagProcessStatus(autotagConfigId);
        setStatus(status);
        setRetryCount(0); // Reset retry count on successful request
        
        // Merge backend logs with frontend logs
        if (status.logs && status.logs.length > 0) {
          setLogs(prev => {
            const newLogs = status.logs.filter(newLog => 
              !prev.some(existingLog => 
                existingLog.timestamp === newLog.timestamp && 
                existingLog.message === newLog.message
              )
            );
            return [...prev, ...newLogs];
          });
        }

        if (status.status === 'completed') {
          addLog('SUCCESS', '🎉 Auto-Tag process completed successfully!');
          stopPolling();
        } else if (status.status === 'failed') {
          addLog('ERROR', '❌ Auto-Tag process failed');
          stopPolling();
        }
      } catch (error) {
        console.error('Error fetching status:', error);
        setRetryCount(prevCount => {
          const newCount = prevCount + 1;
          
          if (newCount >= maxRetries) {
            addLog('ERROR', `❌ Failed to fetch status after ${maxRetries} retries. Stopping polling.`);
            setError(`Connection lost. Failed to fetch status after ${maxRetries} retries.`);
            stopPolling();
            return newCount;
          } else {
            addLog('ERROR', `⚠️ Failed to fetch status (attempt ${newCount}/${maxRetries}). Retrying...`);
            return newCount;
          }
        });
      }
    }, pollingIntervalMs);

    setPollingInterval(interval);
  };

  // Start polling for background task progress
  const startBackgroundTaskPolling = async (taskId: string, autotagConfigId: number) => {
    // Stop any existing polling
    stopPolling();
    
    setIsPolling(true);
    addLog('INFO', `🔄 Starting background task polling for task: ${taskId}`);

    const interval = setInterval(async () => {
      try {
        const progress = await pollExtensionCreationProgress(taskId);
        setRetryCount(0); // Reset retry count on successful request
        
        // Log progress updates
        addLog('INFO', `📊 Progress: Step ${progress.current_step}/${progress.total_steps} - ${progress.current_extension}`);
        
        // Update progress bar based on current step
        const progressPercent = Math.round((progress.current_step / progress.total_steps) * 100);
        
        // Create a status object that matches our expected interface
        const simulatedStatus = {
          status: progress.status as 'pending' | 'running' | 'completed' | 'failed' | 'in_progress',
          progress: progressPercent,
          steps: {
            property_created: true, // Property should already be created
            extension_created: progress.status === 'completed',
            data_element_created: false, // Not implemented yet
            rules_created: false // Not implemented yet
          },
          logs: [] // Extensions don't have detailed logs like the old system
        };
        
        setStatus(simulatedStatus);

        // Log extension IDs as they become available
        if (progress.analytics_extension_id) {
          addLog('SUCCESS', `✅ Adobe Analytics Extension created: ${progress.analytics_extension_id}`);
        }
        if (progress.plugins_extension_id) {
          addLog('SUCCESS', `✅ Common Analytics Plugins Extension created: ${progress.plugins_extension_id}`);
        }
        if (progress.datalayer_extension_id) {
          addLog('SUCCESS', `✅ Adobe Client Data Layer Extension created: ${progress.datalayer_extension_id}`);
        }

        if (progress.status === 'completed') {
          addLog('SUCCESS', '🎉 All extensions created successfully!');
          addLog('INFO', '📋 Extension IDs have been stored in the database');
          stopPolling();
        } else if (progress.status === 'failed') {
          addLog('ERROR', `❌ Extension creation failed: ${progress.error_message || 'Unknown error'}`);
          stopPolling();
        } else if (progress.status === 'partial_success') {
          addLog('SUCCESS', '⚠️ Some extensions created successfully, others failed');
          stopPolling();
        }
      } catch (error) {
        console.error('Error fetching background task progress:', error);
        setRetryCount(prevCount => {
          const newCount = prevCount + 1;
          
          if (newCount >= maxRetries) {
            addLog('ERROR', `❌ Failed to fetch background task progress after ${maxRetries} retries. Stopping polling.`);
            setError(`Connection lost. Failed to fetch background task progress after ${maxRetries} retries.`);
            stopPolling();
            return newCount;
          } else {
            addLog('ERROR', `⚠️ Failed to fetch background task progress (attempt ${newCount}/${maxRetries}). Retrying...`);
            return newCount;
          }
        });
      }
    }, pollingIntervalMs);

    setPollingInterval(interval);
  };

  // Initialize the process
  useEffect(() => {
    const initializeProcess = async () => {
      try {
        setIsStarting(true);
        setError(null);
        setRetryCount(0);
        
        // Test backend connectivity first
        addLog('INFO', '🔍 Testing backend connectivity...');
        addLog('INFO', `🌐 API_CONFIG.BASE_URL: ${API_CONFIG.BASE_URL}`);
        addLog('INFO', `🌐 Testing connection to: ${API_CONFIG.BASE_URL.replace('/api', '')}/`);
        setConnectionStatus('checking');
        
        const isConnected = await testBackendConnection();
        
        if (!isConnected) {
          setConnectionStatus('disconnected');
          setError('Cannot connect to backend server. Please ensure the backend is running on ' + API_CONFIG.BASE_URL.replace('/api', ''));
          addLog('ERROR', '❌ Backend server is not responding');
          addLog('INFO', `💡 Expected backend URL: ${API_CONFIG.BASE_URL.replace('/api', '')}`);
          addLog('INFO', '💡 Please verify the backend server is running and try refreshing the page');
          return;
        }

        setConnectionStatus('connected');
        addLog('SUCCESS', '✅ Backend connection established');
        addLog('SUCCESS', `✅ API base URL: ${API_CONFIG.BASE_URL}`);

        // Get the autotag configuration ID from session storage
        const autotagConfigId = sessionStorage.getItem('autotag_config_id');
        if (!autotagConfigId) {
          throw new Error('Autotag configuration ID not found in session storage');
        }

        addLog('INFO', `📋 Using autotag configuration ID: ${autotagConfigId}`);

        // Get session data
        const propertyId = sessionStorage.getItem('autotag_property_id');
        const reportSuiteDev = sessionStorage.getItem('autotag_report_suite_dev');
        const reportSuiteStaging = sessionStorage.getItem('autotag_report_suite_staging');
        const reportSuiteProd = sessionStorage.getItem('autotag_report_suite_prod');

        if (!propertyId || !reportSuiteDev || !reportSuiteStaging || !reportSuiteProd) {
          const missingFields = [];
          if (!propertyId) missingFields.push('property_id');
          if (!reportSuiteDev) missingFields.push('report_suite_dev');
          if (!reportSuiteStaging) missingFields.push('report_suite_staging');
          if (!reportSuiteProd) missingFields.push('report_suite_prod');
          
          throw new Error(`Missing required configuration data: ${missingFields.join(', ')}`);
        }

        addLog('INFO', '📊 Session configuration validated');
        addLog('INFO', `🏠 Property ID: ${propertyId}`);
        addLog('INFO', `📈 Report Suites: Dev(${reportSuiteDev}), Staging(${reportSuiteStaging}), Prod(${reportSuiteProd})`);

        // Start the background extension creation process
        addLog('INFO', '🚀 Starting background extension creation...');
        const backgroundTask = await startAutotagProcessWithExtensions(Number(autotagConfigId));
        addLog('SUCCESS', `✅ Background extension creation started with task ID: ${backgroundTask.task_id}`);
        
        // Start polling for extension creation progress instead of old autotag status
        await startBackgroundTaskPolling(backgroundTask.task_id, Number(autotagConfigId));

      } catch (error) {
        console.error('Error initializing process:', error);
        const errorMessage = error instanceof Error ? error.message : 'Unknown error';
        setError(errorMessage);
        addLog('ERROR', `❌ Failed to initialize Auto-Tag process: ${errorMessage}`);
        
        if (errorMessage.includes('fetch')) {
          addLog('INFO', '💡 This might be a network issue. Please check your connection and try again.');
        }
      } finally {
        setIsStarting(false);
      }
    };

    // Only initialize if we have an ID
    if (id) {
      initializeProcess();
    }

    // Cleanup function
    return () => {
      stopPolling();
    };
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Manual retry function
  const handleRetry = () => {
    setError(null);
    setRetryCount(0);
    window.location.reload(); // Simple reload for now
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      {/* Connection Status Banner */}
      {connectionStatus !== 'connected' && (
        <Alert className={connectionStatus === 'checking' ? 'border-blue-200 bg-blue-50' : 'border-red-200 bg-red-50'}>
          <AlertDescription className="flex items-center justify-between">
            <span className={connectionStatus === 'checking' ? 'text-blue-800' : 'text-red-800'}>
              {connectionStatus === 'checking' 
                ? '🔍 Checking backend connectivity...' 
                : '❌ Backend server disconnected. Please ensure the server is running.'}
            </span>
            {connectionStatus === 'disconnected' && (
              <Button onClick={handleRetry} size="sm" variant="outline">
                Retry Connection
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}

      {/* Process Status Header */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            Auto-Tag Process Status
            <Badge variant={
              connectionStatus === 'connected' ? 'default' : 
              connectionStatus === 'checking' ? 'secondary' : 'destructive'
            }>
              {connectionStatus === 'connected' ? 'Connected' : 
               connectionStatus === 'checking' ? 'Connecting' : 'Disconnected'}
            </Badge>
            {isPolling && <Badge variant="outline">Polling</Badge>}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div>
              <span className="font-medium">Project ID:</span> {id}
            </div>
            <div>
              <span className="font-medium">Polling Interval:</span> {pollingIntervalMs}ms
            </div>
            <div>
              <span className="font-medium">Retry Count:</span> {retryCount}/{maxRetries}
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Log Data Section */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              Auto-Tag Log Data
              <Badge variant="outline">{logs.length} entries</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="bg-gray-50 rounded-lg p-4 font-mono text-sm h-[500px] overflow-y-auto">
              {logs.map((log, index) => (
                <div key={index} className="whitespace-pre-wrap mb-1">
                  <span className="text-gray-600">[{log.timestamp}] </span>
                  <span className={cn(
                    log.level === 'INFO' && 'text-blue-600',
                    log.level === 'DEBUG' && 'text-yellow-600',
                    log.level === 'SUCCESS' && 'text-green-600',
                    log.level === 'ERROR' && 'text-red-600',
                    'font-semibold'
                  )}>{log.level}: </span>
                  <span className="text-gray-800">{log.message}</span>
                </div>
              ))}
              {logs.length === 0 && (
                <div className="text-gray-500 italic">No log entries yet...</div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Process Status Section */}
        <Card>
          <CardHeader>
            <CardTitle>Process Status</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <div>
              <div className="flex justify-between mb-2">
                <span className="text-sm font-medium">Overall Progress</span>
                <span className="text-sm font-medium">{status?.progress || 0}%</span>
              </div>
              <Progress value={status?.progress || 0} className="h-2" />
            </div>

            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span>Property Created</span>
                <span className={cn(
                  "px-2 py-1 rounded text-xs font-semibold",
                  status?.steps.property_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
                )}>
                  {status?.steps.property_created ? "Completed" : "Pending"}
                </span>
              </div>

              <div className="flex items-center justify-between">
                <span>Extensions Created</span>
                <span className={cn(
                  "px-2 py-1 rounded text-xs font-semibold",
                  status?.steps.extension_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
                )}>
                  {status?.steps.extension_created ? "Completed" : "Pending"}
                </span>
              </div>

              <div className="flex items-center justify-between">
                <span>Data Elements Created</span>
                <span className={cn(
                  "px-2 py-1 rounded text-xs font-semibold",
                  status?.steps.data_element_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
                )}>
                  {status?.steps.data_element_created ? "Completed" : "Pending"}
                </span>
              </div>

              <div className="flex items-center justify-between">
                <span>Rules Created</span>
                <span className={cn(
                  "px-2 py-1 rounded text-xs font-semibold",
                  status?.steps.rules_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
                )}>
                  {status?.steps.rules_created ? "Completed" : "Pending"}
                </span>
              </div>
            </div>

            {/* Control Buttons */}
            <div className="flex gap-2">
              {isPolling ? (
                <Button onClick={stopPolling} variant="outline" size="sm">
                  Stop Polling
                </Button>
              ) : (
                <Button 
                  onClick={() => {
                    const autotagConfigId = sessionStorage.getItem('autotag_config_id');
                    if (autotagConfigId) {
                      startPolling(Number(autotagConfigId));
                    }
                  }} 
                  variant="outline" 
                  size="sm"
                  disabled={connectionStatus !== 'connected'}
                >
                  Start Polling
                </Button>
              )}
              <Button onClick={handleRetry} variant="outline" size="sm">
                Refresh
              </Button>
            </div>

            {/* Error Display */}
            {error && (
              <Alert className="border-red-200 bg-red-50">
                <AlertDescription className="text-red-800">
                  {error}
                </AlertDescription>
              </Alert>
            )}

            {/* Loading States */}
            {isStarting && (
              <Alert className="border-blue-200 bg-blue-50">
                <AlertDescription className="text-blue-800">
                  🚀 Initializing process...
                </AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}