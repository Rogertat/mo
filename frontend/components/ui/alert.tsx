import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const alertVariants = cva(
  "relative w-full rounded-lg border px-4 py-3 [&>svg~*]:pl-9 [&>svg+div]:translate-y-[-3px] [&>svg]:absolute [&>svg]:left-4 [&>svg]:top-3 [&>svg]:h-5 [&>svg]:w-5 [&>svg]:rounded-full [&>svg]:p-0.5",
  {
    variants: {
      variant: {
        default: "bg-gray-100 border-gray-200 text-gray-900 [&>svg]:text-gray-500",
        success: "bg-success-light border-success-light text-gray-900 [&>svg]:text-success",
        error: "bg-danger-light border-danger-light text-gray-900 [&>svg]:text-danger",
        warning: "bg-warning-light border-warning-light text-gray-900 [&>svg]:text-warning",
        info: "bg-info-light border-info-light text-gray-900 [&>svg]:text-info",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

const Alert = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement> & VariantProps<typeof alertVariants>
>(({ className, variant, ...props }, ref) => (
  <div
    ref={ref}
    role="alert"
    className={cn(alertVariants({ variant }), className)}
    {...props}
  />
))
Alert.displayName = "Alert"

const AlertTitle = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, children, ...props }, ref) => 
  children ? (
    <h5
      ref={ref}
      className={cn("mb-1 text-body-md font-semibold leading-none tracking-tight text-gray-900", className)}
      {...props}
    >
      {children}
    </h5>
  ) : null
)
AlertTitle.displayName = "AlertTitle"

const AlertDescription = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn("text-body-md text-gray-700 [&_p]:leading-relaxed", className)}
    {...props}
  />
))
AlertDescription.displayName = "AlertDescription"

export { Alert, AlertTitle, AlertDescription }
