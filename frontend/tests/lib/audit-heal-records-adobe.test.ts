import {
  healScoreDeltaDetail,
  healStatusLabel,
  healVerificationSummary,
  buildHealStatusDisplayEvent,
  isHealRecordAwaitingProof,
  isHealRecordReadyForRollback,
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

  it("stores verifying for adobe heal while deferred runtime proof runs", () => {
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
    expect(record.verificationStatus).toBe("verifying")
    expect(healStatusLabel(record.history?.[0] || { action: "healed", at: "" })).toBe(
      "Verifying…"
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
      "Verification passed"
    )
    expect(healScoreDeltaDetail(record).overall).toBe("Health score 52 → 71 (+19)")
  })

  it("backfills implementationId from healed history for rollback toggle", () => {
    writeHealRecords(projectId, {
      [storageKey]: {
        rowKey: "Form & Engagement Tracking Audit::form_tracking_1_formStart::0",
        url: "https://example.com/apply",
        issueTypes: ["Form"],
        categories: ["Form & Engagement Tracking Audit"],
        history: [
          {
            action: "healed",
            at: "2026-07-22T10:00:00Z",
            implementationId: "adobe_impl_1",
            verificationStatus: "published_unverified",
          },
        ],
      },
    })

    const record = readHealRecords(projectId)[storageKey]
    expect(record.implementationId).toBe("adobe_impl_1")
    expect(isHealRecordReadyForRollback(record, "adobe_launch")).toBe(true)
  })

  it("keeps local heal records while backend deploy is still in flight", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_inflight",
      configId: 9,
      issueTypes: ["Form"],
      categories: ["Form & Engagement Tracking Audit"],
      platform: "adobe_launch",
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_inflight",
                config_id: 9,
                row_keys: [storageKey],
                heal_manifest: {
                  deploy_status: "running",
                  heal_context: { row_keys: [storageKey] },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[storageKey]?.implementationId).toBe("adobe_impl_inflight")
    expect(isHealRecordReadyForRollback(merged[storageKey], "adobe_launch")).toBe(true)
  })

  it("preserves verifying local heal records while backend history still lags", () => {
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

    expect(merged[storageKey]?.implementationId).toBe("adobe_impl_orphan")
    expect(isHealRecordAwaitingProof(merged[storageKey])).toBe(true)
    expect(isHealRecordReadyForRollback(merged[storageKey], "adobe_launch")).toBe(true)
  })

  it("clears endless Verifying when backend settles as PUBLISHED_UNVERIFIED", () => {
    // Regression: xerabank Launch dropdown (2026-08-10) stayed on Verifying…
    // after deploy finished with proof_ran=false / PUBLISHED_UNVERIFIED because
    // optimistic verifying outranked completion and awaited-proof included that status.
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_156_1786341423",
      configId: 156,
      issueTypes: ["Dark Data"],
      categories: ["Tag Presence Audit"],
      scenarioIds: ["cdp_launch_dropdown_1"],
      platform: "adobe_launch",
    })
    expect(readHealRecords(projectId)[storageKey]?.verificationStatus).toBe("verifying")

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 156,
          implementation_id: "adobe_impl_156_1786341423",
          completion_details: {
            implementation_id: "adobe_impl_156_1786341423",
            verification_status: "PUBLISHED_UNVERIFIED",
            proof_skip_reason: "deferred_proof_disabled",
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_156_1786341423",
                config_id: 156,
                completed_at: "2026-08-10T11:31:08.000Z",
                row_keys: [storageKey],
                heal_manifest: {
                  deploy_status: "completed",
                  status: "completed",
                  heal_context: {
                    row_keys: [storageKey],
                    scenario_ids: ["cdp_launch_dropdown_1"],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[storageKey]?.verificationStatus).toBe("published_unverified")
    expect(isHealRecordAwaitingProof(merged[storageKey])).toBe(false)
    expect(healVerificationSummary(merged[storageKey])).toMatch(/verification pending/i)
  })

  it("keeps settled orphan heal history for the project and only hides Rollback", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/apply",
      implementationId: "adobe_impl_orphan_settled",
      configId: 9,
      issueTypes: ["Form"],
      categories: ["Form & Engagement Tracking Audit"],
      platform: "adobe_launch",
    })
    const existing = readHealRecords(projectId)
    existing[storageKey] = {
      ...existing[storageKey],
      verificationStatus: "verified",
    }
    writeHealRecords(projectId, existing)

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          auto_tag_schema_details: {
            adobe_heal_history: [],
          },
        },
      ],
    })

    expect(merged[storageKey]).toBeDefined()
    expect(merged[storageKey]?.history?.some((event) => event.action === "healed")).toBe(true)
    expect(merged[storageKey]?.archived).toBe(true)
    expect(isHealRecordReadyForRollback(merged[storageKey], "adobe_launch")).toBe(false)
    expect(readHealRecords(projectId)[storageKey]).toBeDefined()
  })

  it("restores Heal Status history from project-scoped rows even after a day", () => {
    const yesterday = "2026-08-18T10:00:00.000Z"
    const merged = mergeAdobeHealRecordsFromBackend(
      projectId,
      { configurations: [{ auto_tag_schema_details: { adobe_heal_history: [] } }] },
      [
        {
          action: "heal",
          status: "verified",
          platform: "adobe_launch",
          implementation_id: "adobe_impl_old",
          actor_email: "healer@example.com",
          row_keys: [storageKey],
          scenario_ids: ["form_tracking_1_formStart"],
          created_at: yesterday,
          execution_details: { verification: { status: "verified" } },
        },
      ]
    )

    expect(merged[storageKey]?.history?.some((event) => event.action === "healed")).toBe(true)
    expect(merged[storageKey]?.history?.[0]?.at).toBe(yesterday)
    expect(buildHealStatusDisplayEvent(merged[storageKey])?.verificationStatus).toBe("verified")
    expect(isHealRecordReadyForRollback(merged[storageKey], "adobe_launch")).toBe(false)
  })

  it("preserves local verifying heal when early by-project omits the newest history row", () => {
    const loginKey =
      "https://xerabank.xerago.com/login.html::Tag Presence Audit::cdp_launch_login_1::0"
    const newImpl = "adobe_impl_151_new_verifying"
    const oldImpl = "adobe_impl_151_old_failed"

    saveHealRecordsForBatch(projectId, {
      rowKeys: [loginKey],
      url: "https://xerabank.xerago.com/login.html",
      implementationId: newImpl,
      configId: 151,
      issueTypes: ["Dark Data"],
      categories: ["Tag Presence Audit"],
      scenarioIds: ["cdp_launch_login_1"],
      platform: "adobe_launch",
    })

    const early = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 151,
          implementation_id: newImpl,
          completion_details: {
            implementation_id: newImpl,
            verification_status: "VERIFYING",
            proof: {
              verification_status: "VERIFYING",
              implementation_id: newImpl,
            },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: oldImpl,
                config_id: 151,
                completed_at: "2026-08-05T14:00:48.000Z",
                row_keys: [loginKey],
                heal_manifest: {
                  deploy_status: "completed",
                  status: "failed",
                  heal_context: {
                    row_keys: [loginKey],
                    scenario_ids: ["cdp_launch_login_1"],
                  },
                  verification: {
                    verification_status: "PROOF_FAILED",
                    row_results: [
                      {
                        storage_key: loginKey,
                        scenario_id: "cdp_launch_login_1",
                        verification_status: "failed",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(early[loginKey]?.implementationId).toBe(newImpl)
    expect(early[loginKey]?.verificationStatus).toBe("verifying")
    expect(isHealRecordAwaitingProof(early[loginKey])).toBe(true)

    const verified = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 151,
          implementation_id: newImpl,
          completion_details: {
            implementation_id: newImpl,
            verification_status: "VERIFIED",
            last_verified_at: "2026-08-05T14:24:31.000Z",
            proof: {
              status: "passed",
              verification_status: "VERIFIED",
              implementation_id: newImpl,
            },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: oldImpl,
                config_id: 151,
                completed_at: "2026-08-05T14:00:48.000Z",
                row_keys: [loginKey],
                heal_manifest: {
                  deploy_status: "completed",
                  status: "failed",
                  heal_context: {
                    row_keys: [loginKey],
                    scenario_ids: ["cdp_launch_login_1"],
                  },
                  verification: {
                    verification_status: "PROOF_FAILED",
                    row_results: [
                      {
                        storage_key: loginKey,
                        scenario_id: "cdp_launch_login_1",
                        verification_status: "failed",
                      },
                    ],
                  },
                },
              },
              {
                implementation_id: newImpl,
                config_id: 151,
                completed_at: "2026-08-05T14:24:18.000Z",
                row_keys: [loginKey],
                heal_manifest: {
                  deploy_status: "completed",
                  status: "verified",
                  heal_context: {
                    row_keys: [loginKey],
                    scenario_ids: ["cdp_launch_login_1"],
                  },
                  verification: {
                    verification_status: "VERIFIED",
                    row_results: [
                      {
                        storage_key: loginKey,
                        scenario_id: "cdp_launch_login_1",
                        verification_status: "verified",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(verified[loginKey]?.verificationStatus).toBe("verified")
    expect(healVerificationSummary(verified[loginKey])).toBe("Verification passed")
    expect(buildHealStatusDisplayEvent(verified[loginKey])?.verificationStatus).toBe(
      "verified"
    )
  })

  it("characterization: healed event without verificationStatus is Published — verification pending", () => {
    expect(healStatusLabel({ action: "healed", at: "2026-07-20T10:00:00Z" })).toBe(
      "Published — verification pending"
    )
  })

  it("maps event-scoped Adobe rollback flags from a flat backend manifest", () => {
    const secondKey =
      "https://example.com/apply::CTA Tracking::cta_tracking_2::0"
    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_partial",
                config_id: 9,
                completed_at: "2026-07-21T10:00:00Z",
                row_keys: [storageKey, secondKey],
                heal_manifest: {
                  deploy_status: "completed",
                  rolled_back: false,
                  heal_context: {
                    row_keys: [storageKey, secondKey],
                    scenario_ids: ["form_tracking_1_formStart", "cta_tracking_2"],
                  },
                  created: [
                    {
                      type: "rule",
                      id: "RL1",
                      name: "Form start",
                      scenario_id: "form_tracking_1_formStart",
                      rolled_back: true,
                    },
                    {
                      type: "rule",
                      id: "RL2",
                      name: "CTA",
                      scenario_id: "cta_tracking_2",
                    },
                  ],
                  updated: [],
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[storageKey].rolledBack).toBe(true)
    expect(merged[storageKey].implementationId).toBeUndefined()
    expect(merged[secondKey].rolledBack).not.toBe(true)
    expect(merged[secondKey].implementationId).toBe("adobe_impl_partial")
  })

  it("characterization: maps every current verificationStatus label", () => {
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "published_unverified" })
    ).toBe("Published — verification pending")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "pending" })
    ).toBe("Verifying…")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "verifying" })
    ).toBe("Verifying…")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "verified" })
    ).toBe("Verification passed")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "partial" })
    ).toBe("Verification failed")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "failed" })
    ).toBe("Verification failed")
    expect(
      healStatusLabel({ action: "healed", at: "", verificationStatus: "inconclusive" })
    ).toBe("Verification inconclusive")
    expect(healStatusLabel({ action: "rolled_back", at: "" })).toBe("Rolled back")
  })

  it("merges deferred proof VERIFIED from completion_details onto heal records", () => {
    const pageViewKey =
      "https://xerabank.xerago.com/about.html::Tag Presence Audit::adobe_page_view::0"
    saveHealRecordsForBatch(projectId, {
      rowKeys: [pageViewKey],
      url: "https://xerabank.xerago.com/about.html",
      implementationId: "adobe_impl_105_1784712960",
      configId: 105,
      issueTypes: ["Tag presence"],
      categories: ["Tag Presence Audit"],
      scenarioIds: ["adobe_page_view"],
      platform: "adobe_launch",
      beforeSnapshots: {
        [pageViewKey]: {
          scenarioId: "adobe_page_view",
          status: "FAIL",
          url: "https://xerabank.xerago.com/about.html",
        },
      },
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 105,
          implementation_id: "adobe_impl_105_1784712960",
          completion_details: {
            implementation_id: "adobe_impl_105_1784712960",
            verification_status: "VERIFIED",
            last_verified_at: "2026-07-22T09:42:22.000Z",
            proof: {
              status: "passed",
              row_count: 1,
            },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_105_1784712960",
                config_id: 105,
                completed_at: "2026-07-22T09:42:11.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  rolled_back: false,
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                  verification: {
                    verification_status: "VERIFIED",
                    row_results: [
                      {
                        storage_key: pageViewKey,
                        scenario_id: "adobe_page_view",
                        category: "Tag Presence Audit",
                        verification_status: "verified",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    const record = merged[pageViewKey]
    expect(record.verificationStatus).toBe("verified")
    expect(record.history?.[0]?.afterStatus).toBe("PASS")
    expect(healStatusLabel(record.history?.[0] || { action: "healed", at: "" })).toBe(
      "Verification passed"
    )
  })

  it("merges deferred proof for click interaction rows", () => {
    const clickKey =
      "https://example.com/cta::Interaction Tracking Audit::button_click_tracking::0"
    saveHealRecordsForBatch(projectId, {
      rowKeys: [clickKey],
      url: "https://example.com/cta",
      implementationId: "adobe_impl_click",
      configId: 20,
      issueTypes: ["Button / CTA"],
      categories: ["Interaction Tracking Audit"],
      scenarioIds: ["button_click_tracking"],
      platform: "adobe_launch",
      beforeSnapshots: {
        [clickKey]: {
          scenarioId: "button_click_tracking",
          status: "FAIL",
          url: "https://example.com/cta",
        },
      },
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 20,
          implementation_id: "adobe_impl_click",
          completion_details: {
            implementation_id: "adobe_impl_click",
            verification_status: "VERIFIED",
            proof: { status: "passed" },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_click",
                config_id: 20,
                completed_at: "2026-07-22T10:00:00Z",
                row_keys: [clickKey],
                heal_manifest: {
                  deploy_status: "completed",
                  heal_context: {
                    row_keys: [clickKey],
                    scenario_ids: ["button_click_tracking"],
                  },
                  verification: {
                    row_results: [
                      {
                        storage_key: clickKey,
                        scenario_id: "button_click_tracking",
                        verification_status: "verified",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[clickKey].verificationStatus).toBe("verified")
    expect(healStatusLabel(merged[clickKey].history?.[0] || { action: "healed", at: "" })).toBe(
      "Verification passed"
    )
  })

  it("upgrades stale failed status when deferred proof VERIFIED for a newer implementation", () => {
    const pageViewKey =
      "https://xerabank.xerago.com/::Tag Presence Audit::adobe_page_view::0"

    // Simulate leftover localStorage from an earlier PROOF_FAILED heal.
    saveHealRecordsForBatch(projectId, {
      rowKeys: [pageViewKey],
      url: "https://xerabank.xerago.com/",
      implementationId: "adobe_impl_114_old_failed",
      configId: 114,
      issueTypes: ["Tag presence"],
      categories: ["Tag Presence Audit"],
      scenarioIds: ["adobe_page_view"],
      platform: "adobe_launch",
    })
    updateHealRecordVerification(projectId, {
      [pageViewKey]: { verificationStatus: "failed" },
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 114,
          implementation_id: "adobe_impl_114_new_verified",
          completion_details: {
            implementation_id: "adobe_impl_114_new_verified",
            verification_status: "VERIFIED",
            last_verified_at: "2026-07-23T08:57:26.000Z",
            proof: {
              status: "passed",
              implementation_id: "adobe_impl_114_new_verified",
              row_count: 1,
            },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_114_old_failed",
                config_id: 114,
                completed_at: "2026-07-23T07:26:58.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                  verification: {
                    verification_status: "PROOF_FAILED",
                    row_results: [
                      {
                        storage_key: pageViewKey,
                        scenario_id: "adobe_page_view",
                        verification_status: "failed",
                      },
                    ],
                  },
                },
              },
              {
                implementation_id: "adobe_impl_114_new_verified",
                config_id: 114,
                completed_at: "2026-07-23T08:57:05.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                  verification: {
                    verification_status: "VERIFIED",
                    row_results: [
                      {
                        storage_key: pageViewKey,
                        scenario_id: "adobe_page_view",
                        verification_status: "verified",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    const record = merged[pageViewKey]
    expect(record.implementationId).toBe("adobe_impl_114_new_verified")
    expect(record.verificationStatus).toBe("verified")
    expect(healVerificationSummary(record)).toBe("Verification passed")
  })

  it("clears stale rolledBack when a newer heal is active again", () => {
    const pageViewKey =
      "https://xerabank.xerago.com/::Tag Presence Audit::adobe_page_view::0"

    writeHealRecords(projectId, {
      [pageViewKey]: {
        rowKey: "Tag Presence Audit::adobe_page_view::0",
        url: "https://xerabank.xerago.com/",
        implementationId: "adobe_impl_114_1784796616",
        configId: 114,
        healedAt: "2026-07-23T07:26:45.245453+00:00",
        issueTypes: ["Tag presence"],
        categories: ["Tag Presence Audit"],
        scenarioIds: ["adobe_page_view"],
        platform: "adobe_launch",
        rolledBack: true,
        rolledBackAt: "2026-07-23T08:44:24.725656+00:00",
        verificationStatus: "verified",
        history: [
          {
            action: "healed",
            at: "2026-07-23T07:26:45.245453+00:00",
            implementationId: "adobe_impl_114_1784796616",
            verificationStatus: "verified",
          },
          {
            action: "rolled_back",
            at: "2026-07-23T08:44:24.725656+00:00",
            implementationId: "adobe_impl_114_1784796616",
          },
        ],
      },
    })

    expect(isHealRecordReadyForRollback(readHealRecords(projectId)[pageViewKey], "adobe_launch")).toBe(
      false
    )

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 114,
          implementation_id: "adobe_impl_114_1784796616",
          completion_details: {
            implementation_id: "adobe_impl_114_1784796616",
            verification_status: "VERIFIED",
            proof: { status: "passed", implementation_id: "adobe_impl_114_1784796616" },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_114_1784796616",
                config_id: 114,
                completed_at: "2026-07-23T08:57:05.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  rolled_back: false,
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                  verification: {
                    verification_status: "VERIFIED",
                    row_results: [
                      {
                        storage_key: pageViewKey,
                        scenario_id: "adobe_page_view",
                        verification_status: "verified",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    const record = merged[pageViewKey]
    expect(record.rolledBack).toBe(false)
    expect(record.rolledBackAt).toBeUndefined()
    expect(record.implementationId).toBe("adobe_impl_114_1784796616")
    expect(record.verificationStatus).toBe("verified")
    expect(isHealRecordReadyForRollback(record, "adobe_launch")).toBe(true)
    expect(healVerificationSummary(record)).toBe("Verification passed")
  })

  it("preserves optimistic local rollback when backend heal timestamp is still older", () => {
    const pageViewKey =
      "https://xerabank.xerago.com/::Tag Presence Audit::adobe_page_view::0"

    writeHealRecords(projectId, {
      [pageViewKey]: {
        rowKey: "Tag Presence Audit::adobe_page_view::0",
        url: "https://xerabank.xerago.com/",
        implementationId: "adobe_impl_optimistic",
        configId: 42,
        healedAt: "2026-07-23T07:00:00.000Z",
        issueTypes: ["Tag presence"],
        categories: ["Tag Presence Audit"],
        scenarioIds: ["adobe_page_view"],
        platform: "adobe_launch",
        rolledBack: true,
        rolledBackAt: "2026-07-23T09:00:00.000Z",
        verificationStatus: "verified",
        history: [
          {
            action: "healed",
            at: "2026-07-23T07:00:00.000Z",
            implementationId: "adobe_impl_optimistic",
            verificationStatus: "verified",
          },
          {
            action: "rolled_back",
            at: "2026-07-23T09:00:00.000Z",
            implementationId: "adobe_impl_optimistic",
          },
        ],
      },
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 42,
          implementation_id: "adobe_impl_optimistic",
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_optimistic",
                config_id: 42,
                // Backend still has the pre-rollback heal timestamp.
                completed_at: "2026-07-23T07:00:00.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  rolled_back: false,
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[pageViewKey].rolledBack).toBe(true)
    expect(merged[pageViewKey].implementationId).toBeUndefined()
    expect(isHealRecordReadyForRollback(merged[pageViewKey], "adobe_launch")).toBe(false)
    expect(
      merged[pageViewKey].history?.some((event) => event.action === "rolled_back")
    ).toBe(true)
  })

  it("preserves optimistic rollback when backend bumps completed_at during rollback save", () => {
    const pageViewKey =
      "https://xerabank.xerago.com/::Tag Presence Audit::adobe_page_view::0"

    writeHealRecords(projectId, {
      [pageViewKey]: {
        rowKey: "Tag Presence Audit::adobe_page_view::0",
        url: "https://xerabank.xerago.com/",
        configId: 42,
        healedAt: "2026-07-23T07:00:00.000Z",
        issueTypes: ["Tag presence"],
        categories: ["Tag Presence Audit"],
        scenarioIds: ["adobe_page_view"],
        platform: "adobe_launch",
        rolledBack: true,
        rolledBackAt: "2026-07-23T09:00:00.100Z",
        verificationStatus: "verified",
        history: [
          {
            action: "healed",
            at: "2026-07-23T07:00:00.000Z",
            implementationId: "adobe_impl_optimistic",
            verificationStatus: "verified",
          },
          {
            action: "rolled_back",
            at: "2026-07-23T09:00:00.100Z",
            implementationId: "adobe_impl_optimistic",
          },
        ],
      },
    })

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 42,
          implementation_id: "adobe_impl_optimistic",
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_optimistic",
                config_id: 42,
                // Rollback save bumped completed_at a few seconds after local rollback.
                completed_at: "2026-07-23T09:00:03.000Z",
                row_keys: [pageViewKey],
                heal_manifest: {
                  deploy_status: "completed",
                  rolled_back: false,
                  heal_context: {
                    row_keys: [pageViewKey],
                    scenario_ids: ["adobe_page_view"],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[pageViewKey].rolledBack).toBe(true)
    expect(merged[pageViewKey].implementationId).toBeUndefined()
    expect(isHealRecordReadyForRollback(merged[pageViewKey], "adobe_launch")).toBe(false)
  })

  it("keeps per-row inconclusive when impl-wide completion is VERIFIED", () => {
    const passKey =
      "https://example.com/::Form & Engagement::scroll_depth_tracking::0"
    const lowKey =
      "https://example.com/::Interaction Tracking Audit::button_click_tracking::0"

    const merged = mergeAdobeHealRecordsFromBackend(projectId, {
      configurations: [
        {
          id: 21,
          implementation_id: "adobe_impl_mixed",
          completion_details: {
            implementation_id: "adobe_impl_mixed",
            verification_status: "VERIFIED",
            proof: { status: "passed" },
          },
          auto_tag_schema_details: {
            adobe_heal_history: [
              {
                implementation_id: "adobe_impl_mixed",
                config_id: 21,
                completed_at: "2026-07-22T11:00:00Z",
                row_keys: [passKey, lowKey],
                heal_manifest: {
                  deploy_status: "completed",
                  heal_context: {
                    row_keys: [passKey, lowKey],
                    scenario_ids: ["scroll_depth_tracking", "button_click_tracking"],
                  },
                  created: [
                    {
                      type: "rule",
                      scenario_id: "scroll_depth_tracking",
                      name: "Scroll",
                    },
                    {
                      type: "rule",
                      scenario_id: "button_click_tracking",
                      name: "Click",
                    },
                  ],
                  verification: {
                    row_results: [
                      {
                        storage_key: passKey,
                        scenario_id: "scroll_depth_tracking",
                        verification_status: "verified",
                      },
                      {
                        storage_key: lowKey,
                        scenario_id: "button_click_tracking",
                        verification_status: "inconclusive",
                      },
                    ],
                  },
                },
              },
            ],
          },
        },
      ],
    })

    expect(merged[passKey].verificationStatus).toBe("verified")
    expect(merged[lowKey].verificationStatus).toBe("inconclusive")
    expect(healStatusLabel(merged[lowKey].history?.[0] || { action: "healed", at: "" })).toBe(
      "Verification inconclusive"
    )
  })
})
