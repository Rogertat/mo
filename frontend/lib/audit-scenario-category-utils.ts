/** Derives UI audit category from scenario title and id; must match audit table grouping. */

export function mapScenarioToCategory(scenarioTitle: string, scenarioId: string): string {
  const title = scenarioTitle.toLowerCase();
  const id = (scenarioId || "").toLowerCase();

  if (
    title.includes("search keyword") ||
    title.includes("search result") ||
    title.includes("searches with result") ||
    title.includes("searches without result") ||
    title.includes("internal search") ||
    (title.includes("search") && title.includes("tracking")) ||
    id.includes("search")
  ) {
    return "Internal Search Audit";
  }

  if (
    title.includes("button click") ||
    title.includes("click tracking") ||
    title.includes("link tracking parameters") ||
    title.includes("interaction") ||
    id.includes("cta_") ||
    id.includes("aep_cta") ||
    id.includes("button_") ||
    id.includes("click_") ||
    // AEP shared/Web SDK interaction ids that carry no click_/button_ token
    id.includes("hover") ||
    id.includes("dropdown") ||
    id.includes("location") ||
    id.includes("commerce") ||
    (title.includes("button") &&
      (title.includes("success") || title.includes("failure") || title.includes("tracking"))) ||
    (title.includes("link") && title.includes("tracking"))
  ) {
    return "Interaction Tracking Audit";
  }

  if (
    title.includes("404") ||
    title.includes("error page") ||
    id.includes("404") ||
    title.includes("error page tagging")
  ) {
    return "Error Detection";
  }

  if (
    title.includes("form") ||
    id.includes("form") ||
    title.includes("form load") ||
    id.includes("form_load") ||
    title.includes("form error") ||
    id.includes("form_error") ||
    title.includes("form drop") ||
    title.includes("abandon") ||
    id.includes("form_drop") ||
    title.includes("form complete") ||
    id.includes("form_complete") ||
    title.includes("form interaction") ||
    id.includes("form_interaction") ||
    title.includes("scroll") ||
    id.includes("scroll") ||
    title.includes("scroll depth")
  ) {
    return "Form & Engagement Tracking Audit";
  }

  if (
    title.includes("multiple server") ||
    id.includes("multiple_server") ||
    title.includes("multiple report suite") ||
    id.includes("multiple_report_suite") ||
    (title.includes("report suite") && title.includes("multiple")) ||
    id.includes("ga4_multiple_properties") ||
    title.includes("multiple ga4 properties") ||
    id.includes("duplicate_events") ||
    title.includes("duplicate event") ||
    id.includes("multiple_datastream") ||
    title.includes("multiple datastream") ||
    id.includes("excessive_firing") ||
    title.includes("excessive firing")
  ) {
    return "Tag Firing Behavior";
  }

  if (
    title.includes("dtm") ||
    id.includes("dtm") ||
    title.includes("rsid") ||
    id.includes("rsid") ||
    title.includes("pagename") ||
    title.includes("page name") ||
    id.includes("pagename") ||
    // AEP config/datastream/org validation (the Web SDK analog of rsid/pagename validation)
    id.includes("config_id") ||
    id.includes("org_id") ||
    id.includes("datastream_config")
  ) {
    return "Library Validation";
  }

  if (
    title.includes("analytics code") ||
    title.includes("appmeasurement") ||
    title.includes("launch") ||
    title.includes("beacon") ||
    title.includes("javascript") ||
    id.includes("analytics")
  ) {
    return "Tag Presence Audit";
  }

  if (
    id.includes("tracking_stability") ||
    title.includes("tracking stability") ||
    id.includes("stability") ||
    title.includes("stability")
  ) {
    return "Tracking Stability Audit";
  }

  return "Tag Presence Audit";
}
