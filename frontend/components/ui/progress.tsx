"use client"

import * as React from "react"
import * as ProgressPrimitive from "@radix-ui/react-progress"

import { cn } from "@/lib/utils"

type ProgressProps = React.ComponentPropsWithoutRef<typeof ProgressPrimitive.Root> & {
  indicatorClassName?: string
}

const Progress = React.forwardRef<
  React.ElementRef<typeof ProgressPrimitive.Root>,
  ProgressProps
>(({ className, value, indicatorClassName, ...props }, ref) => (
  <ProgressPrimitive.Root
    ref={ref}
    className={cn("relative h-[6px] w-full overflow-hidden rounded-full bg-gray-200", className)}
    {...props}
  >
    {/*
      Use value-based thresholds to choose fill color:
      0–50%  -> success
      51–80% -> warning
      81–100 -> danger
    */}
    <ProgressPrimitive.Indicator
      className={cn(
        "h-full w-full flex-1 transition-all",
        indicatorClassName ??
          (() => {
            const v = value || 0
            if (v <= 50) return "bg-success"
            if (v <= 80) return "bg-warning"
            return "bg-danger"
          })()
      )}
      style={{ transform: `translateX(-${100 - (value || 0)}%)` }}
    />
  </ProgressPrimitive.Root>
))
Progress.displayName = ProgressPrimitive.Root.displayName

export { Progress }
