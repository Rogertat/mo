"use client"

import { useEffect, useState, useRef } from "react"
import { useParams, useRouter } from "next/navigation"
import { getProjectById, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress" // Import Progress component
import { Copy, Info, RotateCcw, Play, CheckCircle, XCircle, ArrowLeft } from "lucide-react" // Keep existing, add Copy
import { Switch } from "@/components/ui/switch" // Add Switch
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip" // Add Tooltip components
import Link from "next/link"
import { cn } from "@/lib/utils"
import { Label } from "@/components/ui/label"

export default function AutoTagProcessPage() {
  const params = useParams()
  const router = useRouter()
  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)

  const [logs, setLogs] = useState<string[]>([])
  const [isProcessRunning, setIsProcessRunning] = useState(false)
  const [showCTAs, setShowCTAs] = useState(false)
  const [processSuccess, setProcessSuccess] = useState<boolean | null>(null) // null, true, or false
  const [progress, setProgress] = useState(0)
  const [processSteps, setProcessSteps] = useState([
    { name: "Property Created", completed: false },
    { name: "Data Element Created", completed: false },
    { name: "Extension Created", completed: false },
    { name: "Rules Created", completed: false },
  ])

  const logIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const processTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const progressIntervalRef = useRef<NodeJS.Timeout | null>(null)

  const PROCESS_DURATION_SECONDS = 10

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoadingProject(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          startProcess() // Automatically start the process when project loads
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
      fetchProject()
    }

    return () => {
      // Cleanup on unmount
      if (logIntervalRef.current) clearInterval(logIntervalRef.current)
      if (processTimeoutRef.current) clearTimeout(processTimeoutRef.current)
      if (progressIntervalRef.current) clearInterval(progressIntervalRef.current)
    }
  }, [projectId])

  const startProcess = () => {
    setLogs([])
    setIsProcessRunning(true)
    setShowCTAs(false)
    setProcessSuccess(null)
    setProgress(0)
    setProcessSteps([
      // Reset steps
      { name: "Property Created", completed: false },
      { name: "Data Element Created", completed: false },
      { name: "Extension Created", completed: false },
      { name: "Rules Created", completed: false },
    ])

    const startTime = Date.now()

    // Simulate log generation
    let logCount = 0
    logIntervalRef.current = setInterval(() => {
      logCount++
      const timestamp = new Date().toLocaleTimeString()
      let message = ""
      if (logCount <= 5) {
        message = `[${timestamp}] INFO: Initializing Auto-Tag for ${project?.name || "project"}...`
      } else if (logCount <= 10) {
        message = `[${timestamp}] DEBUG: Analyzing website structure for ${project?.domain || "example.com"}...`
      } else if (logCount <= 15) {
        message = `[${timestamp}] SUCCESS: Identified 5 key elements for tagging.`
      } else if (logCount <= 20) {
        message = `[${timestamp}] INFO: Generating tag configuration based on XDR goals.`
      } else if (logCount <= 25) {
        message = `[${timestamp}] WARNING: Some custom dimensions require manual review.`
      } else if (logCount <= 30) {
        message = `[${timestamp}] INFO: Preparing deployment package.`
      } else {
        message = `[${timestamp}] INFO: Auto-Tag process nearing completion.`
      }
      setLogs((prevLogs) => [...prevLogs, message])
    }, 300) // Add a log every 0.3 seconds

    // Simulate progress
    progressIntervalRef.current = setInterval(() => {
      const elapsed = Date.now() - startTime
      const calculatedProgress = Math.min(100, Math.floor((elapsed / (PROCESS_DURATION_SECONDS * 1000)) * 100))
      setProgress(calculatedProgress)
    }, 100) // Update progress every 0.1 seconds

    // Simulate step completion at intervals
    setTimeout(
      () => {
        setProcessSteps((prev) => prev.map((step, i) => (i === 0 ? { ...step, completed: true } : step)))
      },
      PROCESS_DURATION_SECONDS * 1000 * 0.2,
    ) // Property Created after 20%
    setTimeout(
      () => {
        setProcessSteps((prev) => prev.map((step, i) => (i === 1 ? { ...step, completed: true } : step)))
      },
      PROCESS_DURATION_SECONDS * 1000 * 0.4,
    ) // Data Element Created after 40%
    setTimeout(
      () => {
        setProcessSteps((prev) => prev.map((step, i) => (i === 2 ? { ...step, completed: true } : step)))
      },
      PROCESS_DURATION_SECONDS * 1000 * 0.6,
    ) // Extension Created after 60%
    setTimeout(
      () => {
        setProcessSteps((prev) => prev.map((step, i) => (i === 3 ? { ...step, completed: true } : step)))
      },
      PROCESS_DURATION_SECONDS * 1000 * 0.8,
    ) // Rules Created after 80%

    // End process after PROCESS_DURATION_SECONDS
    processTimeoutRef.current = setTimeout(() => {
      if (logIntervalRef.current) clearInterval(logIntervalRef.current)
      if (progressIntervalRef.current) clearInterval(progressIntervalRef.current)
      setIsProcessRunning(false)
      setShowCTAs(true)

      // Simulate success or error randomly
      const success = Math.random() > 0.3 // 70% chance of success
      setProcessSuccess(success)

      if (success) {
        setLogs((prevLogs) => [
          ...prevLogs,
          `[${new Date().toLocaleTimeString()}] SUCCESS: Auto-Tag configuration created and deployed.`,
        ])
      } else {
        setLogs((prevLogs) => [
          ...prevLogs,
          `[${new Date().toLocaleTimeString()}] ERROR: Auto-Tag process encountered issues. Please check debug info.`,
        ])
      }
    }, PROCESS_DURATION_SECONDS * 1000)
  }

  const handleRerun = () => {
    startProcess()
  }

  const handleDownloadData = () => {
    alert("Downloading Auto-Tag configuration data...")
    // In a real app, trigger a server action to generate and download data
  }

  const handleShowDebugInfo = () => {
    alert(
      `Debug Info for ${project?.name || "Project"} Auto-Tag:\n\n` +
        `Errors: 3\n` +
        `Warnings: 1\n` +
        `Details: Missing required data layer variables for some events. Check console logs for more details.`,
    )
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

      {isProcessRunning ? (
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
                <p key={index} className="whitespace-pre-wrap">
                  {log}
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
            <CardContent className="flex-1 flex flex-col items-center justify-center p-4">
              <div className="w-full space-y-4 text-center">
                <p className="text-lg font-medium">Auto-Tagging in progress...</p>
                <Progress value={progress} className="w-full" />
                <p className="text-sm text-muted-foreground">{progress}% Complete</p>
                <div className="mt-4 space-y-2 text-left">
                  {processSteps.map((step, index) => (
                    <div key={index} className="flex items-center gap-2">
                      {step.completed ? (
                        <CheckCircle className="h-5 w-5 text-green-500" />
                      ) : (
                        <div className="h-5 w-5 rounded-full border border-muted-foreground" />
                      )}
                      <span className={cn("text-base", step.completed ? "text-foreground" : "text-muted-foreground")}>
                        {step.name}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : (
        // Display only success/error message and install instructions when not running
        <div className="flex flex-col items-center justify-center space-y-6 py-8">
          {processSuccess === true && (
            <>
              <CheckCircle className="h-16 w-16 text-green-500 mx-auto" />
              <p className="text-xl font-semibold text-green-600">Auto-Tag Successfully Deployed</p>
              <div className="text-muted-foreground mt-2">
                <p>100 Data Elements Created</p>
                <p>50 Rules Created</p>
              </div>

              {/* Web Install Instructions Card */}
              <Card className="w-full max-w-3xl">
                <CardHeader>
                  <CardTitle>Web Install Instructions</CardTitle>
                </CardHeader>
                <CardContent className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <p className="text-sm text-muted-foreground">Environment</p>
                      <p className="font-medium">Development</p>
                    </div>
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm text-muted-foreground">Environment ID</p>
                        <p className="font-medium">EN8e58983700f644e19bea25be6545ec55</p>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => navigator.clipboard.writeText("EN8e58983700f644e19bea25be6545ec55")}
                        className="ml-2"
                      >
                        <Copy className="h-4 w-4" />
                        <span className="sr-only">Copy Environment ID</span>
                      </Button>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center gap-2">
                      <Label htmlFor="load-async">Load Library Asynchronously</Label>
                      <TooltipProvider>
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <Info className="h-4 w-4 text-muted-foreground" />
                          </TooltipTrigger>
                          <TooltipContent>
                            <p>Loading the library asynchronously can improve page load performance.</p>
                          </TooltipContent>
                        </Tooltip>
                      </TooltipProvider>
                      <Switch id="load-async" defaultChecked />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-sm text-muted-foreground">
                      Paste this code inside the {"<head>"} tag of your document.
                    </p>
                    <p className="text-sm font-medium">Standard</p>
                    <div className="relative rounded-md bg-muted p-4 font-mono text-sm">
                      <pre className="overflow-x-auto pr-10">
                        <code>
                          {
                            '<script src="https://assets.adobedtm.com/4fa03d1212c6/32316ae27fda/launch-48437b7e5..."></script>'
                          }
                        </code>
                      </pre>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() =>
                          navigator.clipboard.writeText(
                            '<script src="https://assets.adobedtm.com/4fa03d1212c6/32316ae27fda/launch-48437b7e5..."></script>',
                          )
                        }
                        className="absolute right-2 top-2"
                      >
                        <Copy className="h-4 w-4" />
                        <span className="sr-only">Copy code snippet</span>
                      </Button>
                    </div>
                  </div>

                  <div className="text-sm text-muted-foreground">
                    <p>
                      After installing the embed code and deploying your changes, you can validate your implementation
                      using the Adobe Experience Cloud Debugger extension.
                    </p>
                    <ul className="list-disc list-inside mt-2">
                      <li>
                        <a href="#" className="text-primary hover:underline">
                          Chrome Extension
                        </a>
                      </li>
                      <li>
                        <a href="#" className="text-primary hover:underline">
                          Firefox Extension
                        </a>
                      </li>
                    </ul>
                  </div>
                </CardContent>
              </Card>
            </>
          )}
          {processSuccess === false && (
            <>
              <XCircle className="h-16 w-16 text-red-500 mx-auto" />
              <p className="text-xl font-semibold text-red-600">Process Completed with Errors!</p>
              <p className="text-muted-foreground">Review logs and debug info for details.</p>
            </>
          )}
          {processSuccess === null && (
            <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
              <Play className="h-8 w-8 mb-2" />
              <p>Process not started. Click "Rerun" to begin.</p>
            </div>
          )}
        </div>
      )}

      {/* Action CTAs */}
      <div className="flex justify-end space-x-2 mt-4">
        {showCTAs && (
          <>
            {processSuccess === false && (
              <Button variant="outline" onClick={handleShowDebugInfo}>
                <Info className="mr-2 h-4 w-4" />
                Show Debug Info
              </Button>
            )}
            <Button onClick={handleRerun}>
              {" "}
              {/* Moved outside conditional to always show when process is done */}
              <RotateCcw className="mr-2 h-4 w-4" />
              Rerun
            </Button>
          </>
        )}
      </div>
    </div>
  )
}
