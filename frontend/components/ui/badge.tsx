import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const badgeVariants = cva(
  "inline-flex items-center rounded-full px-2 py-1 text-[11px] font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-primary/15 focus:ring-offset-2",
  {
    variants: {
      // Keep original variants for compatibility, add design-system status variants
      variant: {
        default:
          "border border-transparent bg-primary text-white",
        secondary:
          "border border-transparent bg-secondary text-white",
        destructive:
          "border border-transparent bg-danger text-white",
        outline: "border border-gray-200 text-gray-700",

        // Design system status badges
        completed: "border border-transparent bg-success-light text-success",
        pending: "border border-transparent bg-warning-light text-warning",
        failed: "border border-transparent bg-danger-light text-danger",
        running: "border border-transparent bg-info-light text-info",
        inactive: "border border-transparent bg-gray-100 text-gray-500",
        active: "border border-transparent bg-success-light text-success",
      },
      size: {
        sm: "text-[11px] px-1.5 py-0.5",
        md: "text-[12px] px-2 py-1",
        lg: "text-[13px] px-2.5 py-1.5",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "md",
    },
  }
)

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, size, ...props }: BadgeProps) {
  return (
    <div
      className={cn(badgeVariants({ variant, size }), className)}
      {...props}
    />
  )
}

export { Badge, badgeVariants }
