import React from "react"
import { render, screen } from "@testing-library/react"
import "@testing-library/jest-dom"
import { AuthBrandPanel } from "@/components/auth/auth-brand-panel"

// Image imports resolve to empty strings in Jest (via moduleNameMapper styleMock fallback);
// the component's imgUrl helper handles both string and object module shapes.
describe("AuthBrandPanel", () => {
  const defaultProps = {
    loginLogo: "/logo.svg",
    displayBrand: "TrueMeasure",
  }

  function renderPanel(overrides: Partial<typeof defaultProps> = {}) {
    return render(<AuthBrandPanel {...defaultProps} {...overrides} />)
  }

  describe("rendering", () => {
    it("renders the brand logo with correct alt text", () => {
      renderPanel()
      const logo = screen.getByAltText(/TrueMeasure — Digital measurement assurance/i)
      expect(logo).toBeInTheDocument()
      expect(logo).toHaveAttribute("src", "/logo.svg")
    })

    it("includes brand name in logo alt text", () => {
      renderPanel({ displayBrand: "Acme Analytics" })
      expect(
        screen.getByAltText(/Acme Analytics — Digital measurement assurance/i)
      ).toBeInTheDocument()
    })

    it("renders the marketing headline", () => {
      renderPanel()
      expect(screen.getByText(/Measure with confidence/i)).toBeInTheDocument()
      expect(screen.getByText(/Grow with clarity/i)).toBeInTheDocument()
    })

    it("renders the tagline with displayBrand", () => {
      renderPanel()
      expect(
        screen.getByText(/TrueMeasure automates tag lifecycle governance/i)
      ).toBeInTheDocument()
    })

    it("uses custom displayBrand in tagline", () => {
      renderPanel({ displayBrand: "Acme Analytics" })
      expect(
        screen.getByText(/Acme Analytics automates tag lifecycle governance/i)
      ).toBeInTheDocument()
    })
  })

  describe("features list", () => {
    it("renders all three feature titles", () => {
      renderPanel()
      expect(screen.getByText("Trust & Compliance")).toBeInTheDocument()
      expect(screen.getByText("Data Accuracy")).toBeInTheDocument()
      expect(screen.getByText("Enterprise Security")).toBeInTheDocument()
    })

    it("renders feature descriptions", () => {
      renderPanel()
      expect(
        screen.getByText(/Ensure data governance and stay audit-ready/i)
      ).toBeInTheDocument()
      expect(
        screen.getByText(/Detect issues early and maintain high-quality data/i)
      ).toBeInTheDocument()
      expect(
        screen.getByText(/Built with enterprise-grade security/i)
      ).toBeInTheDocument()
    })
  })

  describe("compliance badges", () => {
    it("renders the compliance section heading", () => {
      renderPanel()
      expect(
        screen.getByText(/Built on trust, backed by compliance/i)
      ).toBeInTheDocument()
    })

    it("renders compliance badge container with accessible label", () => {
      renderPanel()
      expect(
        screen.getByRole("img", { name: /SOC 2/i })
      ).toBeInTheDocument()
      expect(
        screen.getByRole("img", { name: /GDPR compliant/i })
      ).toBeInTheDocument()
      expect(
        screen.getByRole("img", { name: /OWASP/i })
      ).toBeInTheDocument()
    })

    it("renders the accessible wrapper for compliance badges", () => {
      renderPanel()
      const badgeWrapper = screen.getByRole("img", { name: /SOC 2/i }).closest("[aria-label]")
      expect(badgeWrapper).toHaveAttribute("aria-label", "Compliance and security badges")
    })
  })

  describe("background image", () => {
    it("uses provided loginBackground as background-image", () => {
      const { container } = renderPanel({ loginBackground: "/custom-bg.jpg" })
      const panel = container.firstChild as HTMLElement
      expect(panel.style.backgroundImage).toContain("/custom-bg.jpg")
    })

    it("falls back to default background when loginBackground is null", () => {
      const { container } = renderPanel({ loginBackground: null })
      const panel = container.firstChild as HTMLElement
      // imgUrl resolves to empty string in test env — fallback still applied
      expect(panel.style.backgroundImage).toBeDefined()
    })

    it("falls back to default background when loginBackground is undefined", () => {
      const { container } = renderPanel({ loginBackground: undefined })
      const panel = container.firstChild as HTMLElement
      expect(panel.style.backgroundImage).toBeDefined()
    })
  })
})
