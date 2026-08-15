/**
 * GTM / GA4 audit playbook — business impact and recommendation copy for exports and reports.
 * Returns empty strings when no playbook override exists so callers can fall back to API data.
 */

const GTM_SCENARIO_IMPACT: Record<string, string> = {
  gtm_tag_presence:
    'Without the Google Tag Manager script on the page, your marketing and analytics tags will not run, so you will not get data from this page.',
  gtm_library_validation:
    'If tracking does not start correctly, important user actions may be missed or recorded late.',
  ga4_page_view_coverage:
    'Without page view tracking, you cannot reliably see how many people visited or where they came from.',
  gtm_error_detection:
    'Errors in the browser can break tracking without you noticing, so your reports may be incomplete or wrong.',
  gtm_form_start:
    'Without form-start tracking, you cannot see how many people began a form versus how many gave up.',
  gtm_form_load:
    'Without form-load tracking, you cannot see how many forms were available when users landed on the page.',
  gtm_form_validation_error:
    'Without validation-error tracking, you cannot measure where users struggle with required fields.',
  gtm_form_complete:
    'Without form-completion tracking, you cannot reliably count successful submissions or conversions.',
  gtm_cta_tracking:
    'Important button clicks may not be counted, so you cannot measure real conversions or return on investment.',
  gtm_cta_tracking_missing:
    'Some buttons are not set up to be tracked, so you will not know which ones users actually click.',
  gtm_cta_tracking_unknown_event:
    'Button clicks are tracked with unclear names, which makes reports harder to read and act on.',
  gtm_cta_tracking_delayed_collect:
    'Clicks are noticed but sent late or blocked, which makes it harder to tie actions back to the right visit.',
  gtm_cta_scroll_event_name_mismatch:
    'Button clicks are being counted as scroll activity, which mixes up your interaction numbers.',
  ga4_business_events_presence:
    'Key actions like purchases or sign-ups may not be measured, so you cannot clearly see business results.',
  ga4_duplicate_events:
    'The same action may be counted more than once, which inflates your numbers and can lead to wrong decisions.',
  ga4_events_without_parameters:
    'Events are recorded without enough detail, so you cannot tell what the user actually did.',
  ga4_multiple_properties:
    'Data is sent to more than one analytics account, which splits the full picture of the user journey.',
  scroll_depth_tracking:
    'You cannot see how far users scroll, so you do not know whether they reached important content on the page.',
  page404_error_tagging:
    'Broken or missing pages are not tracked, so you may miss where users hit dead ends and leave.',
  button_click_tracking:
    'Button clicks are not fully tracked, so you cannot show which calls-to-action drive results.',
}

const GTM_SCENARIO_RECOMMENDATION: Record<string, Partial<Record<'PASS' | 'WARN' | 'FAIL' | 'INFO', string>>> = {
  gtm_tag_presence: {
    FAIL: 'Add the Google Tag Manager code to every page template, publish the container, then test the page in Preview mode.',
    WARN: 'Check that Google Tag Manager loads on this page. If it only loads sometimes, an ad blocker or wrong container ID may be the cause.',
  },
  gtm_library_validation: {
    FAIL: 'Set up the data layer before the GTM code loads, and confirm GTM is available after the page finishes loading.',
    WARN: 'Check when tracking starts on the page. Wait until GTM is ready before sending non-essential events.',
  },
  ga4_page_view_coverage: {
    FAIL: 'Set up Google Analytics so a page view is recorded when this page loads or when the user navigates to it.',
    PASS: 'Keep page view tracking working on every visit to this page.',
  },
  gtm_error_detection: {
    FAIL: 'Fix tracking errors shown in the browser console before you trust the data, then publish your GTM changes again.',
    WARN: 'Review warnings in the browser console and fix minor issues so tracking stays reliable.',
    PASS: 'Continue checking the browser console for tracking errors after each release.',
  },
  gtm_form_start: {
    FAIL: 'Track when a user starts a form (for example on first click or focus) and send that as an event to Google Analytics.',
    WARN: 'Make sure form-start fires once per attempt and includes useful details such as which form or which page it was on.',
  },
  gtm_form_load: {
    FAIL: 'Track when a form is present on page load (formLoad) and include the form name or category in the GA4 event.',
  },
  gtm_form_validation_error: {
    FAIL: 'Track validation failures on submit (formValidationError) so you can see which fields block completion.',
  },
  gtm_form_complete: {
    FAIL: 'Track successful form submissions (formComplete or formSubmitted) after all required fields pass validation.',
  },
  gtm_cta_tracking: {
    FAIL: 'Set up click tracking for your main buttons and send clear event names to Google Analytics, then test in Preview mode.',
    WARN: 'Review your button tracking so each important button has its own clear event name in analytics.',
  },
  gtm_cta_tracking_missing: {
    FAIL: 'Add tracking for the buttons listed in this audit and give each one a clear name in Google Analytics.',
  },
  scroll_depth_tracking: {
    FAIL: 'Track scroll depth at 25%, 50%, 75%, and 100% of the page so you can see how far users read.',
    WARN: 'Scroll tracking exists but not all depth levels are covered. Add the missing milestones (25%, 50%, 75%, 100%).',
  },
  ga4_duplicate_events: {
    WARN: 'Check your tag setup so each event fires only once per page visit, unless you deliberately want duplicates.',
  },
  ga4_events_without_parameters: {
    WARN: 'Add useful details to each event (such as value, product ID, or form name) so reports explain what happened.',
  },
  ga4_multiple_properties: {
    WARN: 'Confirm you meant to send data to more than one analytics account. If not, use one account or separate them by site or environment.',
  },
  ga4_business_events_presence: {
    INFO: 'Set up tracking for important business actions on this page, such as add to cart, purchase, or form submit.',
    PASS: 'Confirm that all key conversion and engagement actions on this page are tracked correctly in Google Analytics.',
  },
  page404_error_tagging: {
    FAIL: 'Send a dedicated event when users land on a 404 or error page so you can spot broken links and dead ends.',
  },
}

function normalizeScenarioId(scenarioId: string | undefined): string {
  return String(scenarioId ?? '').trim().toLowerCase()
}

function normalizeStatus(status: string | undefined): string {
  return String(status ?? '').toUpperCase()
}

export function isGtmAuditType(auditType?: string | null): boolean {
  const t = String(auditType ?? '').toLowerCase()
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
  return GTM_SCENARIO_IMPACT[id] ?? ''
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
  return byStatus[s] ?? byStatus.WARN ?? byStatus.FAIL ?? ''
}
