import { describe, expect, it } from "vitest"
import {
  normalizeAuditRequestPlatforms,
  toBackendAuditType,
  toBackendAuditTypes,
} from "@/lib/audit-platform-ids"

describe("toBackendAuditType", () => {
  it("keeps gtm as gtm for UI and alias forms", () => {
    expect(toBackendAuditType("gtm")).toBe("gtm")
    expect(toBackendAuditType("GTM")).toBe("gtm")
    expect(toBackendAuditType("google_tag_manager")).toBe("gtm")
    expect(toBackendAuditType("Google Tag Manager")).toBe("gtm")
    expect(toBackendAuditType("ga4")).toBe("gtm")
  })

  it("maps Launch UI aliases to launch", () => {
    expect(toBackendAuditType("adobe_launch")).toBe("launch")
    expect(toBackendAuditType("launch")).toBe("launch")
    expect(toBackendAuditType("adobe_analytics")).toBe("launch")
  })

  it("maps AEP aliases to aep_websdk", () => {
    expect(toBackendAuditType("aep_websdk")).toBe("aep_websdk")
    expect(toBackendAuditType("aep")).toBe("aep_websdk")
    expect(toBackendAuditType("websdk")).toBe("aep_websdk")
  })
})

describe("normalizeAuditRequestPlatforms", () => {
  it("coalesces single-platform audit_type into audit_types", () => {
    expect(
      normalizeAuditRequestPlatforms({
        project_id: 1,
        audit_type: "gtm",
      } as { project_id: number; audit_type?: string })
    ).toMatchObject({ audit_type: "gtm", audit_types: ["gtm"] })

    expect(
      normalizeAuditRequestPlatforms({
        audit_type: "adobe_launch",
      })
    ).toMatchObject({ audit_type: "launch", audit_types: ["launch"] })
  })

  it("normalizes multi-platform lists with gtm preserved", () => {
    expect(
      normalizeAuditRequestPlatforms({
        audit_types: ["adobe_launch", "gtm"],
      })
    ).toEqual({
      audit_types: ["launch", "gtm"],
      audit_type: "launch",
    })
  })

  it("dedupes backend types", () => {
    expect(toBackendAuditTypes(["gtm", "GTM", "google_tag_manager"])).toEqual(["gtm"])
  })
})
