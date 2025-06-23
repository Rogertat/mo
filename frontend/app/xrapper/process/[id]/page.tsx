"use client"

import { useEffect, useState, useRef } from "react"
import { useParams, useRouter } from "next/navigation"
import { getProjectById, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ArrowLeft, Download, Info, RotateCcw, Play, CheckCircle, XCircle } from "lucide-react"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

export default function XrapperProcessPage() {
  const params = useParams()
  const router = useRouter()
  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)

  const [logs, setLogs] = useState<string[]>([])
  const [isProcessRunning, setIsProcessRunning] = useState(false)
  const [showCTAs, setShowCTAs] = useState(false)
  const [liveViewCountdown, setLiveViewCountdown] = useState(0)

  const logIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const processTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const countdownIntervalRef = useRef<NodeJS.Timeout | null>(null)

  const LIVE_VIEW_DURATION_SECONDS = 15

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
      if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
    }
  }, [projectId])

  const startProcess = () => {
    setLogs([])
    setIsProcessRunning(true)
    setShowCTAs(false)
    setLiveViewCountdown(LIVE_VIEW_DURATION_SECONDS)

    // Simulate log generation
    let logCount = 0
    logIntervalRef.current = setInterval(() => {
      logCount++
      const timestamp = new Date().toLocaleTimeString()
      let message = ""
      if (logCount <= 5) {
        message = `[${timestamp}] INFO: Initializing Xrapper for ${project?.name || "project"}...`
      } else if (logCount <= 10) {
        message = `[${timestamp}] DEBUG: Fetching data from ${project?.domain || "example.com"}...`
      } else if (logCount <= 15) {
        message = `[${timestamp}] SUCCESS: Validating tag 'page_view' - OK.`
      } else if (logCount <= 20) {
        message = `[${timestamp}] WARNING: Tag 'form_submit' missing optional parameter 'campaign_id'.`
      } else if (logCount <= 25) {
        message = `[${timestamp}] INFO: Analyzing user flow on ${project?.platform || "web"} platform.`
      } else if (logCount <= 30) {
        message = `[${timestamp}] SUCCESS: All critical tags validated.`
      } else {
        message = `[${timestamp}] INFO: Process nearing completion.`
      }
      setLogs((prevLogs) => [...prevLogs, message])
    }, 500) // Add a log every 0.5 seconds

    // Simulate live view countdown
    countdownIntervalRef.current = setInterval(() => {
      setLiveViewCountdown((prev) => {
        if (prev <= 1) {
          if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
          return 0
        }
        return prev - 1
      })
    }, 1000)

    // End process after LIVE_VIEW_DURATION_SECONDS
    processTimeoutRef.current = setTimeout(() => {
      if (logIntervalRef.current) clearInterval(logIntervalRef.current)
      if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
      setIsProcessRunning(false)
      setShowCTAs(true)
      setLogs((prevLogs) => [...prevLogs, `[${new Date().toLocaleTimeString()}] INFO: Xrapper process completed.`])

      // Simulate validation results
      const success = Math.random() > 0.2 // 80% chance of success
      const breakdown = [
        { tag: "page_view", expected: 100, actual: 100 },
        { tag: "product_view", expected: 50, actual: success ? 50 : 45 }, // Simulate failure
        { tag: "add_to_cart", expected: 20, actual: success ? 20 : 18 },
        { tag: "purchase", expected: 5, actual: success ? 5 : 3 },
      ]
      const overallStatus = success ? "Validated" : "Issue"
      const errorLogs = success ? [] : ["Product view tag mismatch.", "Purchase tag missing data."]
      const logCount = logs.length + 1 // Total logs including completion message

      setProject((prevProject) => {
        if (!prevProject) return null
        return {
          ...prevProject,
          status: overallStatus, // Update project status
          validationResults: {
            overallStatus,
            logCount,
            errorLogs,
            breakdown,
          },
        }
      })
    }, LIVE_VIEW_DURATION_SECONDS * 1000)
  }

  const handleRerun = () => {
    startProcess()
  }

  const handleDownloadData = () => {
    alert("Downloading Xrapper data...")
    // In a real app, trigger a server action to generate and download data
  }

  const handleShowDebugInfo = () => {
    alert(
      `Debug Info for ${project?.name || "Project"}:\n\n` +
        `Correct Fields: 15\n` +
        `Incorrect Fields: 2\n` +
        `Triggered CTAs: 5\n` +
        `Diagnostics: All core services online. Minor warnings present.`,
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
        <Link href="/xrapper">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Xrapper Dashboard
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">Xrapper Process: {project.name}</h2>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
        {/* Left Side: Log Data */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Xrapper Log Data</CardTitle>
            <CardDescription>Real-time output from the Xrapper validation process.</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md">
            {logs.length === 0 && isProcessRunning && <p className="text-muted-foreground">Starting process...</p>}
            {logs.map((log, index) => (
              <p key={index} className="whitespace-pre-wrap">
                {log}
              </p>
            ))}
            {!isProcessRunning && logs.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Click "Rerun" to start the Xrapper process.</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right Side: Live Website View */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Live Website View</CardTitle>
            <CardDescription>
              {isProcessRunning
                ? `Simulating user journey on ${project.domain} (${liveViewCountdown}s remaining)`
                : `Live view of ${project.domain}`}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 p-0 overflow-hidden relative">
            {isProcessRunning ? (
              <iframe
                src={project.domain || "https://example.com"} // Fallback to example.com
                title="Live Website View"
                className="w-full h-full border-0"
                sandbox="allow-scripts allow-same-origin allow-popups allow-forms" // Basic sandbox for security
              />
            ) : (
              // New content for when process is complete
              <div className="flex flex-col items-center justify-center space-y-6 py-8">
                {project.validationResults && (
                  <Card className="w-full max-w-4xl">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        {project.validationResults.overallStatus === "Validated" ? (
                          <CheckCircle className="h-6 w-6 text-green-500" />
                        ) : (
                          <XCircle className="h-6 w-6 text-red-500" />
                        )}
                        Detailed Validation Report
                      </CardTitle>
                      <CardDescription>
                        Overall Status:{" "}
                        <Badge
                          className={
                            project.validationResults.overallStatus === "Validated"
                              ? "bg-green-100 text-green-800"
                              : "bg-red-100 text-red-800"
                          }
                        >
                          {project.validationResults.overallStatus}
                        </Badge>
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <p className="text-sm text-muted-foreground">Total Logs</p>
                          <p className="font-medium">{project.validationResults.logCount}</p>
                        </div>
                        <div>
                          <p className="text-sm text-muted-foreground">Errors Found</p>
                          <p className="font-medium text-red-600">{project.validationResults.errorLogs.length}</p>
                        </div>
                      </div>

                      {project.validationResults.errorLogs.length > 0 && (
                        <div className="space-y-2">
                          <p className="text-sm text-muted-foreground">Error Details:</p>
                          <ul className="list-disc list-inside text-sm text-red-600">
                            {project.validationResults.errorLogs.map((log, index) => (
                              <li key={index}>{log}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <h4 className="text-lg font-semibold mt-4">Tag Validation Breakdown:</h4>
                      <div className="rounded-md border">
                        <Table>
                          <TableHeader>
                            <TableRow>
                              <TableHead>Tag Name</TableHead>
                              <TableHead>Expected Events</TableHead>
                              <TableHead>Actual Events</TableHead>
                              <TableHead>Status</TableHead>
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {project.validationResults.breakdown.map((item, index) => (
                              <TableRow key={index}>
                                <TableCell className="font-medium">{item.tag}</TableCell>
                                <TableCell>{item.expected}</TableCell>
                                <TableCell>{item.actual}</TableCell>
                                <TableCell>
                                  {item.expected === item.actual ? (
                                    <CheckCircle className="h-5 w-5 text-green-500" />
                                  ) : (
                                    <XCircle className="h-5 w-5 text-red-500" />
                                  )}
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      </div>
                    </CardContent>
                  </Card>
                )}
                {!project.validationResults && (
                  <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                    <Play className="h-8 w-8 mb-2" />
                    <p>Process not started. Click "Rerun" to begin.</p>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Action CTAs */}
      <div className="flex justify-end space-x-2 mt-4">
        {showCTAs && (
          <>
            <Button variant="outline" onClick={handleDownloadData}>
              <Download className="mr-2 h-4 w-4" />
              Download Data
            </Button>
            <Button variant="outline" onClick={handleShowDebugInfo}>
              <Info className="mr-2 h-4 w-4" />
              Show Debug Info
            </Button>
            <Button onClick={handleRerun}>
              <RotateCcw className="mr-2 h-4 w-4" />
              Rerun
            </Button>
          </>
        )}
      </div>
    </div>
  )
}
