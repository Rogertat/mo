/**
 * Normalized labels map to fixed XDM-style paths for Define Goals (shown under metric/dimension cards).
 */
const norm = (s: string) => (s || "").trim().toLowerCase();

const METRIC_TECH_PATHS: Record<string, string> = {
  "form load": "{{tenant_ID}}.form.formLoad.value",
  "form start": "{{tenant_ID}}.form.formStart.value",
  "form complete": "{{tenant_ID}}.fillOutForm.formComplete.value",
  "form steps complete": "{{tenant_ID}}.fillOutForm.formStepsComplete.value",
  abandonment: "{{tenant_ID}}.fillOutForm.formAbandonment.value",
  "form abandonment": "{{tenant_ID}}.fillOutForm.formAbandonment.value",
  "form completion time": "{{tenant_ID}}.fillOutForm.formStepsComplete.time",
  "form validation": "{{tenant_ID}}.fillOutForm.formValidation.value",
  "validation errors": "{{tenant_ID}}.fillOutForm.formValidation.value",
  "internal campaign click": "web.webInteraction.linkClicks.value",
  "searches with result": "{{tenant_ID}}.search.withResult.value",
  "searches without result": "{{tenant_ID}}.search.withOutResult.value",
  "search result click": "{{tenant_ID}}.search.resultClick.value",
};

const DIMENSION_TECH_PATHS: Record<string, string> = {
  "form name": "web.fillOutForm.webFormName",
  "form category": "{{tenant_ID}}.fillOutForm.formType",
  "abandonment field name": "{{tenant_ID}}.fillOutForm.abandonedFieldName",
  "field abandonment": "{{tenant_ID}}.fillOutForm.abandonedFieldName",
  "form error message": "{{tenant_ID}}.fillOutForm.errorMessage",
  "validation error name with field name":
    "{{tenant_ID}}.fillOutForm.errorMessage",
  "form status": "{{tenant_ID}}.fillOutForm.status",
  "application status": "{{tenant_ID}}.fillOutForm.status",
  "internal campaign category": "web.webInteraction.region",
  "internal campaign cta text": "web.webInteraction.name",
  "internal campaign slot": "{{tenant_ID}}.webInteraction.slot",
  "internal campaign title": "{{tenant_ID}}.webInteraction.title",
  "search keyword": "search.keywords",
};

export function getDefineGoalsTechnicalPathForMetric(
  metricName: string
): string | undefined {
  const k = norm(metricName);
  return METRIC_TECH_PATHS[k];
}

export function getDefineGoalsTechnicalPathForDimension(
  dimensionName: string
): string | undefined {
  const k = norm(dimensionName);
  return DIMENSION_TECH_PATHS[k];
}
