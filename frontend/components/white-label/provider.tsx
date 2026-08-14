"use client"

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react"
import {
  applyWhiteLabelTheme,
  DEFAULT_WHITE_LABEL_CONFIG,
  fetchPublicWhiteLabelConfig,
  resolveWhiteLabelAssetUrl,
  type WhiteLabelAssetKey,
  type WhiteLabelConfig,
} from "@/lib/white-label"

type WhiteLabelContextValue = {
  config: WhiteLabelConfig
  loading: boolean
  refresh: () => Promise<void>
  setConfig: (config: WhiteLabelConfig) => void
  assetUrl: (key: WhiteLabelAssetKey) => string | null
  brandName: string
  productName: string
}

const WhiteLabelContext = createContext<WhiteLabelContextValue | null>(null)

function mergeConfig(partial: Partial<WhiteLabelConfig> | WhiteLabelConfig): WhiteLabelConfig {
  return {
    ...DEFAULT_WHITE_LABEL_CONFIG,
    ...partial,
    brand: { ...DEFAULT_WHITE_LABEL_CONFIG.brand, ...(partial.brand || {}) },
    theme: { ...DEFAULT_WHITE_LABEL_CONFIG.theme, ...(partial.theme || {}) },
    typography: { ...DEFAULT_WHITE_LABEL_CONFIG.typography, ...(partial.typography || {}) },
    layout: { ...DEFAULT_WHITE_LABEL_CONFIG.layout, ...(partial.layout || {}) },
    locale: { ...DEFAULT_WHITE_LABEL_CONFIG.locale, ...(partial.locale || {}) },
    notifications: {
      ...DEFAULT_WHITE_LABEL_CONFIG.notifications,
      ...(partial.notifications || {}),
    },
    assetUrls: { ...(partial.assetUrls || {}) },
  }
}

export function WhiteLabelProvider({ children }: Readonly<{ children: React.ReactNode }>) {
  const [config, setConfigState] = useState<WhiteLabelConfig>(DEFAULT_WHITE_LABEL_CONFIG)
  const [loading, setLoading] = useState(true)

  const apply = useCallback((next: WhiteLabelConfig) => {
    const merged = mergeConfig(next)
    setConfigState(merged)
    applyWhiteLabelTheme(merged)
  }, [])

  const refresh = useCallback(async () => {
    try {
      const remote = await fetchPublicWhiteLabelConfig()
      apply(remote)
    } catch {
      apply(DEFAULT_WHITE_LABEL_CONFIG)
    } finally {
      setLoading(false)
    }
  }, [apply])

  useEffect(() => {
    refresh().catch(() => {})
  }, [refresh])

  const value = useMemo<WhiteLabelContextValue>(
    () => ({
      config,
      loading,
      refresh,
      setConfig: apply,
      assetUrl: (key) => resolveWhiteLabelAssetUrl(config.assetUrls?.[key] ?? null),
      brandName: config.brand.brandName || "TrueMeasure",
      productName: config.brand.productName || config.brand.brandName || "TrueMeasure",
    }),
    [config, loading, refresh, apply],
  )

  return <WhiteLabelContext.Provider value={value}>{children}</WhiteLabelContext.Provider>
}

export function useWhiteLabel() {
  const ctx = useContext(WhiteLabelContext)
  if (!ctx) {
    // Safe fallback when provider is absent (tests / isolated stories)
    return {
      config: DEFAULT_WHITE_LABEL_CONFIG,
      loading: false,
      refresh: async () => undefined,
      setConfig: () => undefined,
      assetUrl: () => null,
      brandName: DEFAULT_WHITE_LABEL_CONFIG.brand.brandName,
      productName: DEFAULT_WHITE_LABEL_CONFIG.brand.productName,
    } satisfies WhiteLabelContextValue
  }
  return ctx
}
