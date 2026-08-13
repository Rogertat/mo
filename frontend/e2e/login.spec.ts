import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"

/** Mock-only credential for stubbed login API — not a production secret. */
const E2E_LOGIN_PASSWORD = process.env.E2E_LOGIN_PASSWORD ?? "e2e-mock-login" // NOSONAR

type LoginMockOptions = {
  loginStatus?: number
  loginBody?: unknown
  loginAbort?: boolean
  sendOtpStatus?: number
  sendOtpBody?: unknown
  verifyOtpStatus?: number
  verifyOtpBody?: unknown
  ssoProvidersStatus?: number
  ssoProviders?: unknown[]
  ssoVerifyStatus?: number
  ssoVerifyBody?: unknown
  whiteLabelConfig?: Record<string, unknown> | null
}

type LoginMockState = {
  loginCalls: number
  sendOtpCalls: number
  verifyOtpCalls: number
  ssoVerifyCalls: number
  lastLoginBody: unknown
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

async function installLoginMocks(page: Page, options: LoginMockOptions = {}) {
  const state: LoginMockState = {
    loginCalls: 0,
    sendOtpCalls: 0,
    verifyOtpCalls: 0,
    ssoVerifyCalls: 0,
    lastLoginBody: null,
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

    // Never intercept Vite source modules (e.g. /lib/api/*.ts)
    if (path.includes(".") && !path.includes("/api/")) {
      return route.continue()
    }

    if (path.includes("/public/white-labeling") && method === "GET") {
      if (options.whiteLabelConfig === null) {
        return fulfill(route, { detail: "not found" }, 404)
      }
      return fulfill(route, {
        ok: true,
        config:
          options.whiteLabelConfig ??
          ({
            brand: { brandName: "TrueMeasure", productName: "TrueMeasure" },
            assetUrls: {},
          } as Record<string, unknown>),
      })
    }

    if (path.includes("/public/sso/providers") && method === "GET") {
      const status = options.ssoProvidersStatus ?? 200
      if (status >= 400) {
        return fulfill(route, { success: false, detail: "providers unavailable" }, status)
      }
      return fulfill(route, {
        success: true,
        providers: options.ssoProviders ?? [],
      })
    }

    if (path.endsWith("/login") && method === "POST") {
      state.loginCalls += 1
      state.lastLoginBody = req.postDataJSON()
      if (options.loginAbort) {
        return route.abort("failed")
      }
      return fulfill(
        route,
        options.loginBody ?? {
          access_token: buildTestJwt(),
          user: TEST_USER,
        },
        options.loginStatus ?? 200
      )
    }

    if (path.includes("/login/send-otp") && method === "POST") {
      state.sendOtpCalls += 1
      return fulfill(
        route,
        options.sendOtpBody ?? { success: true, message: "OTP sent" },
        options.sendOtpStatus ?? 200
      )
    }

    if (path.includes("/login/verify-otp") && method === "POST") {
      state.verifyOtpCalls += 1
      return fulfill(
        route,
        options.verifyOtpBody ?? {
          access_token: buildTestJwt(),
          user: TEST_USER,
        },
        options.verifyOtpStatus ?? 200
      )
    }

    if (path.includes("/sso/verify") && method === "POST") {
      state.ssoVerifyCalls += 1
      return fulfill(
        route,
        options.ssoVerifyBody ?? {
          access_token: buildTestJwt(),
          id: TEST_USER.id,
          name: TEST_USER.name,
          email: TEST_USER.email,
          role: TEST_USER.role,
        },
        options.ssoVerifyStatus ?? 200
      )
    }

    // Soft-pass unknown API calls so Home can render after login.
    return fulfill(route, { success: true, data: [] })
  }

  // Match backend only â€” `**/api/**` also hits Vite modules under /lib/api/
  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return state
}

async function gotoLogin(page: Page) {
  await page.goto("/login")
  await expect(page.getByRole("heading", { name: /Sign in to/i })).toBeVisible({
    timeout: 30_000,
  })
}

async function fillCredentials(
  page: Page,
  email: string,
  password: string,
  opts: { rememberMe?: boolean; privacy?: boolean } = {}
) {
  await page.locator("#email").fill(email)
  await page.locator("#password").fill(password)
  if (opts.rememberMe) {
    await page.locator("#remember").check()
  }
  if (opts.privacy !== false) {
    await page.getByRole("checkbox").nth(1).check()
  }
}

test.describe("Login /login", () => {
  test("0. already authenticated redirects to home", async ({ page }) => {
    await seedAuth(page)
    await installLoginMocks(page)
    await page.goto("/login")
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    await expect(page.getByRole("heading", { name: /Sign in to/i })).toHaveCount(0)
  })

  test("0. no token keeps login form visible", async ({ page }) => {
    await installLoginMocks(page)
    await gotoLogin(page)
    await expect(page.locator("#email")).toBeVisible()
    await expect(page.getByRole("button", { name: /^Sign in$/i })).toBeVisible()
  })

  test("1. empty/invalid email shows validation and does not call API", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)

    await page.locator("#email").focus()
    await page.locator("#email").blur()
    await expect(page.getByText("Email is required", { exact: true })).toBeVisible()

    await page.locator("#email").fill("not-a-valid-email")
    await page.locator("#email").blur()
    await expect(
      page.getByText("Please enter a valid email address", { exact: true })
    ).toBeVisible()

    await page.locator("#password").fill(E2E_LOGIN_PASSWORD)
    await page.getByRole("checkbox").nth(1).check()
    // HTML5 type=email may block submit; force JS validation path if needed
    const submitEnabled = await page.getByRole("button", { name: /^Sign in$/i }).isEnabled()
    if (submitEnabled) {
      await page.getByRole("button", { name: /^Sign in$/i }).click()
    } else {
      await page.locator("#email").evaluate((el: HTMLInputElement) => {
        el.type = "text"
        el.removeAttribute("required")
      })
      await page.getByRole("button", { name: /^Sign in$/i }).click()
    }
    await expect(
      page.getByText("Please enter a valid email address", { exact: true })
    ).toBeVisible()
    expect(state.loginCalls).toBe(0)
  })

  test("1. empty/short password rejected client-side", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)

    await page.locator("#password").focus()
    await page.locator("#password").blur()
    await expect(page.getByText("Password is required", { exact: true })).toBeVisible()

    await page.locator("#email").fill("user@company.com")
    await page.locator("#password").fill("short")
    await page.locator("#password").blur()
    await page.getByRole("checkbox").nth(1).check()
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(
      page.getByText("Password must be at least 8 characters long", { exact: true })
    ).toBeVisible()
    expect(state.loginCalls).toBe(0)
  })

  test("1. privacy policy required before login API", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD, { privacy: false })
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(
      page.getByText("You must acknowledge the Privacy Policy to continue.", {
        exact: true,
      })
    ).toBeVisible()
    expect(state.loginCalls).toBe(0)
    await expect(page).toHaveURL(/\/login/)
  })

  test("1. valid credentials persist session and navigate home", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD)
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    expect(state.loginCalls).toBe(1)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeTruthy()
    const localToken = await page.evaluate(() => localStorage.getItem("authToken"))
    expect(localToken).toBeNull()
  })

  test("1. invalid credentials stay on login with error", async ({ page }) => {
    const state = await installLoginMocks(page, {
      loginStatus: 401,
      loginBody: { detail: "Invalid email or password" },
    })
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", "wrongpass")
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page.getByText("Invalid email or password", { exact: true })).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
    expect(state.loginCalls).toBe(1)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeNull()
  })

  test("1. network failure shows retryable error and stays on login", async ({ page }) => {
    await installLoginMocks(page, { loginAbort: true })
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD)
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page.getByText("Login failed. Please try again.", { exact: true })).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
  })

  test("1. Remember me writes auth to localStorage", async ({ page }) => {
    await installLoginMocks(page)
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD, { rememberMe: true })
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    const localToken = await page.evaluate(() => localStorage.getItem("authToken"))
    const sessionToken = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(localToken).toBeTruthy()
    expect(sessionToken).toBeTruthy()
  })

  test("1. password visibility toggle does not change submitted value", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD)
    await expect(page.locator("#password")).toHaveAttribute("type", "password")
    await page.getByRole("button", { name: /Show password/i }).click()
    await expect(page.locator("#password")).toHaveAttribute("type", "text")
    await expect(page.locator("#password")).toHaveValue(E2E_LOGIN_PASSWORD)
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    expect(state.lastLoginBody).toMatchObject({
      email: "user@company.com",
      password: E2E_LOGIN_PASSWORD,
    })
  })

  test("2. OTP modal opens clean on email step", async ({ page }) => {
    await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await expect(page.getByRole("heading", { name: "Demo User Login OTP" })).toBeVisible()
    await expect(page.getByPlaceholder("you@company.com").nth(1)).toHaveValue("")
    await expect(page.getByText(/Enter your registered email/i)).toBeVisible()
  })

  test("2. OTP invalid email does not call send-otp", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("bad-email")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await expect(
      page.getByText("Please enter a valid email address", { exact: true })
    ).toBeVisible()
    expect(state.sendOtpCalls).toBe(0)
  })

  test("2. successful send-otp advances to verify step", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await expect(page.getByText("OTP sent successfully.")).toBeVisible()
    await expect(page.getByPlaceholder("Enter OTP")).toBeVisible()
    expect(state.sendOtpCalls).toBe(1)
  })

  test("2. failed send-otp stays on email step", async ({ page }) => {
    await installLoginMocks(page, {
      sendOtpStatus: 400,
      sendOtpBody: { detail: "Demo user not found" },
    })
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await expect(page.getByText("Demo user not found")).toBeVisible()
    await expect(page.getByRole("button", { name: /^Continue$/i })).toBeVisible()
    await expect(page.getByPlaceholder("Enter OTP")).toHaveCount(0)
  })

  test("2. non-6-digit OTP rejected before verify-otp", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await page.getByPlaceholder("Enter OTP").fill("123")
    await page.getByRole("button", { name: /Verify & Login/i }).click()
    await expect(page.getByText("Please enter a valid 6-digit OTP", { exact: true })).toBeVisible()
    expect(state.verifyOtpCalls).toBe(0)
  })

  test("2. successful verify-otp authenticates and navigates home", async ({ page }) => {
    const state = await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await page.getByPlaceholder("Enter OTP").fill("123456")
    await page.getByRole("button", { name: /Verify & Login/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    expect(state.verifyOtpCalls).toBe(1)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeTruthy()
  })

  test("2. failed OTP keeps modal open and no auth", async ({ page }) => {
    await installLoginMocks(page, {
      verifyOtpStatus: 400,
      verifyOtpBody: { detail: "OTP expired" },
    })
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await page.getByPlaceholder("Enter OTP").fill("123456")
    await page.getByRole("button", { name: /Verify & Login/i }).click()
    await expect(page.getByText("OTP expired")).toBeVisible()
    await expect(page.getByRole("heading", { name: "Demo User Login OTP" })).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeNull()
  })

  test("2. closing OTP modal mid-flow leaves no half session", async ({ page }) => {
    await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /Demo User Login OTP/i }).click()
    await page.locator('input[name="demo_otp_email"]').fill("demo@company.com")
    await page.getByRole("button", { name: /^Continue$/i }).click()
    await page.getByPlaceholder("Enter OTP").fill("123456")
    await page.getByRole("button", { name: /^Cancel$/i }).click()
    await expect(page.getByRole("heading", { name: "Demo User Login OTP" })).toHaveCount(0)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeNull()
    await expect(page).toHaveURL(/\/login/)
  })

  test("3. SSO providers load without blocking password form", async ({ page }) => {
    await installLoginMocks(page, {
      ssoProviders: [
        {
          id: "saml-1",
          name: "corp",
          display_name: "Corp SAML",
          protocol: "SAML",
          is_active: true,
          is_default: true,
          is_connected: true,
          login_url: null,
        },
      ],
    })
    await gotoLogin(page)
    // Password form is usable immediately even while SSO is still checking
    await expect(page.locator("#email")).toBeVisible()
    await page.locator("#email").fill("ready@company.com")
    await page.locator("#password").fill(E2E_LOGIN_PASSWORD)
    await expect(page.getByRole("button", { name: /^Sign in$/i })).toBeEnabled()
  })

  test("3. inactive/disconnected SSO providers do not navigate", async ({ page }) => {
    await installLoginMocks(page, {
      ssoProviders: [
        {
          id: "oidc-dead",
          name: "dead",
          display_name: "Dead OIDC",
          protocol: "OIDC",
          is_active: false,
          is_default: false,
          is_connected: false,
          login_url: null,
        },
      ],
    })
    await gotoLogin(page)
    // Wait for SSO section to finish loading
    await expect(page.getByText("Checking SSO...")).toHaveCount(0, { timeout: 10_000 })
    const ssoBtn = page.getByRole("button", { name: /Sign in with SSO/i }).first()
    await expect(ssoBtn).toBeDisabled()
    await expect(page).toHaveURL(/\/login/)
  })

  test("3. active connected OIDC provider redirects to login_url", async ({ page }) => {
    await installLoginMocks(page, {
      ssoProviders: [
        {
          id: "oidc-1",
          name: "okta",
          display_name: "Okta",
          protocol: "OIDC",
          is_active: true,
          is_default: true,
          is_connected: true,
          login_url: "https://idp.example.com/oidc/authorize",
        },
      ],
    })
    await gotoLogin(page)
    await expect(page.getByText("Checking SSO...")).toHaveCount(0, { timeout: 10_000 })

    const ssoBtn = page.getByRole("button", { name: /Sign in with SSO/i }).first()
    await expect(ssoBtn).toBeEnabled()

    let idpUrl = ""
    await page.route("https://idp.example.com/**", async (route) => {
      idpUrl = route.request().url()
      await route.fulfill({ status: 200, contentType: "text/plain", body: "ok" })
    })

    await Promise.all([
      page.waitForRequest((req) => req.url().startsWith("https://idp.example.com/"), {
        timeout: 10_000,
      }),
      ssoBtn.click(),
    ])
    expect(idpUrl).toContain("https://idp.example.com/oidc/authorize")
  })

  test("3. providers API failure still allows password login", async ({ page }) => {
    const state = await installLoginMocks(page, { ssoProvidersStatus: 500 })
    await gotoLogin(page)
    await fillCredentials(page, "user@company.com", E2E_LOGIN_PASSWORD)
    await page.getByRole("button", { name: /^Sign in$/i }).click()
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    expect(state.loginCalls).toBe(1)
  })

  test("4. sso_error shows failure and does not verify", async ({ page }) => {
    const state = await installLoginMocks(page)
    await page.goto("/login?sso_error=access_denied")
    await expect(
      page.getByText("SSO authentication failed. Please try logging in again.", {
        exact: true,
      })
    ).toBeVisible({ timeout: 15_000 })
    expect(state.ssoVerifyCalls).toBe(0)
    await expect(page).toHaveURL(/\/login\/?$/)
  })

  test("4. valid session_token logs in and cleans URL", async ({ page }) => {
    const state = await installLoginMocks(page)
    await page.goto("/login?session_token=sso-temp-token")
    await expect(page).toHaveURL(/\/$/, { timeout: 15_000 })
    expect(state.ssoVerifyCalls).toBeGreaterThanOrEqual(1)
    expect(state.ssoVerifyCalls).toBeLessThanOrEqual(2)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    expect(token).toBeTruthy()
    expect(page.url()).not.toContain("session_token")
  })

  test("4. SSO verify without access_token fails closed", async ({ page }) => {
    const state = await installLoginMocks(page, {
      ssoVerifyBody: {
        id: 1,
        name: "No Token",
        email: "sso@company.com",
        role: "admin",
      },
    })
    await page.goto("/login?session_token=sso-temp-token")
    await expect(
      page.getByText(/SSO login did not return an access token/i)
    ).toBeVisible({ timeout: 15_000 })
    await expect(page).toHaveURL(/\/login\/?$/)
    // Must not loop: one verify attempt (Strict Mode may allow a second mount at most)
    expect(state.ssoVerifyCalls).toBeGreaterThanOrEqual(1)
    expect(state.ssoVerifyCalls).toBeLessThanOrEqual(2)
    const token = await page.evaluate(() => sessionStorage.getItem("authToken"))
    const stash = await page.evaluate(() => sessionStorage.getItem("session_token"))
    expect(token).toBeNull()
    expect(stash).toBeNull()
    expect(page.url()).not.toContain("session_token")
  })

  test("4. SSO verify HTTP failure clears stash and stays on login", async ({ page }) => {
    await installLoginMocks(page, {
      ssoVerifyStatus: 500,
      ssoVerifyBody: { detail: "boom" },
    })
    await page.goto("/login?session_token=sso-temp-token")
    await expect(
      page.getByText("SSO authentication failed. Please try again.", { exact: true })
    ).toBeVisible({ timeout: 15_000 })
    await expect(page).toHaveURL(/\/login\/?$/)
    const stash = await page.evaluate(() => sessionStorage.getItem("session_token"))
    expect(stash).toBeNull()
    expect(page.url()).not.toContain("session_token")
  })

  test("5. Sign up navigates to signup page", async ({ page }) => {
    await installLoginMocks(page)
    await gotoLogin(page)
    await page.getByRole("button", { name: /^Sign up$/i }).click()
    await expect(page).toHaveURL(/\/signup/, { timeout: 15_000 })
    await expect(page.getByRole("heading", { name: /Create your .* account/i })).toBeVisible({
      timeout: 30_000,
    })
  })

  test("6. default branding renders when white-label assets missing", async ({ page }) => {
    await installLoginMocks(page, { whiteLabelConfig: null })
    await gotoLogin(page)
    await expect(page.getByRole("heading", { name: /Sign in to TrueMeasure/i })).toBeVisible()
    await expect(
      page.getByAltText(/TrueMeasure â€” Digital measurement assurance/i)
    ).toBeVisible()
  })

  test("6. configured white-label brand name appears on login", async ({ page }) => {
    await installLoginMocks(page, {
      whiteLabelConfig: {
        brand: { brandName: "Acme Analytics", productName: "Acme Analytics" },
        assetUrls: {
          login_logo: "https://cdn.example.com/acme-login.svg",
        },
      },
    })
    await gotoLogin(page)
    await expect(page.getByRole("heading", { name: /Sign in to Acme Analytics/i })).toBeVisible({
      timeout: 15_000,
    })
    await expect(
      page.getByAltText(/Acme Analytics â€” Digital measurement assurance/i)
    ).toBeVisible()
  })
})
