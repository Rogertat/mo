"""Rewrite checkDataLayerValuesDefined into early-return helpers."""
from pathlib import Path

path = Path("frontend/lib/audit-adobe-heal-validation.ts")
text = path.read_text(encoding="utf-8")

start = text.find("function checkDataLayerValuesDefined(")
assert start > 0
# find matching end - next function at same indent
end = text.find("\nfunction ", start + 1)
assert end > start
old = text[start:end]

# Also fix rowsHaveGa4OnlyBeacons
old_ga4 = """function rowsHaveGa4OnlyBeacons(rows: AdobeHealValidationRow[]): boolean {
  let sawGa4 = false
  let sawAdobeBeacon = false
  for (const row of rows) {
    const record = row as Record<string, unknown>
    const sources = [record, record.element_metadata as Record<string, unknown> | undefined].filter(
      (value): value is Record<string, unknown> => Boolean(value && typeof value === "object")
    )
    for (const source of sources) {
      const observed = source.observed_contract
      if (!observed || typeof observed !== "object" || Array.isArray(observed)) continue
      const beacons = (observed as Record<string, unknown>).beacons
      if (!Array.isArray(beacons)) continue
      for (const beacon of beacons) {
        const url = firstString((beacon as Record<string, unknown>)?.url, (typeof beacon === "string" ? beacon : "")).toLowerCase()
        if (url.includes("google-analytics.com/g/collect")) {
          sawGa4 = true
        }
        if (url.includes("/b/ss/")) {
          sawAdobeBeacon = true
        }
      }
    }
  }
  return sawGa4 && !sawAdobeBeacon
}"""

new_ga4 = """function beaconUrlHints(rows: AdobeHealValidationRow[]): { sawGa4: boolean; sawAdobeBeacon: boolean } {
  let sawGa4 = false
  let sawAdobeBeacon = false
  for (const row of rows) {
    const record = row as Record<string, unknown>
    const sources = [record, record.element_metadata as Record<string, unknown> | undefined].filter(
      (value): value is Record<string, unknown> => Boolean(value && typeof value === "object")
    )
    for (const source of sources) {
      const observed = source.observed_contract
      if (!observed || typeof observed !== "object" || Array.isArray(observed)) continue
      const beacons = (observed as Record<string, unknown>).beacons
      if (!Array.isArray(beacons)) continue
      for (const beacon of beacons) {
        const url = firstString(
          (beacon as Record<string, unknown>)?.url,
          typeof beacon === "string" ? beacon : ""
        ).toLowerCase()
        if (url.includes("google-analytics.com/g/collect")) sawGa4 = true
        if (url.includes("/b/ss/")) sawAdobeBeacon = true
      }
    }
  }
  return { sawGa4, sawAdobeBeacon }
}

function rowsHaveGa4OnlyBeacons(rows: AdobeHealValidationRow[]): boolean {
  const { sawGa4, sawAdobeBeacon } = beaconUrlHints(rows)
  return sawGa4 && !sawAdobeBeacon
}"""

if old_ga4 not in text:
    raise SystemExit("ga4 fn not found")
text = text.replace(old_ga4, new_ga4)

# Re-find checkDataLayer after ga4 replace
start = text.find("function checkDataLayerValuesDefined(")
end = text.find("\nfunction ", start + 1)
# Read rest of original function to preserve final logic - we'll replace whole thing

# Get the remainder of the function after metricsToCheck.length === 0 block from original
# For safety, keep reading the original from file via git? We already have start:end of current.

old_check = text[start:end]

# Read the trailing part of old_check after "if (metricsToCheck.length === 0)" to preserve
# Actually I'll embed a full rewritten version based on what I read.

