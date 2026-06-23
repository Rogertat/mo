import {
  HealVerificationAbortedError,
  isHealVerificationAborted,
  sleep,
} from "../../lib/heal-verification-abort"

describe("heal verification abort helpers", () => {
  it("detects heal verification abort errors", () => {
    expect(isHealVerificationAborted(new HealVerificationAbortedError())).toBe(true)
    expect(
      isHealVerificationAborted(
        Object.assign(new Error("cancelled"), { name: "HealVerificationAbortedError" })
      )
    ).toBe(true)
    expect(isHealVerificationAborted(new Error("other"))).toBe(false)
  })

  it("rejects sleep immediately when signal is already aborted", async () => {
    const controller = new AbortController()
    controller.abort()

    await expect(sleep(1000, controller.signal)).rejects.toBeInstanceOf(
      HealVerificationAbortedError
    )
  })

  it("stops sleep when signal aborts before the delay elapses", async () => {
    jest.useFakeTimers()
    const controller = new AbortController()
    const pending = sleep(3000, controller.signal)

    controller.abort()
    await expect(pending).rejects.toBeInstanceOf(HealVerificationAbortedError)
    jest.useRealTimers()
  })
})
