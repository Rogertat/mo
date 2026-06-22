export class ApiError extends Error {
  status: number

  constructor(message: string, status = 500) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

export const API_CONFIG = {
  BASE_URL: "http://localhost:8000",
  AUTOTAG_API_BASE: "http://localhost:8001",
  PYTHON_API_URL: "http://localhost:8002",
  ENVIRONMENT: "test",
}
