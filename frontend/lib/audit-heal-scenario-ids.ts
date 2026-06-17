/** Scenario identifiers and issue-type labels — no runtime imports (shared constants). */

export const SCENARIO_ISSUE_TYPES: Readonly<Record<string, readonly string[]>> = {
  adobe_launch: ["Tag presence"],
  aep_alloy_launch: ["Tag presence"],
  adobe_analytics_beacons: ["Tag presence"],
  adobe_analytics_js: ["Library validation"],
  rsid_detection: ["Library validation"],
  pagename_detection: ["Library validation"],
  multiple_report_suite: ["Tag firing behavior"],
  multiple_server_calls: ["Tag firing behavior"],
  button_click_tracking: ["Button / CTA"],
  button_tracking_summary: ["Button / CTA"],
  aep_button_click_tracking: ["Button / CTA"],
  scroll_depth_tracking: ["Scroll depth"],
  page404_error_tagging: ["Error page"],
  gtm_tag_presence: ["Tag presence"],
  gtm_library_validation: ["Library validation"],
  gtm_error_detection: ["Error page"],
}

/** Scenarios whose heals are Launch/library configuration — not site data layer pushes. */
export const LAUNCH_INFRASTRUCTURE_SCENARIO_IDS = new Set<string>([
  "adobe_launch",
  "aep_alloy_launch",
  "adobe_analytics_beacons",
  "adobe_analytics_js",
  "rsid_detection",
  "pagename_detection",
  "multiple_report_suite",
  "multiple_server_calls",
  "aep_config_id",
  "aep_interact_ee",
  "aep_page_view",
  "gtm_tag_presence",
  "gtm_library_validation",
  "gtm_error_detection",
])
