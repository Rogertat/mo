import { asString } from "@/lib/as-string"
// Authentication token utilities and session persistence.

export type AuthUser = {
  id: number | string
  name?: string
  email?: string
  role?: string
  allowed_domain?: string
}

export type AuthSessionResponse = {
  access_token?: string
  user?: AuthUser
  must_change_password?: boolean
}

const AUTH_TOKEN_KEY = "authToken"
const USER_KEY = "user"
const SESSION_EXPIRY_KEY = "sessionExpiry"
const LOGIN_TIME_KEY = "loginTime"
const MUST_CHANGE_PASSWORD_KEY = "mustChangePassword"

const CLOCK_SKEW_SECONDS = 30

function stripBearerPrefix(raw: string): string {
  const trimmed = asString(raw)
  const lower = trimmed.toLowerCase()
  if (lower.startsWith("bearer ")) {
    return trimmed.slice(7).trim()
  }
  return trimmed
}

function base64UrlToBase64(input: string): string {
  let value = input.split("-").join("+").split("_").join("/")
  const remainder = value.length % 4
  if (remainder === 2) value += "=="
  else if (remainder === 3) value += "="
  else if (remainder === 1) return ""
  return value
}

export function decodeJwtPayload(token: string): Record<string, unknown> | null {
  const normalized = stripBearerPrefix(token)
  const parts = normalized.split(".")
  if (parts.length !== 3) return null

  const base64 = base64UrlToBase64(parts[1])
  if (!base64) return null

  try {
    const json = atob(base64)
    const payload = JSON.parse(json) as Record<string, unknown>
    return payload && typeof payload === "object" ? payload : null
  } catch {
    return null
  }
}

export function isUsableAuthToken(token: string | null | undefined): boolean {
  const normalized = stripBearerPrefix(asString(token))
  if (!normalized) return false

  const payload = decodeJwtPayload(normalized)
  if (!payload) return false

  const sub = payload.sub
  if (sub === undefined || sub === null || asString(sub) === "") {
    return false
  }

  const exp = payload.exp
  if (typeof exp === "number" && Number.isFinite(exp)) {
    const nowSeconds = Math.floor(Date.now() / 1000)
    if (exp <= nowSeconds + CLOCK_SKEW_SECONDS) {
      return false
    }
  }

  return true
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return
  try {
    localStorage.removeItem(AUTH_TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    sessionStorage.removeItem(AUTH_TOKEN_KEY)
    sessionStorage.removeItem(USER_KEY)
    sessionStorage.removeItem(SESSION_EXPIRY_KEY)
    sessionStorage.removeItem(LOGIN_TIME_KEY)
    sessionStorage.removeItem(MUST_CHANGE_PASSWORD_KEY)
  } catch {
    // ignore storage access errors
  }
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null
  try {
    const raw =
      sessionStorage.getItem(AUTH_TOKEN_KEY) ??
      localStorage.getItem(AUTH_TOKEN_KEY) ??
      ""
    const token = stripBearerPrefix(raw)
    if (!token) return null
    if (!isUsableAuthToken(token)) {
      clearAuthSession()
      return null
    }
    return token
  } catch {
    return null
  }
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null
  try {
    const raw =
      sessionStorage.getItem(USER_KEY) ??
      localStorage.getItem(USER_KEY) ??
      ""
    if (!raw) return null
    return JSON.parse(raw) as AuthUser
  } catch {
    return null
  }
}

export function persistAuthSession(
  authResponse: AuthSessionResponse,
  options?: { rememberMe?: boolean }
): void {
  if (typeof window === "undefined") {
    throw new Error("Auth session can only be persisted in the browser.")
  }

  const accessToken = authResponse?.access_token
  if (!accessToken || !isUsableAuthToken(accessToken)) {
    throw new Error("Login succeeded but no valid access token was returned.")
  }

  const userData = authResponse.user
  if (!userData) {
    throw new Error("Login succeeded but user details are missing.")
  }

  const token = stripBearerPrefix(accessToken)
  const userJson = JSON.stringify({
    id: userData.id,
    name: userData.name,
    email: userData.email,
    role: userData.role,
    allowed_domain: userData.allowed_domain,
  })

  sessionStorage.setItem(AUTH_TOKEN_KEY, token)
  sessionStorage.setItem(USER_KEY, userJson)
  sessionStorage.setItem(LOGIN_TIME_KEY, new Date().toISOString())

  const payload = decodeJwtPayload(token)
  const expSeconds = typeof payload?.exp === "number" ? payload.exp : null
  const expiryTime = expSeconds
    ? new Date(expSeconds * 1000)
    : new Date(Date.now() + 8 * 60 * 60 * 1000)
  sessionStorage.setItem(SESSION_EXPIRY_KEY, expiryTime.toISOString())

  if (options?.rememberMe) {
    localStorage.setItem(AUTH_TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, userJson)
  } else {
    localStorage.removeItem(AUTH_TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  if (authResponse.must_change_password) {
    sessionStorage.setItem(MUST_CHANGE_PASSWORD_KEY, "true")
  } else {
    sessionStorage.removeItem(MUST_CHANGE_PASSWORD_KEY)
  }
}

/** @deprecated Use getAuthToken — retained for legacy callers */
export function getApiKey(): string | null {
  return localStorage.getItem("apiKey")
}

export function setApiKey(apiKey: string): void {
  localStorage.setItem("apiKey", apiKey)
}

export function clearApiKey(): void {
  localStorage.removeItem("apiKey")
}

export function isAuthenticated(): boolean {
  return !!getAuthToken()
}
