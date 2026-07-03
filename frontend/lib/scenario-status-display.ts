// Maps API values to Johari-aligned labels used in audit UI (cards + tables).
const SCENARIO_STATUS_JOHARI_LABEL: Record<string, string> = {
  PASS: "Accurate",
  WARN: "Mistracked",
  FAIL: "Dark Data",
  ORPHAN: "Unutilized",
  // Neutral, score-free rows: the audit checked for the interaction but the page exposed no
  // matching control (e.g. no WhatsApp link / back-to-top button on this page).
  INFO: "Not Present",
}

export function scenarioStatusDisplayLabel(
  rawStatus: string | undefined | null
): string {
  const u = String(rawStatus ?? "")
    .toUpperCase()
    .trim()
  if (!u) return "—"
  const label = SCENARIO_STATUS_JOHARI_LABEL[u]
  if (label === undefined) {
    console.debug(
      "[audit-ui] scenario status has no Johari label, showing raw:",
      u
    )
    return u
  }
  return label
}
