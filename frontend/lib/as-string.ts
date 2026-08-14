/**
 * Narrow unknown values to strings without Object.prototype.toString
 * (Sonar typescript:S6551 / no-base-to-string).
 *
 * Objects/arrays/symbols/functions yield "" rather than "[object Object]".
 * Primitives are stringified; strings are trimmed.
 */
export function asString(value: unknown): string {
  if (typeof value === "string") return value.trim()
  if (typeof value === "number" || typeof value === "boolean") return String(value)
  if (typeof value === "bigint") return value.toString()
  return ""
}

/** First non-empty asString among the candidates. */
export function firstString(...values: unknown[]): string {
  for (const value of values) {
    const text = asString(value)
    if (text) return text
  }
  return ""
}

/** Empty string becomes undefined so optional fields stay omitted (S6606). */
export function absentIfBlank(value: string): string | undefined {
  return value ? value : undefined
}

/** Use fallback only when value is blank. */
export function fallbackText(value: string, fallback: string): string {
  return value ? value : fallback
}
