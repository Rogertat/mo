"use client"

import { useEffect, useState } from "react"
import { useParams, useSearchParams } from "next/navigation"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { CheckCircle, AlertTriangle, Clock, Play, RefreshCw } from "lucide-react"
import { toast } from "@/hooks/use-toast"
import { getImplementationStatus } from "@/lib/api/autotag-api"

interface ProcessStatus {
  status: 'pending' | 'running' | 'completed' | 'error'
  progress: number
  steps: {
    property_created: boolean
    extension_created: boolean
    data_element_created: boolean
    rules_created: boolean
  }
  logs: Log[]
}

interface Log {
  timestamp: string
  level: string
  message: string
}

interface ImplementationStep {
  id: string
  name: string
  description: string
  status: 'pending' | 'running' | 'completed' | 'error'
  started_at?: string
  completed_at?: string
  result?: any
  error?: string
}

interface ImplementationStatus {
  implementation_id: string
  status: 'pending' | 'running' | 'completed' | 'error'
  current_step: number
  total_steps: number
  steps: ImplementationStep[]
  started_at: string
  completed_at?: string
  results?: any
}

export default function AutoTagProcessPage() {
  const { id } = useParams()
  const searchParams = useSearchParams()
  const implementationId = searchParams.get('implementationId')
  
  const [status, setStatus] = useState<ProcessStatus>({
    status: 'pending',
    progress: 0,
    steps: {
      property_created: false,
      extension_created: false,
      data_element_created: false,
      rules_created: false
    },
    logs: []
  })
  
  const [implementationStatus, setImplementationStatus] = useState<ImplementationStatus | null>(null)
  const [logs, setLogs] = useState<Log[]>([])
  const [error, setError] = useState<string | null>(null)
  const [isStarting, setIsStarting] = useState(false)
  const [isMonitoring, setIsMonitoring] = useState(false)
  const [retryCount, setRetryCount] = useState(0)
  const maxRetries = 3

  // Add log entry with timestamp
  const addLog = (level: string, message: string) => {
    const newLog: Log = {
      timestamp: new Date().toISOString(),
      level,
      message,
    };
    setLogs((prev) => [...prev, newLog]);
  };

  // Monitor implementation progress
  const monitorImplementation = async () => {
    if (!implementationId) return;
    
    setIsMonitoring(true);
    try {
      const status = await getImplementationStatus(implementationId);
      setImplementationStatus(status);
      
      // Reset retry count on successful fetch
      setRetryCount(0);
      
      // Update process status based on implementation status
      const newStatus: ProcessStatus = {
        status: status.status,
        progress: Math.round((status.current_step / status.total_steps) * 100),
        steps: {
          property_created: status.steps.some((step: ImplementationStep) => 
            step.name.toLowerCase().includes('property') && step.status === 'completed'
          ),
          extension_created: status.steps.some((step: ImplementationStep) => 
            step.name.toLowerCase().includes('extension') && step.status === 'completed'
          ),
          data_element_created: status.steps.some((step: ImplementationStep) => 
            step.name.toLowerCase().includes('data element') && step.status === 'completed'
          ),
          rules_created: status.steps.some((step: ImplementationStep) => 
            step.name.toLowerCase().includes('rule') && step.status === 'completed'
          )
        },
        logs: logs
      };
      
      setStatus(newStatus);
      
      // Add logs for completed steps
      status.steps.forEach((step: ImplementationStep) => {
        if (step.status === 'completed' && step.completed_at) {
          addLog('SUCCESS', `✅ ${step.name} completed`);
          if (step.result) {
            // Add detailed results
            if (step.result.count) {
              addLog('INFO', `📊 Created ${step.result.count} ${step.name.toLowerCase()}`);
            }
            if (step.result.extension_ids) {
              addLog('INFO', `🔧 Extensions installed: ${Object.keys(step.result.extension_ids).join(', ')}`);
            }
          }
        } else if (step.status === 'error' && step.error) {
          addLog('ERROR', `❌ ${step.name} failed: ${step.error}`);
          setError(step.error);
        } else if (step.status === 'running') {
          addLog('INFO', `⏳ ${step.name} in progress...`);
        }
      });
      
      // If completed, show results
      if (status.status === 'completed' && status.results) {
        addLog('SUCCESS', '🎉 Auto-tag implementation completed successfully!');
        addLog('INFO', `📄 Property: ${status.results.property_name} (${status.results.property_id})`);
        addLog('INFO', `🔧 Extensions: ${status.results.extensions_count}`);
        addLog('INFO', `📊 Data Elements: ${status.results.data_elements_count}`);
        addLog('INFO', `📝 Rules: ${status.results.rules_count} (including global rule)`);
        addLog('INFO', `🌍 Environments: ${status.results.environments_count}`);
        
        // Add environment details
        if (status.results.environment_list) {
          status.results.environment_list.forEach((env: any) => {
            addLog('INFO', `🌐 ${env.stage} environment: ${env.url}`);
          });
        }
      }

    } catch (error) {
      console.error('Error monitoring implementation:', error);
      
      // Increment retry count and handle retries
      const newRetryCount = retryCount + 1;
      setRetryCount(newRetryCount);
      
      if (newRetryCount <= maxRetries) {
        addLog('WARNING', `⚠️ Retry ${newRetryCount}/${maxRetries}: Connection issue, retrying...`);
        // Wait longer between retries
        await new Promise(resolve => setTimeout(resolve, newRetryCount * 2000));
      } else {
        addLog('ERROR', `❌ Failed to get implementation status after ${maxRetries} retries: ${error instanceof Error ? error.message : String(error)}`);
        setError(`Failed to monitor implementation after ${maxRetries} retries. Please refresh the page or contact support.`);
      }
    } finally {
      setIsMonitoring(false);
    }
  };

  // Start monitoring if we have an implementation ID
  useEffect(() => {
    if (implementationId) {
      addLog('INFO', `🔍 Monitoring implementation: ${implementationId}`);
      monitorImplementation();
      
      // Set up polling every 3 seconds
      const interval = setInterval(() => {
        if (implementationStatus?.status === 'completed' || implementationStatus?.status === 'error') {
          clearInterval(interval);
        } else {
          monitorImplementation();
        }
      }, 3000);
      
      return () => clearInterval(interval);
    }
  }, [implementationId]);

  // Initialize the process
  useEffect(() => {
    const initializeProcess = async () => {
      if (!implementationId) {
        addLog('INFO', '🔍 No implementation ID provided, starting with mock process...');
        setIsStarting(true);
        
        // Fallback to mock process if no implementation ID
        try {
        addLog('INFO', '🚀 Starting simulated Auto-Tag process...');
        
          // Simulate property creation
          await new Promise(resolve => setTimeout(resolve, 2000));
          addLog('SUCCESS', '✅ Property configuration ready (simulated)');
        
        // Simulate extension creation process
        addLog('INFO', '🔧 Simulating extension creation...');
          await new Promise(resolve => setTimeout(resolve, 2000));
        addLog('SUCCESS', '✅ Adobe Analytics Extension created (simulated)');
        addLog('SUCCESS', '✅ Common Analytics Plugins Extension created (simulated)');
        addLog('SUCCESS', '✅ Adobe Client Data Layer Extension created (simulated)');
        
        // Simulate data elements creation
        addLog('INFO', '📊 Simulating data elements creation...');
          await new Promise(resolve => setTimeout(resolve, 1500));
        addLog('SUCCESS', '✅ Data elements created (simulated)');
        
        // Simulate rules creation
        addLog('INFO', '📋 Simulating rules creation...');
          await new Promise(resolve => setTimeout(resolve, 1000));
        addLog('SUCCESS', '✅ Rules created (simulated)');
        
        // Mark process as completed
        addLog('SUCCESS', '🎉 Auto-Tag process completed successfully (simulated)');
        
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
          console.error('Error in mock process:', error);
        const errorMessage = error instanceof Error ? error.message : 'Unknown error';
        setError(errorMessage);
          addLog('ERROR', `❌ Failed to complete mock process: ${errorMessage}`);
      } finally {
        setIsStarting(false);
        }
      }
    };

      initializeProcess();
  }, [implementationId]);

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="h-5 w-5 text-green-500" />
      case 'error':
        return <AlertTriangle className="h-5 w-5 text-red-500" />
      case 'running':
        return <RefreshCw className="h-5 w-5 text-blue-500 animate-spin" />
      default:
        return <Clock className="h-5 w-5 text-gray-500" />
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'bg-green-100 text-green-800'
      case 'error':
        return 'bg-red-100 text-red-800'
      case 'running':
        return 'bg-blue-100 text-blue-800'
      default:
        return 'bg-gray-100 text-gray-800'
    }
  }

  return (
    <div className="container mx-auto py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Auto-Tag Process</h1>
          <p className="text-muted-foreground">
            {implementationId ? 'Monitoring real implementation' : 'Simulated process'}
          </p>
        </div>
        <div className="flex items-center space-x-2">
          {implementationId && (
            <Button
              onClick={monitorImplementation}
              disabled={isMonitoring}
              variant="outline"
            >
              <RefreshCw className={`h-4 w-4 mr-2 ${isMonitoring ? 'animate-spin' : ''}`} />
              {isMonitoring ? 'Refreshing...' : 'Refresh Status'}
              </Button>
          )}
        </div>
      </div>

      {/* Status Overview */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center space-x-2">
            {getStatusIcon(status.status)}
            <span>Process Status</span>
          </CardTitle>
          <CardDescription>
            Current progress of the auto-tag implementation
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium">Overall Progress</span>
            <Badge className={getStatusColor(status.status)}>
              {status.status.toUpperCase()}
            </Badge>
          </div>
          <Progress value={status.progress} className="w-full" />
          <div className="text-sm text-muted-foreground">
            {status.progress}% complete
          </div>
        </CardContent>
      </Card>

      {/* Implementation Steps */}
      {implementationStatus && (
        <Card>
          <CardHeader>
            <CardTitle>Implementation Steps</CardTitle>
            <CardDescription>
              Detailed progress of each implementation step
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {implementationStatus.steps.map((step, index) => (
                <div key={step.id} className="flex items-center space-x-3">
                  <div className="flex-shrink-0">
                    {getStatusIcon(step.status)}
            </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium">{step.name}</p>
                    <p className="text-sm text-muted-foreground">{step.description}</p>
                    {step.error && (
                      <p className="text-sm text-red-600 mt-1">{step.error}</p>
                    )}
                  </div>
                  <Badge className={getStatusColor(step.status)}>
                    {step.status.toUpperCase()}
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Process Steps */}
      <Card>
        <CardHeader>
          <CardTitle>Process Steps</CardTitle>
          <CardDescription>
            High-level process steps
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="flex items-center space-x-3">
              <CheckCircle className={`h-5 w-5 ${status.steps.property_created ? 'text-green-500' : 'text-gray-300'}`} />
              <span className="text-sm">Property Created</span>
            </div>
            <div className="flex items-center space-x-3">
              <CheckCircle className={`h-5 w-5 ${status.steps.extension_created ? 'text-green-500' : 'text-gray-300'}`} />
              <span className="text-sm">Extensions Created</span>
            </div>
            <div className="flex items-center space-x-3">
              <CheckCircle className={`h-5 w-5 ${status.steps.data_element_created ? 'text-green-500' : 'text-gray-300'}`} />
              <span className="text-sm">Data Elements Created</span>
            </div>
            <div className="flex items-center space-x-3">
              <CheckCircle className={`h-5 w-5 ${status.steps.rules_created ? 'text-green-500' : 'text-gray-300'}`} />
              <span className="text-sm">Rules Created</span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Error Display */}
      {error && (
        <Alert>
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Logs */}
      <Card>
        <CardHeader>
          <CardTitle>Process Logs</CardTitle>
          <CardDescription>
            Detailed logs of the implementation process
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {logs.map((log, index) => (
              <div key={index} className="flex items-start space-x-2 text-sm">
                <span className="text-muted-foreground min-w-[100px]">
                  {new Date(log.timestamp).toLocaleTimeString()}
                </span>
                <span className={`font-mono ${
                  log.level === 'ERROR' ? 'text-red-600' :
                  log.level === 'SUCCESS' ? 'text-green-600' :
                  log.level === 'WARNING' ? 'text-yellow-600' :
                  'text-gray-600'
                }`}>
                  [{log.level}]
                </span>
                <span className="flex-1">{log.message}</span>
              </div>
            ))}
            {logs.length === 0 && (
              <p className="text-muted-foreground">No logs available yet...</p>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}