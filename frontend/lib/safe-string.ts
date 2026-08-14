/** Strip trailing `/` without `/\/+$/` (typescript:S5852 super-linear regex). */
export function stripTrailingSlashes(value: string): string {
  let end = value.length
  while (end > 0 && value.charCodeAt(end - 1) === 47) end -= 1
  return value.slice(0, end)
}

/** Strip wrapping `_` without `^_+|_+$` (typescript:S5852). */
export function stripWrappingUnderscores(value: string): string {
  const us = 95
  let start = 0
  let end = value.length
  while (start < end && value.charCodeAt(start) === us) start += 1
  while (end > start && value.charCodeAt(end - 1) === us) end -= 1
  return value.slice(start, end)
}

/** Drop a scheme prefix such as `https://` without a trailing-slash regex. */
export function stripUrlScheme(value: string): string {
  const lower = value.toLowerCase()
  if (lower.startsWith("https://")) return value.slice(8)
  if (lower.startsWith("http://")) return value.slice(7)
  return value
}
