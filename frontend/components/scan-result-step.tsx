"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"

interface ScanResultStepProps {
  readonly scanResults: QuickScanResponse | null
  readonly onRunAudit: () => void
  readonly onStartKPIs: () => void
}

/**
 * Converts technical error messages into user-friendly explanations
 */
function formatErrorMessage(error: string): { title: string; message: string; suggestion?: string } {
  const errorLower = error.toLowerCase()
  
  // Extract URL if present (format: "error at https://example.com/")
  const urlRegex = /at\s+(https?:\/\/[^\s]+)/i;
  const urlMatch = urlRegex.exec(error);
  let url: URL | null = null
  let hostname = 'the website'
  
  if (urlMatch) {
    try {
      url = new URL(urlMatch[1])
      hostname = url.hostname
    } catch {
      // If URL parsing fails, try to extract hostname from the match
      const hostRegex = /(?:https?:\/\/)?([^/\s]+)/;
      const hostMatch = hostRegex.exec(urlMatch[1]);
      if (hostMatch) {
        hostname = hostMatch[1]
      }
    }
  }
  
  // DNS Resolution Errors
  if (errorLower.includes('err_name_not_resolved')) {
    return {
      title: "Domain Not Found",
      message: `The domain "${hostname}" could not be found.`,
      suggestion: "Please check that the domain name is spelled correctly and that the website exists."
    }
  }
  
  // Connection Refused
  if (errorLower.includes('err_connection_refused')) {
    return {
      title: "Connection Refused",
      message: `Unable to connect to "${hostname}".`,
      suggestion: "The website may be down or blocking connections. Please try again later or verify the website is accessible."
    }
  }
  
  // Connection Timeout
  if (errorLower.includes('err_connection_timed_out') || errorLower.includes('timeout')) {
    return {
      title: "Connection Timeout",
      message: `The connection to "${hostname}" timed out.`,
      suggestion: "The website took too long to respond. This could be due to network issues or the website being slow. Please try again."
    }
  }
  
  // SSL/Certificate Errors
  if (errorLower.includes('err_ssl') || errorLower.includes('err_cert') || errorLower.includes('certificate')) {
    return {
      title: "Security Certificate Error",
      message: `There's an issue with the security certificate for "${hostname}".`,
      suggestion: "The website's SSL certificate may be invalid or expired. Please verify the website's security settings."
    }
  }
  
  // Internet Disconnected
  if (errorLower.includes('err_internet_disconnected')) {
    return {
      title: "No Internet Connection",
      message: "Unable to connect to the internet.",
      suggestion: "Please check your internet connection and try again."
    }
  }
  
  // Invalid URL
  if (errorLower.includes('invalid url') || errorLower.includes('protocol error')) {
    return {
      title: "Invalid URL",
      message: "The provided URL is not valid.",
      suggestion: "Please enter a valid domain name (e.g., example.com) without 'http://' or 'https://'."
    }
  }
  
  // Generic fallback - try to extract meaningful parts
  return {
    title: "Scan Error",
    message: error.length > 100 ? `${error.substring(0, 100)}...` : error,
    suggestion: "Please verify the domain name is correct and try again. If the problem persists, contact support."
  }
}

/**
 * Calculates overall scan status based on all scenarios
 * Returns 'PASS' if all pass, 'FAIL' if all fail, 'PARTIALLY PASSED' if mixed
 */
function calculateScanStatus(scanResults: QuickScanResponse): 'PASS' | 'FAIL' | 'PARTIALLY PASSED' {
  // Count all scenarios
  const scenarios = [
    scanResults.adobe_beacons_detected,
    scanResults.launch_container_detected,
    scanResults.rsids_found.length > 0,
    scanResults.js_objects.hasS,
    scanResults.js_objects.hasSatellite,
    scanResults.js_objects.hasAppMeasurement,
  ]
  
  const passedCount = scenarios.filter(Boolean).length
  const totalCount = scenarios.length
  
  // All pass
  if (passedCount === totalCount) {
    return 'PASS'
  }
  
  // All fail
  if (passedCount === 0) {
    return 'FAIL'
  }
  
  // Mixed results
  return 'PARTIALLY PASSED'
}

