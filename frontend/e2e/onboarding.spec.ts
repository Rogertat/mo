import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"

const CATALOG = {
  groups: [
    {
      key: "tag",
      label: "Tag Management & Data Collection",
      items: [
        {
          id: "adobe_launch",
          name: "Adobe Launch",
          category: "Tag Management",
          auth: "API key auth",
          desc: "Adobe Launch / Tags property credentials",
          logoBg: "#eb1000",
          status: "available",
        },
        {
          id: "gtm",
          name: "Google Tag Manager",
          category: "Tag Management",
          auth: "Google OAuth",
          desc: "GTM container connection",
          logoBg: "#4285f4",
          status: "available",
        },
        {
          id: "adobe_experience_platform",
          name: "Adobe Experience Platform",
          category: "Data Collection",
          auth: "IMS credentials",
          desc: "AEP Web SDK / datastream",
          logoBg: "#fa0f00",
          status: "available",
        },
        {
          id: "tealium",
          name: "Tealium",
          category: "Tag Management",
          auth: "API key",
          desc: "Tealium iQ",
          logoBg: "#00b2a9",
          status: "available",
        },
      ],
    },
  ],
}

async function seedAuth(page: Page) {
  const token = buildTestJwt()
  await page.addInitScript(
    ({ authToken, userData }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
    },
    { authToken: token, userData: TEST_USER }
  )
}

type SignupMockState = {
  sendOtpCalls: number
  submitCalls: number
  lastSendOtpBody: unknown
  failSendOtp: boolean
  failSubmit: boolean
  holdSubmitMs: number
  connections: Array<{ integration: string; status: string }>
}

async function installOnboardingMocks(page: Page, overrides: Partial<SignupMockState> = {}) {
  const state: SignupMockState = {
    sendOtpCalls: 0,
    submitCalls: 0,
    lastSendOtpBody: null,
    failSendOtp: false,
    failSubmit: false,
    holdSubmitMs: 0,
    connections: [],
    ...overrides,
  }

  const fulfill = async (route: Route, body: unknown, status = 200) => {
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(body),
    })
  }

  const apiHandler = async (route: Route) => {
    const req = route.request()
    const method = req.method()
    const path = new URL(req.url()).pathname

    if (path.includes("/signup/send-otp") && method === "POST") {
      state.sendOtpCalls += 1
      state.lastSendOtpBody = req.postDataJSON()
      if (state.failSendOtp) {
        return fulfill(route, { detail: "OTP service unavailable" }, 500)
      }
      return fulfill(route, { ok: true, message: "OTP sent" })
    }

    if (path.includes("/signup/submit") && method === "POST") {
      state.submitCalls += 1
      if (state.holdSubmitMs > 0) {
        await new Promise((r) => setTimeout(r, state.holdSubmitMs))
      }
      if (state.failSubmit) {
        return fulfill(route, { detail: "Invalid OTP" }, 400)
      }
      const token = buildTestJwt({ email: "jane@acme.com", role: "admin" })
      return fulfill(route, {
        access_token: token,
        token_type: "bearer",
        user: {
          id: 42,
          name: "Jane Smith",
          email: "jane@acme.com",
          role: "admin",
        },
      })
    }

    if (path.includes("/configuration/integrations/catalog") && method === "GET") {
      return fulfill(route, CATALOG)
    }

    if (path.includes("/configuration/integrations/connections") && method === "GET") {
      return fulfill(route, { integrationConnections: state.connections })
    }

    if (path.includes("/configuration/integrations/credentials") && method === "GET") {
      return fulfill(route, {})
    }

    if (path.includes("/configuration/integrations/") && path.includes("/connect") && method === "POST") {
      const idMatch = path.match(/integrations\/([^/]+)\/connect/)
      const id = idMatch?.[1] ?? "adobe_launch"
      state.connections = [
        ...state.connections.filter((c) => c.integration !== id),
        { integration: id, status: "connected" },
      ]
      return fulfill(route, { ok: true, message: "Connected", status: "connected" })
    }

    if (path.includes("/configuration/integrations/") && path.includes("/disconnect") && method === "POST") {
      const idMatch = path.match(/integrations\/([^/]+)\/disconnect/)
      const id = idMatch?.[1] ?? ""
      state.connections = state.connections.filter((c) => c.integration !== id)
      return fulfill(route, { ok: true, message: "Disconnected" })
    }

    if (path.includes("/industries") && method === "GET") {
      return fulfill(route, { data: [{ id: 1, name: "Other" }] })
    }

    if (path.endsWith("/projects") && method === "GET") {
      return fulfill(route, [])
    }

    return fulfill(route, {})
  }

  // Only mock the Python API host — never `**/api/**` (Vite serves `/src/lib/api/*`).
  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return state
}

