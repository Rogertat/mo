"use client"

import { useEffect, useState } from "react"
import { useParams } from "next/navigation"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { cn } from "@/lib/utils"
import { startAutotagProcess, getAutotagProcessStatus, getAutotagByProject } from "@/lib/api/autotag-api"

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

  useEffect(() => {
    const startProcess = async () => {
      try {
        setIsStarting(true);
        setError(null);

        // Get the autotag configuration ID from session storage
        const autotagConfigId = sessionStorage.getItem('autotag_config_id');
        if (!autotagConfigId) {
          throw new Error('Autotag configuration ID not found');
        }

        // Start the process with the autotag configuration ID
        await startAutotagProcess(Number(autotagConfigId));
        
        // Start polling for status using the autotag configuration ID
        setIsPolling(true);

        // Get session data
        const propertyId = sessionStorage.getItem('autotag_property_id')
        const reportSuiteDev = sessionStorage.getItem('autotag_report_suite_dev')
        const reportSuiteStaging = sessionStorage.getItem('autotag_report_suite_staging')
        const reportSuiteProd = sessionStorage.getItem('autotag_report_suite_prod')

        if (!propertyId || !reportSuiteDev || !reportSuiteStaging || !reportSuiteProd) {
          setError('Missing required configuration data')
          setLogs(prev => [...prev, {
            timestamp: new Date().toLocaleTimeString('en-US', {
              hour12: false,
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit'
            }),
            level: 'ERROR',
            message: 'Missing required configuration data'
          }])
          return
        }

        // Start polling for status
        const interval = setInterval(async () => {
          try {
            const status = await getAutotagProcessStatus(Number(autotagConfigId))
            setStatus(status)
            
            // Merge backend logs with frontend logs
            if (status.logs && status.logs.length > 0) {
              setLogs(prev => {
                const newLogs = status.logs.filter(newLog => 
                  !prev.some(existingLog => 
                    existingLog.timestamp === newLog.timestamp && 
                    existingLog.message === newLog.message
                  )
                )
                return [...prev, ...newLogs]
              })
            }

            if (status.status === 'completed') {
              setLogs(prev => [...prev, {
                timestamp: new Date().toLocaleTimeString('en-US', {
                  hour12: false,
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit'
                }),
                level: 'SUCCESS',
                message: '🎉 Auto-Tag process completed successfully!'
              }])
              clearInterval(interval)
            } else if (status.status === 'failed') {
              setLogs(prev => [...prev, {
                timestamp: new Date().toLocaleTimeString('en-US', {
                  hour12: false,
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit'
                }),
                level: 'ERROR',
                message: '❌ Auto-Tag process failed'
              }])
              clearInterval(interval)
            }
          } catch (error) {
            console.error('Error fetching status:', error)
            setError(error instanceof Error ? error.message : 'Failed to fetch status')
            setLogs(prev => [...prev, {
              timestamp: new Date().toLocaleTimeString('en-US', {
                hour12: false,
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit'
              }),
              level: 'ERROR',
              message: `Failed to fetch status: ${error instanceof Error ? error.message : 'Unknown error'}`
            }])
            clearInterval(interval)
          }
        }, 2000)

        return () => clearInterval(interval)
      } catch (error) {
        console.error('Error starting process:', error)
        setError(error instanceof Error ? error.message : 'Error starting process')
        setLogs(prev => [...prev, {
          timestamp: new Date().toLocaleTimeString('en-US', {
            hour12: false,
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
          }),
          level: 'ERROR',
          message: `Failed to start Auto-Tag process: ${error instanceof Error ? error.message : 'Unknown error'}`
        }])
      } finally {
        setIsStarting(false);
      }
    }

    startProcess()
  }, [id])

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Log Data Section */}
        <Card>
          <CardHeader>
            <CardTitle>Auto-Tag Log Data</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="bg-gray-50 rounded-lg p-4 font-mono text-sm h-[500px] overflow-y-auto">
              {logs.map((log, index) => (
                <div key={index} className="whitespace-pre-wrap">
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

            {error && (
              <div className="bg-red-50 text-red-800 p-4 rounded-lg text-sm">
                {error}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}