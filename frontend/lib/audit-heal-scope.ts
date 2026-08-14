/** Heal selection coverage — warn when only a fraction of failures are selected. */

export const HEAL_SCOPE_WARN_COVERAGE_RATIO = 0.5

export type HealScopeCoverage = {
  selectedCount: number
  eligibleTotal: number
  coverageRatio: number
  coveragePercent: number
  isPartialSelection: boolean
  shouldWarnScope: boolean
  warningMessage: string | null
}

export function computeHealScopeCoverage(
  selectedCount: number,
  eligibleTotal: number
): HealScopeCoverage {
  const safeSelected = Math.max(0, selectedCount)
  const safeTotal = Math.max(0, eligibleTotal)
  let coverageRatio = 0
  if (safeTotal > 0) {
    coverageRatio = Math.min(1, safeSelected / safeTotal)
  } else if (safeSelected > 0) {
    coverageRatio = 1
  }
  const isPartialSelection = safeSelected > 0 && safeTotal > 0 && safeSelected < safeTotal
  const shouldWarnScope =
    isPartialSelection && coverageRatio < HEAL_SCOPE_WARN_COVERAGE_RATIO

  let warningMessage: string | null = null
  if (isPartialSelection) {
    const percent = Math.round(coverageRatio * 100)
    if (shouldWarnScope) {
      warningMessage = `Only ${safeSelected} of ${safeTotal} healable issues are selected (${percent}%). Auto Heal may deploy rules for a narrow subset — the audit can still fail after deploy. Select more issues or confirm partial heal.`
    } else {
      warningMessage = `${safeSelected} of ${safeTotal} healable issues selected (${percent}%). Remaining failures will not be addressed by this deploy.`
    }
  }

  return {
    selectedCount: safeSelected,
    eligibleTotal: safeTotal,
    coverageRatio,
    coveragePercent: Math.round(coverageRatio * 100),
    isPartialSelection,
    shouldWarnScope,
    warningMessage,
  }
}
