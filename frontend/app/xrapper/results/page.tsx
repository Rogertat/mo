"use client"

import { useEffect, useState, useRef } from "react"
import { useRouter } from "next/navigation"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { ValidationApi } from "@/lib/api/validation-api"
import { CheckCircle, RotateCcw, Play } from "lucide-react"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"
import { useProgress } from "@/context/progress-context"

export default function XrapperResultsPage() {
  const router = useRouter()
  const { setCurrentMainStep, setCurrentSubStep } = useProgress()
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
  const [logsDisplayCompleted, setLogsDisplayCompleted] = useState(false)
  const [pendingResults, setPendingResults] = useState<any>(null)


  useEffect(() => {
    // Set progress context
    setCurrentMainStep("xrapper")
    setCurrentSubStep("run-xrapper")
  }, [setCurrentMainStep, setCurrentSubStep])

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
    setIsProcessRunning(true)
    setValidationCompleted(false)
    setLogsDisplayCompleted(false)
    setPendingResults(null)
    lastLogIndexRef.current = 0;
    startPollingLogs()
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
      return `https://${trimmed}`;
    }
    
    return trimmed;
  };

  const startPollingLogs = () => {
    if (isAborted) return
    console.log('🚀 Starting log polling...')
    setIsProcessRunning(true)
    // Update progress to show validation is running
    setCurrentMainStep("xrapper")
    setCurrentSubStep("run-xrapper")
    pollingRef.current = setInterval(() => {
      console.log('⏰ Polling logs interval triggered')
      fetchLogs()
    }, 2000)
    console.log('📞 Making initial fetchLogs call')
    fetchLogs() // initial fetch
  }

  // Helper function to create delayed log update
  const createDelayedLogUpdate = (logLine: string, delay: number) => {
    setTimeout(() => {
      if (!isAborted) {
        setLogs(prevLogs => [...prevLogs, logLine])
      }
    }, delay)
  }

  // Helper function to add logs with streaming effect (reduces nesting)
  const addLogsWithDelay = (newLogs: string[]) => {
    if (newLogs.length === 0) return
    
    newLogs.forEach((logLine, index) => {
      createDelayedLogUpdate(logLine, index * 300)
    })
    
    // Set a timeout to mark logs as completed after all delays
    const totalDelay = newLogs.length * 300
    console.log('⏰ Setting timeout for logs completion, totalDelay:', totalDelay)
    setTimeout(() => {
      if (!isAborted) {
        console.log('✅ addLogsWithDelay: Setting logsDisplayCompleted to true')
        setLogsDisplayCompleted(true)
        // If we have pending results, show them now
        if (pendingResults) {
          console.log('📊 addLogsWithDelay: Showing pending results')
          setResults(pendingResults)
          setPendingResults(null)
          setShowCTAs(true)
        }
      }
    }, totalDelay + 500) // Add extra buffer
  }

  // Helper function to check if validation is complete
  const isValidationComplete = (logLines: string[]) => {
    const completionLine = logLines.find(line =>
      /SUCCESS: Analytics testing job completed successfully|SUCCESS: Both scripts completed successfully|validation completed successfully|Data validation completed successfully|✅ Data validation completed successfully|Data collection completed|Validator created with config path|Processing collected data|Starting data validation against expected configuration/i.test(line)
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
      
      if (logLines.length > lastLogIndexRef.current) {
        const newLogs = logLines.slice(lastLogIndexRef.current)
        console.log('🆕 New logs to display:', newLogs.length)
        
        addLogsWithDelay(newLogs)
        lastLogIndexRef.current = logLines.length;
      }

      if (isValidationComplete(logLines)) {
        setValidationCompleted(true)
        setIsProcessRunning(false)
        // Update progress to show validation is completed
        setCurrentMainStep("xrapper")
        setCurrentSubStep("run-xrapper")
        if (pollingRef.current) clearInterval(pollingRef.current)
        
        // Mark logs as completed and show results after a short delay
        setTimeout(() => {
          console.log('✅ Setting logsDisplayCompleted to true')
          setLogsDisplayCompleted(true)
          // If we have pending results, show them now
          if (pendingResults) {
            console.log('📊 Showing pending results after logs completed')
            setResults(pendingResults)
            setPendingResults(null)
            setShowCTAs(true)
          } else {
            console.log('⚠️ No pending results to show')
          }
        }, 1000) // Give logs time to finish displaying
        
        fetchResults()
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
      const resultsResponse = await ValidationApi.getResults()
      const summaryArr = resultsResponse.results?.summary || []
      const summary = summaryArr[0] || {}
      const errors = resultsResponse.results?.errors || {}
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
        raw: resultsResponse.results
      }
      
      // If logs are still displaying, store results as pending
      if (!logsDisplayCompleted) {
        console.log('📋 Storing results as pending, logsDisplayCompleted:', logsDisplayCompleted)
        setPendingResults(resultsData)
      } else {
        // If logs are already displayed, show results immediately
        console.log('📊 Showing results immediately, logsDisplayCompleted:', logsDisplayCompleted)
        setResults(resultsData)
        setShowCTAs(true)
      }
    } catch (error) {
      setShowCTAs(false)
      setResults(null)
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
    setLogsDisplayCompleted(false)
    setPendingResults(null)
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

  const handleRerun = async () => {
    console.log("storedProjectId:", storedProjectId);

    if (!storedProjectId) return;

    try { 
      resetValidationState()

      const domain = projectDomainUrl ?? projectName;
      saveDomainToSession(domain)
      const normalizedUrl = normalizeUrl(domain);

      const validationPayload = {
        project_id: storedProjectId ?? undefined,
        website_url: normalizedUrl || undefined,
        headless: true
      }
      
      console.log("🚀 Starting validation with payload:", validationPayload)
      
      // Update progress to show validation is starting
      setCurrentMainStep("xrapper")
      setCurrentSubStep("run-xrapper")
      
      ValidationApi.validateSync(validationPayload)
      startPollingLogs()
      
    } catch (error) {
      console.error("❌ Validation failed:", error)
      setIsProcessRunning(false)
      setShowCTAs(true)
      if (pollingRef.current) {
        clearInterval(pollingRef.current)
        pollingRef.current = null
      }
    }
  }

    



  const handleAbort = () => {
    setIsAborted(true)
    setIsProcessRunning(false)
    setValidationCompleted(false)
    setShowCTAs(true)
    if (pollingRef.current) {
      clearInterval(pollingRef.current)
      pollingRef.current = null
    }
  }

  const handleBackToXrapper = () => {
    router.push('/xrapper')
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <h2 className="text-3xl font-bold tracking-tight mb-2">
        Validate Process{projectName ? `: ${projectName}` : ""}
      </h2>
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
                <CardTitle>Live Website View</CardTitle>
                <div className="flex gap-2">
                  <a
                    href="https://demovnc.xerago.com/vnc.html"
                    target="_blank"
                    rel="noopener"
                    className="w-fit"
                  >
                    <Button variant="outline" size="sm">Open My Site</Button>
                  </a>
                  {(showCTAs || !isProcessRunning) && (
                    <Button onClick={handleRerun} disabled={isAborted} size="sm">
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
              <CardDescription>Live view of validation results</CardDescription>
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
                    <div className="grid grid-cols-4 gap-4">
                      <div>
                        <p className="text-sm text-muted-foreground">Total Pages</p>
                        <p className="font-medium">{results.total_pages}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Scanned Pages</p>
                        <p className="font-medium">{results.scanned_pages}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Failed Pages</p>
                        <p className="font-medium text-red-600">{results.failed_pages}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Passed Pages</p>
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
                              <AccordionTrigger>{url}</AccordionTrigger>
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
            {!validationCompleted && !isProcessRunning && (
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