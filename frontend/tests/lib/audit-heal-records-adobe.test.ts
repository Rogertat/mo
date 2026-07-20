import {
  healScoreDeltaDetail,
  healStatusLabel,
  mergeAdobeHealRecordsFromBackend,
  saveHealRecordsForBatch,
  updateHealRecordVerification,
  readHealRecords,
  writeHealRecords,
} from "../../lib/audit-heal-records"

describe("audit-heal-records adobe verification", () => {
  const projectId = 99001
  const storageKey =
    "https://example.com/apply::Form & Engagement Tracking Audit::form_tracking_1_formStart::0"

  beforeEach(() => {
    writeHealRecords(projectId, {})
  })

  it("stores published_unverified for adobe heal until runtime proof runs", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_1",
      configId: 9,
      issueTypes: ["Form"],
      categories: ["Form & Engagement Tracking Audit"],
      scenarioIds: ["form_tracking_1_formStart"],
      platform: "adobe_launch",
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "form_tracking_1_formStart",
          status: "FAIL",
          url: "https://example.com/apply",
        },
      },
      beforeHealthScore: 52,
    })

    const record = readHealRecords(projectId)[storageKey]
    expect(record.verificationStatus).toBe("published_unverified")
    expect(healStatusLabel(record.history?.[0] || { action: "healed", at: "" })).toBe(
      "Published — verification pending"
    )
  })

  it("updates verification result after re-audit", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_1",
      configId: 9,
      issueTypes: ["Form"],
      categories: ["Form & Engagement Tracking Audit"],
      platform: "adobe_launch",
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "form_tracking_1_formStart",
          status: "FAIL",
          url: "https://example.com/apply",
        },
      },
      beforeHealthScore: 52,
    })

    updateHealRecordVerification(
      projectId,
      {
        [storageKey]: {
          scenarioId: "form_tracking_1_formStart",
          url: "https://example.com/apply",
          category: "Form & Engagement Tracking Audit",
          beforeStatus: "FAIL",
          afterStatus: "PASS",
          verificationStatus: "verified",
          beforeHealthScore: 52,
          afterHealthScore: 71,
          scoreDelta: 19,
          beforeCategoryScore: 40,
          afterCategoryScore: 58,
          categoryScoreDelta: 18,
        },
      },
      { beforeHealthScore: 52, verificationAuditId: 123 }
    )

    const record = readHealRecords(projectId)[storageKey]
    expect(record.verificationStatus).toBe("verified")
    expect(record.afterHealthScore).toBe(71)
    expect(record.scoreDelta).toBe(19)
    expect(record.categoryScoreDelta).toBe(18)
    expect(healStatusLabel(record.history?.[0] || { action: "healed", at: "" })).toBe(
      "Healed ✓ Verified"
    )
    expect(healScoreDeltaDetail(record).overall).toBe("Health score 52 → 71 (+19)")
  })

    it("drops orphan local heal records that are missing from backend history", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_orphan",
      configId: 9,
      issueTypes: ["Form"],
      categories: ["Form & Engagement Tracking Audit"],
      platform: "adobe_launch",
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          auto_tag_schema_details: {
            adobe_heal_history: [],
          },
        },
      ],
    })

    expect(merged[storageKey]).toBeUndefined()
    expect(readHealRecords(projectId)[storageKey]).toBeUndefined()
  })

  it("characterization: healed event without verificationStatus is Published — verification pending", () => {
    expect(healStatusLabel({ action: "healed", at: "2026-07-20T10:00:00Z" })).toBe(
      "Published — verification pending"
    )
  })

  it("characterization: maps every current verificationStatus label", () => {
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "published_unverified" })
    ).toBe("Published — verification pending")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "pending" })
    ).toBe("Healed · Verifying…")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "verifying" })
    ).toBe("Healed · Verifying…")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "verified" })
    ).toBe("Healed ✓ Verified")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "partial" })
    ).toBe("Healed · Partial")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "failed" })
    ).toBe("Heal verify failed")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "inconclusive" })
    ).toBe("Proof inconclusive")
    expect(healStatusLabel({ action: "rolled_back", at: "" })).toBe("Rolled back")
  })
})
