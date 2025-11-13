"use client"

import { Circle, ScanSearch, BarChart3, CheckCircle2 } from "lucide-react"
import { cn } from "@/lib/utils"

interface Step {
  id: number
  title: string
  description: string
  icon: React.ComponentType<{ className?: string }>
}

interface ProjectSetupSidebarProps {
  readonly currentStep: number
}

const steps: Step[] = [
  {
    id: 1,
    title: "Create Project",
    description: "Enter website details",
    icon: Circle,
  },
  {
    id: 2,
    title: "Quick Scan",
    description: "Detect Implemenation",
    icon: ScanSearch,
  },
  {
    id: 3,
    title: "Take Action",
    description: "Review audit results",
    icon: BarChart3,
  },
]

export function ProjectSetupSidebar({ currentStep }: ProjectSetupSidebarProps) {
  return (
    <div className="bg-[#166534] text-white p-8 flex flex-col h-full min-h-[600px] justify-start pt-12">
      <div className="mb-12">
        <h2 className="text-2xl font-semibold mb-2">Project Setup</h2>
        <p className="text-sm text-white/80">
          Enter a few details to begin your project setup.
        </p>
      </div>

      <div className="space-y-0">
        {steps.map((step, index) => {
          const Icon = step.icon
          const isActive = step.id === currentStep
          const isLast = index === steps.length - 1

          const isCompleted = step.id < currentStep

          return (
            <div key={step.id} className="relative pb-8">
              <div className="flex items-start gap-4">
                <div className="relative flex-shrink-0 z-10">
                  {(() => {
                    if (isCompleted) {
                      return (
                        <div className="w-10 h-10 rounded-full bg-[#22c55e] border-2 border-white flex items-center justify-center">
                          <CheckCircle2 className="w-5 h-5 text-white" />
                        </div>
                      );
                    }
                    if (isActive) {
                      return (
                        <div className="w-10 h-10 rounded-full bg-[#22c55e] border-2 border-white flex items-center justify-center">
                          <Icon className="w-5 h-5 text-white" />
                        </div>
                      );
                    }
                    return (
                      <div className="w-10 h-10 rounded-full border-2 border-white/30 flex items-center justify-center bg-transparent">
                        <Icon className="w-5 h-5 text-white/50" />
                      </div>
                    );
                  })()}
                </div>
                <div className="flex-1 pt-1">
                  <h3
                    className={cn(
                      "text-sm font-medium mb-1",
                      isActive ? "text-white" : "text-white/70"
                    )}
                  >
                    {step.title}
                  </h3>
                  <p className="text-xs text-white/60">{step.description}</p>
                </div>
              </div>
              {!isLast && (
                <div className="absolute left-5 top-10 w-0.5 h-12 border-l-2 border-dashed border-white/30" />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

