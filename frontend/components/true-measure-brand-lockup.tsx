import trueMeasureLockupSvgUrl from "@/src/assets/xerago-truemeasure-lockup.svg"
import trueMeasureMarkIconSvgUrl from "@/src/assets/xerago-truemeasure-mark.svg"
import { cn } from "@/lib/utils"
import { useWhiteLabel } from "@/components/white-label/provider"

export type TrueMeasureBrandVariant =
  | "sidebar-expanded"
  | "sidebar-collapsed"
  | "welcome-inline"
  | "hero"
  | "compact"

export type TrueMeasureBrandLockupProps = Readonly<{
  variant: TrueMeasureBrandVariant
  className?: string
}>

/**
 * Full TrueMeasure lockup matches the login panel asset; collapsed nav uses the mark only.
 */
export function TrueMeasureBrandLockup({ variant, className }: TrueMeasureBrandLockupProps) {
  const { assetUrl, brandName, productName } = useWhiteLabel()
  const customSidebar = assetUrl("sidebar_logo") || assetUrl("logo")
  const customMark = assetUrl("favicon") || assetUrl("logo")
  const alt = `${brandName || productName || "Brand"} — Digital measurement assurance`

  if (variant === "sidebar-collapsed") {
    return (
      <img
        src={customMark || trueMeasureMarkIconSvgUrl}
        alt={brandName || "Brand"}
        className={cn("h-7 w-7 object-contain object-center", className)}
      />
    )
  }

  // The lockup is a wide single-line asset (442:72 ≈ 6.14:1), so size it by width
  // and let height follow — this keeps it from overflowing narrow containers.
  const stacks: Record<
    Exclude<TrueMeasureBrandVariant, "sidebar-collapsed">,
    { root: string; img: string; align: string }
  > = {
    "sidebar-expanded": {
      root: "flex min-w-0 flex-col",
      img: "h-auto w-full max-w-[12.5rem] object-contain object-left",
      align: "text-left",
    },
    "welcome-inline": {
      root: "flex min-w-0 flex-col",
      img: "h-auto w-full max-w-[min(100%,20rem)] object-contain object-left",
      align: "text-left",
    },
    hero: {
      root: "flex flex-col items-center gap-1",
      img: "h-auto w-full max-w-[min(100%,24rem)] object-contain object-center",
      align: "text-center",
    },
    compact: {
      root: "flex min-w-0 flex-col",
      img: "h-auto w-full max-w-[min(100%,18rem)] object-contain object-center",
      align: "text-left",
    },
  }

  const s = stacks[variant]
  const src = customSidebar || trueMeasureLockupSvgUrl

  return (
    <div className={cn(s.root, s.align, className)}>
      <img src={src} alt={alt} className={s.img} loading="lazy" decoding="async" />
    </div>
  )
}
