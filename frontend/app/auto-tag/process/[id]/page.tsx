"use client"

import { useEffect, useState } from "react"
import { useParams } from "next/navigation"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Button } from "@/components/ui/button"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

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

  // Initialize the process
  useEffect(() => {
    const initializeProcess = async () => {
      try {
        setIsStarting(true);
        setError(null);
        
        addLog('INFO', '🔍 Initializing Auto-Tag process with session data only...');
        addLog('INFO', '📋 No API calls will be made - using session storage data');
        
        // Get session data
        const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
        if (!sessionDataStr) {
          throw new Error('No autotag session data found. Please complete the configuration first.');
        }

        const sessionData = JSON.parse(sessionDataStr);
        addLog('SUCCESS', '✅ Session data loaded successfully');
        addLog('INFO', `📊 Project: ${sessionData.project_name} (ID: ${sessionData.project_id})`);
        addLog('INFO', `🏠 Property: ${sessionData.property_name}`);
        addLog('INFO', `🏢 Company ID: ${sessionData.company_id}`);
        addLog('INFO', `📈 Report Suites: Dev(${sessionData.report_suite_dev}), Staging(${sessionData.report_suite_staging}), Prod(${sessionData.report_suite_prod})`);

        // Simulate process steps with mock data
        addLog('INFO', '🚀 Starting simulated Auto-Tag process...');
        
        // Simulate property creation (already "done" since we have session data)
        addLog('SUCCESS', '✅ Property configuration ready');
        
        // Simulate extension creation process
        addLog('INFO', '🔧 Simulating extension creation...');
        await new Promise(resolve => setTimeout(resolve, 2000)); // Simulate 2 second delay
        addLog('SUCCESS', '✅ Adobe Analytics Extension created (simulated)');
        addLog('SUCCESS', '✅ Common Analytics Plugins Extension created (simulated)');
        addLog('SUCCESS', '✅ Adobe Client Data Layer Extension created (simulated)');
        
        // Simulate data elements creation
        addLog('INFO', '📊 Simulating data elements creation...');
        await new Promise(resolve => setTimeout(resolve, 1500)); // Simulate 1.5 second delay
        addLog('SUCCESS', '✅ Data elements created (simulated)');
        
        // Simulate rules creation
        addLog('INFO', '📋 Simulating rules creation...');
        await new Promise(resolve => setTimeout(resolve, 1000)); // Simulate 1 second delay
        addLog('SUCCESS', '✅ Rules created (simulated)');
        
        // Mark process as completed
        addLog('SUCCESS', '🎉 Auto-Tag process completed successfully (simulated)');
        addLog('INFO', '📝 All configuration data stored in session storage');
        addLog('INFO', '💡 No actual API calls were made to Adobe or database');
        
        // Set completed status
        setStatus({
          status: 'completed',
          progress: 100,
          steps: {
            property_created: true,
            extension_created: true,
            data_element_created: true,
            rules_created: true
          },
          logs: []
        });

      } catch (error) {
        console.error('Error initializing process:', error);
        const errorMessage = error instanceof Error ? error.message : 'Unknown error';
        setError(errorMessage);
        addLog('ERROR', `❌ Failed to initialize Auto-Tag process: ${errorMessage}`);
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
      // stopPolling();
    };
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Manual retry function
  const handleRetry = () => {
    setError(null);
    window.location.reload(); // Simple reload for now
  };

  // Get session data for display
  const getSessionData = () => {
    try {
      const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
      return sessionDataStr ? JSON.parse(sessionDataStr) : null;
    } catch (error) {
      console.error('Error parsing session data:', error);
      return null;
    }
  };

  const sessionData = getSessionData();

  return (
    <div className="container mx-auto p-6 space-y-6">
      {/* Session Data Status Banner */}
      <Alert className="border-blue-200 bg-blue-50">
        <AlertDescription className="flex items-center justify-between">
          <span className="text-blue-800">
            📋 Session-Only Mode: All data stored in browser session. No API calls made.
          </span>
        </AlertDescription>
      </Alert>

      {/* Error Display */}
      {error && (
        <Alert className="border-red-200 bg-red-50">
          <AlertDescription className="flex items-center justify-between">
            <span className="text-red-800">{error}</span>
            <Button onClick={handleRetry} size="sm" variant="outline">
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Process Status Header */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            Auto-Tag Process Status (Session Mode)
            <Badge variant="default">
              Session Only
            </Badge>
            {isStarting && <Badge variant="outline">Processing</Badge>}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div>
              <span className="font-medium">Project ID:</span> {id}
            </div>
            <div>
              <span className="font-medium">Mode:</span> Session Storage Only
            </div>
            <div>
              <span className="font-medium">Status:</span> {status?.status || 'pending'}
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

        {/* Session Data Section */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              Session Configuration Data
              <Badge variant="outline">Session Only</Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="bg-gray-50 rounded-lg p-4 font-mono text-sm h-[500px] overflow-y-auto">
              {sessionData ? (
                <div className="space-y-2">
                  <div><span className="font-semibold text-blue-600">Project:</span> {sessionData.project_name} (ID: {sessionData.project_id})</div>
                  <div><span className="font-semibold text-blue-600">Property:</span> {sessionData.property_name}</div>
                  <div><span className="font-semibold text-blue-600">Company ID:</span> {sessionData.company_id}</div>
                  <div><span className="font-semibold text-blue-600">Organization ID:</span> {sessionData.organization_id}</div>
                  <div><span className="font-semibold text-blue-600">Domain:</span> {sessionData.domain}</div>
                  <div><span className="font-semibold text-blue-600">Client ID:</span> {sessionData.client_id}</div>
                  <div><span className="font-semibold text-blue-600">Report Suites:</span></div>
                  <div className="ml-4">
                    <div>• Dev: {sessionData.report_suite_dev}</div>
                    <div>• Staging: {sessionData.report_suite_staging}</div>
                    <div>• Prod: {sessionData.report_suite_prod}</div>
                  </div>
                  <div><span className="font-semibold text-blue-600">Created:</span> {new Date(sessionData.created_at).toLocaleString()}</div>
                  <div><span className="font-semibold text-blue-600">Status:</span> {sessionData.status}</div>
                  <div><span className="font-semibold text-blue-600">Progress:</span> {sessionData.progress}%</div>
                </div>
              ) : (
                <div className="text-gray-500 italic">No session data found</div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Process Status Section */}
      <Card>
        <CardHeader>
          <CardTitle>Process Status (Simulated)</CardTitle>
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
              <span>Property Configuration</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.property_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.property_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Extensions Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.extension_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.extension_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Data Elements Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.data_element_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.data_element_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Rules Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.rules_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.rules_created ? "Completed" : "Pending"}
              </span>
            </div>
          </div>

          {/* Loading States */}
          {isStarting && (
            <Alert className="border-blue-200 bg-blue-50">
              <AlertDescription className="text-blue-800">
                🚀 Initializing simulated process...
              </AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  )
}