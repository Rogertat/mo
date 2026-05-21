/**
 * GTM / GA4 audit playbook — business impact and recommendation copy for exports and reports.
 * Returns empty strings when no playbook override exists so callers can fall back to API data.
 */

const GTM_SCENARIO_IMPACT: Record<string, string> = {
  gtm_tag_presence:
    'Total Governance Failure: without GTM script, no marketing or analytics tags can load, causing complete page-level data blackout.',
  gtm_library_validation:
    'Initialization Failure: broken dataLayer or GTM runtime causes business events to be missed or delayed.',
  ga4_page_view_coverage:
    'Traffic Blindness: baseline visit measurement breaks, so traffic and source reporting cannot be trusted.',
  gtm_error_detection:
    'Data Quality Risk: console errors can silently break tracking and corrupt decision-making data.',
  gtm_form_start:
    'Lead Attrition Mystery: without form_start tracking, you cannot measure starts versus drop-offs.',
  gtm_cta_tracking:
    'Conversion Blindness: critical CTA actions happen off the books, so true ROI cannot be calculated.',
  gtm_cta_tracking_missing:
    'Funnel Invisibility: missing CTA trigger setup hides which specific buttons drive business value.',
  gtm_cta_tracking_unknown_event:
    'Reporting Devaluation: CTA event fired with weak naming, reducing actionability in reporting.',
  gtm_cta_tracking_delayed_collect:
    'Conversion Blindness: click intent is detected but delayed/blocked collection breaks attribution.',
  gtm_cta_scroll_event_name_mismatch:
    'Metric Pollution: CTA intent is mislabeled as scroll, distorting interaction metrics.',
  ga4_business_events_presence:
    'Bottom-Line Mystery: missing business events prevent reliable measurement of revenue outcomes.',
  ga4_duplicate_events:
    'Metric Inflation: duplicate event firing overstates performance and leads to over-investment.',
  ga4_events_without_parameters:
    'Reporting Devaluation: events fire without context parameters, limiting insight quality.',
  ga4_multiple_properties:
    'Data Fragmentation: multiple GA4 properties split journey data and weaken source-of-truth reporting.',
  scroll_depth_tracking:
    'Completion Rate Blindness: missing depth milestones hides whether users consume key content sections.',
  page404_error_tagging:
    'Revenue Leakage: broken journeys remain undetected, causing avoidable abandonment.',
  button_click_tracking:
    'Conversion Blindness: you cannot prove which CTAs drive revenue or where intent is lost.',
}

const GTM_SCENARIO_RECOMMENDATION: Record<string, Partial<Record<'PASS' | 'WARN' | 'FAIL' | 'INFO', string>>> = {
  gtm_tag_presence: {
    FAIL: 'Install the GTM container snippet on every template and publish the container before validating in Tag Assistant.',
    WARN: 'Confirm the GTM container loads on this page; partial loads often mean tag blocking or wrong container ID.',
  },
  gtm_library_validation: {
    FAIL: 'Implement window.dataLayer = window.dataLayer || [] before the GTM snippet and ensure google_tag_manager is available after load.',
    WARN: 'Review GTM initialization timing; defer non-critical pushes until dataLayer and GTM runtime are ready.',
  },
  ga4_page_view_coverage: {
    FAIL: 'Ensure GA4 page_view fires for this template via GTM triggers (History Change or DOM Ready as appropriate).',
    PASS: 'Keep GA4 page_view firing consistently on this page.',
  },
  gtm_error_detection: {
    FAIL: 'Investigate and fix GTM/GA4 console errors before relying on analytics data; republish after fixes.',
    WARN: 'Review GTM/GA4 console warnings and clean up non-critical issues to improve tracking robustness.',
    PASS: 'Keep monitoring browser console for GTM/GA4 errors during deployments.',
  },
  gtm_form_start: {
    FAIL: 'Add a GTM form_start trigger (or equivalent GA4 event) on form focus/submit start for this page.',
    WARN: 'Validate form_start fires once per form attempt and includes form_id or page context in ep.* parameters.',
  },
  gtm_cta_tracking: {
    FAIL: 'Configure GTM click triggers and GA4 events for primary CTAs on this page; validate in Tag Assistant.',
    WARN: 'Review CTA trigger conditions and event names so each important button maps to a distinct GA4 event.',
  },
  gtm_cta_tracking_missing: {
    FAIL: 'Create GTM triggers for untracked CTAs reported in the audit and map them to named GA4 events.',
  },
  scroll_depth_tracking: {
    FAIL: 'Configure GA4 scroll events at 25/50/75/100% milestones (or equivalent ep.label values) via GTM.',
    WARN: 'Scroll tracking is present but milestones are incomplete; align ep.label or event names with standard depth percentages.',
  },
  ga4_duplicate_events: {
    WARN: 'Review GTM triggers for the reported events and ensure each event fires only once per page load unless intentional.',
  },
  ga4_events_without_parameters: {
    WARN: 'Add meaningful ep.* parameters (e.g., ep.value, ep.item_id, ep.form_id) to non-page_view events so GA4 reports have useful context.',
  },
  ga4_multiple_properties: {
    WARN: 'Confirm that using multiple GA4 properties is intentional. If not, consolidate to a single property or scope each property to specific domains/environments.',
  },
  ga4_business_events_presence: {
    INFO: 'Configure GTM to send key business events (e.g., add_to_cart, purchase, form_submit) to GA4 from this page.',
    PASS: 'Verify that all key conversion and engagement events for this page are mapped correctly to GA4.',
  },
  page404_error_tagging: {
    FAIL: 'Fire a dedicated GA4 event (or page_view with error context) on 404 templates via GTM.',
  },
}

function normalizeScenarioId(scenarioId: string | undefined): string {
  return String(scenarioId || '').trim().toLowerCase()
}

function normalizeStatus(status: string | undefined): string {
  return String(status || '').toUpperCase()
}

export function isGtmAuditType(auditType?: string | null): boolean {
  const t = String(auditType || '').toLowerCase()
  return t === 'gtm'
}

export function getGtmAuditImpact(
  scenarioId: string,
  status: string,
  _scenarioTitle?: string,
): string {
  const s = normalizeStatus(status)
  if (s === 'PASS' || s === 'INFO') return ''
  const id = normalizeScenarioId(scenarioId)
  return GTM_SCENARIO_IMPACT[id] || ''
}

export function getGtmAuditRecommendation(
  scenarioId: string,
  status: string,
  _scenarioTitle?: string,
): string {
  const s = normalizeStatus(status) as 'PASS' | 'WARN' | 'FAIL' | 'INFO'
  const id = normalizeScenarioId(scenarioId)
  const byStatus = GTM_SCENARIO_RECOMMENDATION[id]
  if (!byStatus) return ''
  return byStatus[s] || byStatus.WARN || byStatus.FAIL || ''
}