export function ScanResultStep({ scanResults, onRunAudit, onStartKPIs }: ScanResultStepProps) {
  // const [showDetails, setShowDetails] = useState(false) // Commented out - View Details section is disabled

  if (!scanResults) {
    return (
      <div className="flex-1 bg-white p-8 overflow-hidden">
        <div className="max-w-3xl mx-auto">
          <h2 className="text-2xl font-semibold mb-2">Result</h2>
          <p className="text-gray-600">No scan results available.</p>
        </div>
      </div>
    )
  }

  // Format error message if present (but exclude timeout errors)
  const errorInfo = scanResults.error && 
    !scanResults.error.toLowerCase().includes('err_connection_timed_out') && 
    !scanResults.error.toLowerCase().includes('timeout')
    ? formatErrorMessage(scanResults.error) 
    : null
  
  // Calculate overall scan status
  const scanStatus = calculateScanStatus(scanResults)
  const statusBadge = (() => {
    const baseClasses =
      "flex h-10 min-w-[100px] items-center justify-center rounded-lg border px-6 text-sm font-medium whitespace-nowrap";

    if (scanStatus === 'PASS') {
      return (
        <div className={`${baseClasses} bg-green-50 border-green-200 text-green-700`}>
          ✓ Analytics Detected.
        </div>
      )
    }
    if (scanStatus === 'PARTIALLY PASSED') {
      return (
        <div className={`${baseClasses} bg-yellow-50 border-yellow-200 text-yellow-700`}>
          ⚠ Analytics Partially Detected.
        </div>
      )
    }
    return (
      <div className={`${baseClasses} bg-red-50 border-red-200 text-red-700`}>
        ✗ Analytics Not Detected.
      </div>
    )
  })()

  return (
    <div className="flex-1 bg-white overflow-hidden flex flex-col">
      <div className="w-full space-y-6 flex-1 flex flex-col min-h-0">
        {/* Heading with status badge */}
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="text-2xl font-semibold">Result</h2>
            <p className="text-sm text-gray-600">Review your scan results and choose how to proceed.</p>
          </div>
          {statusBadge}
        </div>

        {/* Error message if scan failed - Show below status */}
        {errorInfo && (
          <div className="p-3 bg-red-50 border border-red-200 rounded-lg">
            <div className="space-y-1.5">
              <div className="flex items-start gap-2">
                <span className="text-sm font-semibold text-red-600">
                  {errorInfo.title}:
                </span>
                <div className="flex-1">
                  <p className="text-sm text-gray-700">{errorInfo.message}</p>
                  {errorInfo.suggestion && (
                    <p className="text-sm text-gray-600 mt-1 italic">
                      {errorInfo.suggestion}
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Conditional: How would you like to proceed / We recommend */}
        <div className="flex-shrink-0">
          {scanStatus === 'FAIL' ? (
            // FAIL status: Show "We recommend" with single Design option
            <>
              <h3 className="text-base font-semibold mb-3">We recommend</h3>
              <div className="space-y-3">
                <Card className="p-4 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors">
                  <div className="flex items-center justify-between gap-4">
                    <div className="flex-1">
                      <p className="text-sm text-gray-700 leading-relaxed">
                        Start new implementation and choose the business KPIs you want to track and measure.
                      </p>
                    </div>
                    <Button
                      onClick={onStartKPIs}
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-6 py-2 h-10 text-sm rounded-lg shadow-sm transition-colors flex-shrink-0"
                    >
                      Design
                    </Button>
                  </div>
                </Card>
              </div>
            </>
          ) : (
            // PASS or PARTIALLY PASSED status: Show existing two options
            <>
              <h3 className="text-base font-semibold mb-3">How would you like to proceed?</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Option 1: Run Full Audit */}
                <Card 
                  className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col"
                  onClick={(e) => {
                    // Prevent card click from interfering with button
                    e.stopPropagation()
                  }}
                >
                  <div className="flex flex-col flex-1 gap-4">
                    <div className="flex-1">
                      <p className="text-sm text-gray-700 leading-relaxed">
                        Get a complete review of your existing tracking setup to identify issues, data gaps, and misconfigurations.
                      </p>
                    </div>
                    <Button
                      onClick={(e) => {
                        e.preventDefault()
                        e.stopPropagation()
                        onRunAudit()
                      }}
                      type="button"
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-6 py-2 h-10 text-sm rounded-lg shadow-sm transition-colors w-full"
                    >
                      Run Full Audit
                    </Button>
                  </div>
                </Card>

                {/* Option 2: Start with KPIs */}
                <Card className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col">
                  <div className="flex flex-col flex-1 gap-4">
                    <div className="flex-1">
                      <p className="text-sm text-gray-700 leading-relaxed">
                        Skip the audit and choose the business KPIs you want to track and measure.
                      </p>
                    </div>
                    <Button
                      onClick={onStartKPIs}
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-6 py-2 h-10 text-sm rounded-lg shadow-sm transition-colors w-full"
                    >
                      Start with KPIs
                    </Button>
                  </div>
                </Card>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}


// ( Adobe Analytics Beacons:
//   PASS
//   Adobe Launch Container:
//   PASS
//   Report Suite IDs (RSIDs):
//   PASS
//   └─ hongleongbankproduction
//   JavaScript Objects:
//   └─ window.s: ✓
//   └─ window._satellite: ✓
//   └─ window.AppMeasurement: ✓)