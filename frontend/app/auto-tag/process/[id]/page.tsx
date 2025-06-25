"use client"

import { useEffect, useState, useRef } from "react"
import { useParams, useRouter } from "next/navigation"
import { getProjectById, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { Copy, Info, RotateCcw, Play, CheckCircle, XCircle, ArrowLeft } from "lucide-react"
import { Switch } from "@/components/ui/switch"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import Link from "next/link"
import { cn } from "@/lib/utils"
import { Label } from "@/components/ui/label"
import { getAutotagByProject, getAutotagProcessStatus, startAutotagProcess, AutotagProcessStatus } from "@/lib/api/autotag-api"
import { toast } from "@/hooks/use-toast"

export default function AutoTagProcessPage() {
  const params = useParams()
  const router = useRouter()
  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)
  const [autotagId, setAutotagId] = useState<number | null>(null)

  const [logs, setLogs] = useState<Array<{ timestamp: string, level: string, message: string }>>([])
  const [isProcessRunning, setIsProcessRunning] = useState(false)
  const [showCTAs, setShowCTAs] = useState(false)
  const [processSuccess, setProcessSuccess] = useState<boolean | null>(null)
  const [progress, setProgress] = useState(0)
  const [processSteps, setProcessSteps] = useState([
    { name: "Property Created", completed: false },
    { name: "Extension Created", completed: false },
    { name: "Data Element Created", completed: false },
    { name: "Rules Created", completed: false },
  ])

  const statusPollingRef = useRef<NodeJS.Timeout | null>(null)

  useEffect(() => {
    const fetchProjectAndAutotag = async () => {
      try {
        setLoadingProject(true)
        // Fetch project details
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          
          // Check for session storage data first
          const storedConfigId = sessionStorage.getItem(`autotag_${projectId}_config_id`)
          const storedPropertyId = sessionStorage.getItem(`autotag_${projectId}_property_id`)
          const storedToken = sessionStorage.getItem(`autotag_${projectId}_access_token`)
          
          if (storedConfigId && storedPropertyId && storedToken) {
            console.log("Found session storage data from configuration, starting process automatically...")
            setAutotagId(Number(storedConfigId))
            
            // Add initial log entry
            setLogs([{
              timestamp: new Date().toISOString(),
              level: "info",
              message: `Starting Auto-Tag process for property ${storedPropertyId}`
            }])
            
            // Start the process automatically
            setTimeout(() => {
              startProcess(Number(storedConfigId))
            }, 1000)
          } else {
            // Fallback: Try to fetch autotag configuration from database
            try {
              const autotagConfig = await getAutotagByProject(projectId)
              if (autotagConfig) {
                setAutotagId(autotagConfig.id)
                setShowCTAs(true) // Show start button if no session data
                
                // Add logs for existing configuration
                const logs = [{
                  timestamp: new Date().toISOString(),
                  level: "info",
                  message: "Auto-Tag configuration loaded. Ready to start process."
                }]
                
                if (autotagConfig.property_id) {
                  logs.push({
                    timestamp: new Date().toISOString(),
                    level: "info",
                    message: `Found existing property ID: ${autotagConfig.property_id}`
                  })
                  
                  // Store property ID in session storage for later use
                  sessionStorage.setItem(`autotag_${projectId}_property_id`, autotagConfig.property_id)
                }
                
                setLogs(logs)
              } else {
                setProjectError("No Auto-Tag configuration found for this project. Please configure Auto-Tag first.")
              }
            } catch (autotagError) {
              console.error("Error fetching autotag config:", autotagError)
              setProjectError("Failed to load Auto-Tag configuration.")
            }
          }
        } else {
          setProjectError("Project not found.")
        }
      } catch (err) {
        setProjectError("Failed to load project details.")
        console.error(err)
      } finally {
        setLoadingProject(false)
      }
    }

    if (projectId) {
      fetchProjectAndAutotag()
    }

    return () => {
      // Cleanup on unmount
      if (statusPollingRef.current) clearInterval(statusPollingRef.current)
    }
  }, [projectId])

  const startProcess = async (id: number) => {
    if (!id) {
      toast({
        title: "Error",
        description: "No Auto-Tag configuration found",
        variant: "destructive",
      })
      return
    }
    
    setIsProcessRunning(true)
    setShowCTAs(false)
    setProcessSuccess(null)
    setProgress(0)
    setProcessSteps([
      { name: "Property Created", completed: false },
      { name: "Extension Created", completed: false },
      { name: "Data Element Created", completed: false },
      { name: "Rules Created", completed: false },
    ])

    // Add starting log
    setLogs(prev => [...prev, {
      timestamp: new Date().toISOString(),
      level: "info",
      message: "Auto-Tag process started..."
    }])

    try {
      // Get the property ID from session storage
      const propertyId = sessionStorage.getItem(`autotag_${projectId}_property_id`)
      const accessToken = sessionStorage.getItem(`autotag_${projectId}_access_token`)
      const clientId = sessionStorage.getItem(`autotag_${projectId}_client_id`)
      const orgId = sessionStorage.getItem(`autotag_${projectId}_org_id`)
      
      if (!propertyId || !accessToken || !clientId || !orgId) {
        throw new Error("Missing required session data for Auto-Tag process")
      }
      
      // Add log for property ID
      setLogs(prev => [...prev, {
        timestamp: new Date().toISOString(),
        level: "info",
        message: `Using property ID: ${propertyId}`
      }])
      
      // Start the autotag process
      await startAutotagProcess(id)
      
      // Add success log
      setLogs(prev => [...prev, {
        timestamp: new Date().toISOString(),
        level: "success",
        message: "Auto-Tag process initiated successfully"
      }])
      
      // Start polling for status updates
      startStatusPolling(id)
    } catch (error) {
      console.error("Error starting autotag process:", error)
      setIsProcessRunning(false)
      setProcessSuccess(false)
      setShowCTAs(true)
      
      // Add error log
      setLogs(prev => [...prev, {
        timestamp: new Date().toISOString(),
        level: "error",
        message: `Failed to start Auto-Tag process: ${error instanceof Error ? error.message : 'Unknown error'}`
      }])
      
      toast({
        title: "Error",
        description: "Failed to start Auto-Tag process",
        variant: "destructive",
      })
    }
  }

  // Helper function to store extension ID in session storage
  const storeExtensionId = (extensionId: string) => {
    if (extensionId && projectId) {
      sessionStorage.setItem(`autotag_${projectId}_extension_id`, extensionId)
      console.log(`Stored extension ID in session: ${extensionId}`)
      
      // Add log entry
      setLogs(prev => [...prev, {
        timestamp: new Date().toISOString(),
        level: "info",
        message: `Extension ID stored: ${extensionId}`
      }])
    }
  }

  const startStatusPolling = (id: number) => {
    // Clear any existing polling
    if (statusPollingRef.current) {
      clearInterval(statusPollingRef.current)
    }
    
    // Start polling for status updates every 2 seconds
    statusPollingRef.current = setInterval(async () => {
      try {
        const status = await getAutotagProcessStatus(id)
        
        // Update UI with status information
        setProgress(status.progress)
        
        // Merge new logs with existing ones, avoiding duplicates
        setLogs(prev => {
          const existingTimestamps = new Set(prev.map(log => log.timestamp))
          const newLogs = status.logs.filter(log => !existingTimestamps.has(log.timestamp))
          return [...prev, ...newLogs]
        })
        
        // Update process steps
        setProcessSteps([
          { name: "Property Created", completed: status.steps.property_created },
          { name: "Extension Created", completed: status.steps.extension_created },
          { name: "Data Element Created", completed: status.steps.data_element_created },
          { name: "Rules Created", completed: status.steps.rules_created },
        ])
        
        // Store extension ID in session storage if available
        if (status.extension_id && !sessionStorage.getItem(`autotag_${projectId}_extension_id`)) {
          storeExtensionId(status.extension_id)
        }
        
        // Check if process is complete
        if (status.status === 'completed') {
          setIsProcessRunning(false)
          setProcessSuccess(true)
          setShowCTAs(true)
          
          // Add completion log
          setLogs(prev => [...prev, {
            timestamp: new Date().toISOString(),
            level: "success",
            message: "🎉 Auto-Tag process completed successfully!"
          }])
          
          // Don't clear session storage data for property_id and extension_id as they may be needed later
          // Only clear temporary process data
          sessionStorage.removeItem(`autotag_${projectId}_config_id`)
          sessionStorage.removeItem(`autotag_${projectId}_access_token`)
          sessionStorage.removeItem(`autotag_${projectId}_client_id`)
          sessionStorage.removeItem(`autotag_${projectId}_org_id`)
          
          // Stop polling
          if (statusPollingRef.current) {
            clearInterval(statusPollingRef.current)
          }
          
          toast({
            title: "Success",
            description: "Auto-Tag process completed successfully!",
            variant: "default",
          })
        } else if (status.status === 'failed') {
          setIsProcessRunning(false)
          setProcessSuccess(false)
          setShowCTAs(true)
          
          // Add failure log
          setLogs(prev => [...prev, {
            timestamp: new Date().toISOString(),
            level: "error",
            message: "❌ Auto-Tag process failed"
          }])
          
          // Stop polling
          if (statusPollingRef.current) {
            clearInterval(statusPollingRef.current)
          }
          
          toast({
            title: "Error",
            description: "Auto-Tag process failed",
            variant: "destructive",
          })
        }
      } catch (error) {
        console.error("Error polling for status:", error)
        
        // Add polling error log
        setLogs(prev => [...prev, {
          timestamp: new Date().toISOString(),
          level: "warning",
          message: "Status polling error - retrying..."
        }])
      }
    }, 2000)
  }

  const handleRerun = () => {
    if (autotagId) {
      startProcess(autotagId)
    }
  }

  const handleDownloadData = () => {
    // Get session storage data
    const propertyId = sessionStorage.getItem(`autotag_${projectId}_property_id`)
    const clientId = sessionStorage.getItem(`autotag_${projectId}_client_id`)
    const orgId = sessionStorage.getItem(`autotag_${projectId}_org_id`)
    
    const configData = {
      project_id: projectId,
      property_id: propertyId,
      client_id: clientId,
      organization_id: orgId,
      timestamp: new Date().toISOString(),
      logs: logs
    }
    
    // Create and download JSON file
    const dataStr = JSON.stringify(configData, null, 2)
    const dataUri = 'data:application/json;charset=utf-8,'+ encodeURIComponent(dataStr)
    
    const exportFileDefaultName = `autotag-config-${projectId}-${new Date().toISOString().split('T')[0]}.json`
    
    const linkElement = document.createElement('a')
    linkElement.setAttribute('href', dataUri)
    linkElement.setAttribute('download', exportFileDefaultName)
    linkElement.click()
    
    toast({
      title: "Success",
      description: "Auto-Tag configuration data downloaded",
    })
  }

  const renderStep = (step: { name: string; completed: boolean }, index: number) => (
    <div key={index} className="flex items-center space-x-3">
      <div className={cn(
        "w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium",
        step.completed
          ? "bg-green-500 text-white"
          : isProcessRunning && index === processSteps.findIndex(s => !s.completed)
          ? "bg-blue-500 text-white animate-pulse"
          : "bg-gray-200 text-gray-600"
      )}>
        {step.completed ? (
          <CheckCircle className="w-4 h-4" />
        ) : (
          index + 1
        )}
      </div>
      <span className={cn(
        "text-sm",
        step.completed ? "text-green-700 font-medium" : "text-gray-600"
      )}>
        {step.name}
      </span>
    </div>
  )

  const LogEntry = ({ log }: { log: { timestamp: string, level: string, message: string } }) => {
    const levelColors = {
      info: "text-blue-600",
      success: "text-green-600",
      warning: "text-yellow-600",
      error: "text-red-600"
    }
    
    return (
      <div className="text-sm font-mono border-b border-gray-100 pb-2 mb-2 last:border-0 last:pb-0 last:mb-0">
        <span className="text-gray-500">
          [{new Date(log.timestamp).toLocaleTimeString()}]
        </span>
        <span className={cn("ml-2 font-medium", levelColors[log.level as keyof typeof levelColors] || "text-gray-600")}>
          [{log.level.toUpperCase()}]
        </span>
        <span className="ml-2">{log.message}</span>
      </div>
    )
  }

  if (loadingProject) {
    return (
      <div className="container mx-auto p-6">
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-gray-900"></div>
        </div>
      </div>
    )
  }

  if (projectError) {
    return (
      <div className="container mx-auto p-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-red-600">Error</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-gray-600 mb-4">{projectError}</p>
            <div className="flex space-x-2">
              <Button variant="outline" onClick={() => router.back()}>
                <ArrowLeft className="w-4 h-4 mr-2" />
                Go Back
              </Button>
              <Link href={`/auto-tag/configure/${projectId}`}>
                <Button>
                  Configure Auto-Tag
                </Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Auto-Tag Process</h1>
          <p className="text-muted-foreground">
            {project?.name || `Project ${projectId}`} • Monitor and manage your Auto-Tag configuration
          </p>
        </div>
        <Button variant="outline" onClick={() => router.back()}>
          <ArrowLeft className="w-4 h-4 mr-2" />
          Back
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {/* Process Status */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                Process Status
                {processSuccess === true && <CheckCircle className="w-5 h-5 text-green-500" />}
                {processSuccess === false && <XCircle className="w-5 h-5 text-red-500" />}
              </CardTitle>
              {showCTAs && (
                <div className="flex space-x-2">
                  {autotagId && (
                    <TooltipProvider>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={handleRerun}
                            disabled={isProcessRunning}
                          >
                            <RotateCcw className="w-4 h-4" />
                          </Button>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>Rerun process</p>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                  )}
                  {!isProcessRunning && autotagId && (
                    <Button
                      size="sm"
                      onClick={() => startProcess(autotagId)}
                    >
                      <Play className="w-4 h-4 mr-2" />
                      Start
                    </Button>
                  )}
                </div>
              )}
            </div>
            <CardDescription>
              {isProcessRunning 
                ? "Auto-Tag process is currently running..." 
                : processSuccess === true 
                ? "Process completed successfully"
                : processSuccess === false
                ? "Process failed"
                : "Ready to start Auto-Tag process"
              }
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <div className="flex justify-between text-sm mb-2">
                <span>Progress</span>
                <span>{progress}%</span>
              </div>
              <Progress value={progress} className="w-full" />
            </div>
            
            <div className="space-y-3">
              {processSteps.map((step, index) => renderStep(step, index))}
            </div>
          </CardContent>
        </Card>

        {/* Process Logs */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Process Logs</CardTitle>
              <Button 
                size="sm" 
                variant="outline"
                onClick={handleDownloadData}
              >
                <Copy className="w-4 h-4 mr-2" />
                Download
              </Button>
            </div>
            <CardDescription>
              Real-time logs from the Auto-Tag configuration process
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="max-h-80 overflow-y-auto bg-gray-50 p-4 rounded-md">
              {logs.length === 0 ? (
                <div className="text-gray-500 text-sm text-center py-4">
                  No logs available yet
                </div>
              ) : (
                <div className="space-y-1">
                  {logs.map((log, index) => (
                    <LogEntry key={index} log={log} />
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Action buttons when process is complete */}
      {processSuccess === true && (
        <Card>
          <CardHeader>
            <CardTitle className="text-green-600">Process Completed Successfully! 🎉</CardTitle>
            <CardDescription>
              Your Auto-Tag configuration has been set up successfully. You can now proceed with the next steps.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex space-x-4">
              <Link href={`/xdr/goals/${projectId}`}>
                <Button>
                  Continue to XDR Goals
                  <ArrowLeft className="w-4 h-4 ml-2 rotate-180" />
                </Button>
              </Link>
              <Button variant="outline" onClick={handleDownloadData}>
                <Copy className="w-4 h-4 mr-2" />
                Download Configuration
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}