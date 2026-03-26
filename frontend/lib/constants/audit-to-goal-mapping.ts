const GOAL_FORM_AND_CONVERSION =
  "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition";
const GOAL_CTA_ENGAGEMENT =
  "Increase user engagement with specific calls-to-action (CTAs) to drive conversions and revenue";
const GOAL_INTERNAL_SEARCH =
  "Ensure that users can efficiently find relavant information through the internal search function and better engagement with the bank's digital offerings";

// Category aliases from both legacy and new audit flows.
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
};

// Helper function to get goal names from audit categories
export function getGoalNamesFromAuditCategories(categories: string[]): string[] {
  const goalNames = new Set<string>();
  categories.forEach((category) => {
    const goalName = AUDIT_CATEGORY_TO_GOAL_MAPPING[category];
    if (goalName) {
      goalNames.add(goalName);
    } else {
      console.warn(`No goal mapping found for audit category: ${category}`);
    }
  });
  return Array.from(goalNames);
}

