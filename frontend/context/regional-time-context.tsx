"use client"

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react"
import { useWhiteLabel } from "@/components/white-label/provider"
import {
  REGIONAL_TIMEZONE_CHANGED_EVENT,
  REGIONAL_TIMEZONE_OPTIONS,
  clearStoredRegionalTimezoneId,
  formatRegionalDate,
  formatRegionalDateTime,
  formatRegionalTime,
  getActiveIanaTimeZone,
  getActiveRegionalTimezoneId,
  normalizeRegionalTimezoneId,
  nowForDateTimeInput,
  readStoredRegionalTimezoneId,
  regionalTimezoneOption,
  setActiveRegionalTimezone,
  writeStoredRegionalTimezoneId,
  type RegionalTimezoneId,
} from "@/lib/regional-time"

type RegionalTimeContextValue = {
  timezoneId: RegionalTimezoneId
  ianaTimeZone: string
  label: string
  shortLabel: string
  options: typeof REGIONAL_TIMEZONE_OPTIONS
  hasUserOverride: boolean
  orgDefaultId: RegionalTimezoneId
  setTimezoneId: (id: RegionalTimezoneId) => void
  resetToOrgDefault: () => void
  formatDateTime: (value?: string | number | Date | null) => string
  formatDate: (value?: string | number | Date | null) => string
  formatTime: (value?: string | number | Date | null) => string
  nowDateTimeInput: () => string
}

const RegionalTimeContext = createContext<RegionalTimeContextValue | null>(null)

function resolveEffectiveTimezoneId(
  userOverride: RegionalTimezoneId | null,
  orgTimezone: string,
): RegionalTimezoneId {
  if (userOverride) return userOverride
  return normalizeRegionalTimezoneId(orgTimezone)
}

export function RegionalTimeProvider({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const { config } = useWhiteLabel()
  const orgDefaultId = normalizeRegionalTimezoneId(config.locale.timezone)
  const [userOverride, setUserOverride] = useState<RegionalTimezoneId | null>(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    setUserOverride(readStoredRegionalTimezoneId())
  }, [])

  const timezoneId = resolveEffectiveTimezoneId(userOverride, config.locale.timezone)
  const option = regionalTimezoneOption(timezoneId)

  useEffect(() => {
    setActiveRegionalTimezone(timezoneId)
  }, [timezoneId, tick])

  useEffect(() => {
    const onChange = () => setTick((n) => n + 1)
    window.addEventListener(REGIONAL_TIMEZONE_CHANGED_EVENT, onChange)
    window.addEventListener("storage", onChange)
    return () => {
      window.removeEventListener(REGIONAL_TIMEZONE_CHANGED_EVENT, onChange)
      window.removeEventListener("storage", onChange)
    }
  }, [])

  const setTimezoneId = useCallback((id: RegionalTimezoneId) => {
    writeStoredRegionalTimezoneId(id)
    setUserOverride(id)
    setActiveRegionalTimezone(id)
    setTick((n) => n + 1)
  }, [])

  const resetToOrgDefault = useCallback(() => {
    clearStoredRegionalTimezoneId()
    setUserOverride(null)
    setActiveRegionalTimezone(orgDefaultId)
    setTick((n) => n + 1)
  }, [orgDefaultId])

  const value = useMemo<RegionalTimeContextValue>(
    () => ({
      timezoneId,
      ianaTimeZone: option.iana,
      label: option.label,
      shortLabel: option.shortLabel,
      options: REGIONAL_TIMEZONE_OPTIONS,
      hasUserOverride: userOverride != null,
      orgDefaultId,
      setTimezoneId,
      resetToOrgDefault,
      formatDateTime: (v) => formatRegionalDateTime(v, undefined, option.iana),
      formatDate: (v) => formatRegionalDate(v, option.iana),
      formatTime: (v) => formatRegionalTime(v, option.iana),
      nowDateTimeInput: () => nowForDateTimeInput(option.iana),
    }),
    [
      timezoneId,
      option,
      userOverride,
      orgDefaultId,
      setTimezoneId,
      resetToOrgDefault,
    ],
  )

  return (
    <RegionalTimeContext.Provider value={value}>{children}</RegionalTimeContext.Provider>
  )
}

export function useRegionalTime(): RegionalTimeContextValue {
  const ctx = useContext(RegionalTimeContext)
  if (!ctx) {
    const id = getActiveRegionalTimezoneId()
    const opt = regionalTimezoneOption(id)
    return {
      timezoneId: id,
      ianaTimeZone: getActiveIanaTimeZone(),
      label: opt.label,
      shortLabel: opt.shortLabel,
      options: REGIONAL_TIMEZONE_OPTIONS,
      hasUserOverride: false,
      orgDefaultId: "UTC",
      setTimezoneId: () => undefined,
      resetToOrgDefault: () => undefined,
      formatDateTime: (v) => formatRegionalDateTime(v),
      formatDate: (v) => formatRegionalDate(v),
      formatTime: (v) => formatRegionalTime(v),
      nowDateTimeInput: () => nowForDateTimeInput(),
    }
  }
  return ctx
}
