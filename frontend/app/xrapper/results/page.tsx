"use client"

import { useEffect, useState, useRef } from "react"
import { useNavigate } from "react-router-dom"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  abortInflightValidateSyncFetch,
  beginValidateSyncRequest,
  ValidationApi,
} from "@/lib/api/validation-api"
import { ArrowLeft, CheckCircle, RotateCcw, Play, ExternalLink } from "lucide-react"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"
import { updateProjectStatus } from "@/app/actions"
// import { EnvironmentDebug } from "@/components/environment-debug"


export default function XrapperResultsPage() {
  const navigate = useNavigate()
  const [logs, setLogs] = useState<string[]>([])
  const [results, setResults] = useState<any>(null)
  const [isProcessRunning, setIsProcessRunning] = useState(true)
  const [showCTAs, setShowCTAs] = useState(false)
  const [projectName, setProjectName] = useState<string>("")
  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const [validationCompleted, setValidationCompleted] = useState(false)
  const logsContainerRef = useRef<HTMLDivElement>(null)
  const [isAborted, setIsAborted] = useState(false)
  const lastLogIndexRef = useRef(0);
  const [storedProjectId, setStoredProjectId] = useState<number | null>(null)
  const [projectDomainUrl, setProjectDomainUrl] = useState<string>("")
  const [validationStartError, setValidationStartError] = useState<string | null>(null)




  useEffect(() => {
    // Move sessionStorage access inside useEffect
    if (typeof window !== "undefined") {
      const storedId = sessionStorage.getItem("xrapper_project_id");
      setStoredProjectId(storedId ? Number(storedId) : null);
      const storedProjectName = sessionStorage.getItem("xrapper_project_name");
      if (storedProjectName) setProjectName(storedProjectName);
      const storedProjectDomain = sessionStorage.getItem("xrapper_project_domain");
      if (storedProjectDomain) setProjectDomainUrl(storedProjectDomain);
    }
    
    // Clear logs/results on mount
    setLogs([])
    setResults(null)
    setShowCTAs(false)
    const viewOnly =
      typeof window !== "undefined" && sessionStorage.getItem("xrapper_view_only") === "1"

    setIsProcessRunning(!viewOnly)
    setValidationCompleted(viewOnly)
    lastLogIndexRef.current = 0;
    if (viewOnly) {
      setShowCTAs(true)
      fetchResults()
    } else {
      startPollingLogs()
    }
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [])

  // Auto-scroll to bottom when logs update
  useEffect(() => {
    if (logsContainerRef.current && logs.length > 0) {
      logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight
    }
    console.log('📝 Logs state updated. Current logs count:', logs.length)
    console.log('📜 Current logs:', logs)
  }, [logs])

   // Helper function to normalize URL input
   const normalizeUrl = (input: string): string => {
    if (!input) return input;
    if (input.length > 2048) return "";
    
    let trimmed = input.trim();
    
    // Remove trailing slashes safely using endsWith()
    while (trimmed.endsWith('/')) {
      trimmed = trimmed.slice(0, -1);
    }
    
    // Add https:// if no protocol specified
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      trimmed = `https://${trimmed}`;
    }

    try {
      const u = new URL(trimmed);
      const host = u.hostname.toLowerCase();
      if (!host.startsWith('www.')) {
        const labels = host.split('.');
        const compoundSuffixes = new Set([
          'co.uk','com.au','co.in','com.sg','com.hk','com.vn','com.kh','com.my','co.nz','com.ph','com.id'
        ]);
        if (labels.length === 2 || (labels.length === 3 && compoundSuffixes.has(`${labels[1]}.${labels[2]}`))) {
          u.hostname = `www.${host}`;
        }
      }
      return u.toString();
    } catch {
      return trimmed;
    }
  };

  const startPollingLogs = () => {
    if (isAborted) return
    console.log('🚀 Starting log polling...')
    setIsProcessRunning(true)
    pollingRef.current = setInterval(() => {
      console.log('⏰ Polling logs interval triggered')
      fetchLogs()
    }, 2000)
    console.log('📞 Making initial fetchLogs call')
    fetchLogs() // initial fetch
  }

  // Helper function to check if validation is complete
  const isValidationComplete = (logLines: string[]) => {
    const completionLine = logLines.find(line =>
      /SUCCESS: Analytics testing job completed successfully|SUCCESS: Both scripts completed successfully|validation completed successfully|Data validation completed successfully| Data validation completed successfully|Data collection completed|Validator created with config path|Processing collected data|Starting data validation against expected configuration/i.test(line)
    )
    
    const hasSubstantialLogs = logLines.length > 15
    const timeBasedCompletion = hasSubstantialLogs && 
      logLines.some(line => /Data collection completed|Validator created|Processing collected data/i.test(line))
    
    return completionLine ?? timeBasedCompletion
  }

  const fetchLogs = async () => {
    if (isAborted) return
    try {
      const logsResponse = await ValidationApi.getLogs()
      console.log('🔍 Raw logs response:', logsResponse)
      const logLines = logsResponse.logs ?? []
      console.log('📋 Parsed log lines:', logLines)
      console.log('📊 Log lines length:', logLines.length)
      console.log('📈 Last log index:', lastLogIndexRef.current)
      // Full snapshot each poll so mid-navigation joins show the whole buffer without stagger delay.
      setLogs(logLines)
      lastLogIndexRef.current = logLines.length

      if (isValidationComplete(logLines)) {
        setValidationCompleted(true)
        if (pollingRef.current) clearInterval(pollingRef.current)
        
        console.log(' Validation completed, waiting for logs to finish before fetching results')
        
        // Update validate_status to 100 when validation completes
        if (storedProjectId !== null) {
          try {
            await updateProjectStatus(storedProjectId, { validate_status: 100 });
            console.log('✅ Updated validate_status to 100 for project:', storedProjectId);
          } catch (statusError) {
            console.error("Failed to update Validate status:", statusError);
          }
        }
        
        // Mark logs as completed after a short delay, then fetch results
        setTimeout(() => {
          // Add a small delay to ensure logs are fully displayed before fetching results
          setTimeout(() => {
            console.log('📊 Logs finished, now fetching results')
            fetchResults()
          }, 500) // Small delay to ensure logs are fully displayed
        }, 1000) // Give logs time to finish displaying
      }
    } catch (error) {
      console.error('❌ Failed to fetch logs:', error)
      setIsProcessRunning(false)
      setShowCTAs(false)
      setLogs([])
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }

  const fetchResults = async () => {
    try {
      let projId: number | undefined
      let domain: string | undefined
      if (typeof window !== "undefined") {
        const sid = sessionStorage.getItem("xrapper_project_id")
        projId = sid ? Number(sid) : undefined
        domain = sessionStorage.getItem("xrapper_project_domain") ?? sessionStorage.getItem("xrapper_project_name") ?? undefined
      }
      const normalizedUrl = domain ? normalizeUrl(domain) : undefined
      const params = projId || normalizedUrl
        ? { project_id: projId, website_url: normalizedUrl }
        : undefined
      const resultsResponse = await ValidationApi.getResults(params)
      // Now the response directly contains summary and errors (no wrapper)
      const summaryArr = (resultsResponse as any).summary || []
      const summary = summaryArr[0] || {}
      const errors = (resultsResponse as any).errors || {}
      const total_pages = Number(summary["Total Number of Page"] ?? 0)
      const failed_pages = Number(summary["Failed Status (no. of pages)"] ?? 0)
      const passed_pages = Number(summary["Passed Status (no. of pages)"] ?? 0)
      const scanned_pages = total_pages
      const resultsData = {
        total_pages,
        failed_pages,
        passed_pages,
        scanned_pages,
        errors,
        raw: {
          summary: summaryArr,
          errors
        }
      }
      
      console.log('Logs completed, showing results')
      setResults(resultsData)
      setShowCTAs(true)
      setIsProcessRunning(false)

      // Keep project validate status in sync once results are available.
      // This makes status resilient even when log-based completion heuristics vary.
      const resolvedProjectId =
        typeof projId === "number" && Number.isFinite(projId)
          ? projId
          : storedProjectId
      if (resolvedProjectId !== null && resolvedProjectId !== undefined) {
        try {
          await updateProjectStatus(resolvedProjectId, { validate_status: 100 })
          console.log("✅ Synced validate_status=100 after fetching validation results", resolvedProjectId)
        } catch (statusError) {
          console.error("Failed to sync Validate status after results fetch:", statusError)
        }
      }
    } catch (error) {
      setShowCTAs(false)
      setResults(null)
      setIsProcessRunning(false)
      console.error('Failed to fetch results:', error)
    }
  }

  // Helper function to reset validation state
  const resetValidationState = () => {
    setLogs([])
    setResults(null)
    setIsProcessRunning(true)
    setShowCTAs(false)
    setValidationCompleted(false)
    setIsAborted(false)
    lastLogIndexRef.current = 0;
    
    if (pollingRef.current) {
      clearInterval(pollingRef.current)
      pollingRef.current = null
    }
  }

  // Helper function to save domain to session storage
  const saveDomainToSession = (domain: string) => {
    if (typeof window !== "undefined") {
      sessionStorage.setItem("xrapper_project_name", domain)
      if (projectDomainUrl) {
        sessionStorage.setItem("xrapper_project_domain", projectDomainUrl)
      }
    }
  }

  const handleRerun = () => {
    if (!storedProjectId) return

    const domain = projectDomainUrl ?? projectName
    saveDomainToSession(domain)
    const normalizedUrl = normalizeUrl(domain)

    const validationPayload = {
      project_id: storedProjectId ?? undefined,
      website_url: normalizedUrl || undefined,
      headless: false,
    }

    const pending = beginValidateSyncRequest(validationPayload)
    if (pending === null) {
      setValidationStartError("A validation is already running. Please wait until it finishes.")
      return
    }
    setValidationStartError(null)
    resetValidationState()
    pending.catch((err: unknown) => {
      const msg = err instanceof Error ? err.message : String(err)
      const conflict =
        msg.includes("409") || msg.toLowerCase().includes("already in progress")
      setValidationStartError(
        conflict
          ? "A validation run is already in progress. Wait for it to finish before starting another."
          : msg,
      )
      setIsProcessRunning(false)
      setShowCTAs(true)
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
        pollingRef.current = null
      }
    })
    startPollingLogs()
  }

    



  const handleAbort = async () => {
    setIsAborted(true)
    setIsProcessRunning(false)
    setValidationCompleted(false)
    setShowCTAs(true)
    if (pollingRef.current) {
      clearInterval(pollingRef.current)
      pollingRef.current = null
    }
    abortInflightValidateSyncFetch()
    try {
      await ValidationApi.requestAbort()
    } catch (err) {
      console.error("Validation abort request failed:", err)
    }
  }

  const handleBackToXrapper = () => {
    navigate('/validate')
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="flex items-center gap-3 mb-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={handleBackToXrapper}
          aria-label="Back to Validate dashboard"
        >
          <ArrowLeft className="h-5 w-5" />
        </Button>
        <h2 className="text-3xl font-bold tracking-tight">
          Validate Process{projectName ? `: ${projectName}` : ""}
        </h2>
      </div>
      
      {/* Environment Debug Info */}
      {/* <EnvironmentDebug /> */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
        {/* Left: Log Data */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>validate Log Data</CardTitle>
            <CardDescription>Real-time output from the validation process.</CardDescription>
          </CardHeader>
          <CardContent ref={logsContainerRef} className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md max-h-[500px]">
            {logs.length === 0 && isProcessRunning && <p className="text-muted-foreground">Starting validate process...</p>}
            {logs.map((log, idx) => (
              <p key={`log-${idx}-${log.slice(0, 30)}`} className="whitespace-pre-wrap mb-1 break-words">{log}</p>
            ))}
            {!isProcessRunning && logs.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Click "Rerun" to start the validate process.</p>
              </div>
            )}
          </CardContent>
        </Card>
        {/* Right: Results & Live Website View */}
        <Card className="flex flex-col">
                      <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Validation Results</CardTitle>
                <div className="flex gap-2">
                  {(showCTAs || !isProcessRunning) && (
                    <Button onClick={handleRerun} size="sm">
                      <RotateCcw className="mr-2 h-4 w-4" />
                      Rerun
                    </Button>
                  )}
                  {isProcessRunning && !isAborted && (
                    <Button 
                      variant="destructive" 
                      size="sm"
                      onClick={handleAbort}
                      className="w-fit"
                    >
                      Abort
                    </Button>
                  )}
                </div>
              </div>
              <CardDescription>Summary and detailed issues from your latest validation run</CardDescription>
              {validationStartError ? (
                <p className="text-sm text-red-600 mt-2" role="alert">
                  {validationStartError}
                </p>
              ) : null}
            </CardHeader>
          <CardContent className="flex-1 p-0 overflow-hidden relative">
            {/* Loader in right panel while waiting for results */}
            {isProcessRunning && (
              <div className="flex flex-col items-center justify-center h-full">
                <div className="mb-4">
                  <div className="flex items-center space-x-2">
                    <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-primary"></div>
                    <span className="text-lg font-semibold">Validation In-Progress...</span>
                  </div>
                  <p className="mt-2 text-muted-foreground">Processing validation request...</p>
                </div>
              </div>
            )}
            {/* Results Panel */}
            {!isProcessRunning && validationCompleted && results && (
              <div className="flex flex-col items-center justify-center space-y-6 py-8 max-h-full overflow-y-auto">
                <Card className="w-full max-w-3xl">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <CheckCircle className="h-6 w-6 text-green-500" />
                      Detailed Validation Report
                    </CardTitle>
                    <CardDescription>
                      Overall Status: <Badge className={Number(results.failed_pages) === 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}>{Number(results.failed_pages) === 0 ? 'Validated' : 'Issues Found'}</Badge>
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-6 justify-items-center">
                      <div className="flex flex-col items-center gap-1 min-w-0">
                        <p className="text-xs sm:text-sm text-muted-foreground text-center leading-tight">Total Pages</p>
                        <p className="font-medium">{results.total_pages}</p>
                      </div>
                      <div className="flex flex-col items-center gap-1 min-w-0">
                        <p className="text-xs sm:text-sm text-muted-foreground text-center leading-tight">Scanned Pages</p>
                        <p className="font-medium">{results.scanned_pages}</p>
                      </div>
                      <div className="flex flex-col items-center gap-1 min-w-0">
                        <p className="text-xs sm:text-sm text-muted-foreground text-center leading-tight">Failed Pages</p>
                        <p className="font-medium text-red-600">{results.failed_pages}</p>
                      </div>
                      <div className="flex flex-col items-center gap-1 min-w-0">
                        <p className="text-xs sm:text-sm text-muted-foreground text-center leading-tight">Passed Pages</p>
                        <p className="font-medium text-green-600">{results.passed_pages}</p>
                      </div>
                    </div>
                    <h4 className="text-lg font-semibold mt-4">Detailed Validation Issues:</h4>
                    {Object.keys(results.errors).length === 0 ? (
                      <p className="text-green-600">No issues found. All pages passed validation.</p>
                    ) : (
                      <Accordion type="multiple" className="w-full">
                        {Object.entries(results.errors).map(([url, issues], idx) => {
                          console.log(url, issues);
                          return (
                            <AccordionItem value={url} key={url}>
                              <AccordionTrigger className="w-full">
                                <span className="min-w-0 flex-1 text-left break-all whitespace-normal pr-2">
                                  {url}
                                </span>
                                <a 
                                  href={url} 
                                  target="_blank" 
                                  rel="noopener noreferrer"
                                  className="shrink-0 text-blue-600 hover:text-blue-800 hover:underline cursor-pointer ml-2"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <ExternalLink className="h-4 w-4" />
                                </a>
                              </AccordionTrigger>
                              <AccordionContent>
                                <ul className="list-disc list-inside text-sm text-red-600 ml-2">
                                  {(issues as any[]).map((issue, i) => (
                                    <li key={`${url}-issue-${i}-${issue.issue?.slice(0, 20) || i}`}>{issue.issue}</li>
                                  ))}
                                </ul>
                              </AccordionContent>
                            </AccordionItem>
                          );
                        })}
                      </Accordion>
                    )}
                    
                    {/* Events Data Section */}
                    {results.events && results.events.length > 0 && (
                      <>
                        <h4 className="text-lg font-semibold mt-6">Event Configuration:</h4>
                        <div className="bg-gray-50 p-4 rounded-md max-h-64 overflow-y-auto">
                          <Accordion type="multiple" className="w-full">
                            {results.events.map((event: any, idx: number) => (
                              <AccordionItem value={`event-${idx}`} key={`event-${idx}-${event.label || event.event || idx}`}>
                                <AccordionTrigger className="text-sm">
                                  {event.label || event.event || `Event ${idx + 1}`}
                                </AccordionTrigger>
                                <AccordionContent>
                                  <pre className="text-xs text-gray-600 whitespace-pre-wrap">
                                    {JSON.stringify(event, null, 2)}
                                  </pre>
                                </AccordionContent>
                              </AccordionItem>
                            ))}
                          </Accordion>
                        </div>
                      </>
                    )}
                  </CardContent>
                </Card>
              </div>
            )}
            {isAborted && !validationCompleted && !isProcessRunning && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground px-4 text-center">
                <p className="font-medium text-foreground">Validation aborted</p>
                <p className="mt-2 text-sm">The run was stopped in the UI and a cancel signal was sent to the server.</p>
              </div>
            )}
            {!isAborted && !validationCompleted && !isProcessRunning && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Process not started. Click "Rerun" to begin Validate process.</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
      {/* Action CTAs */}
      <div className="flex justify-end space-x-2 mt-4">
        {isAborted && (
          <Button variant="outline" onClick={handleBackToXrapper}>
            Back to Validate
          </Button>
        )}
      </div>
    </div>
  )
} 