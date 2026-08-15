export class HealVerificationAbortedError extends Error {
  constructor() {
    super("Post-heal verification was cancelled.")
    this.name = "HealVerificationAbortedError"
  }
}

export function isHealVerificationAborted(error: unknown): boolean {
  return (
    error instanceof HealVerificationAbortedError ||
    (error instanceof Error && error.name === "HealVerificationAbortedError")
  )
}

export function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(new HealVerificationAbortedError())
  }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    if (!signal) return
    const onAbort = () => {
      clearTimeout(timer)
      reject(new HealVerificationAbortedError())
    }
    if (signal.aborted) {
      clearTimeout(timer)
      reject(new HealVerificationAbortedError())
      return
    }
    signal.addEventListener("abort", onAbort, { once: true })
  })
}
