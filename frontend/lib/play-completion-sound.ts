const COMPLETION_SOUND_SRC = "/universfield-mouse-click-117076.mp3"

/** Plays the shared UI cue when an audit or Auto-Heal finishes. */
export function playCompletionSound(): void {
  if (typeof window === "undefined") return
  try {
    const audio = new Audio(COMPLETION_SOUND_SRC)
    audio.volume = 0.6
    void audio.play().catch(() => {
      // Browsers may block autoplay without a prior user gesture; ignore.
    })
  } catch {
    // Non-blocking — never fail the completion flow for audio.
  }
}
