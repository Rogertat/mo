import { render, screen } from "@testing-library/react"
import "@testing-library/jest-dom"
import { OnboardingStepper } from "@/components/onboarding/onboarding-stepper"
import { ONBOARDING_STEPS } from "@/lib/onboarding/constants"

describe("OnboardingStepper", () => {
  it("renders all onboarding step labels", () => {
    render(<OnboardingStepper currentStep={1} />)
    for (const step of ONBOARDING_STEPS) {
      expect(screen.getByText(step.label)).toBeInTheDocument()
    }
  })

  it("exposes progress navigation for assistive tech", () => {
    render(<OnboardingStepper currentStep={2} />)
    expect(screen.getByRole("navigation", { name: /onboarding progress/i })).toBeInTheDocument()
  })

  it("shows in-progress status for the active step", () => {
    render(<OnboardingStepper currentStep={2} />)
    expect(screen.getByText("In Progress")).toBeInTheDocument()
    expect(screen.getAllByText("Pending")).toHaveLength(1)
    expect(screen.getAllByText("Completed")).toHaveLength(1)
  })
})
