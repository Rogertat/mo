"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { QuickScanResponse } from "@/lib/audit-api"

interface ScanResultStepProps {
  scanResults: QuickScanResponse | null
  onRunAudit: () => void
  onStartKPIs: () => void
}

export function ScanResultStep({ scanResults, onRunAudit, onStartKPIs }: ScanResultStepProps) {
  if (!scanResults) {
    return (
      <div className="flex-1 bg-white p-8 overflow-y-auto">
        <div className="max-w-3xl mx-auto">
          <h2 className="text-2xl font-semibold mb-2">Scan Result</h2>
          <p className="text-gray-600">No scan results available.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 bg-white p-8 overflow-y-auto max-h-[calc(90vh-4rem)]">
      <div className="max-w-3xl mx-auto space-y-8">
        <div>
          <h2 className="text-2xl font-semibold mb-2">Scan Result</h2>
        </div>

        {/* Scan Results */}
        <Card className="p-6 border-2 border-gray-200 overflow-visible">
          <div className="space-y-4">
            {/* Adobe Analytics Beacons */}
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-gray-900 min-w-[200px]">
                Adobe Analytics Beacons:
              </span>
              {scanResults.adobe_beacons_detected ? (
                <span className="text-sm font-semibold text-green-600">PASS</span>
              ) : (
                <span className="text-sm font-semibold text-red-600">FAIL</span>
              )}
            </div>

            {/* Adobe Launch Container */}
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-gray-900 min-w-[200px]">
                Adobe Launch Container:
              </span>
              {scanResults.launch_container_detected ? (
                <span className="text-sm font-semibold text-green-600">PASS</span>
              ) : (
                <span className="text-sm font-semibold text-red-600">FAIL</span>
              )}
            </div>

            {/* Report Suite IDs */}
            <div className="flex items-start gap-3">
              <span className="text-sm font-medium text-gray-900 min-w-[200px]">
                Report Suite IDs (RSIDs):
              </span>
              <div className="flex-1">
                {scanResults.rsids_found.length > 0 ? (
                  <>
                    <span className="text-sm font-semibold text-green-600">PASS</span>
                    <div className="mt-2 space-y-1">
                      {scanResults.rsids_found.map((rsid, index) => (
                        <div key={index} className="text-sm text-gray-700 pl-4">
                          └─ {rsid}
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <span className="text-sm font-semibold text-red-600">FAIL</span>
                )}
              </div>
            </div>

            {/* JavaScript Objects */}
            <div className="flex items-start gap-3">
              <span className="text-sm font-medium text-gray-900 min-w-[200px]">
                JavaScript Objects:
              </span>
              <div className="flex-1 space-y-1">
                <div className="text-sm text-gray-700">
                  └─ window.s: {scanResults.js_objects.hasS ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
                <div className="text-sm text-gray-700">
                  └─ window._satellite: {scanResults.js_objects.hasSatellite ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
                <div className="text-sm text-gray-700">
                  └─ window.AppMeasurement: {scanResults.js_objects.hasAppMeasurement ? (
                    <span className="text-green-600">✓</span>
                  ) : (
                    <span className="text-red-600">✗</span>
                  )}
                </div>
              </div>
            </div>

            {/* Scan Duration */}
            <div className="flex items-center gap-3 pt-2 border-t border-gray-200">
              <span className="text-sm font-medium text-gray-900 min-w-[200px]">
                Scan Duration:
              </span>
              <span className="text-sm text-gray-700">
                {scanResults.scan_duration_formatted}
              </span>
            </div>

            {/* Error message if scan failed */}
            {scanResults.error && (
              <div className="pt-2 border-t border-red-200">
                <p className="text-sm text-red-600">Error: {scanResults.error}</p>
              </div>
            )}
          </div>
        </Card>

        {/* How would you like to proceed */}
        <div>
          <h3 className="text-lg font-semibold mb-4">How would you like to proceed?</h3>
          <div className="space-y-4">
            {/* Option 1: Run Full Audit */}
            <Card className="p-6 border-2 border-green-200 bg-green-50/50">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <p className="text-sm text-gray-700">
                    Get a complete review of your existing tracking setup to identify issues, data gaps, and misconfigurations.
                  </p>
                </div>
                <Button
                  onClick={onRunAudit}
                  className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-6 py-2 h-10 rounded-md shadow-sm transition-colors flex-shrink-0"
                >
                  Run Full Audit
                </Button>
              </div>
            </Card>

            {/* Option 2: Start with KPIs */}
            <Card className="p-6 border-2 border-green-200 bg-green-50/50">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <p className="text-sm text-gray-700">
                    Skip the audit and choose the business KPIs you want to track and measure.
                  </p>
                </div>
                <Button
                  onClick={onStartKPIs}
                  className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-6 py-2 h-10 rounded-md shadow-sm transition-colors flex-shrink-0"
                >
                  Start with KPIs
                </Button>
              </div>
            </Card>
          </div>
        </div>
      </div>
    </div>
  )
}

