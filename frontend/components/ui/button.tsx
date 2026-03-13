import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/15 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-white font-semibold hover:bg-primary-600 active:bg-primary-700 active:scale-[0.98] focus-visible:ring-primary/15",
        destructive: "bg-danger text-white font-semibold hover:bg-[#B91C1C] active:bg-[#991B1B] active:scale-[0.98] focus-visible:ring-danger/15",
        outline: "border-[1.5px] border-primary bg-transparent text-primary font-semibold hover:bg-primary-50 focus-visible:ring-primary/15",
        secondary: "border-[1.5px] border-primary bg-transparent text-primary font-semibold hover:bg-primary-50 focus-visible:ring-primary/15",
        neutral: "border border-gray-200 bg-white text-gray-700 font-normal hover:bg-gray-50 focus-visible:ring-primary/15",
        ghost: "bg-transparent text-gray-700 font-normal hover:bg-gray-100 focus-visible:ring-primary/15",
        link: "bg-transparent text-primary font-normal p-0 hover:underline focus-visible:ring-primary/15",
        success: "bg-gradient-to-br from-success to-[#95dbb8] text-white font-semibold hover:opacity-95 hover:-translate-y-[1px] active:scale-[0.98] focus-visible:ring-primary/15",
        warning: "bg-gradient-to-br from-warning to-[#ffb347] text-white font-semibold hover:opacity-95 hover:-translate-y-[1px] active:scale-[0.98] focus-visible:ring-primary/15",
        info: "bg-gradient-to-br from-info to-[#8a8fdb] text-white font-semibold hover:opacity-95 hover:-translate-y-[1px] active:scale-[0.98] focus-visible:ring-primary/15",
      },
      size: {
        xsmall: "h-7 px-[10px] py-1.5 text-xs",
        sm: "h-8 px-3 py-2 text-[13px]",
        default: "h-9 px-4 py-2.5 text-sm",
        lg: "h-10 px-5 py-3 text-[15px]",
        icon: "h-9 w-9",
        "icon-sm": "h-8 w-8",
        "icon-lg": "h-10 w-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button"
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    )
  }
)
Button.displayName = "Button"

export { Button, buttonVariants }
