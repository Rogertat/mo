import * as React from "react"

/**
 * Run `callback` immediately and then every `intervalMs`, pausing while the
 * tab is hidden (visibilitychange) and firing a catch-up tick on return.
 *
 * Drives the ~30 s freshness loops of the approval gate: audit-row request
 * chips, the Approvals/My Requests list, the sidebar pending badge and the
 * viewer dashboards — without hammering the backend from background tabs.
 */
export function useVisibleInterval(callback: () => void, intervalMs: number): void {
  const callbackRef = React.useRef(callback)
  callbackRef.current = callback

  React.useEffect(() => {
    let timer: ReturnType<typeof setInterval> | null = null

    const start = () => {
      if (timer != null) return
      callbackRef.current()
      timer = setInterval(() => callbackRef.current(), intervalMs)
    }
    const stop = () => {
      if (timer != null) {
        clearInterval(timer)
        timer = null
      }
    }
    const onVisibilityChange = () => {
      if (document.hidden) stop()
      else start()
    }

    document.addEventListener("visibilitychange", onVisibilityChange)
    if (!document.hidden) start()
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange)
      stop()
    }
  }, [intervalMs])
}