async function fillAccountBasics(page: Page) {
  await page.locator("#signup-org").fill("Acme Marketing")
  await page.locator("#signup-name").fill("Jane Smith")
  await page.locator("#signup-email").fill("jane@acme.com")
}

async function fillOtp(page: Page, code = "123456") {
  const otpRoot = page.locator("[data-input-otp], input[autocomplete='one-time-code']").first()
  if (await otpRoot.count()) {
    await otpRoot.click()
    await page.keyboard.type(code)
    return
  }
  // Fallback: type into first OTP slot
  await page.locator("[data-slot='input-otp-slot'], [role='textbox']").first().click()
  await page.keyboard.type(code)
}

async function acceptPrivacy(page: Page) {
  await page.locator("#signup-privacy").click()
}

test.describe("Onboarding", () => {
  test("/signup is a login-style page (no onboarding stepper)", async ({ page }) => {
    await installOnboardingMocks(page)
    await page.goto("/signup")
    await expect(page.getByRole("heading", { name: /Create your .* account/i })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.getByRole("button", { name: /^Sign up$/i })).toBeVisible()
    await expect(page.getByText("Platforms", { exact: true })).toHaveCount(0)
    await expect(page.getByText("In Progress")).toHaveCount(0)
  })

  test("onboarding without auth redirects to sign up CTA", async ({ page }) => {
    await installOnboardingMocks(page)
    await page.goto("/onboarding")
    await expect(page.getByText(/Create an account first/i)).toBeVisible({
      timeout: 30_000,
    })
    await page.getByRole("button", { name: /Go to Sign up/i }).click()
    await expect(page).toHaveURL(/\/signup/)
  })

  test("invalid ?step= with auth falls back to Welcome", async ({ page }) => {
    await seedAuth(page)
    await installOnboardingMocks(page)
    await page.goto("/onboarding?step=99")
    await expect(page.getByRole("heading", { name: /Welcome .+ to /i })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.getByText("Welcome", { exact: true }).first()).toBeVisible()
    await expect(page.getByText("Measurement Audit")).toBeVisible()
    await expect(page.getByRole("button", { name: /Start guided setup/i })).toBeVisible()
  })

  test("rejects free email and does not call send-otp without name", async ({ page }) => {
    const state = await installOnboardingMocks(page)
    await page.goto("/signup")
    await expect(page.getByRole("heading", { name: /Create your .* account/i })).toBeVisible({
      timeout: 30_000,
    })

    await page.getByRole("button", { name: /Generate OTP/i }).click()
    await expect(page.getByText(/Enter your name before requesting an OTP/i)).toBeVisible()
    expect(state.sendOtpCalls).toBe(0)

    await page.locator("#signup-name").fill("Jane")
    await page.locator("#signup-email").fill("jane@gmail.com")
    await page.getByRole("button", { name: /Generate OTP/i }).click()
    await expect(
      page.getByText(/Personal\/free email providers are not allowed/i)
    ).toBeVisible()
    expect(state.sendOtpCalls).toBe(0)
  })

  test("Generate OTP success and email change clears sent state", async ({ page }) => {
    const state = await installOnboardingMocks(page)
    await page.goto("/signup")
    await fillAccountBasics(page)
    await page.getByRole("button", { name: /Generate OTP/i }).click()
    await expect(
      page.getByText(/Verification code generated and sent to your email/i).first()
    ).toBeVisible({ timeout: 10_000 })
    expect(state.sendOtpCalls).toBe(1)

    await page.locator("#signup-email").fill("jane2@acme.com")
    await expect(
      page.getByText(/Verification code generated and sent to your email/i)
    ).toHaveCount(0)
  })

  test("failed Generate OTP stays on signup with error", async ({ page }) => {
    await installOnboardingMocks(page, { failSendOtp: true })
    await page.goto("/signup")
    await fillAccountBasics(page)
    await page.getByRole("button", { name: /Generate OTP/i }).click()
    await expect(page.getByText(/OTP service unavailable/i)).toBeVisible()
    await expect(page).toHaveURL(/\/signup/)
    await expect(page.getByRole("heading", { name: /Create your .* account/i })).toBeVisible()
  })

  test("submit validates OTP/password/privacy and failed signup does not advance", async ({
    page,
  }) => {
    const state = await installOnboardingMocks(page, { failSubmit: true })
    await page.goto("/signup")
    await fillAccountBasics(page)
    await page.getByRole("button", { name: /^Sign up$/i }).click()
    await expect(page.getByText(/Enter the 6-digit verification code/i)).toBeVisible()

    await fillOtp(page, "123456")
    await page.locator("#signup-password").fill("short")
    await page.getByRole("button", { name: /^Sign up$/i }).click()
    await expect(page.getByText(/Password must be at least 8 characters/i)).toBeVisible()

    await page.locator("#signup-password").fill("password1")
    await page.getByRole("button", { name: /^Sign up$/i }).click()
    await expect(page.getByText(/acknowledge the Privacy Policy/i)).toBeVisible()

    await acceptPrivacy(page)
    await page.getByRole("button", { name: /^Sign up$/i }).click()
    await expect(page.getByText(/Invalid OTP/i)).toBeVisible({ timeout: 10_000 })
    await expect(page).toHaveURL(/\/signup/)
    expect(state.submitCalls).toBe(1)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeNull()
  })

  test("successful signup authenticates and opens onboarding Welcome", async ({ page }) => {
    const state = await installOnboardingMocks(page, { holdSubmitMs: 400 })
    await page.goto("/signup")
    await fillAccountBasics(page)
    await page.getByRole("button", { name: /Generate OTP/i }).click()
    await expect(page.getByText(/Verification code generated and sent/i).first()).toBeVisible()
    await fillOtp(page, "123456")
    await page.locator("#signup-password").fill("password1")
    await acceptPrivacy(page)

    const signUpBtn = page.getByRole("button", { name: /^Sign up$|Creating account/i })
    await signUpBtn.click()
    await expect(page.getByText(/Creating account/i)).toBeVisible({
      timeout: 5_000,
    })
    await expect(page).toHaveURL(/\/onboarding\?step=1/, { timeout: 15_000 })
    await expect(page.getByRole("heading", { name: /Welcome Jane to /i })).toBeVisible()
    await expect(page.getByText("Measurement Audit")).toBeVisible()
    expect(state.submitCalls).toBe(1)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeTruthy()
  })

  test("account draft survives refresh (no password in draft)", async ({ page }) => {
    await installOnboardingMocks(page)
    await page.goto("/signup")
    await fillAccountBasics(page)
    await page.locator("#signup-password").fill("password1")

    await page.reload()
    await expect(page.locator("#signup-org")).toHaveValue("Acme Marketing")
    await expect(page.locator("#signup-name")).toHaveValue("Jane Smith")
    await expect(page.locator("#signup-email")).toHaveValue("jane@acme.com")
    await expect(page.locator("#signup-password")).toHaveValue("")

    const draftRaw = await page.evaluate(() =>
      sessionStorage.getItem("truemeasure_onboarding_draft")
    )
    expect(draftRaw).toBeTruthy()
    expect(draftRaw).not.toMatch(/password/i)
  })

  test("authenticated Welcome continues to Platforms then Configure and Review", async ({
    page,
  }) => {
    await seedAuth(page)
    await installOnboardingMocks(page)
    await page.goto("/onboarding?step=1")
    await expect(page.getByRole("heading", { name: /Welcome .+ to /i })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.getByText("Auto Heal & Deploy")).toBeVisible()
    await page.getByRole("button", { name: /Start guided setup/i }).click()
    await expect(page).toHaveURL(/step=2/)
    await expect(
      page.getByRole("heading", { name: /Select integrations to configure/i })
    ).toBeVisible()
    // No inner Select/Configure tabs — Configure is stepper step 3.
    await expect(page.getByRole("tab", { name: /Select integrations/i })).toHaveCount(0)

    await expect(page.getByText("Adobe Launch", { exact: true })).toBeVisible()
    await expect(page.getByText("Google Tag Manager", { exact: true })).toBeVisible()
    await expect(page.getByText("Adobe Experience Platform", { exact: true })).toBeVisible()
    await expect(page.getByText(/^Available$/)).toHaveCount(4)

    // Cannot advance without selecting
    await page.getByRole("button", { name: /Configure selected platforms/i }).click()
    await expect(page).toHaveURL(/step=2/)

    // Select Launch + GTM by card
    const launchCard = page.locator("[role='button'][aria-pressed]", { hasText: "Adobe Launch" })
    const gtmCard = page.locator("[role='button'][aria-pressed]", {
      hasText: "Google Tag Manager",
    })
    await launchCard.click()
    await gtmCard.click()
    await expect(launchCard).toHaveAttribute("aria-pressed", "true")
    await expect(gtmCard).toHaveAttribute("aria-pressed", "true")

    await page.getByRole("button", { name: /Configure selected platforms/i }).click()
    await expect(page).toHaveURL(/step=3/)
    await expect(
      page.getByRole("heading", { name: /Configure selected platforms/i })
    ).toBeVisible()

    await page.getByRole("button", { name: /^Back$/i }).click()
    await expect(page).toHaveURL(/step=2/)

    // Deselect both
    await launchCard.click()
    await gtmCard.click()
    await expect(launchCard).toHaveAttribute("aria-pressed", "false")
    await page.getByRole("button", { name: /Configure selected platforms/i }).click()
    await expect(page).toHaveURL(/step=2/)
  })

  test("Connect opens Launch dialog; Continue to Review; Go to Dashboard completes", async ({
    page,
  }) => {
    await seedAuth(page)
    await page.addInitScript(() => {
      sessionStorage.setItem(
        "truemeasure_onboarding_draft",
        JSON.stringify({
          organizationName: "Acme Marketing",
          name: "E2E Admin",
          email: "e2e.admin@example.com",
          otpSent: true,
        })
      )
      sessionStorage.setItem(
        "truemeasure_onboarding_integrations",
        JSON.stringify(["adobe_launch", "gtm", "adobe_experience_platform"])
      )
    })
    await installOnboardingMocks(page)
    await page.goto("/onboarding?step=3")

    await expect(
      page.getByRole("heading", { name: /Configure selected platforms/i })
    ).toBeVisible({ timeout: 30_000 })

    // Expand Launch accordion and open specialized connect dialog
    await page.getByText("Adobe Launch", { exact: true }).first().click()
    await page.getByRole("button", { name: /Connect & Save/i }).first().click()
    await expect(page.getByRole("dialog")).toBeVisible({ timeout: 10_000 })
    await expect(page.getByRole("dialog").getByText("Adobe Launch", { exact: true })).toBeVisible()
    await expect(page.getByRole("dialog").getByPlaceholder(/Client ID/i)).toBeVisible()
    await page.keyboard.press("Escape")

    await page.getByRole("button", { name: /^Continue$/i }).click()
    await expect(page).toHaveURL(/step=4/)
    await expect(page.getByRole("heading", { name: /Review your setup/i })).toBeVisible()
    await expect(page.getByText("Acme Marketing")).toBeVisible()
    await expect(page.getByText(TEST_USER.email)).toBeVisible()

    await page.getByRole("button", { name: /Go to Dashboard/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    const complete = await page.evaluate(() =>
      localStorage.getItem("truemeasure_onboarding_complete")
    )
    expect(complete).toBe("1")
  })
})
