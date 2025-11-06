"use client"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"

interface ScanResultStepProps {
  onRunAudit: () => void
  onStartKPIs: () => void
}

export function ScanResultStep({ onRunAudit, onStartKPIs }: ScanResultStepProps) {
  return (
    <div className="flex-1 bg-white p-8 overflow-y-auto">
      <div className="max-w-3xl mx-auto space-y-8">
        <div>
          <h2 className="text-2xl font-semibold mb-2">Scan Result</h2>
        </div>

        {/* Tracking Detected Card */}
        <Card className="p-6 border-2 border-gray-200">
          <div className="flex items-center gap-4 mb-4">
            <div className="relative w-16 h-16">
              <div className="absolute inset-0 rounded-full bg-green-100 flex items-center justify-center">
                <span className="text-lg font-semibold text-[#166534]">100%</span>
              </div>
            </div>
            <div className="flex-1">
              <h3 className="text-lg font-semibold mb-2">Tracking detected</h3>
              <div className="w-full bg-gray-200 rounded-full h-2 mb-2">
                <div className="bg-[#22c55e] h-2 rounded-full" style={{ width: "100%" }} />
              </div>
              <p className="text-sm text-gray-600">
                Your website already has tracking implemented. Choose how you'd like to proceed.
              </p>
            </div>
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

