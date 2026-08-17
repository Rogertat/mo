import { describe, expect, it } from "@jest/globals"
import {
  QUICK_SCAN_COPY,
  isQuickScanDnsError,
  quickScanActivityMessage,
  quickScanFailureToast,
  quickScanProgressTasks,
} from "@/lib/quick-scan-copy"

describe("quickScanActivityMessage", () => {
  it("maps the five in-progress steps from percentage", () => {
    expect(quickScanActivityMessage({ progress: 5 })).toBe(QUICK_SCAN_COPY.scanStart)
    expect(quickScanActivityMessage({ progress: 30, phase: "loading" })).toBe(
      QUICK_SCAN_COPY.pageLoaded
    )
    expect(quickScanActivityMessage({ progress: 40 })).toBe(QUICK_SCAN_COPY.cookieTags)
    expect(quickScanActivityMessage({ progress: 65, phase: "analyzing" })).toBe(
      QUICK_SCAN_COPY.platformCheck
    )
    expect(quickScanActivityMessage({ progress: 92, phase: "finalizing" })).toBe(
      QUICK_SCAN_COPY.platformCheck
    )
  })

  it("uses terminal copy for cancel, dns, failure, and done", () => {
    expect(quickScanActivityMessage({ status: "CANCELLED" })).toBe(
      QUICK_SCAN_COPY.userStopped
    )
    expect(
      quickScanActivityMessage({
        status: "FAILED",
        error: "Domain 'missing.example' could not be found.",
      })
    ).toBe(QUICK_SCAN_COPY.dnsInvalidDomain)
    expect(quickScanActivityMessage({ status: "FAILED", error: "timeout" })).toBe(
      QUICK_SCAN_COPY.failure
    )
    expect(
      quickScanActivityMessage({ status: "COMPLETED", hasSupportedPlatform: true })
    ).toBe(QUICK_SCAN_COPY.done)
    expect(
      quickScanActivityMessage({ status: "COMPLETED", hasSupportedPlatform: false })
    ).toBe(QUICK_SCAN_COPY.noSupportedPlatform)
  })
})

describe("quickScanProgressTasks", () => {
  it("marks cookie step scanning at 40%", () => {
    const tasks = quickScanProgressTasks({ progress: 40 })
    expect(tasks.map((t) => t.status)).toEqual([
      "completed",
      "completed",
      "scanning",
      "pending",
      "pending",
    ])
    expect(tasks[2]?.name).toBe(QUICK_SCAN_COPY.cookieTags)
  })

  it("shows no-platform copy on the done step when nothing was found", () => {
    const tasks = quickScanProgressTasks({
      progress: 100,
      isComplete: true,
      hasSupportedPlatform: false,
    })
    expect(tasks[4]?.status).toBe("completed")
    expect(tasks[4]?.name).toBe(QUICK_SCAN_COPY.noSupportedPlatform)
  })
})

describe("isQuickScanDnsError / quickScanFailureToast", () => {
  it("detects DNS failures", () => {
    expect(isQuickScanDnsError("net::ERR_NAME_NOT_RESOLVED")).toBe(true)
    expect(isQuickScanDnsError("Scan timeout")).toBe(false)
  })

  it("returns user-facing failure toasts", () => {
    expect(quickScanFailureToast("ERR_NAME_NOT_RESOLVED")).toEqual({
      title: "Domain not found",
      description: QUICK_SCAN_COPY.dnsInvalidDomain,
    })
    expect(quickScanFailureToast("boom")).toEqual({
      title: "Detection didn't finish",
      description: QUICK_SCAN_COPY.failure,
    })
  })
})
