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
    { name: "Data Element Created", completed: false },
    { name: "Extension Created", completed: false },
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
          
          // Fetch autotag configuration
          try {
            const autotagConfig = await getAutotagByProject(projectId)
            if (autotagConfig) {
              setAutotagId(autotagConfig.id)
              // Check if there's a stored property ID and token from the configuration step
              const storedPropertyId = localStorage.getItem(`autotag_${projectId}_property_id`)
              const storedToken = localStorage.getItem(`autotag_${projectId}_access_token`)
              
              if (storedPropertyId && storedToken) {
                console.log("Found stored credentials, starting process automatically...")
                // Start the process automatically if we have the property ID and token
                setTimeout(() => {
                  startProcess(autotagConfig.id)
                }, 500)
              } else {
                setShowCTAs(true) // Show start button if we don't have stored credentials
              }
            } else {
              setProjectError("No Auto-Tag configuration found for this project.")
            }
          } catch (autotagError) {
            console.error("Error fetching autotag config:", autotagError)
            setProjectError("Failed to load Auto-Tag configuration.")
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
    
    setLogs([])
    setIsProcessRunning(true)
    setShowCTAs(false)
    setProcessSuccess(null)
    setProgress(0)
    setProcessSteps([
      { name: "Property Created", completed: false },
      { name: "Data Element Created", completed: false },
      { name: "Extension Created", completed: false },
      { name: "Rules Created", completed: false },
    ])

    try {
      // Start the autotag process
      await startAutotagProcess(id)
      
      // Start polling for status updates
      startStatusPolling(id)
    } catch (error) {
      console.error("Error starting autotag process:", error)
      setIsProcessRunning(false)
      setProcessSuccess(false)
      setShowCTAs(true)
      toast({
        title: "Error",
        description: "Failed to start Auto-Tag process",
        variant: "destructive",
      })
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
        setLogs(status.logs)
        
        // Update process steps
        setProcessSteps([
          { name: "Property Created", completed: status.steps.property_created },
          { name: "Data Element Created", completed: status.steps.data_element_created },
          { name: "Extension Created", completed: status.steps.extension_created },
          { name: "Rules Created", completed: status.steps.rules_created },
        ])
        
        // Check if process is complete
        if (status.status === 'completed') {
          setIsProcessRunning(false)
          setProcessSuccess(true)
          setShowCTAs(true)
          
          // Stop polling
          if (statusPollingRef.current) {
            clearInterval(statusPollingRef.current)
          }
        } else if (status.status === 'failed') {
          setIsProcessRunning(false)
          setProcessSuccess(false)
          setShowCTAs(true)
          
          // Stop polling
          if (statusPollingRef.current) {
            clearInterval(statusPollingRef.current)
          }
        }
      } catch (error) {
        console.error("Error polling for status:", error)
      }
    }, 2000)
  }

  const handleRerun = () => {
    if (autotagId) {
      startProcess(autotagId)
    }
  }

  const handleDownloadData = () => {
    toast({
      title: "Info",
      description: "Downloading Auto-Tag configuration data...",
    })
    // In a real app, trigger a server action to generate and download data
  }

  const handleShowDebugInfo = () => {
    toast({
      title: "Debug Info",
      description: "Check the browser console for detailed debug information",
    })
    console.log("Auto-Tag Debug Info:", {
      projectId,
      autotagId,
      processSteps,
      logs
    })
  }

  if (loadingProject) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p>Loading project details...</p>
      </div>
    )
  }

  if (projectError) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p className="text-red-500">{projectError}</p>
      </div>
    )
  }

  if (!project) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p>Project data is unavailable.</p>
      </div>
    )
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <Link href="/auto-tag">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Auto-Tag Dashboard
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">Auto-Tag Process: {project.name}</h2>
      </div>

      {isProcessRunning || logs.length > 0 ? (
        // Display logs and process status side-by-side while running
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
          {/* Left Side: Log Data */}
          <Card className="flex flex-col">
            <CardHeader>
              <CardTitle>Auto-Tag Log Data</CardTitle>
              <CardDescription>Real-time output from the Auto-Tag configuration process.</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md">
              {logs.length === 0 && isProcessRunning && <p className="text-muted-foreground">Starting process...</p>}
              {logs.map((log, index) => (
                <p key={index} className={cn(
                  "whitespace-pre-wrap",
                  log.level === "ERROR" && "text-red-500",
                  log.level === "WARNING" && "text-amber-500",
                  log.level === "SUCCESS" && "text-green-500"
                )}>
                  [{log.timestamp}] {log.level}: {log.message}
                </p>
              ))}
            </CardContent>
          </Card>

          {/* Right Side: Process Summary / Status */}
          <Card className="flex flex-col border-none shadow-none">
            <CardHeader>
              <CardTitle>Process Status</CardTitle>
              <CardDescription>Current progress and outcome of the Auto-Tag process.</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 space-y-8 flex flex-col justify-center">
              <div className="space-y-2">
                <div className="flex justify-between">
                  <span>Auto-Tagging in progress...</span>
                  <span>{progress}% Complete</span>
                </div>
                <Progress value={progress} className="h-2" />
              </div>

              <div className="space-y-4">
                {processSteps.map((step, index) => (
                  <div key={index} className="flex items-center">
                    {step.completed ? (
                      <CheckCircle className="h-5 w-5 text-green-500 mr-2" />
                    ) : (
                      <div className={cn(
                        "h-5 w-5 rounded-full mr-2",
                        isProcessRunning ? "bg-blue-200" : "bg-gray-200"
                      )} />
                    )}
                    <span>{step.name}</span>
                  </div>
                ))}
              </div>

              {/* Show CTAs when process completes */}
              {showCTAs && (
                <div className="space-y-4 pt-4">
                  {processSuccess === true && (
                    <div className="bg-green-50 p-4 rounded-md border border-green-200 flex items-start">
                      <CheckCircle className="h-5 w-5 text-green-500 mr-2 mt-0.5 flex-shrink-0" />
                      <div>
                        <p className="font-medium text-green-800">Auto-Tag Process Completed Successfully</p>
                        <p className="text-sm text-green-600 mt-1">
                          Your Adobe Launch property has been configured with all necessary tags, data elements, and rules.
                        </p>
                      </div>
                    </div>
                  )}

                  {processSuccess === false && (
                    <div className="bg-red-50 p-4 rounded-md border border-red-200 flex items-start">
                      <XCircle className="h-5 w-5 text-red-500 mr-2 mt-0.5 flex-shrink-0" />
                      <div>
                        <p className="font-medium text-red-800">Auto-Tag Process Encountered Issues</p>
                        <p className="text-sm text-red-600 mt-1">
                          There were some problems during the Auto-Tag configuration. Please check the logs for details.
                        </p>
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <Button onClick={handleRerun} variant="outline" size="sm">
                      <RotateCcw className="mr-2 h-4 w-4" />
                      Re-run Process
                    </Button>
                    <Button onClick={handleDownloadData} variant="outline" size="sm">
                      <Copy className="mr-2 h-4 w-4" />
                      Download Configuration
                    </Button>
                    <Button onClick={handleShowDebugInfo} variant="outline" size="sm">
                      <Info className="mr-2 h-4 w-4" />
                      Debug Info
                    </Button>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : (
        // Show start button if process hasn't started yet
        <Card>
          <CardHeader>
            <CardTitle>Start Auto-Tag Process</CardTitle>
            <CardDescription>
              Configure Adobe Launch tags, data elements, and rules automatically based on your project settings.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={() => autotagId && startProcess(autotagId)} disabled={!autotagId}>
              <Play className="mr-2 h-4 w-4" />
              Start Auto-Tag Process
            </Button>
            {!autotagId && (
              <p className="text-sm text-red-500 mt-2">
                No Auto-Tag configuration found. Please configure Auto-Tag first.
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
