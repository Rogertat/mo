"use client"

import { useEffect, useState, useRef } from "react"
import { useParams } from "next/navigation"
import { getProjectById, type Project, updateProjectStatus } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ArrowLeft, Play, CheckCircle, XCircle } from "lucide-react"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { AnalyticsApi, type AnalyticsResults, type AnalyticsLogs } from "@/lib/api/analytics-api"
import { ValidationApi } from "@/lib/api/validation-api"

export default function XrapperProcessPage() {
  const params = useParams()

  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)

  // Analytics API state
  const [jobResults, setJobResults] = useState<AnalyticsResults | null>(null)
  const [jobLogs, setJobLogs] = useState<AnalyticsLogs | null>(null)
  const [logs, setLogs] = useState<string[]>([])
  const [isProcessRunning, setIsProcessRunning] = useState(false)

  const statusIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const logsIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const countdownIntervalRef = useRef<NodeJS.Timeout | null>(null)

  const LIVE_VIEW_DURATION_SECONDS = 25 // Increased for real analytics testing

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoadingProject(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          await fetchLogsAndResults()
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
    if (projectId) fetchProject()
  }, [projectId])

  const fetchLogsAndResults = async () => {
    setIsProcessRunning(true)
    try {
      // Fetch logs
      const logsResponse = await ValidationApi.getLogs()
      setLogs(logsResponse.logs || [])
      // Fetch results
      setIsProcessRunning(false)
    } catch (error) {
      setIsProcessRunning(false)
      setLogs([])
      console.error('Failed to fetch logs/results:', error)
    }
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
        <h2 className="text-3xl font-bold tracking-tight">Analytics Test: {project.name}</h2>
        {/* jobId && (
          <Badge variant="outline" className="ml-auto">
            Job ID: {jobId.substring(0, 8)}...
          </Badge>
        ) */}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
        {/* Left Side: Log Data */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Analytics Test Logs</CardTitle>
            <CardDescription>
              Real-time output from the analytics validation process
              {jobLogs && ` (${jobLogs.total_logs} logs)`}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md">
            {logs.length === 0 && isProcessRunning && <p className="text-muted-foreground">Starting analytics test...</p>}
            {logs.map((log, index) => (
              <p key={`log-${index}-${log.slice(0, 20)}`} className="whitespace-pre-wrap mb-1">
                {log}
              </p>
            ))}
            {!isProcessRunning && logs.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Click "Rerun" to start the analytics test.</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right Side: Live Website View */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Analytics Test Preview</CardTitle>
            <CardDescription>
              {(() => {
                if (isProcessRunning) {
                  return `Testing analytics on demo website (${LIVE_VIEW_DURATION_SECONDS}s remaining)`;
                }
                if (jobResults) {
                  return `Analytics test completed - View results below`;
                }
                return `Analytics test preview`;
              })()}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 p-0 overflow-hidden relative">
            {isProcessRunning ? (
              <iframe
                src="https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html"
                title="Analytics Test Preview"
                className="w-full h-full border-0"
                sandbox="allow-scripts allow-same-origin allow-popups allow-forms"
              />
            ) : (
              // Results view when process is complete
              <div className="flex flex-col items-center justify-center space-y-6 py-8 max-h-full overflow-y-auto">
                {jobResults && (
                  <Card className="w-full max-w-4xl">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        {jobResults.summary.total_errors === 0 ? (
                          <CheckCircle className="h-6 w-6 text-green-500" />
                        ) : (
                          <XCircle className="h-6 w-6 text-red-500" />
                        )}
                        Analytics Validation Report
                      </CardTitle>
                      <CardDescription>
                        Overall Status:{" "}
                        <Badge
                          className={
                            jobResults.summary.total_errors === 0
                              ? "bg-green-100 text-green-800"
                              : "bg-red-100 text-red-800"
                          }
                        >
                          {jobResults.summary.total_errors === 0 ? "Validated" : "Issues Found"}
                        </Badge>
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <p className="text-sm text-muted-foreground">Pages Tested</p>
                          <p className="font-medium">{jobResults.summary.total_pages_tested}</p>
                        </div>
                        <div>
                          <p className="text-sm text-muted-foreground">Total Errors</p>
                          <p className="font-medium text-red-600">{jobResults.summary.total_errors}</p>
                        </div>
                      </div>

                      {jobResults.summary.total_errors > 0 && (
                        <div className="space-y-2">
                          <p className="text-sm text-muted-foreground">Error Details:</p>
                          <div className="max-h-32 overflow-y-auto">
                            {Object.entries(jobResults.validation_errors).map(([url, errors]) => (
                              <div key={url} className="mb-2">
                                <p className="text-xs text-muted-foreground truncate">{url}</p>
                                <ul className="list-disc list-inside text-sm text-red-600 ml-2">
                                  {errors.map((error, index) => (
                                    <li key={`error-${index}-${error.issue.slice(0, 20)}`}>{error.issue}</li>
                                  ))}
                                </ul>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      <h4 className="text-lg font-semibold mt-4">Test Summary:</h4>
                      <div className="grid grid-cols-2 gap-4 text-sm">
                        <div>
                          <p className="text-muted-foreground">Platform</p>
                          <p className="font-medium">{jobResults.summary.platform}</p>
                        </div>
                        <div>
                          <p className="text-muted-foreground">GUI Mode</p>
                          <p className="font-medium">{jobResults.summary.gui_mode_used ? "Yes" : "No"}</p>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                )}
                {!jobResults && !isProcessRunning && (
                  <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                    <Play className="h-8 w-8 mb-2" />
                    <p>Process not started. Click "Rerun" to begin analytics test.</p>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
