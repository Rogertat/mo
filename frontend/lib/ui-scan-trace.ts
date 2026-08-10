/**
 * Concise client correlation logs for Manual / Diagnose / Scheduled scan UI.
 * Prefer audit_session_id / schedule_id — never log tokens or secrets.
 */

export type UiScanTracePayload = Record<
  string,
  string | number | boolean | null | undefined | ReadonlyArray<string | number>
>

function emit(event: string, payload: UiScanTracePayload): void {
  if (typeof console === "undefined" || typeof console.info !== "function") {
    return
  }
  console.info(event, payload)
}

export function logUiScanStarted(payload: {
  project_id: number
  platforms: ReadonlyArray<string>
  scan_type?: string | null
  execution_source?: string
}): void {
  emit("ui_scan_started", {
    project_id: payload.project_id,
    platforms: [...payload.platforms],
    scan_type: payload.scan_type ?? null,
    execution_source: payload.execution_source ?? "UI",
  })
}

export function logUiScanAccepted(payload: {
  project_id?: number | null
  platforms?: ReadonlyArray<string>
  scan_type?: string | null
  audit_session_id?: string | null
  audit_group_id?: string | null
  result_id?: number | null
  execution_source?: string
}): void {
  emit("ui_scan_accepted", {
    project_id: payload.project_id ?? null,
    platforms: payload.platforms ? [...payload.platforms] : undefined,
    scan_type: payload.scan_type ?? null,
    audit_session_id: payload.audit_session_id ?? null,
    audit_group_id: payload.audit_group_id ?? null,
    result_id: payload.result_id ?? null,
    execution_source: payload.execution_source ?? "UI",
  })
}

export function logUiScheduleCrud(payload: {
  operation: "create" | "update" | "delete" | "run_now" | "read"
  schedule_id?: number | null
  project_id?: number | null
  status?: string | null
}): void {
  emit("ui_schedule_crud", {
    operation: payload.operation,
    schedule_id: payload.schedule_id ?? null,
    project_id: payload.project_id ?? null,
    status: payload.status ?? null,
  })
}

export function logUiResultsLoaded(payload: {
  project_id?: number | null
  count: number
  status_summary?: string | null
  scan_id?: string | null
  result_id?: number | null
}): void {
  emit("ui_results_loaded", {
    project_id: payload.project_id ?? null,
    count: payload.count,
    status_summary: payload.status_summary ?? null,
    scan_id: payload.scan_id ?? null,
    result_id: payload.result_id ?? null,
  })
}

export function logUiResultsError(payload: {
  error: string
  project_id?: number | null
  scan_id?: string | null
}): void {
  emit("ui_results_error", {
    error: payload.error,
    project_id: payload.project_id ?? null,
    scan_id: payload.scan_id ?? null,
  })
}

/** Summarize dashboard row statuses for correlation (e.g. "Completed:3,Failed:1"). */
export function summarizeRowStatuses(
  rows: ReadonlyArray<{ latest_status?: string | null }>
): string {
  const counts = new Map<string, number>()
  for (const row of rows) {
    const key = String(row.latest_status || "unknown").trim() || "unknown"
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return [...counts.entries()]
    .map(([status, count]) => `${status}:${count}`)
    .join(",")
}
