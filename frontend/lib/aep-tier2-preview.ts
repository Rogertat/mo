/** Release 7A — AEP Tier-2 preview badge helpers. */

import type { AepHealPreviewItem } from "@/lib/audit-auto-heal-service"

export function previewRuleBadgeLabel(item: Pick<AepHealPreviewItem, "action" | "simulated">): string {
  if (item.action === "create") return "NEW"
  if (item.action === "skip_already_healed") return "KEPT"
  if (item.action === "manual_fix_required") return "MANUAL"
  if (item.action === "correct_existing_rule" && item.simulated) return "SIMULATED"
  if (item.action === "correct_existing_rule") return "ADJUST"
  return String(item.action || "RULE").toUpperCase()
}

export function previewRuleBadgeToneClass(
  item: Pick<AepHealPreviewItem, "action" | "simulated">
): string {
  if (item.action === "create") return "bg-emerald-100 text-emerald-800"
  if (item.action === "skip_already_healed") return "bg-slate-100 text-slate-700"
  if (item.action === "manual_fix_required") return "bg-red-100 text-red-800"
  if (item.action === "correct_existing_rule" && item.simulated) {
    return "bg-violet-100 text-violet-800"
  }
  if (item.action === "correct_existing_rule") return "bg-amber-100 text-amber-800"
  return "bg-slate-100 text-slate-700"
}
