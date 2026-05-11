import trueMeasureWordmarkSvgUrl from "@/src/assets/truemeasure-logo-v1.svg"
import trueMeasureMarkIconSvgUrl from "@/src/assets/truemeasure-mark-icon.svg"
import { cn } from "@/lib/utils"

const TAGLINE = "Digital measurement assurance"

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
 * TrueMeasure wordmark (SVG) plus Xerago line and tagline as real text so the
 * tagline stays solid — the bundled PNG baked in edge-fade on the tagline.
 */
export function TrueMeasureBrandLockup({ variant, className }: TrueMeasureBrandLockupProps) {
  if (variant === "sidebar-collapsed") {
    return (
      <img
        src={trueMeasureMarkIconSvgUrl}
        alt="TrueMeasure"
        className={cn("h-6 w-6 object-contain object-center", className)}
      />
    )
  }

  const stacks: Record<
    Exclude<TrueMeasureBrandVariant, "sidebar-collapsed">,
    { root: string; xerago: string; img: string; tagline: string; align: string }
  > = {
    "sidebar-expanded": {
      root: "flex min-w-0 flex-col gap-0.5",
      xerago: "text-[10px] font-bold leading-none tracking-[0.14em] text-[#249E5E]",
      img: "h-[22px] w-auto max-w-[min(100%,9.5rem)] object-contain object-left",
      tagline:
        "text-[7px] font-semibold uppercase leading-tight tracking-[0.16em] text-neutral-800 sm:text-[8px]",
      align: "text-left",
    },
    "welcome-inline": {
      root: "flex min-w-0 flex-col gap-0.5",
      xerago: "text-[10px] font-bold leading-none tracking-[0.14em] text-[#249E5E]",
      img: "h-8 w-auto max-w-[220px] object-contain object-left",
      tagline:
        "text-[8px] font-semibold uppercase leading-tight tracking-[0.15em] text-neutral-800",
      align: "text-left",
    },
    hero: {
      root: "flex flex-col items-center gap-1",
      xerago: "text-xs font-bold tracking-[0.16em] text-[#249E5E]",
      img: "h-16 w-auto max-w-[min(100%,20rem)] object-contain",
      tagline:
        "text-center text-[10px] font-semibold uppercase leading-snug tracking-[0.14em] text-neutral-800",
      align: "text-center",
    },
    compact: {
      root: "flex min-w-0 flex-col gap-0.5",
      xerago: "text-[10px] font-bold leading-none tracking-[0.14em] text-[#249E5E]",
      img: "h-9 w-auto max-w-[200px] object-contain object-left",
      tagline:
        "text-[8px] font-semibold uppercase leading-tight tracking-[0.14em] text-neutral-800",
      align: "text-left",
    },
  }

  const s = stacks[variant]

  return (
    <div className={cn(s.root, s.align, className)}>
      <span className={s.xerago}>XERAGO</span>
      <img src={trueMeasureWordmarkSvgUrl} alt="TrueMeasure" className={s.img} />
      <span className={s.tagline}>{TAGLINE}</span>
    </div>
  )
}
