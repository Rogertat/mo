import trueMeasureLockupPngUrl from "@/src/assets/truemeasure-lockup-v1.png"
import trueMeasureMarkIconSvgUrl from "@/src/assets/truemeasure-mark-icon.svg"
import { cn } from "@/lib/utils"

const LOCKUP_ALT = "TrueMeasure by Xerago — Digital measurement assurance"

export type TrueMeasureBrandVariant =
  | "sidebar-expanded"
  | "sidebar-collapsed"
  | "welcome-inline"
  | "hero"
  | "compact"

export interface TrueMeasureBrandLockupProps {
  variant: TrueMeasureBrandVariant
  className?: string
}

/**
 * Full TrueMeasure lockup matches the login panel asset; collapsed nav uses the mark only.
 */
export function TrueMeasureBrandLockup({ variant, className }: TrueMeasureBrandLockupProps) {
  if (variant === "sidebar-collapsed") {
    return (
      <img
        src={trueMeasureMarkIconSvgUrl}
        alt="TrueMeasure"
        className={cn("h-7 w-7 object-contain object-center", className)}
      />
    )
  }

  const stacks: Record<
    Exclude<TrueMeasureBrandVariant, "sidebar-collapsed">,
    { root: string; img: string; align: string }
  > = {
    "sidebar-expanded": {
      root: "flex min-w-0 flex-col",
      img: "h-9 w-auto max-w-[min(100%,12rem)] object-contain object-left sm:h-10",
      align: "text-left",
    },
    "welcome-inline": {
      root: "flex min-w-0 flex-col",
      img: "h-11 w-auto max-w-[min(100%,20rem)] object-contain object-left sm:h-12",
      align: "text-left",
    },
    hero: {
      root: "flex flex-col items-center gap-1",
      img: "h-16 w-auto max-w-[min(100%,20rem)] object-contain",
      align: "text-center",
    },
    compact: {
      root: "flex min-w-0 flex-col",
      img: "h-11 w-auto max-w-[min(100%,20rem)] object-contain object-center sm:h-12",
      align: "text-left",
    },
  }

  const s = stacks[variant]

  return (
    <div className={cn(s.root, s.align, className)}>
      <img src={trueMeasureLockupPngUrl} alt={LOCKUP_ALT} className={s.img} loading="lazy" decoding="async" />
    </div>
  )
}
