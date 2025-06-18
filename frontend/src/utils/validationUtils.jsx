// Validation utilities for project selections
export const validateSelections = (
    selectedGoals,
    selectedCategories,
    selectedKPIs,
    selectedMetrics,
    selectedDimensions
  ) => {
    const errors = [];
    
    if (selectedGoals.length === 0) {
      errors.push("Please select at least one Goal");
    }
    
    if (selectedGoals.length > 0 && selectedCategories.length === 0) {
      errors.push("Please select at least one KPI Category");
    }
    
    if (selectedCategories.length > 0 && selectedKPIs.length === 0) {
      errors.push("Please select at least one KPI");
    }
    
    if (selectedKPIs.length > 0 && selectedMetrics.length === 0) {
      errors.push("Please select at least one Metric");
    }
    
    if (selectedKPIs.length > 0 && selectedDimensions.length === 0) {
      errors.push("Please select at least one Dimension");
    }
    
    return errors;
  };
  
  // Validate stored data structure
  export const validateStoredData = (key, data, requiredFields = []) => {
    try {
      if (!Array.isArray(data)) {
        console.warn(`Invalid ${key} data in localStorage: not an array`);
        return false;
      }
      
      // Check if required fields exist in each item
      for (const item of data) {
        for (const field of requiredFields) {
          if (!item.hasOwnProperty(field)) {
            console.warn(
              `Invalid ${key} data in localStorage: missing ${field}`
            );
            return false;
          }
        }
      }
      return true;
    } catch (error) {
      console.error(`Error validating ${key} data:`, error);
      return false;
    }
  };
  
  // Check if localStorage has required data for summary view
  export const checkCanShowSummary = () => {
    try {
      // Check localStorage for required data
      const storedGoals = localStorage.getItem("selectedGoals");
      const storedCategories = localStorage.getItem("selectedCategories");
      const storedKPIs = localStorage.getItem("selectedKPIs");
      const storedMetrics = localStorage.getItem("selectedMetrics");
      const storedDimensions = localStorage.getItem("selectedDimensions");
  
      if (
        !storedGoals ||
        !storedCategories ||
        !storedKPIs ||
        !storedMetrics ||
        !storedDimensions
      ) {
        return false;
      }
  
      const goals = JSON.parse(storedGoals);
      const categories = JSON.parse(storedCategories);
      const kpis = JSON.parse(storedKPIs);
      const metrics = JSON.parse(storedMetrics);
      const dimensions = JSON.parse(storedDimensions);
  
      // Check if all required arrays have data
      return (
        goals.length > 0 &&
        categories.length > 0 &&
        kpis.length > 0 &&
        metrics.length > 0 &&
        dimensions.length > 0
      );
    } catch (error) {
      console.error("Error checking localStorage data:", error);
      return false;
    }
  };