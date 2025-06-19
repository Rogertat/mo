const API_BASE_URL = import.meta.env.VITE_API_URL;

// Goals API
export const fetchGoals = async (industryId) => {
  try {
    const response = await fetch(
      `${API_BASE_URL}/industries/${industryId}/goals`
    );
    const data = await response.json();
    console.log(data);
    return data || [];
  } catch (error) {
    console.error("Error fetching goals:", error);
    return [];
  }
};

// KPI Categories API
export const fetchKpiCategoriesByGoal = async (goalIds) => {
  try {
    const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds];
    const validGoalIds = goalIdsArray.filter((id) => id != null);
    
    if (validGoalIds.length === 0) {
      return { categories: [], categoryGoalMap: {} };
    }
    
    const response = await fetch(`${API_BASE_URL}/goals/kpi-categories`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        goalIds: validGoalIds,
      }),
    });
    
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    // Transform the response format
    const allCategories = [];
    const categoryToGoalMapping = {};
    const processedCategories = new Set();
    
    if (data && data.goals) {
      Object.entries(data.goals).forEach(([goalIdStr, goalData]) => {
        const goalId = Number.parseInt(goalIdStr);
        if (goalData.kpi_categories && Array.isArray(goalData.kpi_categories)) {
          goalData.kpi_categories.forEach((category) => {
            const categoryKey = `${category.kpi_category_id}_${goalId}`;
            
            if (!processedCategories.has(categoryKey)) {
              processedCategories.add(categoryKey);
              const uniqueCategory = {
                ...category,
                unique_id: categoryKey,
                associated_goal_id: goalId,
                display_name: `${category.kpi_category_name} (Goal: ${goalData.goal_name || goalId})`,
              };
              allCategories.push(uniqueCategory);
            }
            
            if (category.kpi_category_id) {
              const mappingKey = `${category.kpi_category_id}_${goalId}`;
              categoryToGoalMapping[mappingKey] = goalId;
              
              if (!categoryToGoalMapping[category.kpi_category_id]) {
                categoryToGoalMapping[category.kpi_category_id] = goalId;
              }
            }
          });
        }
      });
    }
    
    return {
      categories: allCategories,
      categoryGoalMap: categoryToGoalMapping,
    };
  } catch (error) {
    console.error(`Error fetching KPI categories for goals:`, error);
    return { categories: [], categoryGoalMap: {} };
  }
};

// KPIs API
export const fetchKpisByCategory = async (categoryIds, goalIds) => {
  try {
    const categoryIdsArray = Array.isArray(categoryIds) ? categoryIds : [categoryIds];
    const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds];
    
    const response = await fetch(`${API_BASE_URL}/kpi-categories/kpis`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        kpi_category_ids: categoryIdsArray,
        kpi_goal_id: goalIdsArray,
        is_active: true,
      }),
    });
    
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    return data.data || [];
  } catch (error) {
    console.error(
      `Error fetching KPIs for categories ${categoryIds} and goals ${goalIds}:`,
      error
    );
    return [];
  }
};

// KPI Relationships API
export const fetchKpiRelationships = async (kpiIds) => {
  try {
    const kpiIdsArray = Array.isArray(kpiIds) ? kpiIds : [kpiIds];
    const validKpiIds = kpiIdsArray.filter((id) => id != null);
    
    if (validKpiIds.length === 0) {
      return { kpis: [], metrics: [], dimensions: [] };
    }
    
    const response = await fetch(`${API_BASE_URL}/kpis/relationships`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        kpi_ids: validKpiIds,
        is_active: true,
      }),
    });
    
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    // Extract KPIs, metrics, and dimensions from the response
    const kpiList = [];
    const metricsList = [];
    const dimensionsList = [];
    const metricsMap = new Map();
    const dimensionsMap = new Map();
    
    if (data.success && data.data) {
      Object.entries(data.data).forEach(([kpiIdStr, kpiData]) => {
        const kpiId = Number.parseInt(kpiIdStr);
        
        // Extract KPI info
        if (kpiData.kpi) {
          const kpiItem = {
            kpi_id: kpiData.kpi.id || kpiId,
            kpi_name: kpiData.kpi.name || "",
            is_active: kpiData.kpi.is_active || true,
            kpi_category_id: null,
          };
          kpiList.push(kpiItem);
        }
        
        // Extract metrics with their events
        if (kpiData.metrics && Array.isArray(kpiData.metrics)) {
          kpiData.metrics.forEach((metric) => {
            if (!metricsMap.has(metric.id)) {
              metricsMap.set(metric.id, {
                metric_id: metric.id,
                metric_name: metric.name || "",
                is_active: metric.is_active || true,
                kpi_id: kpiId,
                events: metric.events || [],
              });
            }
          });
        }
        
        // Extract dimensions with their evars and properties
        if (kpiData.dimensions && Array.isArray(kpiData.dimensions)) {
          kpiData.dimensions.forEach((dimension) => {
            if (!dimensionsMap.has(dimension.id)) {
              dimensionsMap.set(dimension.id, {
                dimension_id: dimension.id,
                dimension_name: dimension.name || "",
                is_active: dimension.is_active || true,
                kpi_id: kpiId,
                evars: dimension.evars || [],
                properties: dimension.properties || [],
              });
            }
          });
        }
      });
    }
    
    metricsList.push(...metricsMap.values());
    dimensionsList.push(...dimensionsMap.values());
    
    return {
      kpis: kpiList,
      metrics: metricsList,
      dimensions: dimensionsList,
    };
  } catch (error) {
    console.error(`Error fetching KPI relationships for IDs ${kpiIds}:`, error);
    return { kpis: [], metrics: [], dimensions: [] };
  }
};