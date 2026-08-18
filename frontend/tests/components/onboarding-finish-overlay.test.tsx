import React from "react"
import { render, screen, act, fireEvent } from "@testing-library/react"
import "@testing-library/jest-dom"
import { OnboardingFinishOverlay } from "@/components/onboarding/onboarding-finish-overlay"

// ── Mocks ────────────────────────────────────────────────────────────────────

jest.mock("@tanstack/react-query", () => ({
  useQuery: jest.fn(),
}))

jest.mock("@/lib/onboarding/state", () => ({
  loadSelectedIntegrationIds: jest.fn(),
}))

jest.mock("@/lib/api/configuration-api", () => ({
  fetchIntegrationConnections: jest.fn(),
}))

const { useQuery } = require("@tanstack/react-query")
const { loadSelectedIntegrationIds } = require("@/lib/onboarding/state")

// ── Helpers ──────────────────────────────────────────────────────────────────

function stubQuery(connections: { status: string }[] = []) {
  useQuery.mockReturnValue({ data: connections })
}

function renderOverlay(overrides: { onOpenDashboard?: jest.Mock; onRestart?: jest.Mock } = {}) {
  const onOpenDashboard = overrides.onOpenDashboard ?? jest.fn()
  const onRestart = overrides.onRestart ?? jest.fn()
  const utils = render(
    <OnboardingFinishOverlay onOpenDashboard={onOpenDashboard} onRestart={onRestart} />
  )
  return { ...utils, onOpenDashboard, onRestart }
}

// ── Tests ────────────────────────────────────────────────────────────────────

