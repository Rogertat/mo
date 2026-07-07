"use client"

import { useEffect, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"
import { getDetectedTools } from "@/lib/quick-scan-detected-tools"

interface ScanResultStepProps {
  readonly scanResults: QuickScanResponse | null
  readonly onRunAudit: () => void
  readonly onUrlListAudit: () => void
  readonly hideUrlListAudit?: boolean
  /** When true, shows KPI entry in addition to audit options; URL-list audit still follows hideUrlListAudit. */
  readonly isAdminUser?: boolean
  readonly onStartWithKpi?: () => void
  readonly analyticsImplementationType?: "adobe_analytics" | "aep_websdk"
  readonly projectId?: number
  readonly onToolSelected?: (tool: string) => Promise<void>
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
 * AEP: websdk_detected (Launch/_satellite/window.alloy + /interact or /ee).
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

  // If GTM or GA is present, do not show a hard FAIL just because Adobe/AEP signals are missing.
  // This prevents messages like "Google Tag Manager Not Detected" when GTM is actually present.
  const hasGtmOrGa =
    !!scanResults.gtm_detected ||
    !!scanResults.ga_detected ||
    !!scanResults.js_objects?.hasDataLayer ||
    !!scanResults.js_objects?.hasGoogleTagManager ||
    !!scanResults.js_objects?.hasGtag

  if (passedCount === totalCount) return 'PASS'

  // No Adobe/AEP signals, but GTM/GA exists → treat as at least PARTIALLY PASSED
  if (passedCount === 0 && hasGtmOrGa) return 'PARTIALLY PASSED'

  if (passedCount === 0) return 'FAIL'
  return 'PARTIALLY PASSED'
}

function getImplementationLabel(scanResults: QuickScanResponse) {
  const hasTealium = !!scanResults.tealium_detected || !!scanResults.js_objects?.hasUtag
  const hasLaunch = !!scanResults.launch_container_detected || !!scanResults.js_objects?.hasSatellite
  const hasWebSdk = !!scanResults.websdk_detected || !!scanResults.js_objects?.hasAlloy
  const hasGtm = !!scanResults.gtm_detected || !!scanResults.js_objects?.hasDataLayer || !!scanResults.js_objects?.hasGoogleTagManager
  const hasGa = !!scanResults.ga_detected || !!scanResults.js_objects?.hasGtag

  // Check for combinations with GTM/GA first (most specific)
  if (hasGtm && hasLaunch && hasWebSdk) {
    return "Google Tag Manager + Adobe Launch + AEP Detected."
  }
  if (hasGtm && hasTealium && hasLaunch) {
    return "Google Tag Manager + Tealium iQ + Adobe Launch Detected."
  }
  if (hasGtm && hasTealium) {
    return "Google Tag Manager + Tealium iQ Detected."
  }
  if (hasGtm && hasLaunch) {
    return "Google Tag Manager + Adobe Launch Detected."
  }
  if (hasGtm && hasWebSdk) {
    return "Google Tag Manager + AEP Detected."
  }
  if (hasGa && hasLaunch) {
    return "Google Analytics + Adobe Launch Detected."
  }
  if (hasGa && hasGtm) {
    return "Google Tag Manager Detected."
  }

  // Check for all three first (most specific) - existing combinations
  if (hasTealium && hasLaunch && hasWebSdk) {
    return "Tealium iQ + Adobe Launch + AEP Detected."
  }

  // Then check pairs (most specific combinations first)
  if (hasTealium && hasLaunch) {
    return "Tealium iQ + Adobe Launch Detected."
  }
  if (hasTealium && hasWebSdk) {
    return "Tealium iQ + AEP Detected."
  }
  if (hasLaunch && hasWebSdk) {
    return "Adobe Launch + AEP Detected."
  }

  // Then individual
  if (hasGtm) {
    return "Google Tag Manager Detected."
  }
  if (hasGa) {
    return "Google Analytics Detected."
  }
  if (hasWebSdk) {
    return "AEP Detected."
  }
  if (hasTealium) {
    return "Tealium iQ Detected."
  }
  if (hasLaunch) {
    return "Adobe Launch Detected."
  }

  return "No analytics implementation detected."
}

export function ScanResultStep({
  scanResults,
  onRunAudit,
  onUrlListAudit,
  hideUrlListAudit = false,
  isAdminUser = false,
  onStartWithKpi,
  analyticsImplementationType,
  projectId,
  onToolSelected,
}: ScanResultStepProps) {
  const [selectedTool, setSelectedTool] = useState<string | null>(null)
  const [isUpdating, setIsUpdating] = useState(false)
  const onToolSelectedRef = useRef(onToolSelected)
  onToolSelectedRef.current = onToolSelected

  // When scan finds exactly one tool, persist it as project tool (no radio step).
  useEffect(() => {
    if (!scanResults || !projectId || !onToolSelectedRef.current) return
    const dt = getDetectedTools(scanResults)
    if (dt.count !== 1 || !dt.tools[0]?.value) return
    const value = dt.tools[0].value
    if (selectedTool === value) return
    let cancelled = false
    ;(async () => {
      setIsUpdating(true)
      try {
        await onToolSelectedRef.current!(value)
        if (!cancelled) setSelectedTool(value)
      } catch {
        if (!cancelled) setSelectedTool(null)
      } finally {
        setIsUpdating(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [scanResults, projectId, selectedTool])

  // If scan completes with no tools detected, persist a clear value so dashboards don't show an empty cell.
  useEffect(() => {
    if (!scanResults || !projectId || !onToolSelectedRef.current) return
    const dt = getDetectedTools(scanResults)
    if (dt.count !== 0) return
    const value = "No analytics"
    if (selectedTool === value) return
    let cancelled = false
    ;(async () => {
      setIsUpdating(true)
      try {
        await onToolSelectedRef.current!(value)
        if (!cancelled) setSelectedTool(value)
      } catch {
        if (!cancelled) setSelectedTool(null)
      } finally {
        setIsUpdating(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [scanResults, projectId, selectedTool])

  if (!scanResults) {
    return (
      <div className="flex-1 bg-white p-8 overflow-hidden">
        <div className="max-w-3xl mx-auto">
          <h2 className="text-2xl font-semibold mb-2">Diagnostic Report</h2>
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
  const detectedTools = getDetectedTools(scanResults)
  const isBlocked = !!scanResults.page_blocked
  const needsSelection = detectedTools.count > 1 && !selectedTool
  const canRunAudit = !needsSelection

  const handleToolSelect = async (toolValue: string) => {
    setSelectedTool(toolValue)
    if (projectId && onToolSelected) {
      setIsUpdating(true)
      try {
        await onToolSelected(toolValue)
      } catch (error) {
        console.error("Failed to update project:", error)
        setSelectedTool(null) // Reset on error
      } finally {
        setIsUpdating(false)
      }
    }
  }

  return (
    <div className="flex-1 bg-white overflow-hidden flex flex-col">
      <div className="w-full space-y-4 flex-1 flex flex-col min-h-0">
        {/* Blocked-page warning: the site served a bot/security wall, not its real
            content, so tool detection may be incomplete. Shown above the status so a
            near-empty tool list is never mistaken for "this site has no analytics". */}
        {isBlocked && (
          <div className="p-3 bg-amber-50 border border-amber-300 rounded-lg">
            <div className="flex items-start gap-2">
              <span className="text-amber-600 text-sm font-semibold flex-shrink-0">⚠</span>
              <div className="flex-1">
                <p className="text-sm font-semibold text-amber-800">
                  This site blocked our scanner{scanResults.block_vendor ? ` (${scanResults.block_vendor})` : ""}
                  {scanResults.block_status ? ` — HTTP ${scanResults.block_status}` : ""}
                </p>
                <p className="text-sm text-amber-700 mt-0.5">
                  {scanResults.block_reason ||
                    "The site's bot protection refused automated access."}{" "}
                  Detected tools below may be incomplete — this does <span className="font-semibold">not</span> mean the site has no analytics.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Scan Results - Status Message Only */}
        <div className="flex items-center">
          {/* Status-Specific Messaging */}
          {scanStatus === 'PASS' && (
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-sm text-green-700 font-medium">
              {implLabel}
            </div>
          )}

          {scanStatus === 'PARTIALLY PASSED' && (
            <div className="p-3 bg-green-50 border border-green-200 rounded-lg text-sm text-green-700 font-medium">
              {implLabel}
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

        {/* Tool Selection UI when multiple tools detected */}
        {needsSelection && (
          <div className="p-4 bg-blue-50 border border-blue-200 rounded-lg mb-4">
            <h3 className="text-base font-semibold mb-3 text-gray-900">
              Select which one you want to proceed with:
            </h3>
            <div className="space-y-2">
              {detectedTools.tools.map((tool) => (
                <label
                  key={tool.id}
                  className="flex items-center space-x-2 p-3 rounded-lg border border-gray-200 bg-white hover:bg-gray-50 cursor-pointer transition-colors"
                >
                  <input
                    type="radio"
                    name="analytics-tool"
                    value={tool.value}
                    checked={selectedTool === tool.value}
                    onChange={() => handleToolSelect(tool.value)}
                    disabled={isUpdating}
                    className="w-4 h-4 text-green-600 focus:ring-green-500"
                  />
                  <span className="text-sm font-medium text-gray-900">{tool.label}</span>
                </label>
              ))}
            </div>
            {isUpdating && (
              <p className="text-xs text-gray-500 mt-2">Updating project...</p>
            )}
          </div>
        )}

        {/* Conditional: How would you like to proceed / We recommend - Only show if tool selected or single tool */}
        {!needsSelection && (
          <div className="flex-shrink-0">
          {scanStatus === 'FAIL' ? (
            // FAIL: non-admin — single audit CTA; admin — KPI + full audit
            <>
              <h3 className="text-base font-semibold mb-3">We recommend</h3>
              <div className="space-y-3">
                {isAdminUser ? (
                  <>
                    <Card className="p-4 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors">
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                        <p className="text-sm text-gray-700 leading-relaxed flex-1">
                          Run a full audit to review the current implementation and identify gaps.
                        </p>
                        <Button
                          type="button"
                          onClick={onRunAudit}
                          disabled={!canRunAudit}
                          className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors flex-shrink-0 sm:self-center disabled:opacity-50"
                        >
                          Run full audit
                        </Button>
                      </div>
                    </Card>
                    {/* <Card className="p-4 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors">
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                        <p className="text-sm text-gray-700 leading-relaxed flex-1">
                          If you prefer to manually capture business goals and KPIs and have the analytics implementation done through the system, choose this option.
                        </p>
                        <Button
                          type="button"
                          onClick={() => onStartWithKpi?.()}
                          className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors flex-shrink-0 sm:self-center"
                        >
                          Start with KPI
                        </Button>
                      </div>
                    </Card> */}
                  </>
                ) : (
                  <Card className="p-4 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors">
                    <div className="flex items-center justify-between gap-4">
                      <div className="flex-1">
                        <p className="text-sm text-gray-700 leading-relaxed">
                          Run a full audit to review the current implementation and identify gaps.
                        </p>
                      </div>
                      <Button
                        type="button"
                        onClick={onRunAudit}
                        disabled={!canRunAudit}
                        className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors flex-shrink-0 disabled:opacity-50"
                      >
                        Run Audit of any 25 url
                      </Button>
                    </div>
                  </Card>
                )}
              </div>
            </>
          ) : (
            // PASS or PARTIALLY PASSED status: Show existing two options
            <>
              <h3 className="text-base font-semibold mb-4">How would you like to proceed?</h3>
              <div
                className={
                  hideUrlListAudit
                    ? "mx-auto grid w-full max-w-2xl grid-cols-1 gap-4"
                    : "mx-auto grid w-full max-w-5xl grid-cols-1 gap-4 md:grid-cols-2"
                }
              >
                {isAdminUser ? (
                  <>
                    <Card
                      className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col"
                      onClick={(e) => {
                        e.stopPropagation()
                      }}
                    >
                      <div className="flex flex-col flex-1 gap-4">
                        <p className="text-sm text-gray-700 leading-relaxed">
                          If you&apos;re confident about the current implementation and want to use our algorithmically identified goals, choose this option to receive a full audit, including gap analysis, recommendations, and fixes....
                        </p>
                        <Button
                          type="button"
                          onClick={(e) => {
                            e.preventDefault()
                            e.stopPropagation()
                            onRunAudit()
                          }}
                          disabled={!canRunAudit}
                          className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors w-full disabled:opacity-50"
                        >
                          Run full audit
                        </Button>
                      </div>
                    </Card>
                    {/* <Card
                      className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col"
                      onClick={(e) => {
                        e.stopPropagation()
                      }}
                    >
                      <div className="flex flex-col flex-1 gap-4">
                        <p className="text-sm text-gray-700 leading-relaxed">
                          If you prefer to manually capture business goals and KPIs and have the analytics implementation done through the system, choose this option.
                        </p>
                        <Button
                          type="button"
                          onClick={(e) => {
                            e.preventDefault()
                            e.stopPropagation()
                            onStartWithKpi?.()
                          }}
                          className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors w-full"
                        >
                          Start with KPI
                        </Button>
                      </div>
                    </Card> */}
                  </>
                ) : (
                  <Card 
                    className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col"
                    onClick={(e) => {
                      // Prevent card click from interfering with button
                      e.stopPropagation()
                    }}
                  >
                    <div className="flex flex-col flex-1 gap-4">
                      <Button
                        onClick={(e) => {
                          e.preventDefault()
                          e.stopPropagation()
                          onRunAudit()
                        }}
                        type="button"
                        disabled={!canRunAudit}
                        className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors w-full disabled:opacity-50"
                      >
                        Run Audit of any 25 url
                      </Button>
                    </div>
                  </Card>
                )}

                {!hideUrlListAudit && (
                  <>
                    {/* Option 2: URL List Audit */}
                    <Card className="p-5 border-2 border-green-200 bg-green-50/50 hover:bg-green-50 transition-colors flex flex-col">
                      <div className="flex flex-col flex-1 gap-4">
                        <Button
                          onClick={onUrlListAudit}
                          disabled={!canRunAudit}
                          className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-4 py-1.5 h-9 text-[13px] rounded-lg shadow-sm transition-colors w-full disabled:opacity-50"
                        >
                          Choose and run Specific 25 URLs
                        </Button>
                      </div>
                    </Card>
                  </>
                )}

              </div>
            </>
          )}
          </div>
        )}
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