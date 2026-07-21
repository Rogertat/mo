/**
 * Release 1 — truthful heal status labels and tones.
 */
import {
  healStatusLabel,
  healStatusTone,
  healStatusToneClassName,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"

function healed(verificationStatus?: HealStatusEvent["verificationStatus"]): HealStatusEvent {
  return { action: "healed", at: "2026-07-20T10:00:00Z", verificationStatus }
}

describe("Release 1 heal status truthfulness", () => {
  it("maps every legacy and canonical verification value", () => {
    expect(healStatusLabel(healed())).toBe("Published — verification pending")
    expect(healStatusLabel(healed("published_unverified"))).toBe(
      "Published — verification pending"
    )
    expect(healStatusLabel(healed("pending"))).toBe("Healed · Verifying…")
    expect(healStatusLabel(healed("verifying"))).toBe("Healed · Verifying…")
    expect(healStatusLabel(healed("verified"))).toBe("Healed ✓ Verified")
    expect(healStatusLabel(healed("partial"))).toBe("Healed · Partial")
    expect(healStatusLabel(healed("failed"))).toBe("Heal verify failed")
    expect(healStatusLabel(healed("inconclusive"))).toBe("Proof inconclusive")
    expect(healStatusLabel({ action: "rolled_back", at: "" })).toBe("Rolled back")
  })

  it("never uses green tone unless verified", () => {
    const green = "text-emerald-700"
    expect(healStatusToneClassName(healStatusTone(healed()))).not.toBe(green)
    expect(healStatusToneClassName(healStatusTone(healed("published_unverified")))).not.toBe(green)
    expect(healStatusToneClassName(healStatusTone(healed("pending")))).not.toBe(green)
    expect(healStatusToneClassName(healStatusTone(healed("inconclusive")))).not.toBe(green)
    expect(healStatusToneClassName(healStatusTone(healed("failed")))).not.toBe(green)
    expect(healStatusToneClassName(healStatusTone(healed("verified")))).toBe(green)
  })

  it("renders unverifiable / inconclusive as amber inconclusive tone", () => {
    expect(healStatusTone(healed("inconclusive"))).toBe("inconclusive")
    expect(healStatusToneClassName(healStatusTone(healed("inconclusive")))).toBe("text-amber-700")
    expect(healStatusLabel(healed("inconclusive"))).toMatch(/inconclusive/i)
  })

  it("publish success without proof is Published/Unverified (blue pending tone)", () => {
    expect(healStatusTone(healed("published_unverified"))).toBe("pending")
    expect(healStatusToneClassName(healStatusTone(healed("published_unverified")))).toBe(
      "text-blue-700"
    )
    expect(healStatusLabel(healed("published_unverified"))).toBe(
      "Published — verification pending"
    )
  })

  it("Release 5 verifying transition uses amber verifying tone until verified", () => {
    expect(healStatusLabel(healed("verifying"))).toBe("Healed · Verifying…")
    expect(healStatusTone(healed("verifying"))).toBe("pending")
    expect(healStatusToneClassName(healStatusTone(healed("verifying")))).not.toBe(
      "text-emerald-700"
    )
    expect(healStatusLabel(healed("verified"))).toBe("Healed ✓ Verified")
    expect(healStatusToneClassName(healStatusTone(healed("verified")))).toBe("text-emerald-700")
  })

  it("keeps rollback history label unchanged", () => {
    expect(healStatusLabel({ action: "rolled_back", at: "2026-07-20T12:00:00Z" })).toBe(
      "Rolled back"
    )
    expect(healStatusTone({ action: "rolled_back", at: "" })).toBe("rollback")
  })
})
