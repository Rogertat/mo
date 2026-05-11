const GOAL_FORM_AND_CONVERSION =
  "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition";
const GOAL_CTA_ENGAGEMENT =
  "Increase user engagement with specific calls-to-action (CTAs) to drive conversions and revenue";
const GOAL_INTERNAL_SEARCH =
  "Ensure that users can efficiently find relavant information through the internal search function and better engagement with the bank's digital offerings";

// Category aliases from both legacy and new audit flows.
// See mapScenarioToCategory in audit-scenario-category-utils.ts for UI category strings.
export const AUDIT_CATEGORY_TO_GOAL_MAPPING: Record<string, string> = {
  // Legacy labels
  "Form Tracking": GOAL_FORM_AND_CONVERSION,
  "Button Click Tracking": GOAL_CTA_ENGAGEMENT,
  // New labels from audit-results-real.tsx
  "Form & Engagement Tracking Audit": GOAL_FORM_AND_CONVERSION,
  "Interaction Tracking Audit": GOAL_CTA_ENGAGEMENT,
  // Search-focused labels
  "Internal Search Audit": GOAL_INTERNAL_SEARCH,
  "Internal Search Tracking": GOAL_INTERNAL_SEARCH,
  // Other scenario-derived categories (technical / presence audits)
  "Error Detection": GOAL_FORM_AND_CONVERSION,
  "Tag Firing Behavior": GOAL_CTA_ENGAGEMENT,
  "Library Validation": GOAL_FORM_AND_CONVERSION,
  "Tag Presence Audit": GOAL_CTA_ENGAGEMENT,
  "Tracking Stability Audit": GOAL_CTA_ENGAGEMENT,
  "Analysis": GOAL_FORM_AND_CONVERSION,
};

/** When a category key is missing from the map, use this goal name if present in the industry list. */
export const DEFAULT_AUDIT_FALLBACK_GOAL_NAME = GOAL_FORM_AND_CONVERSION;

// Helper function to get goal names from audit categories
export function getGoalNamesFromAuditCategories(categories: string[]): string[] {
  const goalNames = new Set<string>();
  categories.forEach((category) => {
    const trimmed = category?.trim();
    if (!trimmed) return;
    const goalName =
      AUDIT_CATEGORY_TO_GOAL_MAPPING[trimmed] ?? DEFAULT_AUDIT_FALLBACK_GOAL_NAME;
    goalNames.add(goalName);
  });
  return Array.from(goalNames);
}

