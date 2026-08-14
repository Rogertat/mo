/**
 * Regional date/time — backend stores UTC; UI displays in user-selected zone (UTC or IST).
 */

export const UTC_TIME_ZONE = "UTC"

export const USER_TIMEZONE_STORAGE_KEY = "xdr.regional.timezone"

export type RegionalTimezoneId = "UTC" | "IST"

export type RegionalTimezoneOption = {
  id: RegionalTimezoneId
  label: string
  iana: string
  shortLabel: string
}

export const REGIONAL_TIMEZONE_OPTIONS: readonly RegionalTimezoneOption[] = [
  {
    id: "UTC",
    label: "UTC (Coordinated Universal Time)",
    shortLabel: "UTC",
    iana: "UTC",
  },
  {
    id: "IST",
    label: "IST (India Standard Time, UTC+5:30)",
    shortLabel: "IST",
    iana: "Asia/Kolkata",
  },
] as const

const LEGACY_TIMEZONE_TO_ID: Record<string, RegionalTimezoneId> = {
  UTC: "UTC",
  IST: "IST",
  "UTC+00:00 London": "UTC",
  "UTC+00:00": "UTC",
  "UTC+05:30 Chennai": "IST",
  "UTC+05:30": "IST",
  "Asia/Kolkata": "IST",
  "Asia/Calcutta": "IST",
}

let activeTimezoneId: RegionalTimezoneId = "UTC"
let activeIanaTimeZone = "UTC"

export const REGIONAL_TIMEZONE_CHANGED_EVENT = "xdr:regional-timezone-changed"

const NAIVE_ISO_HAS_TZ = /(?:Z|[+-]\d{2}:\d{2})$/

export function normalizeRegionalTimezoneId(
  raw: string | null | undefined,
): RegionalTimezoneId {
  const key = String(raw ?? "").trim()
  if (!key) return "UTC"
  const mapped = LEGACY_TIMEZONE_TO_ID[key]
  if (mapped) return mapped
  const match = REGIONAL_TIMEZONE_OPTIONS.find(
    (opt) => opt.id === key || opt.iana === key || opt.label === key,
  )
  return match?.id ?? "UTC"
}

export function regionalTimezoneOption(
  id: RegionalTimezoneId,
): RegionalTimezoneOption {
  return (
    REGIONAL_TIMEZONE_OPTIONS.find((opt) => opt.id === id) ??
    REGIONAL_TIMEZONE_OPTIONS[0]
  )
}

export function setActiveRegionalTimezone(id: RegionalTimezoneId): void {
  const opt = regionalTimezoneOption(id)
  const changed =
    activeTimezoneId !== opt.id || activeIanaTimeZone !== opt.iana
  activeTimezoneId = opt.id
  activeIanaTimeZone = opt.iana
  if (changed && typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent(REGIONAL_TIMEZONE_CHANGED_EVENT, {
        detail: { id: opt.id, iana: opt.iana },
      }),
    )
  }
}

export function getActiveRegionalTimezoneId(): RegionalTimezoneId {
  return activeTimezoneId
}

export function getActiveIanaTimeZone(): string {
  return activeIanaTimeZone
}

export function readStoredRegionalTimezoneId(): RegionalTimezoneId | null {
  if (typeof window === "undefined") return null
  try {
    const raw = window.localStorage.getItem(USER_TIMEZONE_STORAGE_KEY)
    if (!raw) return null
    return normalizeRegionalTimezoneId(raw)
  } catch {
    return null
  }
}

export function writeStoredRegionalTimezoneId(id: RegionalTimezoneId): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.setItem(USER_TIMEZONE_STORAGE_KEY, id)
  } catch {
    // ignore quota / private mode
  }
}

export function clearStoredRegionalTimezoneId(): void {
  if (typeof window === "undefined") return
  try {
    window.localStorage.removeItem(USER_TIMEZONE_STORAGE_KEY)
  } catch {
    // ignore
  }
}

