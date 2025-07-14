"use client"

import { cn } from "@/lib/utils"
import { useProgress } from "@/context/progress-context"
import React, { useState } from "react"
import { ChevronUp, ChevronDown } from "lucide-react"

const mainStepsConfig = [
  {
    key: "xdr",
    name: "Step 1 - Design",
    subSteps: [
      { key: "define-goals", name: "Define Goals" },
      { key: "preview", name: "Preview" },
    ],
  },
  {
    key: "auto-tag",
    name: "Step 2 - Deploy",
    subSteps: [
      { key: "configure", name: "Configure" },
      { key: "paste-code", name: "Get code" },
    ],
  },
  {
    key: "xrapper",
    name: "Step 3 - Validate",
    subSteps: [{ key: "run-xrapper", name: "Validate" }],
  },
] as const

export function GlobalStatusBar() {
  const { currentMainStep, currentSubStep } = useProgress()
  const [isCollapsed, setIsCollapsed] = useState(false)

  const currentMainStepIndex = mainStepsConfig.findIndex((step) => step.key === currentMainStep)
  const currentSubStepIndex = currentMainStepIndex >= 0 
    ? mainStepsConfig[currentMainStepIndex].subSteps.findIndex((s) => s.key === currentSubStep)
    : -1

  return (
    <div className="w-full bg-background border-b border-gray-200 py-4 px-8 shadow-sm">
      <div className="flex items-center justify-between max-w-7xl mx-auto">
        {isCollapsed ? (
          <div className="flex items-center justify-between w-full">
            <span className="text-lg font-semibold text-gray-700">Your Progress</span>
            <button
              onClick={() => setIsCollapsed(false)}
              className="p-1 rounded-full hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
              aria-label="Expand status bar"
            >
              <ChevronDown className="h-5 w-5 text-gray-600" />
            </button>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-center flex-1 space-x-4">
              {mainStepsConfig.map((mainStep, mainIndex) => (
                <React.Fragment key={mainStep.key}>
                  <div className="flex items-center gap-4">
                    <span className="text-sm font-semibold whitespace-nowrap text-gray-700">
                      {mainStep.name}
                    </span>
                    {mainStep.subSteps.map((subStep, subIndex) => {
                      const isActiveSubStep = 
                        currentMainStep === mainStep.key && 
                        currentSubStep === subStep.key

                      // A substep is completed if:
                      // 1. We're on a later main step, OR
                      // 2. We're on the same main step but a later substep
                      const isCompletedSubStep =
                        currentMainStepIndex > mainIndex ||
                        (currentMainStepIndex === mainIndex && currentSubStepIndex > subIndex)

                      // Only show as active/green if it's truly the current step or completed
                      const shouldHighlight = isActiveSubStep || isCompletedSubStep

                      return (
                        <div
                          key={subStep.key}
                          className={cn(
                            "flex items-center px-4 py-2 rounded-full text-sm whitespace-nowrap transition-colors",
                            shouldHighlight
                              ? "bg-green-600 text-white"
                              : "bg-gray-200 text-gray-700",
                          )}
                        >
                          {subStep.name}
                        </div>
                      )
                    })}
                  </div>
                  {mainIndex < mainStepsConfig.length - 1 && (
                    <span className="text-gray-400 text-xl font-bold mx-2">→</span>
                  )}
                </React.Fragment>
              ))}
            </div>
            <button
              onClick={() => setIsCollapsed(true)}
              className="p-1 rounded-full hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-primary ml-4"
              aria-label="Collapse status bar"
            >
              <ChevronUp className="h-5 w-5 text-gray-600" />
            </button>
          </>
        )}
      </div>
    </div>
  )
}