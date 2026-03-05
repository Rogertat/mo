"use client"

import { createContext, useContext, useState, useEffect, type ReactNode, useCallback, useMemo } from "react"

interface TipCard {
  id: string
  title: string
  content: string
  position?: 'top-right' | 'bottom-right' | 'floating'
  page?: string
}

interface TipsContextType {
  tipsEnabled: boolean
  dismissedTips: Set<string>
  enableTips: () => void
  disableTips: () => void
  dismissTip: (tipId: string) => void
  isTipVisible: (tipId: string) => boolean
  showTip: (tipId: string) => void
  hideTip: (tipId: string) => void
  resetTips: () => void
}

const noop = () => {}
const defaultTipsContext: TipsContextType = {
  tipsEnabled: false,
  dismissedTips: new Set(),
  enableTips: noop,
  disableTips: noop,
  dismissTip: noop,
  isTipVisible: () => false,
  showTip: noop,
  hideTip: noop,
  resetTips: noop,
}

const TipsContext = createContext<TipsContextType | undefined>(undefined)

// Session storage keys
const TIPS_ENABLED_KEY = 'xelera:tips_enabled'
const DISMISSED_TIPS_KEY = 'xelera:dismissed_tips'
const DONT_SHOW_AGAIN_KEY = 'xelera:dont_show_again'

export function TipsProvider({ children }: Readonly<{ children: ReactNode }>) {
  const [tipsEnabled, setTipsEnabled] = useState(false)
  const [dismissedTips, setDismissedTips] = useState<Set<string>>(new Set())

  // Initialize from session storage on mount
  useEffect(() => {
    const loadTipsState = () => {
      try {
        // Check if "Don't Show Again" was clicked
        const dontShowAgain = sessionStorage.getItem(DONT_SHOW_AGAIN_KEY)
        if (dontShowAgain === 'true') {
          setTipsEnabled(false)
          return
        }

        // Check if tips were enabled
        const enabled = sessionStorage.getItem(TIPS_ENABLED_KEY)
        if (enabled === 'true') {
          setTipsEnabled(true)
        }

        // Load dismissed tips
        const dismissed = sessionStorage.getItem(DISMISSED_TIPS_KEY)
        if (dismissed) {
          const dismissedArray = JSON.parse(dismissed)
          setDismissedTips(new Set(dismissedArray))
        }
      } catch (error) {
        console.error('Error loading tips state:', error)
      }
    }

    loadTipsState()
  }, [])

  const enableTips = useCallback(() => {
    setTipsEnabled(true)
    sessionStorage.setItem(TIPS_ENABLED_KEY, 'true')
    sessionStorage.removeItem(DONT_SHOW_AGAIN_KEY) // Clear the "don't show again" flag
  }, [])

  const disableTips = useCallback(() => {
    setTipsEnabled(false)
    sessionStorage.setItem(DONT_SHOW_AGAIN_KEY, 'true')
    sessionStorage.removeItem(TIPS_ENABLED_KEY)
  }, [])

  const dismissTip = useCallback((tipId: string) => {
    setDismissedTips(prev => {
      const newSet = new Set(prev)
      newSet.add(tipId)
      
      // Save to session storage
      try {
        const dismissedArray = Array.from(newSet)
        sessionStorage.setItem(DISMISSED_TIPS_KEY, JSON.stringify(dismissedArray))
      } catch (error) {
        console.error('Error saving dismissed tips:', error)
      }
      
      return newSet
    })
  }, [])

  const isTipVisible = useCallback((tipId: string) => {
    return tipsEnabled && !dismissedTips.has(tipId)
  }, [tipsEnabled, dismissedTips])

  const showTip = useCallback((tipId: string) => {
    if (tipsEnabled) {
      setDismissedTips(prev => {
        const newSet = new Set(prev)
        newSet.delete(tipId)
        
        // Update session storage
        try {
          const dismissedArray = Array.from(newSet)
          sessionStorage.setItem(DISMISSED_TIPS_KEY, JSON.stringify(dismissedArray))
        } catch (error) {
          console.error('Error updating dismissed tips:', error)
        }
        
        return newSet
      })
    }
  }, [tipsEnabled])

  const hideTip = useCallback((tipId: string) => {
    dismissTip(tipId)
  }, [dismissTip])

  const resetTips = useCallback(() => {
    setDismissedTips(new Set())
    sessionStorage.removeItem(DISMISSED_TIPS_KEY)
    sessionStorage.removeItem(DONT_SHOW_AGAIN_KEY)
    sessionStorage.removeItem(TIPS_ENABLED_KEY)
  }, [])

  const contextValue = useMemo(() => ({
    tipsEnabled,
    dismissedTips,
    enableTips,
    disableTips,
    dismissTip,
    isTipVisible,
    showTip,
    hideTip,
    resetTips
  }), [tipsEnabled, dismissedTips, enableTips, disableTips, dismissTip, isTipVisible, showTip, hideTip, resetTips])

  return (
    <TipsContext.Provider value={contextValue}>
      {children}
    </TipsContext.Provider>
  )
}

export function useTips(): TipsContextType {
  const context = useContext(TipsContext)
  if (context === undefined) {
    return defaultTipsContext
  }
  return context
} 