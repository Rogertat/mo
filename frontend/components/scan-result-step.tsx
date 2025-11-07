"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"

interface ScanResultStepProps {
  scanResults: QuickScanResponse | null
  onRunAudit: () => void
  onStartKPIs: () => void
}

/**
 * Converts technical error messages into user-friendly explanations
 */
function formatErrorMessage(error: string): { title: string; message: string; suggestion?: string } {
  const errorLower = error.toLowerCase()
  
  // Extract URL if present (format: "error at https://example.com/")
  const urlMatch = error.match(/at\s+(https?:\/\/[^\s]+)/i)
  let url: URL | null = null
  let hostname = 'the website'
  
  if (urlMatch) {
    try {
      url = new URL(urlMatch[1])
      hostname = url.hostname
    } catch {
      // If URL parsing fails, try to extract hostname from the match
      const hostMatch = urlMatch[1].match(/(?:https?:\/\/)?([^\/\s]+)/)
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
 * Returns 'PASS' if all pass, 'FAIL' if all fail, 'WARN' if mixed
 */
function calculateScanStatus(scanResults: QuickScanResponse): 'PASS' | 'FAIL' | 'WARN' {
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
  return 'WARN'
}

export function ScanResultStep({ scanResults, onRunAudit, onStartKPIs }: ScanResultStepProps) {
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
  
  // Calculate overall scan status (not displayed, used for conditional rendering)
  const scanStatus = calculateScanStatus(scanResults)

  return (
    <div className="flex-1 bg-white p-8 overflow-hidden flex flex-col">
      <div className="max-w-3xl mx-auto space-y-4 flex-1 flex flex-col min-h-0">
        <div>
          <h2 className="text-xl font-semibold mb-1">Scan Result</h2>
        </div>

        {/* Scan Results */}
        <Card className="p-4 border-2 border-gray-200 overflow-visible max-h-[500px]">
          <div className="space-y-2">
            {/* Adobe Analytics Beacons */}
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

            {/* Adobe Launch Container */}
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

            {/* Report Suite IDs */}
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

            {/* JavaScript Objects */}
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

            {/* Scan Duration */}
            <div className="flex items-center gap-2 pt-1 border-t border-gray-200">
              <span className="text-xs font-medium text-gray-900 min-w-[180px]">
                Scan Duration:
              </span>
              <span className="text-xs text-gray-700">
                {scanResults.scan_duration_formatted}
              </span>
            </div>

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
            // PASS or WARN status: Show existing two options
            <>
              <h3 className="text-base font-semibold mb-2">How would you like to proceed?</h3>
              <div className="space-y-2">
                {/* Option 1: Run Full Audit */}
                <Card className="p-3 border-2 border-green-200 bg-green-50/50">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex-1">
                      <p className="text-xs text-gray-700">
                        Get a complete review of your existing tracking setup to identify issues, data gaps, and misconfigurations.
                      </p>
                    </div>
                    <Button
                      onClick={onRunAudit}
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

