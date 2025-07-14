"use client"

import { useEffect, useState, useRef } from "react"
import { useRouter } from "next/navigation"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { ValidationApi, ValidationResponse, ValidationResults, ValidationLogs } from "@/lib/api/validation-api"
import { CheckCircle, RotateCcw, Play } from "lucide-react"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"

export default function XrapperResultsPage() {
  const router = useRouter()
  const [logs, setLogs] = useState<string[]>([])
  const [results, setResults] = useState<any | null>(null)
  const [isProcessRunning, setIsProcessRunning] = useState(true)
  const [showCTAs, setShowCTAs] = useState(false)
  const [projectName, setProjectName] = useState<string>("")
  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const [validationCompleted, setValidationCompleted] = useState(false)
  const logsContainerRef = useRef<HTMLDivElement>(null)
  const [isAborted, setIsAborted] = useState(false)
  const [domainInput, setDomainInput] = useState("")
  const [validationError, setValidationError] = useState<string | null>(null)
  const [validationResponse, setValidationResponse] = useState<ValidationResponse | null>(null)
  const [validationResults, setValidationResults] = useState<ValidationResults | null>(null)
  const [validationLogs, setValidationLogs] = useState<ValidationLogs | null>(null)
  const [showValidationResults, setShowValidationResults] = useState(false)
  const lastLogIndexRef = useRef(0);
  const [storedProjectId, setStoredProjectId] = useState<number | null>(null)
  const [projectDomainUrl, setProjectDomainUrl] = useState<string>("")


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
    
    const trimmed = input.trim().replace(/\/+$/, ''); // Remove trailing slashes
    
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
    pollingRef.current = setInterval(() => {
      console.log('⏰ Polling logs interval triggered')
      fetchLogs()
    }, 2000)
    console.log('📞 Making initial fetchLogs call')
    fetchLogs() // initial fetch
  }

  const fetchLogs = async () => {
    if (isAborted) return
    try {
      const logsResponse = await ValidationApi.getLogs()
      console.log('🔍 Raw logs response:', logsResponse)
      const logLines = logsResponse.logs || []
      console.log('📋 Parsed log lines:', logLines)
      console.log('📊 Log lines length:', logLines.length)
      console.log('📈 Last log index:', lastLogIndexRef.current)
      
      if (logLines.length > lastLogIndexRef.current) {
        const newLogs = logLines.slice(lastLogIndexRef.current)
        console.log('🆕 New logs to display:', newLogs.length)
        
        // Add new logs one by one with a delay for streaming effect
        newLogs.forEach((logLine, index) => {
          setTimeout(() => {
            if (!isAborted) {
              setLogs(prevLogs => [...prevLogs, logLine])
            }
          }, index * 300) // 300ms delay between each log line
        })
        
        lastLogIndexRef.current = logLines.length;
      }
      // Detect completion by log line
      const completionLine = logLines.find(line =>
        /SUCCESS: Analytics testing job completed successfully|SUCCESS: Both scripts completed successfully|validation completed successfully|Data validation completed successfully|✅ Data validation completed successfully|Data collection completed|Validator created with config path|Processing collected data|Starting data validation against expected configuration/i.test(line)
      )
      
      // Also add a simple fallback - if we have substantial logs and the last few don't show new activity
      const hasSubstantialLogs = logLines.length > 15
      const timeBasedCompletion = hasSubstantialLogs && 
        logLines.some(line => /Data collection completed|Validator created|Processing collected data/i.test(line))
      
      if (completionLine || timeBasedCompletion) {
        console.log('🎉 Validation detected as completed:', completionLine || 'Time-based completion with substantial logs')
        setValidationCompleted(true)
        setIsProcessRunning(false)
        if (pollingRef.current) clearInterval(pollingRef.current)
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
      const total_pages = Number(summary["Total Number of Page"] || 0)
      const failed_pages = Number(summary["Failed Status (no. of pages)"] || 0)
      const passed_pages = Number(summary["Passed Status (no. of pages)"] || 0)
      const scanned_pages = total_pages
      setResults({
        total_pages,
        failed_pages,
        passed_pages,
        scanned_pages,
        errors,
        raw: resultsResponse.results
      })
      setShowCTAs(true)
    } catch (error) {
      setShowCTAs(false)
      setResults(null)
      console.error('Failed to fetch results:', error)
    }
  }

    const handleRerun = async () => {
    console.log("storedProjectId:", storedProjectId);

    if (storedProjectId) { 
      try { 
        setValidationError(null)
        setShowValidationResults(false)
        setValidationResponse(null)
        setValidationResults(null)
        setValidationLogs(null)
        setIsAborted(false)
        setLogs([])
        setResults(null)
        setIsProcessRunning(true)
        setShowCTAs(false)
        setValidationCompleted(false)
        lastLogIndexRef.current = 0;
        if (pollingRef.current) {
          clearInterval(pollingRef.current)
          pollingRef.current = null
        }

        // Use domain input, then project domain URL, then project name as fallback
        const domain = domainInput || projectDomainUrl || projectName;
        if (typeof window !== "undefined") {
          sessionStorage.setItem("xrapper_project_name", domain)
          if (projectDomainUrl) {
            sessionStorage.setItem("xrapper_project_domain", projectDomainUrl)
          }
        }
        const normalizedUrl = normalizeUrl(domain);

        const validationPayload = {
          project_id: storedProjectId ?? undefined,
          website_url: normalizedUrl || undefined,
          headless: true
        }
        
        console.log("🚀 Starting validation with payload:", validationPayload)
        
        // Call the validation API (fire and forget) - same as Proceed Xrapper
        ValidationApi.validateSync(validationPayload)
        
        // Start polling for logs immediately like the original flow
        startPollingLogs()
        
      } catch (error) {
        console.error("❌ Validation failed:", error)
        setValidationError(error instanceof Error ? error.message : 'Validation failed')
        setIsProcessRunning(false)
        setShowCTAs(true)
        if (pollingRef.current) {
          clearInterval(pollingRef.current)
          pollingRef.current = null
        }
      }
    }
  }

    

  const handleDownloadData = () => {
    if (!results) return
    const blob = new Blob([JSON.stringify({ results, logs }, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `xrapper-results.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const handleShowDebugInfo = () => {
    if (!results) return
    alert('Debug Info: ' + JSON.stringify(results, null, 2))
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
        Xrapper Process{projectName ? `: ${projectName}` : ""}
      </h2>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
        {/* Left: Log Data */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Xrapper Log Data</CardTitle>
            <CardDescription>Real-time output from the Xrapper validation process.</CardDescription>
          </CardHeader>
          <CardContent ref={logsContainerRef} className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md max-h-[500px]">
            {logs.length === 0 && isProcessRunning && <p className="text-muted-foreground">Starting Xrapper process...</p>}
            {logs.map((log, idx) => (
              <p key={idx} className="whitespace-pre-wrap mb-1 break-words">{log}</p>
            ))}
            {!isProcessRunning && logs.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Click "Rerun" to start the Xrapper process.</p>
              </div>
            )}
          </CardContent>
        </Card>
        {/* Right: Results & Live Website View */}
        <Card className="flex flex-col">
                      <CardHeader>
              <CardTitle>Live Website View</CardTitle>
              <div className="flex gap-2">
                <Button 
                  variant="outline" 
                  size="sm"
                  onClick={() => window.open('http://10.100.21.224:6080/vnc.html', '_blank')}
                  className="w-fit"
                >
                  Open My Site
                </Button>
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
                        {Object.entries(results.errors).map(([url, issues], idx) => (
                          console.log(url, issues),
                          <AccordionItem value={url} key={url}>
                            <AccordionTrigger>{url}</AccordionTrigger>
                            <AccordionContent>
                              <ul className="list-disc list-inside text-sm text-red-600 ml-2">
                                {(issues as any[]).map((issue, i) => (
                                  <li key={i}>{issue.issue}</li>
                                ))}
                              </ul>
                            </AccordionContent>
                          </AccordionItem>
                        ))}
                      </Accordion>
                    )}
                    
                    {/* Events Data Section */}
                    {results.events && results.events.length > 0 && (
                      <>
                        <h4 className="text-lg font-semibold mt-6">Event Configuration:</h4>
                        <div className="bg-gray-50 p-4 rounded-md max-h-64 overflow-y-auto">
                          <Accordion type="multiple" className="w-full">
                            {results.events.map((event: any, idx: number) => (
                              <AccordionItem value={`event-${idx}`} key={idx}>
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
                <p>Process not started. Click "Rerun" to begin Xrapper process.</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
      {/* Action CTAs */}
      <div className="flex justify-end space-x-2 mt-4">
        {(showCTAs || !isProcessRunning) && (
          <>
            {/* <Button variant="outline" onClick={handleDownloadData} disabled={!results}>
              <Download className="mr-2 h-4 w-4" />
              Download Data
            </Button> */}
            {/* <Button variant="outline" onClick={handleShowDebugInfo} disabled={!results}>
              <Info className="mr-2 h-4 w-4" />
              Show Debug Info
            </Button> */}
            {isAborted && (
              <Button variant="outline" onClick={handleBackToXrapper}>
                Back to Xrapper
              </Button>
            )}
            <Button onClick={handleRerun} disabled={isAborted}>
              <RotateCcw className="mr-2 h-4 w-4" />
              Rerun
            </Button>
          </>
        )}
      </div>
    </div>
  )
} 