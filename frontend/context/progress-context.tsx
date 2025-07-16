"use client"

import { createContext, useContext, useState, type ReactNode, useCallback, useMemo } from "react"

type MainStepKey = "xdr" | "auto-tag" | "xrapper" | null
type SubStepKey = "define-goals" | "preview" | "configure" | "paste-code" | "run-xrapper" | null

interface ProgressContextType {
  currentMainStep: MainStepKey
  currentSubStep: SubStepKey
  setCurrentMainStep: (step: MainStepKey) => void
  setCurrentSubStep: (subStep: SubStepKey) => void
}

const ProgressContext = createContext<ProgressContextType | undefined>(undefined)

interface ProgressProviderProps {
  readonly children: ReactNode;
}

export function ProgressProvider({ children }: ProgressProviderProps) {
  const [currentMainStep, setCurrentMainStep] = useState<MainStepKey>(null)
  const [currentSubStep, setCurrentSubStep] = useState<SubStepKey>(null)

  const setMainStep = useCallback((step: MainStepKey) => {
    setCurrentMainStep(step)
  }, [])

  const setSubStep = useCallback((subStep: SubStepKey) => {
    setCurrentSubStep(subStep)
  }, [])

  const value = useMemo(
    () => ({
      currentMainStep,
      currentSubStep,
      setCurrentMainStep: setMainStep,
      setCurrentSubStep: setSubStep,
    }),
    [currentMainStep, currentSubStep, setMainStep, setSubStep]
  )

  return (
    <ProgressContext.Provider value={value}>
      {children}
    </ProgressContext.Provider>
  )
}

export function useProgress() {
  const context = useContext(ProgressContext)
  if (context === undefined) {
    throw new Error("useProgress must be used within a ProgressProvider")
  }
  return context
}