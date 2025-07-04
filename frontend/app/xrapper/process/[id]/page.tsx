"use client"

import { useEffect, useState, useRef } from "react"
import { useParams, useRouter } from "next/navigation"
import { getProjectById, type Project, updateProjectStatus } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ArrowLeft, Download, Info, RotateCcw, Play, CheckCircle, XCircle } from "lucide-react"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { AnalyticsApi, type AnalyticsTestRequest, type AnalyticsJobStatus, type AnalyticsResults, type AnalyticsLogs } from "@/lib/api/analytics-api"
import { ValidationApi } from "@/lib/api/validation-api"

export default function XrapperProcessPage() {
  const params = useParams()
  const router = useRouter()
  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)

  // Analytics API state
  const [jobId, setJobId] = useState<string | null>(null)
  const [jobStatus, setJobStatus] = useState<AnalyticsJobStatus | null>(null)
  const [jobResults, setJobResults] = useState<AnalyticsResults | null>(null)
  const [jobLogs, setJobLogs] = useState<AnalyticsLogs | null>(null)
  const [logs, setLogs] = useState<string[]>([])
  const [results, setResults] = useState<any | null>(null)
  const [isProcessRunning, setIsProcessRunning] = useState(false)
  const [showCTAs, setShowCTAs] = useState(false)
  const [liveViewCountdown, setLiveViewCountdown] = useState(0)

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
      const resultsResponse = await ValidationApi.getResults()
      // Map backend response to UI structure
      const summary = resultsResponse.results?.summary || {}
      const errors = resultsResponse.results?.errors || {}
      // Example mapping, adjust as needed based on your backend
      setResults({
        status: summary.total_errors === 0 ? 'Validated' : 'Issues Found',
        totalLogs: logsResponse.total_logs || 0,
        errorsFound: summary.total_errors || 0,
        tags: summary.tags || [], // Adjust if your backend uses a different structure
        domain: summary.domain || project?.domain || '',
        raw: resultsResponse.results
      })
      setIsProcessRunning(false)
      setShowCTAs(true)
    } catch (error) {
      setIsProcessRunning(false)
      setShowCTAs(false)
      setResults(null)
      setLogs([])
      console.error('Failed to fetch logs/results:', error)
    }
  }

  const startAnalyticsProcess = async () => {
    try {
      setLogs([])
      setIsProcessRunning(true)
      setShowCTAs(false)
      setLiveViewCountdown(LIVE_VIEW_DURATION_SECONDS)

      // Prepare the analytics test payload
      const payload: AnalyticsTestRequest = {
        base_url: "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/",
        entry_url: "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html",
        headless: true
      }

      // Start the analytics test
      const testResponse = await AnalyticsApi.startAnalyticsTest(payload)
      const newJobId = testResponse.job_id

      // Project status is already set to 100 when "Proceed Xrapper" was clicked
      // No need to update status here as it's already in the correct state

      // Store job_id in session storage
      sessionStorage.setItem(`analytics_job_id_${projectId}`, newJobId)
      setJobId(newJobId)

      // Add initial log
      setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] INFO: Analytics testing started with job ID: ${newJobId}`])

      // Start countdown
      countdownIntervalRef.current = setInterval(() => {
        setLiveViewCountdown((prev) => {
          if (prev <= 1) {
            if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
            return 0
          }
          return prev - 1
        })
      }, 1000)

      // Start polling for status and logs
      await pollJobStatus(newJobId)
      await pollJobLogs(newJobId)

    } catch (error) {
      console.error("Error starting analytics process:", error)
      setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] ERROR: Failed to start analytics test: ${error}`])
      setIsProcessRunning(false)
    }
  }

  const checkJobStatus = async (jobId: string) => {
    try {
      const status = await AnalyticsApi.getJobStatus(jobId)
      setJobStatus(status)
      
      if (status.status === "completed") {
        setIsProcessRunning(false)
        setShowCTAs(true)
        await fetchJobResults(jobId)
        await fetchJobLogs(jobId)
      }
    } catch (error) {
      console.error("Error checking job status:", error)
    }
  }

  const pollJobStatus = async (jobId: string) => {
    const pollStatus = async () => {
      try {
        const status = await AnalyticsApi.getJobStatus(jobId)
        setJobStatus(status)
        
        if (status.status === "completed") {
          setIsProcessRunning(false)
          setShowCTAs(true)
          if (statusIntervalRef.current) clearInterval(statusIntervalRef.current)
          if (logsIntervalRef.current) clearInterval(logsIntervalRef.current)
          if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
          
          // Fetch final results
          await fetchJobResults(jobId)
          await fetchJobLogs(jobId)
        }
      } catch (error) {
        console.error("Error polling job status:", error)
      }
    }

    // Poll immediately then every 2 seconds
    await pollStatus()
    statusIntervalRef.current = setInterval(pollStatus, 2000)
  }

  const pollJobLogs = async (jobId: string) => {
    const pollLogs = async () => {
      try {
        const logsResponse = await AnalyticsApi.getJobLogs(jobId)
        setJobLogs(logsResponse)
        setLogs(logsResponse.logs)
      } catch (error) {
        console.error("Error polling job logs:", error)
      }
    }

    // Poll immediately then every 1 second for real-time logs
    await pollLogs()
    logsIntervalRef.current = setInterval(pollLogs, 1000)
  }

  const fetchJobResults = async (jobId: string) => {
    try {
      const results = await AnalyticsApi.getJobResults(jobId)
      setJobResults(results)
      
      // Update project status based on results
      const hasErrors = Object.values(results.validation_errors).some(errors => errors.length > 0)
      
      // Update project status to indicate Xrapper process is complete
      try {
        const statusResult = await updateProjectStatus(projectId, { tagxpert_status: hasErrors ? 90 : 100 });
        if (!statusResult.success) {
          console.warn("⚠️ Project status update failed:", statusResult.message);
        }
      } catch (statusError) {
        console.warn("⚠️ Project status update failed:", statusError);
        // Continue with the process even if status update fails
      }
      
      setProject(prevProject => {
        if (!prevProject) return null
        return {
          ...prevProject,
          status: hasErrors ? "In Progress" : "Validated"
        }
      })
    } catch (error) {
      console.error("Error fetching job results:", error)
    }
  }

  const fetchJobLogs = async (jobId: string) => {
    try {
      const logsResponse = await AnalyticsApi.getJobLogs(jobId)
      setJobLogs(logsResponse)
      setLogs(logsResponse.logs)
    } catch (error) {
      console.error("Error fetching job logs:", error)
    }
  }

  const handleRerun = async () => {
    // Clear session storage and start fresh
    sessionStorage.removeItem(`analytics_job_id_${projectId}`)
    setJobId(null)
    setJobStatus(null)
    setJobResults(null)
    setJobLogs(null)
    
    // Clear intervals
    if (statusIntervalRef.current) clearInterval(statusIntervalRef.current)
    if (logsIntervalRef.current) clearInterval(logsIntervalRef.current)
    if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
    
    await startAnalyticsProcess()
  }

  const handleDownloadData = () => {
    if (!jobResults) return
    
    // Create downloadable data
    const downloadData = {
      jobId: jobId,
      results: jobResults,
      logs: jobLogs,
      timestamp: new Date().toISOString()
    }
    
    const blob = new Blob([JSON.stringify(downloadData, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `analytics-results-${jobId}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const handleShowDebugInfo = () => {
    if (!jobResults) return
    
    const debugInfo = `Debug Info for ${project?.name || "Project"}:\n\n` +
      `Job ID: ${jobId}\n` +
      `Status: ${jobStatus?.status || "Unknown"}\n` +
      `Total Pages Tested: ${jobResults.summary.total_pages_tested}\n` +
      `Pages with Errors: ${jobResults.summary.pages_with_errors}\n` +
      `Total Errors: ${jobResults.summary.total_errors}\n` +
      `Platform: ${jobResults.summary.platform}\n` +
      `GUI Mode: ${jobResults.summary.gui_mode_used ? "Yes" : "No"}\n\n` +
      `Raw Data Available: ${Object.keys(jobResults.raw_data).length} pages\n` +
      `Validation Errors: ${Object.keys(jobResults.validation_errors).length} pages with issues`
    
    alert(debugInfo)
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
        {jobId && (
          <Badge variant="outline" className="ml-auto">
            Job ID: {jobId.substring(0, 8)}...
          </Badge>
        )}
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
              <p key={index} className="whitespace-pre-wrap mb-1">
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
              {isProcessRunning
                ? `Testing analytics on demo website (${liveViewCountdown}s remaining)`
                : jobResults 
                  ? `Analytics test completed - View results below`
                  : `Analytics test preview`}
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
                                    <li key={index}>{error.issue}</li>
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

      {/* Action CTAs */}
      {/* <div className="flex justify-end space-x-2 mt-4">
        {(showCTAs || !isProcessRunning) && (
          <>
            <Button variant="outline" onClick={handleDownloadData} disabled={!jobResults}>
              <Download className="mr-2 h-4 w-4" />
              Download Data
            </Button>
            <Button variant="outline" onClick={handleShowDebugInfo} disabled={!jobResults}>
              <Info className="mr-2 h-4 w-4" />
              Show Debug Info
            </Button>
            <Button onClick={handleRerun}>
              <RotateCcw className="mr-2 h-4 w-4" />
              Rerun
            </Button>
          </>
        )}
      </div> */}
    </div>
  )
}
