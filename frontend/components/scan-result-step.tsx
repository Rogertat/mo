"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"
import { CheckCircle, XCircle, AlertCircle } from "lucide-react"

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
          <h2 className="text-2xl font-semibold mb-2">Scan Result</h2>
          <p className="text-gray-600">No scan results available.</p>
        </div>
      </div>
    )
  }

  // Format error message if present
  const errorInfo = scanResults.error ? formatErrorMessage(scanResults.error) : null
  
  // Calculate overall scan status
  const scanStatus = calculateScanStatus(scanResults)

  // Helper functions to extract nested ternary operations
  const getCardClassName = (status: typeof scanStatus): string => {
    if (status === 'PASS') return 'p-4 border-2 overflow-visible max-h-[500px] border-green-300 bg-green-50/30'
    if (status === 'FAIL') return 'p-4 border-2 overflow-visible max-h-[500px] border-red-300 bg-red-50/30'
    return 'p-4 border-2 overflow-visible max-h-[500px] border-yellow-300 bg-yellow-50/30'
  }

  const getBadgeClassName = (status: typeof scanStatus): string => {
    if (status === 'PASS') return 'flex items-center gap-2 px-3 py-1.5 rounded-full bg-green-50 border border-green-200'
    if (status === 'FAIL') return 'flex items-center gap-2 px-3 py-1.5 rounded-full bg-red-50 border border-red-200'
    return 'flex items-center gap-2 px-3 py-1.5 rounded-full bg-yellow-50 border border-yellow-200'
  }

  const getStatusTextClassName = (status: typeof scanStatus): string => {
    if (status === 'PASS') return 'text-sm font-semibold text-green-700'
    if (status === 'FAIL') return 'text-sm font-semibold text-red-700'
    return 'text-sm font-semibold text-yellow-700'
  }

  return (
    <div className="flex-1 bg-white p-8 overflow-hidden flex flex-col">
      <div className="max-w-3xl mx-auto space-y-4 flex-1 flex flex-col min-h-0">
        <div>
          <h2 className="text-xl font-semibold mb-1">Scan Result</h2>
        </div>

        {/* Scan Results */}
        <Card className={getCardClassName(scanStatus)}>
          <div className="space-y-3">
            {/* Simplified Adobe Analytics Status with Badge and Icon */}
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-900">
                Adobe Analytics:
              </span>
              <div className={getBadgeClassName(scanStatus)}>
                {scanStatus === 'PASS' && <CheckCircle className="h-4 w-4 text-green-600" />}
                {scanStatus === 'FAIL' && <XCircle className="h-4 w-4 text-red-600" />}
                {scanStatus === 'PARTIALLY PASSED' && <AlertCircle className="h-4 w-4 text-yellow-600" />}
                <span className={getStatusTextClassName(scanStatus)}>
                  {scanStatus}
                </span>
              </div>
            </div>

            {/* Status-Specific Messaging */}
            {scanStatus === 'PASS' && (
              <div className="p-2.5 bg-green-50 border border-green-200 rounded text-xs text-green-700">
                ✓ Analytics Detected.
              </div>
            )}

            {scanStatus === 'PARTIALLY PASSED' && (
              <div className="p-2.5 bg-yellow-50 border border-yellow-200 rounded text-xs text-yellow-700">
                ⚠ Analytics Partially Detected.
              </div>
            )}

            {scanStatus === 'FAIL' && (
              <div className="p-2.5 bg-red-50 border border-red-200 rounded text-xs text-red-700">
                ✗ Analytics Not Detected.
              </div>
            )}

            {/* Expandable Details Section - Commented out for future use */}
            {/*
            <div className="pt-2 border-t border-gray-200">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowDetails(!showDetails)}
                className="text-xs text-gray-600 hover:text-gray-900 h-auto p-1"
              >
                {showDetails ? 'Hide Details' : 'View Details'}
                <ChevronDown className={`h-3 w-3 ml-1 transition-transform ${showDetails ? 'rotate-180' : ''}`} />
              </Button>

              {showDetails && (
                <div className="mt-3 space-y-2 animate-in fade-in slide-in-from-top-2 duration-200">
                  Adobe Analytics Beacons
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                Adobe Analytics Beacons:
              </span>
              {scanResults.adobe_beacons_detected ? (
                <span className="text-xs font-semibold text-green-600">PASS</span>
              ) : (
                <span className="text-xs font-semibold text-red-600">FAIL</span>
              )}
            </div>

                  Adobe Launch Container
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                Adobe Launch Container:
              </span>
              {scanResults.launch_container_detected ? (
                <span className="text-xs font-semibold text-green-600">PASS</span>
              ) : (
                <span className="text-xs font-semibold text-red-600">FAIL</span>
              )}
            </div>

                  Report Suite IDs
            <div className="flex items-start gap-2">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                Report Suite IDs (RSIDs):
              </span>
              <div className="flex-1">
                {scanResults.rsids_found.length > 0 ? (
                  <>
                    <span className="text-xs font-semibold text-green-600">PASS</span>
                    <div className="mt-1 space-y-0.5">
                      {scanResults.rsids_found.map((rsid, index) => (
                        <div key={index} className="text-xs text-gray-700 pl-3">
                          └─ {rsid}
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <span className="text-xs font-semibold text-red-600">FAIL</span>
                )}
              </div>
            </div>

                  JavaScript Objects
            <div className="flex items-start gap-2">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                JavaScript Objects:
              </span>
              <div className="flex-1 space-y-0.5">
                <div className="text-xs text-gray-700">
                  └─ window.s: {scanResults.js_objects.hasS ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
                <div className="text-xs text-gray-700">
                  └─ window._satellite: {scanResults.js_objects.hasSatellite ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
                <div className="text-xs text-gray-700">
                  └─ window.AppMeasurement: {scanResults.js_objects.hasAppMeasurement ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
              </div>
            </div>
                </div>
              )}
            </div>
            */}


            {/* Scan Duration - Commented out for future use */}
            {/*
            <div className="flex items-center gap-2 pt-1 border-t border-gray-200">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                Scan Duration:
              </span>
              <span className="text-xs text-gray-700">
                {scanResults.scan_duration_formatted}
              </span>
            </div>
            */}

            {/* Error message if scan failed - User-friendly version */}
            {errorInfo && (
              <div className="pt-2 border-t border-red-200">
                <div className="space-y-1.5">
                  <div className="flex items-start gap-2">
                    <span className="text-xs font-semibold text-red-600 min-w-[180px]">
                      {errorInfo.title}:
                    </span>
                    <div className="flex-1">
                      <p className="text-xs text-gray-700">{errorInfo.message}</p>
                      {errorInfo.suggestion && (
                        <p className="text-xs text-gray-600 mt-1 italic">
                          {errorInfo.suggestion}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </Card>

        {/* Conditional: How would you like to proceed / We recommend */}
        <div className="flex-shrink-0">
          {scanStatus === 'FAIL' ? (
            // FAIL status: Show "We recommend" with single Design option
            <>
              <h3 className="text-base font-semibold mb-2">We recommend</h3>
              <div className="space-y-2">
                <Card className="p-3 border-2 border-green-200 bg-green-50/50">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex-1">
                      <p className="text-xs text-gray-700">
                        Start new implementation and choose the business KPIs you want to track and measure.
                      </p>
                    </div>
                    <Button
                      onClick={onStartKPIs}
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-8 text-xs rounded-md shadow-sm transition-colors flex-shrink-0"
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
              <h3 className="text-base font-semibold mb-2">How would you like to proceed?</h3>
              <div className="space-y-2">
                {/* Option 1: Run Full Audit */}
                <Card 
                  className="p-3 border-2 border-green-200 bg-green-50/50"
                  onClick={(e) => {
                    // Prevent card click from interfering with button
                    e.stopPropagation()
                  }}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex-1">
                      <p className="text-xs text-gray-700">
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
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-8 text-xs rounded-md shadow-sm transition-colors flex-shrink-0"
                    >
                      Run Full Audit
                    </Button>
                  </div>
                </Card>

                {/* Option 2: Start with KPIs */}
                <Card className="p-3 border-2 border-green-200 bg-green-50/50">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex-1">
                      <p className="text-xs text-gray-700">
                        Skip the audit and choose the business KPIs you want to track and measure.
                      </p>
                    </div>
                    <Button
                      onClick={onStartKPIs}
                      className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-8 text-xs rounded-md shadow-sm transition-colors flex-shrink-0"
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