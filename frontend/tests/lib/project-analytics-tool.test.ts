import { describe, expect, it } from "vitest"
import {
  resolveProjectAnalyticsToolFromSelection,
  wizardToolIdsToProjectAnalyticsTool,
} from "@/lib/project-analytics-tool"

describe("wizardToolIdsToProjectAnalyticsTool", () => {
  it("maps every selected wizard tool id via the catalog", () => {
    expect(
      wizardToolIdsToProjectAnalyticsTool(["gtm", "adobe_analytics"])
    ).toBe("Google Tag Manager, Adobe Analytics")
  })

  it("deduplicates repeated ids while preserving order", () => {
    expect(
      wizardToolIdsToProjectAnalyticsTool(["gtm", "gtm", "adobe_analytics"])
    ).toBe("Google Tag Manager, Adobe Analytics")
  })

  it("returns null when no ids map to catalog entries", () => {
    expect(wizardToolIdsToProjectAnalyticsTool([])).toBeNull()
  })
})

describe("resolveProjectAnalyticsToolFromSelection", () => {
  it("prefers wizard ids over audit type", () => {
    expect(
      resolveProjectAnalyticsToolFromSelection({
        selectedToolIds: ["gtm", "adobe_analytics"],
        auditType: "adobe_launch",
      })
    ).toBe("Google Tag Manager, Adobe Analytics")
  })

  it("uses audit type only when wizard ids are absent", () => {
    expect(
      resolveProjectAnalyticsToolFromSelection({
        auditType: "gtm",
      })
    ).toBe("Google Tag Manager")
  })
})