new_check = r'''const DATA_LAYER_CHECK_ID = "data_layer_values_missing"
const DATA_LAYER_CHECK_LABEL = "Required data layer values (Define Goals)"

function dataLayerCheck(passed: boolean, message: string): AdobeHealValidationCheck {
  return {
    id: DATA_LAYER_CHECK_ID,
    label: DATA_LAYER_CHECK_LABEL,
    passed,
    message,
  }
}

function checkGoalsUnavailable(
  rows: AdobeHealValidationRow[]
): AdobeHealValidationCheck {
  if (healRowsHaveAdobeDataLayerEvidence(rows)) {
    return dataLayerCheck(
      true,
      "Observed adobeDataLayer pushes were captured during audit. Auto Heal will generate goals from the site payload when you proceed."
    )
  }
  const hasErrorPageHeal = rows.some(
    (row) => asString(row.scenario_id).toLowerCase() === "page404_error_tagging"
  )
  return dataLayerCheck(
    false,
    hasErrorPageHeal
      ? "No industry Page Load metric is available for Error page heals. Add a 404 Page View KPI with page.* paths and pageload trigger in Define Goals, or configure it on the project industry template."
      : "No Define Goals are available for this project. Link the audit to a project with an industry, then open Define Goals or retry Auto Heal to auto-select KPIs for the selected scenarios."
  )
}

function checkUnconfiguredMergedCoverage(options: {
  rows: AdobeHealValidationRow[]
  requiresSiteDataLayerPush: boolean
  defineGoalsContractConfirmed: boolean
}): AdobeHealValidationCheck {
  const { rows, requiresSiteDataLayerPush, defineGoalsContractConfirmed } = options
  if (requiresSiteDataLayerPush && !healRowsHaveAdobeDataLayerEvidence(rows)) {
    if (defineGoalsContractConfirmed) {
      return dataLayerCheck(
        true,
        "Auto-selected KPI contracts are confirmed. Auto Heal will authorize inject tracking for clicks with no site data-layer event."
      )
    }
    return dataLayerCheck(
      false,
      "Selected clicks have no site data-layer event. Confirm the auto-selected KPI contracts below, or save Define Goals with a datalayer_event_name (for example clickInteraction) so Auto Heal can inject tracking."
    )
  }
  return dataLayerCheck(
    true,
    "Define Goals are not saved yet. Auto Heal will auto-select industry or blueprint KPI metrics for the selected scenarios when you proceed."
  )
}

function checkUnconfiguredAutoSelectable(options: {
  rows: AdobeHealValidationRow[]
  scenarioIds: string[]
  requiresDataLayer: boolean
  requiresSiteDataLayerPush: boolean
  defineGoalsContractConfirmed: boolean
  mergedMetricsCoverSelection: boolean
  deployReadyMetrics: GoalMetricSpec[]
}): AdobeHealValidationCheck | null {
  const {
    rows,
    scenarioIds,
    requiresDataLayer,
    requiresSiteDataLayerPush,
    defineGoalsContractConfirmed,
    mergedMetricsCoverSelection,
    deployReadyMetrics,
  } = options

  if (!requiresDataLayer) {
    return dataLayerCheck(
      true,
      "Define Goals are not saved yet. Auto Heal will auto-select industry KPI metrics for the selected Launch or library scenarios when you proceed."
    )
  }

  if (requiresSiteDataLayerPush) {
    if (!healRowsHaveAdobeDataLayerEvidence(rows)) {
      if (defineGoalsContractConfirmed && mergedMetricsCoverSelection) {
        return dataLayerCheck(
          true,
          "Auto-selected KPI contracts are confirmed. Auto Heal will authorize inject tracking for interactions with no site data-layer event."
        )
      }
      return dataLayerCheck(
        false,
        "Selected interactions have no site data-layer event. Confirm the auto-selected KPI contracts below, or save Define Goals with datalayer_event_name and data layer paths."
      )
    }
    const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
    if (
      metricsToCheck.length > 0 &&
      metricsToCheck.every((metric) => metricMeetsHealContract(metric, rows, scenarioIds))
    ) {
      return dataLayerCheck(
        true,
        "Define Goals are not saved yet. Auto Heal will auto-select industry or blueprint KPI metrics for the selected scenarios when you proceed."
      )
    }
    return dataLayerCheck(
      false,
      "Interaction heals require saved Define Goals with datalayer_event_name and data layer paths. Open Define Goals and save those fields, or heal Launch/library scenarios first."
    )
  }

  return dataLayerCheck(
    true,
    "Define Goals are not saved yet. Auto Heal will auto-select pageload KPI metrics and authorize page-load contracts from those goals when you proceed."
  )
}

function checkConfiguredNonDataLayer(
  deployReadyMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  goalsAutoSelectable: boolean
): AdobeHealValidationCheck {
  const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
  if (metricsToCheck.length === 0 && !goalsAutoSelectable) {
    return dataLayerCheck(
      false,
      "Define Goals are saved but no pageload metrics match the selected Page Load / infrastructure issues. Add a Page View metric with Pageload trigger and datalayer_event_name, or retry Auto Heal to generate blueprint Page Load goals."
    )
  }
  if (metricsToCheck.length === 0 && goalsAutoSelectable) {
    return dataLayerCheck(
      true,
      "Saved Define Goals do not include pageload metrics for the selected infrastructure issues. Auto Heal will generate blueprint Page Load goals when you proceed."
    )
  }
  return dataLayerCheck(
    true,
    "Selected issues are Launch or library configuration fixes. Saved or auto-selected Define Goals will be used without requiring site data layer pushes for this heal."
  )
}

'''

