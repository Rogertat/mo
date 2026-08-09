import { asString } from "@/lib/as-string"
/**
 * Canonical Define Goals event_trigger_type vocabulary (mirrors backend adobe_trigger_types.py).
 * Explicit alias lookup only — no regex, no default fallbacks.
 */

export const PAGELOAD_CANONICAL = "pageload"
export const INTERACTION_CANONICAL = "interaction"

export const PAGE_BEACON_TYPE = "page"
export const LINK_BEACON_TYPE = "link"
export const CUSTOM_LINK_TYPE = "o"

/** Lookup keys are str(value).trim().toLowerCase() */
export const TRIGGER_TYPE_ALIASES: Readonly<Record<string, string>> = {
  pageload: PAGELOAD_CANONICAL,
  "page load": PAGELOAD_CANONICAL,
  "page-load": PAGELOAD_CANONICAL,
  page_load: PAGELOAD_CANONICAL,
  pageview: PAGELOAD_CANONICAL,
  "page view": PAGELOAD_CANONICAL,
  "non-page load": INTERACTION_CANONICAL,
  "non page load": INTERACTION_CANONICAL,
  "non-page-load": INTERACTION_CANONICAL,
  non_page_load: INTERACTION_CANONICAL,
  click: "click",
  focus: "focus",
  submit: "submit",
  blur: "blur",
  change: "change",
  scroll: "scroll",
  mouseover: "mouseover",
}

export function listSupportedTriggerLabels(): string[] {
  return Object.keys(TRIGGER_TYPE_ALIASES).sort((a, b) => a.localeCompare(b))
}

export function canonicalizeTriggerType(value: unknown): string | null {
  if (value === null || value === undefined) return null
  const text = asString(value)
  if (!text) return null
  return TRIGGER_TYPE_ALIASES[text.toLowerCase()] ?? null
}

export function isPageloadTrigger(value: unknown): boolean {
  return canonicalizeTriggerType(value) === PAGELOAD_CANONICAL
}

export function beaconTypeForCanonicalTrigger(canonical: string): typeof PAGE_BEACON_TYPE | typeof LINK_BEACON_TYPE {
  return canonical === PAGELOAD_CANONICAL ? PAGE_BEACON_TYPE : LINK_BEACON_TYPE
}

export function beaconTypeForTrigger(value: unknown): typeof PAGE_BEACON_TYPE | typeof LINK_BEACON_TYPE | null {
  const canonical = canonicalizeTriggerType(value)
  if (!canonical) return null
  return beaconTypeForCanonicalTrigger(canonical)
}