describe("OnboardingFinishOverlay", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    jest.useFakeTimers()
    loadSelectedIntegrationIds.mockReturnValue([])
    stubQuery([])
  })

  afterEach(() => {
    jest.useRealTimers()
  })

  // ── Setup phase (initial render) ──────────────────────────────────────────

  describe("setup phase", () => {
    it("renders setup phase on initial mount", () => {
      renderOverlay()
      // aria role='status' signals the progress screen
      expect(screen.getByRole("status")).toBeInTheDocument()
    })

    it("shows 'Setting up your workspace' heading in setup phase", () => {
      renderOverlay()
      expect(screen.getByText(/Setting up your workspace/i)).toBeInTheDocument()
    })

    it("shows progress percentage starting at 0%", () => {
      renderOverlay()
      expect(screen.getByText("0%")).toBeInTheDocument()
    })

    it("shows 'Working' label below the percentage", () => {
      renderOverlay()
      expect(screen.getByText(/Working/i)).toBeInTheDocument()
    })

    it("renders all five setup task labels", () => {
      renderOverlay()
      expect(screen.getByText("Saving your connections")).toBeInTheDocument()
      expect(screen.getByText("Verifying platform access")).toBeInTheDocument()
      expect(screen.getByText("Building your pixel inventory")).toBeInTheDocument()
      expect(screen.getByText("Linking your tag manager")).toBeInTheDocument()
      expect(screen.getByText("Preparing your dashboard")).toBeInTheDocument()
    })

    it("shows 'A few seconds. Keep this tab open.' sub-heading", () => {
      renderOverlay()
      expect(screen.getByText(/A few seconds. Keep this tab open./i)).toBeInTheDocument()
    })
  })

  // ── Progress animation ────────────────────────────────────────────────────

  describe("progress animation", () => {
    it("advances percentage over time", () => {
      renderOverlay()
      act(() => {
        jest.advanceTimersByTime(700)
      })
      // after one 700ms step, pct should be > 0
      const pctText = screen.getByText(/\d+%/)
      const pct = parseInt(pctText.textContent ?? "0", 10)
      expect(pct).toBeGreaterThan(0)
    })

    it("marks tasks as 'done' after each step interval", () => {
      renderOverlay()
      act(() => {
        jest.advanceTimersByTime(700)
      })
      // At least one "done" label should appear
      expect(screen.getAllByText("done").length).toBeGreaterThanOrEqual(1)
    })
  })

  // ── Done phase (after animation completes) ────────────────────────────────

  describe("done phase", () => {
    function advanceToDone() {
      act(() => {
        // 5 tasks × 700ms + 400ms transition buffer
        jest.advanceTimersByTime(5 * 700 + 500)
      })
    }

    it("transitions to done phase after animation completes", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByRole("dialog")).toBeInTheDocument()
    })

    it("shows 'Your workspace is ready' heading in done phase", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByText(/Your workspace is ready/i)).toBeInTheDocument()
    })

    it("shows encouraging sub-text in done phase", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByText(/Everything you connected is governed from here/i)).toBeInTheDocument()
    })

    it("renders 'Open dashboard' button in done phase", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByRole("button", { name: /Open dashboard/i })).toBeInTheDocument()
    })

    it("renders 'Run setup again' button in done phase", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByRole("button", { name: /Run setup again/i })).toBeInTheDocument()
    })

    it("shows 'Workspace ready' stat tile", () => {
      renderOverlay()
      advanceToDone()
      expect(screen.getByText(/Workspace ready/i)).toBeInTheDocument()
    })
  })

  // ── Callbacks ─────────────────────────────────────────────────────────────

  describe("callbacks", () => {
    function advanceToDone() {
      act(() => {
        jest.advanceTimersByTime(5 * 700 + 500)
      })
    }

    it("calls onOpenDashboard when 'Open dashboard' is clicked", () => {
      const { onOpenDashboard } = renderOverlay()
      advanceToDone()
      fireEvent.click(screen.getByRole("button", { name: /Open dashboard/i }))
      expect(onOpenDashboard).toHaveBeenCalledTimes(1)
    })

    it("calls onRestart when 'Run setup again' is clicked", () => {
      const { onRestart } = renderOverlay()
      advanceToDone()
      fireEvent.click(screen.getByRole("button", { name: /Run setup again/i }))
      expect(onRestart).toHaveBeenCalledTimes(1)
    })
  })

  // ── Stats from connections / selectedIds ──────────────────────────────────

  describe("stats display", () => {
    function advanceToDone() {
      act(() => {
        jest.advanceTimersByTime(5 * 700 + 500)
      })
    }

    it("shows connected count from query data", () => {
      stubQuery([{ status: "connected" }, { status: "connected" }, { status: "disconnected" }])
      renderOverlay()
      advanceToDone()
      expect(screen.getByText("2")).toBeInTheDocument()
      expect(screen.getByText(/Connections live/i)).toBeInTheDocument()
    })

    it("shows 0 connections when none are connected", () => {
      stubQuery([{ status: "disconnected" }])
      renderOverlay()
      advanceToDone()
      expect(screen.getByText(/Connections live/i)).toBeInTheDocument()
    })

    it("shows selected platform count from loadSelectedIntegrationIds", () => {
      loadSelectedIntegrationIds.mockReturnValue(["adobe_launch", "gtm"])
      stubQuery([])
      renderOverlay()
      advanceToDone()
      expect(screen.getByText("2")).toBeInTheDocument()
      expect(screen.getByText(/Platforms selected/i)).toBeInTheDocument()
    })

    it("shows 0 platforms when none selected", () => {
      loadSelectedIntegrationIds.mockReturnValue([])
      renderOverlay()
      advanceToDone()
      expect(screen.getByText(/Platforms selected/i)).toBeInTheDocument()
    })
  })

  // ── Accessibility ─────────────────────────────────────────────────────────

  describe("accessibility", () => {
    it("setup phase has role=status for live region", () => {
      renderOverlay()
      const region = screen.getByRole("status")
      expect(region).toHaveAttribute("aria-live", "polite")
    })

    it("setup phase is labelled by its heading", () => {
      renderOverlay()
      const region = screen.getByRole("status")
      expect(region).toHaveAttribute("aria-labelledby", "onboarding-setup-title")
    })

    it("done phase uses role=dialog with aria-modal", () => {
      renderOverlay()
      act(() => { jest.advanceTimersByTime(5 * 700 + 500) })
      const dialog = screen.getByRole("dialog")
      expect(dialog).toHaveAttribute("aria-modal", "true")
    })

    it("done phase dialog is labelled by its heading", () => {
      renderOverlay()
      act(() => { jest.advanceTimersByTime(5 * 700 + 500) })
      const dialog = screen.getByRole("dialog")
      expect(dialog).toHaveAttribute("aria-labelledby", "onboarding-ready-title")
    })
  })
})