# Extract the tail of the original function (from deployReadyMetrics.length === 0 onward)
# from old_check
marker = "  if (deployReadyMetrics.length === 0) {"
tail_idx = old_check.find(marker)
if tail_idx < 0:
    raise SystemExit("tail marker not found")
# Also need the signature and setup through the early branches - rewrite setup + early + call helpers + tail

# Get everything from "if (deployReadyMetrics.length === 0)" to end of function, but replace nested structure carefully
# Actually use the original tail but it's still complex. Split further.

tail = old_check[tail_idx:]
# Close the function properly - tail includes remaining of function body and closing brace of function
# old_check ends before next function, so last chars should be "}\n\n" or similar
# Ensure tail is just the remainder body without leading - we'll embed in new function

new_fn = new_check + r'''function checkDataLayerValuesDefined(
  goalMetrics: GoalMetricSpec[],
  goalsLoaded: boolean,
  goalsConfigured: boolean,
  goalsAutoSelectable: boolean,
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  defineGoalsContractConfirmed: boolean
): AdobeHealValidationCheck {
  const requiresDataLayer = healSelectionRequiresDataLayerContract(rows, scenarioIds)
  const requiresSiteDataLayerPush = healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)
  const deployReadyMetrics = listDeployReadyMetricsForHeal(goalMetrics, rows, scenarioIds)
  const healRows: AdobeHealValidationRow[] =
    rows.length > 0 ? rows : scenarioIds.map((scenario_id) => ({ scenario_id }))
  const mergedMetricsCoverSelection =
    healRows.length > 0 &&
    healRows.every(
      (row) => findMatchingGoalMetricForHeal(deployReadyMetrics, row) !== null
    )
  const goalsAvailable =
    goalsConfigured || goalsAutoSelectable || mergedMetricsCoverSelection

  if (!goalsLoaded) {
    return dataLayerCheck(
      false,
      "Define Goals data is still loading. Wait for the project contract to finish loading before Auto Heal."
    )
  }

  if (!goalsAvailable) {
    return checkGoalsUnavailable(rows)
  }

  if (!goalsConfigured && mergedMetricsCoverSelection) {
    return checkUnconfiguredMergedCoverage({
      rows,
      requiresSiteDataLayerPush,
      defineGoalsContractConfirmed,
    })
  }

  if (!goalsConfigured && goalsAutoSelectable) {
    const auto = checkUnconfiguredAutoSelectable({
      rows,
      scenarioIds,
      requiresDataLayer,
      requiresSiteDataLayerPush,
      defineGoalsContractConfirmed,
      mergedMetricsCoverSelection,
      deployReadyMetrics,
    })
    if (auto) return auto
  }

  if (!requiresDataLayer) {
    return checkConfiguredNonDataLayer(
      deployReadyMetrics,
      rows,
      scenarioIds,
      goalsAutoSelectable
    )
  }

''' + tail

text = text[:start] + new_fn + text[end:]
path.write_text(text, encoding="utf-8")
print("rewrote checkDataLayerValuesDefined", len(old_check), "->", len(new_fn))