/** Parse backend ISO strings; naive values are treated as UTC. */
export function parseBackendUtcDate(value?: string | null): Date | null {
  const raw = String(value ?? "").trim()
  if (!raw) return null
  const normalized = NAIVE_ISO_HAS_TZ.test(raw) ? raw : `${raw}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return null
  return date
}

export type RegionalFormatOptions = Intl.DateTimeFormatOptions

function baseDateTimeOptions(
  ianaTimeZone: string,
  hour12 = true,
): RegionalFormatOptions {
  return {
    timeZone: ianaTimeZone,
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12,
  }
}

export function formatRegionalDateTime(
  value?: string | number | Date | null,
  options?: RegionalFormatOptions,
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  if (value == null || value === "") return ""
  const date =
    value instanceof Date
      ? value
      : typeof value === "number"
        ? new Date(value)
        : parseBackendUtcDate(String(value))
  if (!date || Number.isNaN(date.getTime())) return ""
  const fmt = options ?? baseDateTimeOptions(ianaTimeZone)
  return new Intl.DateTimeFormat("en-GB", fmt).format(date)
}

export function formatRegionalDate(
  value?: string | number | Date | null,
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  return formatRegionalDateTime(
    value,
    {
      timeZone: ianaTimeZone,
      year: "numeric",
      month: "short",
      day: "numeric",
    },
    ianaTimeZone,
  )
}

/** Date-only label for filter chips (YYYY-MM-DD strings or ISO timestamps). */
export function formatRegionalDateLabel(
  value: string,
  options?: { omitYear?: boolean },
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  if (!value) return ""
  const parsed = value.includes("T")
    ? parseBackendUtcDate(value)
    : parseBackendUtcDate(`${value}T00:00:00Z`)
  if (!parsed) return value
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: ianaTimeZone,
    month: "short",
    day: "numeric",
    ...(options?.omitYear ? {} : { year: "numeric" }),
  }).format(parsed)
}

export function formatRegionalTime(
  value?: string | number | Date | null,
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  return formatRegionalDateTime(
    value,
    {
      timeZone: ianaTimeZone,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: true,
    },
    ianaTimeZone,
  )
}

export function regionalGeneratedLabel(
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  const short =
    REGIONAL_TIMEZONE_OPTIONS.find((opt) => opt.iana === ianaTimeZone)?.shortLabel ??
    ianaTimeZone
  return `Generated (${short}): ${formatRegionalDateTime(new Date(), undefined, ianaTimeZone)}`
}

/** `YYYY-MM-DDTHH:mm` for `<input type="datetime-local">` in the selected zone. */
export function nowForDateTimeInput(
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  return utcToDateTimeLocalInput(new Date().toISOString(), ianaTimeZone)
}

export function utcToDateTimeLocalInput(
  utcValue: string | Date,
  ianaTimeZone: string = activeIanaTimeZone,
): string {
  const date =
    utcValue instanceof Date ? utcValue : parseBackendUtcDate(String(utcValue))
  if (!date || Number.isNaN(date.getTime())) return ""
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: ianaTimeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date)
  const pick = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? ""
  return `${pick("year")}-${pick("month")}-${pick("day")}T${pick("hour")}:${pick("minute")}`
}

/** Convert datetime-local value (in regional zone) to UTC ISO for the API. */
export function dateTimeLocalToUtcIso(
  localValue: string,
  ianaTimeZone: string = activeIanaTimeZone,
): string | null {
  const raw = String(localValue ?? "").trim()
  if (!raw) return null
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(raw)
  if (!match) return null
  const [, y, mo, d, h, mi] = match
  const probe = new Date(
    `${y}-${mo}-${d}T${h}:${mi}:00${ianaTimeZone === "UTC" ? "Z" : ""}`,
  )
  if (ianaTimeZone === "UTC") {
    return Number.isNaN(probe.getTime()) ? null : probe.toISOString()
  }
  const utcGuess = Date.UTC(
    Number(y),
    Number(mo) - 1,
    Number(d),
    Number(h),
    Number(mi),
  )
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: ianaTimeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  })
  for (let offsetMin = -840; offsetMin <= 840; offsetMin += 1) {
    const candidate = new Date(utcGuess - offsetMin * 60_000)
    const parts = formatter.formatToParts(candidate)
    const pick = (type: Intl.DateTimeFormatPartTypes) =>
      parts.find((p) => p.type === type)?.value ?? ""
    const formatted = `${pick("year")}-${pick("month")}-${pick("day")}T${pick("hour")}:${pick("minute")}`
    if (formatted === raw) {
      return candidate.toISOString()
    }
  }
  return null
}

export function isPastRegionalDateTimeInput(
  localValue: string,
  ianaTimeZone: string = activeIanaTimeZone,
): boolean {
  const utc = dateTimeLocalToUtcIso(localValue, ianaTimeZone)
  if (!utc) return false
  return new Date(utc).getTime() < Date.now()
}
