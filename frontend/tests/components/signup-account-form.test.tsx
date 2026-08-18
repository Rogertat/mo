import React from "react"
import { render, screen, fireEvent, waitFor } from "@testing-library/react"
import "@testing-library/jest-dom"
import { MemoryRouter } from "react-router-dom"
import { SignupAccountForm } from "@/components/auth/signup-account-form"

// ── Mocks ────────────────────────────────────────────────────────────────────

// InputOTP relies on ResizeObserver and browser APIs unavailable in jsdom.
// Mock it with a simple controlled input that exposes the same onChange interface.
jest.mock("@/components/ui/input-otp", () => ({
  InputOTP: ({ value, onChange, maxLength, disabled, children }: any) => (
    <input
      data-testid="otp-input"
      type="text"
      value={value}
      maxLength={maxLength}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
      aria-label="Verification code"
    />
  ),
  InputOTPGroup: ({ children }: any) => <>{children}</>,
  InputOTPSlot: () => null,
}))

jest.mock("@/lib/onboarding/signup", () => ({
  isAllowedOrganizationEmail: jest.fn((email: string) => {
    const personal = ["gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "protonmail.com"]
    const domain = email.split("@")[1] || ""
    return !personal.includes(domain)
  }),
  sendSignupOtp: jest.fn(),
  submitSignup: jest.fn(),
}))

jest.mock("@/lib/onboarding/state", () => ({
  loadAccountDraft: jest.fn(() => ({
    organizationName: "",
    name: "",
    email: "",
    otpSent: false,
  })),
  saveAccountDraft: jest.fn(),
}))

jest.mock("@/lib/auth", () => ({
  persistAuthSession: jest.fn(),
  getAuthToken: jest.fn(() => null),
}))

const { sendSignupOtp, submitSignup } = require("@/lib/onboarding/signup")
const { persistAuthSession } = require("@/lib/auth")

// ── Helpers ──────────────────────────────────────────────────────────────────

function renderForm(onSuccess = jest.fn()) {
  return render(
    <MemoryRouter>
      <SignupAccountForm productName="TrueMeasure" onSuccess={onSuccess} />
    </MemoryRouter>
  )
}

function fillField(labelOrPlaceholder: RegExp | string, value: string) {
  const input = screen.getByPlaceholderText(labelOrPlaceholder) as HTMLInputElement
  fireEvent.change(input, { target: { value } })
  return input
}

function fillOtp(value: string) {
  const input = screen.getByTestId("otp-input") as HTMLInputElement
  fireEvent.change(input, { target: { value } })
  return input
}

function submitForm() {
  fireEvent.click(screen.getByRole("button", { name: /Create account/i }))
}

// ── Tests ────────────────────────────────────────────────────────────────────

describe("SignupAccountForm", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    sendSignupOtp.mockResolvedValue(undefined)
    submitSignup.mockResolvedValue({ access_token: "tok", token_type: "bearer" })
  })

  // ── Rendering ─────────────────────────────────────────────────────────────

  describe("rendering", () => {
    it("renders the account creation heading with productName", () => {
      renderForm()
      expect(screen.getByText(/Create your TrueMeasure account/i)).toBeInTheDocument()
    })

    it("renders all form fields", () => {
      renderForm()
      expect(screen.getByPlaceholderText(/Acme Marketing/i)).toBeInTheDocument()
      expect(screen.getByPlaceholderText(/Jane Smith/i)).toBeInTheDocument()
      expect(screen.getByPlaceholderText(/you@company.com/i)).toBeInTheDocument()
      expect(screen.getByPlaceholderText(/Min. 8 characters/i)).toBeInTheDocument()
    })

    it("renders the Send OTP button", () => {
      renderForm()
      expect(screen.getByRole("button", { name: /Send OTP/i })).toBeInTheDocument()
    })

    it("renders the Create account submit button", () => {
      renderForm()
      expect(screen.getByRole("button", { name: /Create account/i })).toBeInTheDocument()
    })

    it("renders a link to sign in", () => {
      renderForm()
      expect(screen.getByRole("link", { name: /Sign in/i })).toBeInTheDocument()
    })

    it("renders the privacy policy checkbox", () => {
      renderForm()
      expect(screen.getByRole("checkbox")).toBeInTheDocument()
    })

    it("renders the privacy policy link", () => {
      renderForm()
      expect(screen.getAllByRole("link", { name: /Privacy Policy/i }).length).toBeGreaterThan(0)
    })

    it("renders org-name character counter", () => {
      renderForm()
      expect(screen.getByText("0 / 50")).toBeInTheDocument()
    })
  })

  // ── Password visibility toggle ────────────────────────────────────────────

  describe("password visibility toggle", () => {
    it("password field starts as type=password", () => {
      renderForm()
      const input = screen.getByPlaceholderText(/Min. 8 characters/i) as HTMLInputElement
      expect(input.type).toBe("password")
    })

    it("toggles password to visible on show-button click", () => {
      renderForm()
      const toggleBtn = screen.getByRole("button", { name: /Show password/i })
      fireEvent.click(toggleBtn)
      const input = screen.getByPlaceholderText(/Min. 8 characters/i) as HTMLInputElement
      expect(input.type).toBe("text")
    })

    it("toggles password back to hidden on second click", () => {
      renderForm()
      const toggleBtn = screen.getByRole("button", { name: /Show password/i })
      fireEvent.click(toggleBtn)
      fireEvent.click(screen.getByRole("button", { name: /Hide password/i }))
      const input = screen.getByPlaceholderText(/Min. 8 characters/i) as HTMLInputElement
      expect(input.type).toBe("password")
    })
  })

  // ── Org name character limit ──────────────────────────────────────────────

  describe("organization name character limit", () => {
    it("counter updates when user types", () => {
      renderForm()
      fillField(/Acme Marketing/i, "Hello Corp")
      expect(screen.getByText("10 / 50")).toBeInTheDocument()
    })

    it("enforces maxLength of 50 characters", () => {
      renderForm()
      const long = "A".repeat(60)
      const input = fillField(/Acme Marketing/i, long)
      expect((input as HTMLInputElement).value.length).toBeLessThanOrEqual(50)
    })
  })

  // ── Validation on submit ──────────────────────────────────────────────────

  describe("form validation", () => {
    it("shows error when organization name is empty on submit", async () => {
      renderForm()
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/Organization name is required/i)).toBeInTheDocument()
      )
    })

    it("shows error when name is empty on submit", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/Your name is required/i)).toBeInTheDocument()
      )
    })

    it("shows error when email is empty on submit", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/Work email is required/i)).toBeInTheDocument()
      )
    })

    it("shows error when personal email domain is used", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@gmail.com")
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/organization email/i)).toBeInTheDocument()
      )
    })

    it("shows error when OTP is incomplete on submit", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      // leave OTP empty
      submitForm()
      await waitFor(() => {
        // The error alert contains the message; the hint text also contains similar wording.
        // We check specifically for the alert role.
        expect(screen.getByRole("alert")).toHaveTextContent(/6-digit verification code/i)
      })
    })

    it("shows error when OTP has fewer than 6 digits", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fillOtp("123")
      submitForm()
      await waitFor(() => {
        expect(screen.getByRole("alert")).toHaveTextContent(/6-digit verification code/i)
      })
    })

    it("shows error when password is too short", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fillOtp("123456")
      fillField(/Min. 8 characters/i, "short")
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/Password must be at least 8 characters/i)).toBeInTheDocument()
      )
    })

    it("shows privacy error when checkbox not checked after all other fields are valid", async () => {
      renderForm()
      fillField(/Acme Marketing/i, "Acme Inc")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fillOtp("123456")
      fillField(/Min. 8 characters/i, "ValidPass99!")
      // do not check privacy
      submitForm()
      await waitFor(() =>
        expect(
          screen.getByText(/You must acknowledge the Privacy Policy/i)
        ).toBeInTheDocument()
      )
    })
  })

  // ── Send OTP button ───────────────────────────────────────────────────────

  describe("Send OTP", () => {
    it("shows error when name is missing before sending OTP", async () => {
      renderForm()
      fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }))
      await waitFor(() =>
        expect(screen.getByText(/Enter your name before requesting an OTP/i)).toBeInTheDocument()
      )
    })

    it("shows error when email is missing before sending OTP", async () => {
      renderForm()
      fillField(/Jane Smith/i, "Jane")
      fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }))
      await waitFor(() =>
        expect(screen.getByText(/Enter your work email before requesting an OTP/i)).toBeInTheDocument()
      )
    })

    it("shows error when personal email is used for OTP", async () => {
      renderForm()
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@gmail.com")
      fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }))
      await waitFor(() =>
        expect(screen.getByText(/organization email/i)).toBeInTheDocument()
      )
    })

    it("calls sendSignupOtp with valid name and work email", async () => {
      renderForm()
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }))
      await waitFor(() =>
        expect(sendSignupOtp).toHaveBeenCalledWith({ email: "jane@acme.com", name: "Jane" })
      )
    })

    it("shows API error when sendSignupOtp rejects", async () => {
      sendSignupOtp.mockRejectedValue(new Error("Email server down"))
      renderForm()
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fireEvent.click(screen.getByRole("button", { name: /Send OTP/i }))
      await waitFor(() =>
        expect(screen.getByText(/Email server down/i)).toBeInTheDocument()
      )
    })
  })

  // ── Privacy checkbox ──────────────────────────────────────────────────────

  describe("privacy checkbox", () => {
    it("checkbox is unchecked by default", () => {
      renderForm()
      expect(screen.getByRole("checkbox")).not.toBeChecked()
    })

    it("checkbox can be checked by the user", async () => {
      renderForm()
      const checkbox = screen.getByRole("checkbox")
      fireEvent.click(checkbox)
      await waitFor(() => expect(checkbox).toBeChecked())
    })
  })

  // ── Successful submit ─────────────────────────────────────────────────────

  describe("successful submit", () => {
    async function fillAndSubmitValid(onSuccess = jest.fn()) {
      renderForm(onSuccess)
      fillField(/Acme Marketing/i, "Acme Corp")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fillOtp("123456")
      fillField(/Min. 8 characters/i, "Password99!")
      fireEvent.click(screen.getByRole("checkbox"))
      submitForm()
      return onSuccess
    }

    it("calls submitSignup with correct payload on valid submission", async () => {
      const onSuccess = jest.fn()
      await fillAndSubmitValid(onSuccess)
      await waitFor(() =>
        expect(submitSignup).toHaveBeenCalledWith({
          organizationName: "Acme Corp",
          name: "Jane",
          email: "jane@acme.com",
          otp: "123456",
          password: "Password99!",
        })
      )
    })

    it("calls persistAuthSession on success", async () => {
      const onSuccess = jest.fn()
      await fillAndSubmitValid(onSuccess)
      await waitFor(() =>
        expect(persistAuthSession).toHaveBeenCalledWith({ access_token: "tok", token_type: "bearer" })
      )
    })

    it("calls onSuccess callback after successful signup", async () => {
      const onSuccess = jest.fn()
      await fillAndSubmitValid(onSuccess)
      await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1))
    })

    it("shows API error message when submitSignup rejects", async () => {
      submitSignup.mockRejectedValue(new Error("OTP expired"))
      renderForm()
      fillField(/Acme Marketing/i, "Acme Corp")
      fillField(/Jane Smith/i, "Jane")
      fillField(/you@company.com/i, "jane@acme.com")
      fillOtp("123456")
      fillField(/Min. 8 characters/i, "Password99!")
      fireEvent.click(screen.getByRole("checkbox"))
      submitForm()
      await waitFor(() =>
        expect(screen.getByText(/OTP expired/i)).toBeInTheDocument()
      )
    })
  })

  // ── Security ──────────────────────────────────────────────────────────────

  describe("security", () => {
    it("does not render password value as visible text in DOM", () => {
      renderForm()
      fillField(/Min. 8 characters/i, "superSecret99!")
      expect(screen.queryByText("superSecret99!")).not.toBeInTheDocument()
    })
  })
})
