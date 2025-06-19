// LocalStorage utilities for managing project data

export const STORAGE_KEYS = {
    SELECTED_GOALS: 'selectedGoals',
    SELECTED_CATEGORIES: 'selectedCategories', 
    SELECTED_KPIS: 'selectedKPIs',
    SELECTED_METRICS: 'selectedMetrics',
    SELECTED_DIMENSIONS: 'selectedDimensions',
    SELECTED_EVENTS: 'selectedEvents',
    SELECTED_EVARS: 'selectedEVars',
    SELECTED_PROPS: 'selectedProps',
    COMPLETE_KPI_DATA: 'completeKpiData',
    CATEGORY_GOAL_MAP: 'categoryGoalMap',
    KPI_CATEGORY_MAP: 'kpiCategoryMap',
    METRIC_KPI_MAP: 'metricKpiMap',
    DIMENSION_KPI_MAP: 'dimensionKpiMap',
  };
  
  // Generic storage functions
  export const getStoredData = (key, fallback = []) => {
    try {
      const stored = localStorage.getItem(key);
      return stored ? JSON.parse(stored) : fallback;
    } catch (error) {
      console.error(`Error getting ${key} from localStorage:`, error);
      return fallback;
    }
  };
  
  export const setStoredData = (key, data) => {
    try {
      localStorage.setItem(key, JSON.stringify(data));
      return true;
    } catch (error) {
      console.error(`Error setting ${key} in localStorage:`, error);
      return false;
    }
  };
  
  export const removeStoredData = (key) => {
    try {
      localStorage.removeItem(key);
      return true;
    } catch (error) {
      console.error(`Error removing ${key} from localStorage:`, error);
      return false;
    }
  };
  
  // Specific data management functions
  export const getAllStoredProjectData = () => {
    return {
      selectedGoals: getStoredData(STORAGE_KEYS.SELECTED_GOALS),
      selectedCategories: getStoredData(STORAGE_KEYS.SELECTED_CATEGORIES),
      selectedKPIs: getStoredData(STORAGE_KEYS.SELECTED_KPIS),
      selectedMetrics: getStoredData(STORAGE_KEYS.SELECTED_METRICS),
      selectedDimensions: getStoredData(STORAGE_KEYS.SELECTED_DIMENSIONS),
      selectedEvents: getStoredData(STORAGE_KEYS.SELECTED_EVENTS),
      selectedEVars: getStoredData(STORAGE_KEYS.SELECTED_EVARS),
      selectedProps: getStoredData(STORAGE_KEYS.SELECTED_PROPS),
      completeKpiData: getStoredData(STORAGE_KEYS.COMPLETE_KPI_DATA, {}),
      categoryGoalMap: getStoredData(STORAGE_KEYS.CATEGORY_GOAL_MAP, {}),
      kpiCategoryMap: getStoredData(STORAGE_KEYS.KPI_CATEGORY_MAP, {}),
      metricKpiMap: getStoredData(STORAGE_KEYS.METRIC_KPI_MAP, {}),
      dimensionKpiMap: getStoredData(STORAGE_KEYS.DIMENSION_KPI_MAP, {}),
    };
  };
  
  export const saveAllProjectData = (data) => {
    const success = [];
    const failures = [];
  
    Object.entries(data).forEach(([key, value]) => {
      const storageKey = STORAGE_KEYS[key.toUpperCase().replace(/([A-Z])/g, '_$1').replace(/^_/, '')];
      if (storageKey) {
        if (setStoredData(storageKey, value)) {
          success.push(key);
        } else {
          failures.push(key);
        }
      }
    });
  
    return { success, failures };
  };
  
  export const clearAllProjectData = () => {
    const keysToRemove = Object.values(STORAGE_KEYS);
    const success = [];
    const failures = [];
  
    keysToRemove.forEach((key) => {
      if (removeStoredData(key)) {
        success.push(key);
      } else {
        failures.push(key);
      }
    });
  
    return { success, failures };
  };
  
  // Validation functions
  export const validateStoredProjectData = () => {
    const data = getAllStoredProjectData();
    const errors = [];
  
    // Check required fields
    const requiredFields = [
      'selectedGoals',
      'selectedCategories', 
      'selectedKPIs',
      'selectedMetrics',
      'selectedDimensions'
    ];
  
    requiredFields.forEach((field) => {
      if (!data[field] || !Array.isArray(data[field]) || data[field].length === 0) {
        errors.push(`Missing or empty ${field}`);
      }
    });
  
    return {
      isValid: errors.length === 0,
      errors,
      data
    };
  };
  
  // Update specific data while preserving existing structure
  export const updateCompleteKpiData = (kpiId, updates) => {
    const currentCompleteData = getStoredData(STORAGE_KEYS.COMPLETE_KPI_DATA, {});
    
    if (!currentCompleteData[kpiId]) {
      currentCompleteData[kpiId] = {};
    }
  
    // Merge updates with existing data
    currentCompleteData[kpiId] = {
      ...currentCompleteData[kpiId],
      ...updates
    };
  
    return setStoredData(STORAGE_KEYS.COMPLETE_KPI_DATA, currentCompleteData);
  };
  
  // Helper to check if summary view is ready
  export const canShowSummary = () => {
    const validation = validateStoredProjectData();
    return validation.isValid;
  };