import { ApiClient, API_TIMEOUT_PROFILES } from "../api-config"
import type { OpsDashboardPayload } from "@/lib/ops-dashboard"

export function fetchOpsDashboard(windowDays = 7): Promise<OpsDashboardPayload> {
  return ApiClient.get<OpsDashboardPayload>(
    "/ops-dashboard",
    { window_days: windowDays },
    { timeoutMs: API_TIMEOUT_PROFILES.projectRead }
  )
}
