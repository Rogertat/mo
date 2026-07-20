/**
 * Release 3 — AEP Confirm & Apply gating.
 */
import {
  aepDirectApplyBlockedReason,
  isAepConfirmApplyDisabled,
} from "@/lib/aep-heal-preview-gate"

describe("aep-heal-preview-gate (Release 3)", () => {
  it("disables Confirm while preview is loading or missing", () => {
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: true,
        preview: null,
      })
    ).toBe(true)

    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: false,
        preview: null,
      })
    ).toBe(true)
  })

  it("disables Confirm when preview has nothing_to_do", () => {
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: false,
        preview: { nothing_to_do: true },
      })
    ).toBe(true)
  })

  it("enables Confirm when preview succeeds with work to do", () => {
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: false,
        preview: { nothing_to_do: false },
        previewError: null,
      })
    ).toBe(false)
  })

  it("does not gate editor Send request on preview", () => {
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: true,
        loading: true,
        preview: null,
      })
    ).toBe(false)
  })

  it("blocks direct apply when preview is missing or nothing_to_do", () => {
    expect(aepDirectApplyBlockedReason({ preview: null })).toMatch(/preview has not finished/i)
    expect(aepDirectApplyBlockedReason({ preview: { nothing_to_do: true } })).toMatch(
      /nothing to deploy/i
    )
    expect(aepDirectApplyBlockedReason({ preview: { nothing_to_do: false } })).toBeNull()
  })
})
