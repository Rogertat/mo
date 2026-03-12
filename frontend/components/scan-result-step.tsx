"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"

interface ScanResultStepProps {
  readonly scanResults: QuickScanResponse | null
  readonly onRunAudit: () => void
  readonly onStartKPIs: () => void
  readonly analyticsImplementationType?: "adobe_analytics" | "aep_websdk"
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
 * Calculates scan status based on selected implementation type.
 * AEP Web SDK: websdk_detected (Launch/_satellite/window.alloy + /interact or /ee).
 * Adobe Analytics: beacons, Launch, RSIDs, window.s, _satellite, AppMeasurement.
 */
function calculateScanStatus(
  scanResults: QuickScanResponse,
  analyticsImplementationType?: "adobe_analytics" | "aep_websdk"
): 'PASS' | 'FAIL' | 'PARTIALLY PASSED' {
  const isAep = analyticsImplementationType === "aep_websdk"

  const scenarios = isAep
    ? [scanResults.websdk_detected ?? false]
    : [
        scanResults.adobe_beacons_detected,
        scanResults.launch_container_detected,
        scanResults.rsids_found.length > 0,
        scanResults.js_objects.hasS,
        scanResults.js_objects.hasSatellite,
        scanResults.js_objects.hasAppMeasurement,
      ]

  const passedCount = scenarios.filter(Boolean).length
  const totalCount = scenarios.length

  if (passedCount === totalCount) return 'PASS'
  if (passedCount === 0) return 'FAIL'
  return 'PARTIALLY PASSED'
}

function getImplementationLabel(scanResults: QuickScanResponse) {
  const hasTealium = !!scanResults.tealium_detected || !!scanResults.js_objects?.hasUtag
  const hasLaunch = !!scanResults.launch_container_detected || !!scanResults.js_objects?.hasSatellite
  const hasWebSdk = !!scanResults.websdk_detected || !!scanResults.js_objects?.hasAlloy

  if (hasTealium && hasWebSdk) return "Tealium iQ + AEP Web SDK Detected."
  if (hasLaunch && hasWebSdk) return "Adobe Launch + AEP Web SDK Detected."
  if (hasWebSdk) return "AEP Web SDK Detected."
  if (hasTealium) return "Tealium iQ Detected."
  if (hasLaunch) return "Adobe Launch Detected."
  return "No Adobe / Tealium implementation detected."
}

export function ScanResultStep({ scanResults, onRunAudit, onStartKPIs, analyticsImplementationType }: ScanResultStepProps) {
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

  // Format error message if present (but exclude timeout errors)
  const errorInfo = scanResults.error && 
    !scanResults.error.toLowerCase().includes('err_connection_timed_out') && 
    !scanResults.error.toLowerCase().includes('timeout')
    ? formatErrorMessage(scanResults.error) 
    : null
  
  const scanStatus = calculateScanStatus(scanResults, analyticsImplementationType)
  const implLabel = getImplementationLabel(scanResults)

  return (
    <div className="flex-1 bg-white overflow-hidden flex flex-col">
      <div className="w-full space-y-4 flex-1 flex flex-col min-h-0">
        {/* Scan Results - Status Message Only */}
        <div className="flex items-center">
          {/* Status-Specific Messaging */}
          {scanStatus === 'PASS' && (
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-sm text-green-700 font-medium">
              {implLabel}
            </div>
          )}

          {scanStatus === 'PARTIALLY PASSED' && (
            <div className="p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-sm text-yellow-700 font-medium">
              {implLabel.replace("Detected.", "Partially Detected.")}
            </div>
          )}

          {scanStatus === 'FAIL' && (
            <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700 font-medium">
              {implLabel.replace("Detected.", "Not Detected.")}
            </div>
          )}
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
              <h3 className="text-base font-semibold mb-4">How would you like to proceed?</h3>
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
                        If you're confident about the current implementation and want to use our algorithmically identified goals, choose this option to receive a full audit, including gap analysis, recommendations, and fixes.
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
                        If you prefer to manually capture business goals and KPIs and have the analytics implementation done through the system, choose this option.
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