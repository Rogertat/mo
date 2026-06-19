import type { HealInteractionMappingsState } from "@/lib/heal-interaction-config"
import { buildHealInteractionMappingsFromApiPayload } from "@/lib/heal-interaction-config"

/** API-shaped defaults mirrored from backend heal_interaction_defaults seed rows. */
export const DEFAULT_HEAL_INTERACTION_MAPPINGS_API = {
  interaction_trigger_types: {
    Form: ["focus", "submit", "click", "blur", "change", "interaction"],
    Click: ["click", "interaction"],
    Scroll: ["scroll", "pageload", "interaction"],
    Search: ["click", "submit", "pageload", "interaction"],
    Video: ["click", "pageload", "interaction"],
    Hover: ["click", "mouseover", "interaction"],
    "Page Load": ["pageload"],
  },
  issue_type_to_interaction: {
    Form: "Form",
    "Button / CTA": "Click",
    "Scroll depth": "Scroll",
    "Internal search": "Search",
    "Error page": "Page Load",
    "Tag presence": "Page Load",
    "Library validation": "Page Load",
    "Tracking stability": "Page Load",
    "Tag firing behavior": "Page Load",
  },
  form_phase_trigger_types: {
    formstart: ["focus"],
    formsubmit: ["submit"],
    fielderror: ["click", "change"],
    formload: ["pageload", "click"],
    formabandon: ["click", "blur"],
  },
  path_roots_by_interaction: {
    Click: ["internalcampaign"],
    Form: ["form"],
    Search: ["searches", "search"],
    Scroll: ["scroll"],
    Video: ["video"],
    "Page Load": ["page"],
  },
  scenario_issue_types: {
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
  },
  launch_infrastructure_scenario_ids: [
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
  ],
  interaction_types_requiring_rules: ["Form", "Click", "Scroll", "Search", "Video", "Hover"],
  interaction_types_requiring_data_layer: ["Form", "Click", "Scroll", "Search", "Video", "Hover"],
} as const

export function defaultHealInteractionMappingsForTests(): HealInteractionMappingsState {
  return buildHealInteractionMappingsFromApiPayload(DEFAULT_HEAL_INTERACTION_MAPPINGS_API)
}
