// Data processing utilities for transforming and managing project data

// Process complete details from API response
export const processCompleteDetails = (completeDetailsResponse) => {
    try {
      const details = completeDetailsResponse.details;
  
      // Get existing data from localStorage to preserve any locally added items
      const existingCompleteData = localStorage.getItem("completeKpiData");
      const existingData = existingCompleteData ? JSON.parse(existingCompleteData) : {};
  
      const result = {
        goals: [],
        categories: [],
        kpis: [],
        metrics: [],
        dimensions: [],
        events: new Set(),
        eVars: new Set(),
        props: new Set(),
        completeData: {},
        mappings: {
          categoryGoalMapping: {},
          kpiCategoryMapping: {},
          metricKpiMapping: {},
          dimensionKpiMapping: {}
        }
      };
  
      // Process goals
      if (details.goals && Array.isArray(details.goals)) {
        result.goals = details.goals.map((goal) => ({
          id: goal.goal_id,
          name: goal.goal_name,
          goal_name: goal.goal_name,
        }));
  
        details.goals.forEach((goal) => {
          if (goal.kpi_categories && Array.isArray(goal.kpi_categories)) {
            goal.kpi_categories.forEach((category) => {
              // Add category with goal association
              const categoryWithGoal = {
                kpi_category_id: category.kpi_category_id,
                kpi_category_name: category.kpi_category_name,
                name: category.kpi_category_name,
                associated_goal_id: goal.goal_id,
                unique_id: `${category.kpi_category_id}_${goal.goal_id}`,
              };
              result.categories.push(categoryWithGoal);
  
              // Build category-goal mapping
              result.mappings.categoryGoalMapping[category.kpi_category_id] = goal.goal_id;
              result.mappings.categoryGoalMapping[`${category.kpi_category_id}_${goal.goal_id}`] = goal.goal_id;
  
              // Process KPIs
              if (category.kpis && Array.isArray(category.kpis)) {
                category.kpis.forEach((kpi) => {
                  
                  result.mappings.kpiCategoryMapping[kpi.kpi_id] = category.kpi_category_id;
  
                  // Get existing data for this KPI to preserve locally added items
                  const existingKpiData = existingData[kpi.kpi_id];
  
                  // Process metrics from API
                  const apiMetrics = Array.isArray(kpi.metrics)
                    ? kpi.metrics.map((metric) => {
                        
                        let eventsData = [];
                        
                        // ✅ Always process backend data first
                        if (Array.isArray(metric.events)) {
                          eventsData = metric.events.map((event) => ({
                            id: event.event_id,
                            event_id: event.event_id,
                            name: event.event_name,
                            event_name: event.event_name,
                            is_custom: event.is_custom || false,
                          }));
                        }
                        
                        // ✅ Then merge with existing localStorage data (only if it has more data)
                        if (existingKpiData && existingKpiData.metrics && existingKpiData.metrics.data) {
                          const existingMetric = existingKpiData.metrics.data.find(m => m.metric_id === metric.metric_id);
                          if (existingMetric && existingMetric.events) {
                            // ✅ Handle both data structures: { data: [...] } and direct array [...]
                            let existingEventsData = [];
                            if (existingMetric.events.data && Array.isArray(existingMetric.events.data)) {
                              existingEventsData = existingMetric.events.data;
                            } else if (Array.isArray(existingMetric.events)) {
                              existingEventsData = existingMetric.events;
                            }
                            
                            // ✅ Only use localStorage data if it has more events than backend
                            if (existingEventsData.length > eventsData.length) {
                              eventsData = existingEventsData;
                            }
                          }
                        }
                        
                        
                        return {
                          metric_id: metric.metric_id || Math.floor(Math.random() * 100000) + 1000,
                          metric_name: metric.metric_name,
                          name: metric.metric_name,
                          is_custom: metric.is_custom || false,
                          events: { data: eventsData },
                        };
                      })
                    : [];
  
                  // Process dimensions from API
                  const apiDimensions = Array.isArray(kpi.dimensions)
                    ? kpi.dimensions.map((dimension) => {
                        
                        let evarsData = [];
                        let propertiesData = [];
                        
                        // ✅ Always process backend data first
                        if (Array.isArray(dimension.evars)) {
                          evarsData = dimension.evars.map((evar) => ({
                            id: evar.evar_id,
                            evar_id: evar.evar_id,
                            name: evar.evar_name,
                            evar_name: evar.evar_name,
                            is_custom: evar.is_custom || false,
                          }));
                        }
  
                        if (Array.isArray(dimension.properties)) {
                          propertiesData = dimension.properties.map((prop) => ({
                            id: prop.property_id,
                            property_id: prop.property_id,
                            name: prop.property_name,
                            property_name: prop.property_name,
                            is_custom: prop.is_custom || false,
                          }));
                        }
  
                        // ✅ Then merge with existing localStorage data (only if it has more data)
                        if (existingKpiData && existingKpiData.dimensions && existingKpiData.dimensions.data) {
                          const existingDimension = existingKpiData.dimensions.data.find(d => d.dimension_id === dimension.dimension_id);
                          if (existingDimension) {
                            // ✅ Only use localStorage data if it has more eVars than backend
                            if (existingDimension.evars && existingDimension.evars.data && existingDimension.evars.data.length > evarsData.length) {
                              evarsData = existingDimension.evars.data;
                            }
                            
                            // ✅ Only use localStorage data if it has more properties than backend
                            if (existingDimension.properties && existingDimension.properties.data && existingDimension.properties.data.length > propertiesData.length) {
                              propertiesData = existingDimension.properties.data;
                            }
                          }
                        }
                        
                        return {
                          dimension_id: dimension.dimension_id,
                          dimension_name: dimension.dimension_name,
                          name: dimension.dimension_name,
                          is_custom: dimension.is_custom || false,
                          evars: { data: evarsData },
                          properties: { data: propertiesData },
                        };
                      })
                    : [];
  
                  // Merge with existing locally added items
                  let finalMetrics = [...apiMetrics];
                  if (existingKpiData && existingKpiData.metrics && existingKpiData.metrics.data) {
                    const locallyAddedMetrics = existingKpiData.metrics.data.filter(existingMetric => {
                      const existsInApi = apiMetrics.some(apiMetric =>
                        apiMetric.metric_id === existingMetric.metric_id && !existingMetric.is_custom
                      );
                      return !existsInApi || existingMetric.is_custom;
                    });
                    finalMetrics = [...apiMetrics, ...locallyAddedMetrics];
                  }
  
                  let finalDimensions = [...apiDimensions];
                  if (existingKpiData && existingKpiData.dimensions && existingKpiData.dimensions.data) {
                    const locallyAddedDimensions = existingKpiData.dimensions.data.filter(existingDimension => {
                      const existsInApi = apiDimensions.some(apiDimension =>
                        apiDimension.dimension_id === existingDimension.dimension_id && !existingDimension.is_custom
                      );
                      return !existsInApi || existingDimension.is_custom;
                    });
                    finalDimensions = [...apiDimensions, ...locallyAddedDimensions];
                  }
  
                  // Build complete data structure for each KPI
                  result.completeData[kpi.kpi_id] = {
                    kpi_id: kpi.kpi_id,
                    kpi_name: kpi.kpi_name,
                    metrics: { data: finalMetrics },
                    dimensions: { data: finalDimensions },
                  };
  
                  // Add to result arrays
                  result.kpis.push({
                    kpi_id: kpi.kpi_id,
                    kpi_name: kpi.kpi_name,
                    kpi_goal_id: goal.goal_id,
                    kpi_category_id: category.kpi_category_id,
                  });
  
                  // Process metrics for final arrays
                  finalMetrics.forEach((metric) => {
                    result.metrics.push({
                      ...metric,
                      metric_id: metric.metric_id,
                      metric_name: metric.metric_name || metric.name,
                      name: metric.metric_name || metric.name,
                      is_custom: metric.is_custom || false,
                      events: metric.events || { data: [] },
                    });
                    
                    result.mappings.metricKpiMapping[metric.metric_id] = kpi.kpi_id;
  
                    // Collect events
                    if (metric.events && metric.events.data && Array.isArray(metric.events.data)) {
                      metric.events.data.forEach((event) => {
                        result.events.add(event.event_name || event.name);
                      });
                    }
                  });
  
                  // Process dimensions for final arrays
                  finalDimensions.forEach((dimension) => {
                    result.dimensions.push({
                      ...dimension,
                      dimension_id: dimension.dimension_id,
                      dimension_name: dimension.dimension_name || dimension.name,
                      name: dimension.dimension_name || dimension.name,
                      is_custom: dimension.is_custom || false,
                      evars: dimension.evars || { data: [] },
                      properties: dimension.properties || { data: [] },
                    });
                    
                    result.mappings.dimensionKpiMapping[dimension.dimension_id] = kpi.kpi_id;
  
                    // Collect eVars
                    if (dimension.evars && dimension.evars.data && Array.isArray(dimension.evars.data)) {
                      dimension.evars.data.forEach((evar) => {
                        result.eVars.add(evar.evar_name || evar.name);
                      });
                    }
  
                    // Collect props
                    if (dimension.properties && dimension.properties.data && Array.isArray(dimension.properties.data)) {
                      dimension.properties.data.forEach((prop) => {
                        result.props.add(prop.property_name || prop.name);
                      });
                    }
                  });
                });
              }
            });
          }
        });
      }
  
      // Convert sets to arrays
      result.events = Array.from(result.events);
      result.eVars = Array.from(result.eVars);
      result.props = Array.from(result.props);
  
  
      return result;
    } catch (error) {
      console.error("Error processing complete details:", error);
      throw error;
    }
  };
  
  // Create unique cards for KPI display
  export const createUniqueCards = (kpis, goals, categories, categoryGoalMap, kpiCategoryMap) => {
    
    const uniqueCards = [];
    const processedKPIs = new Set();

    kpis.forEach((kpi, index) => {
      const kpiId = kpi.kpi_id;
      
      if (processedKPIs.has(kpiId)) {
        return;
      }
      processedKPIs.add(kpiId);

      // Find the associated goal and category for this KPI
      let associatedGoal = null;
      let associatedCategory = null;

      // Method 1: Use kpi_goal_id from the KPI object
      if (kpi.kpi_goal_id || kpi.goal_id) {
        const goalId = kpi.kpi_goal_id || kpi.goal_id;
        associatedGoal = goals.find((g) => g.id === goalId);
        
        const categoryId = kpi.kpi_category_id || kpiCategoryMap[kpiId];
        if (categoryId) {
          associatedCategory = categories.find(
            (cat) =>
              cat.kpi_category_id === categoryId &&
              cat.associated_goal_id === goalId
          );
          
          if (!associatedCategory) {
            const mappingKey = `${categoryId}_${goalId}`;
            if (categoryGoalMap[mappingKey] === goalId) {
              associatedCategory = categories.find(
                (cat) => cat.unique_id === mappingKey
              );
            }
          }
        }
      }

      // Method 2: Fallback to mapping objects
      if (!associatedGoal || !associatedCategory) {
        const categoryId = kpiCategoryMap[kpiId];
        if (categoryId) {
          const goalId = categoryGoalMap[categoryId];
          if (goalId && !associatedGoal) {
            associatedGoal = goals.find((goal) => goal.id === goalId);
          }
          if (!associatedCategory) {
            const targetCategory = categories.find(
              (cat) =>
                cat.kpi_category_id === categoryId &&
                cat.associated_goal_id === goalId
            );
            if (targetCategory) {
              associatedCategory = targetCategory;
            } else {
              associatedCategory = categories.find(
                (cat) => cat.kpi_category_id === categoryId
              );
            }
          }
        }
      }

      // Create card with current associations
      const cardData = {
        id: kpiId,
        goal: associatedGoal || {
          id: null,
          name: "Unknown Goal",
          goal_name: "Unknown Goal",
        },
        category: associatedCategory || {
          kpi_category_id: null,
          kpi_category_name: "Unknown Category",
          name: "Unknown Category",
        },
        kpi: kpi,
      };

      uniqueCards.push(cardData);
    });

    return uniqueCards;
  };
  
  // Generate color classes for UI styling
  export const generateGoalColorMap = (goals) => {
    const colorClasses = [
      "blue", "indigo", "purple", "pink", "rose", "orange", "amber",
      "yellow", "lime", "green", "emerald", "teal", "cyan", "sky", "violet",
    ];
  
    const colorMap = {};
    goals.forEach((goal, index) => {
      const colorIndex = index % colorClasses.length;
      colorMap[goal.id] = colorClasses[colorIndex];
    });
    
    return colorMap;
  };
  
  // Get left border styling class for UI components
  export const getLeftBorderClass = (itemId, itemType, contextGoalId, goalColorMap, categoryGoalMap, kpiCategoryMap, metricKpiMap, dimensionKpiMap) => {
    let goalId;
  
    // Determine the parent goal based on the item type
    if (itemType === "goal") {
      goalId = itemId;
    } else if (itemType === "category") {
      goalId = categoryGoalMap[itemId];
    } else if (itemType === "kpi") {
      const categoryId = kpiCategoryMap[itemId];
      goalId = categoryGoalMap[categoryId];
    } else if (itemType === "metric") {
      const kpiId = metricKpiMap[itemId];
      if (kpiId) {
        const categoryId = kpiCategoryMap[kpiId];
        goalId = categoryGoalMap[categoryId];
      }
    } else if (itemType === "dimension") {
      const kpiId = dimensionKpiMap[itemId];
      if (kpiId) {
        const categoryId = kpiCategoryMap[kpiId];
        goalId = categoryGoalMap[categoryId];
      }
    }
  
    // If a contextGoalId is provided, use it instead
    if (contextGoalId) {
      goalId = contextGoalId;
    }
  
    // If we found a valid goalId and it has a color in the map
    if (goalId && goalColorMap[goalId]) {
      const colorName = goalColorMap[goalId];
      
      // Return hardcoded Tailwind classes
      switch (colorName) {
        case "blue":
          return "border-l-4 border-blue-500 bg-blue-50 pl-2";
        case "indigo":
          return "border-l-4 border-indigo-500 bg-indigo-50 pl-2";
        case "purple":
          return "border-l-4 border-purple-500 bg-purple-50 pl-2";
        case "pink":
          return "border-l-4 border-pink-500 bg-pink-50 pl-2";
        case "rose":
          return "border-l-4 border-rose-500 bg-rose-50 pl-2";
        case "orange":
          return "border-l-4 border-orange-500 bg-orange-50 pl-2";
        case "amber":
          return "border-l-4 border-amber-500 bg-amber-50 pl-2";
        case "yellow":
          return "border-l-4 border-yellow-500 bg-yellow-50 pl-2";
        case "lime":
          return "border-l-4 border-lime-500 bg-lime-50 pl-2";
        case "green":
          return "border-l-4 border-green-500 bg-green-50 pl-2";
        case "emerald":
          return "border-l-4 border-emerald-500 bg-emerald-50 pl-2";
        case "teal":
          return "border-l-4 border-teal-500 bg-teal-50 pl-2";
        case "cyan":
          return "border-l-4 border-cyan-500 bg-cyan-50 pl-2";
        case "sky":
          return "border-l-4 border-sky-500 bg-sky-50 pl-2";
        case "violet":
          return "border-l-4 border-violet-500 bg-violet-50 pl-2";
        default:
          return "border-l-4 border-gray-500 bg-gray-50 pl-2";
      }
    }
  
    return "border-l-4 border-transparent pl-2";
  };