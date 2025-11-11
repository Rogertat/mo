// Direct mapping: Each audit category → One specific goal name
export const AUDIT_CATEGORY_TO_GOAL_MAPPING: Record<string, string> = {
  "Form Tracking": "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition",
  "Button Click Tracking": "Increase user engagement with specific calls-to-action (CTAs) to drive conversions and revenue",
};

// Helper function to get goal names from audit categories
export function getGoalNamesFromAuditCategories(categories: string[]): string[] {
  const goalNames: string[] = [];
  categories.forEach(category => {
    const goalName = AUDIT_CATEGORY_TO_GOAL_MAPPING[category];
    if (goalName) {
      goalNames.push(goalName);
    } else {
      console.warn(`No goal mapping found for audit category: ${category}`);
    }
  });
  return goalNames;
}

