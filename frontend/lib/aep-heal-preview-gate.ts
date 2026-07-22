/**
 * Release 3 — AEP Confirm & Apply gating.
 * Confirm stays disabled until a successful preview exists and has work to do.
 */

export type AepHealPreviewGateInput = {
  deploying: boolean
  isEditor: boolean
  loading: boolean
  preview: {
    nothing_to_do?: boolean
    live_binding_blocked?: boolean
    datastream_binding?: { live_required_error?: string }
  } | null
  previewError?: string | null
}

export function isAepConfirmApplyDisabled(input: AepHealPreviewGateInput): boolean {
  if (input.deploying) return true
  if (input.isEditor) return false
  if (input.loading) return true
  if (input.previewError) return true
  if (!input.preview) return true
  if (input.preview.nothing_to_do === true) return true
  if (aepDirectApplyBlockedReason({ preview: input.preview })) return true
  return false
}

export function aepDirectApplyBlockedReason(input: {
  preview: {
    nothing_to_do?: boolean
    live_binding_blocked?: boolean
    datastream_binding?: { live_required_error?: string }
  } | null
}): string | null {
  if (!input.preview) {
    return "The preview has not finished loading yet — review the plan, then confirm."
  }
  if (input.preview.nothing_to_do) {
    return "There is nothing to deploy for this selection — every item is already healed or has no automatic fix."
  }
  const liveError = String(input.preview.datastream_binding?.live_required_error || "").trim()
  if (liveError) return liveError
  if (input.preview.live_binding_blocked) {
    return "Live datastream binding is required but AEP Platform access is simulated — connect live AEP before applying."
  }
  return null
}
