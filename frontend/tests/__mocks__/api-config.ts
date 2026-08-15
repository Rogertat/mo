export class ApiError extends Error {
  status: number
  data?: unknown

  constructor(message: string, status = 500, data?: unknown) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.data = data
  }
}

export const API_CONFIG = {
  BASE_URL: "http://localhost:8000",
  AUTOTAG_API_BASE: "http://localhost:8001",
  PYTHON_API_URL: "http://localhost:8002",
  ENVIRONMENT: "test",
}

export const resolveApiBaseUrl = (): string => "http://localhost:8000/api"

export function joinApiPath(apiBase: string, path: string): string {
  const base = String(apiBase || "").replace(/\/$/, "") || "/api"
  const segment = String(path || "").trim()
  if (!segment) return base
  return `${base}${segment.startsWith("/") ? segment : `/${segment}`}`
}

export const API_TIMEOUT_PROFILES = {
  default: 10000,
  projectWrite: 45000,
}

/** Auth headers the raw-fetch heal/rollback helpers attach (app JWT + JSON). */
export const getAuthRequestHeaders = (): Record<string, string> => ({
  "Content-Type": "application/json",
  Authorization: "Bearer test-token",
})

export const ApiClient = {
  get: jest.fn(),
  post: jest.fn(),
  put: jest.fn(),
  patch: jest.fn(),
  delete: jest.fn(),
}
