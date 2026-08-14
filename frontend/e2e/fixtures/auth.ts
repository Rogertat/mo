import { test as base } from "@playwright/test"

/** Minimal JWT that frontend `isUsableAuthToken` accepts (sub + future exp). */
export function buildTestJwt(overrides: Record<string, unknown> = {}): string {
  const header = Buffer.from(JSON.stringify({ alg: "none", typ: "JWT" })).toString("base64url")
  const payload = Buffer.from(
    JSON.stringify({
      sub: "1",
      email: "e2e.admin@example.com",
      role: "admin",
      exp: Math.floor(Date.now() / 1000) + 8 * 60 * 60,
      ...overrides,
    })
  ).toString("base64url")
  return `${header}.${payload}.e2e-signature`
}

export const TEST_USER = {
  id: 1,
  name: "E2E Admin",
  email: "e2e.admin@example.com",
  role: "admin",
}

type AuthFixtures = {
  /** Injects a usable auth session before navigation (skips live /login). */
  authenticatedPage: void
}

export const test = base.extend<AuthFixtures>({
  authenticatedPage: [
    async ({ page }, use) => {
      const token = buildTestJwt()
      await page.addInitScript(
        ({ authToken, user }) => {
          sessionStorage.setItem("authToken", authToken)
          sessionStorage.setItem("user", JSON.stringify(user))
          sessionStorage.setItem("loginTime", new Date().toISOString())
          sessionStorage.setItem(
            "sessionExpiry",
            new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
          )
        },
        { authToken: token, user: TEST_USER }
      )
      await use()
    },
    { auto: true },
  ],
})

export { expect } from "@playwright/test"
