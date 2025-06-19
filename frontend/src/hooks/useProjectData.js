import { useState, useEffect } from 'react';
import { 
  fetchGoals, 
  fetchKpiCategoriesByGoal, 
  fetchKpisByCategory, 
  fetchKpiRelationships 
} from '../api/kpiApi';
import { fetchEvents, fetchEVars, fetchProps } from '../api/analyticsApi';

export const useProjectData = (project) => {
  // API data states
  const [goals, setGoals] = useState([]);
  const [kpiCategories, setKpiCategories] = useState([]);
  const [kpis, setKpis] = useState([]);
  const [metrics, setMetrics] = useState([]);
  const [dimensions, setDimensions] = useState([]);

  // Selection states
  const [selectedGoals, setSelectedGoals] = useState([]);
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [selectedKPIs, setSelectedKPIs] = useState([]);
  const [selectedMetrics, setSelectedMetrics] = useState([]);
  const [selectedDimensions, setSelectedDimensions] = useState([]);
  const [selectedEvents, setSelectedEvents] = useState([]);
  const [selectedEVars, setSelectedEVars] = useState([]);
  const [selectedProps, setSelectedProps] = useState([]);

  // Mapping states
  const [goalColorMap, setGoalColorMap] = useState({});
  const [categoryGoalMap, setCategoryGoalMap] = useState({});
  const [kpiCategoryMap, setKpiCategoryMap] = useState({});
  const [metricKpiMap, setMetricKpiMap] = useState({});
  const [dimensionKpiMap, setDimensionKpiMap] = useState({});

  // Complete KPI data for summary view
  const [completeKpiData, setCompleteKpiData] = useState({});

  // Loading states
  const [isLoadingGoals, setIsLoadingGoals] = useState(false);
  const [isLoadingCategories, setIsLoadingCategories] = useState(false);
  const [isLoadingKpis, setIsLoadingKpis] = useState(false);
  const [isLoadingMetricsAndDimensions, setIsLoadingMetricsAndDimensions] = useState(false);

  // Error states
  const [noIndustryId, setNoIndustryId] = useState(false);

  // Cache and relationship data
  const [relationshipDataCache, setRelationshipDataCache] = useState({});

  // Load goals when project is available
  useEffect(() => {
    const loadGoals = async () => {
      setIsLoadingGoals(true);
      try {
        const industryId = project?.project_industry_id;
        if (!industryId) {
          console.error("No industry ID available for the project");
          setGoals([]);
          setNoIndustryId(true);
          return;
        }

        setNoIndustryId(false);
        const fetchedGoals = await fetchGoals(industryId);
        setGoals(fetchedGoals);

        // Define professional colors for left border indicators
        const colorClasses = [
          "blue", "indigo", "purple", "pink", "rose", "orange", "amber", 
          "yellow", "lime", "green", "emerald", "teal", "cyan", "sky", "violet",
        ];

        // Initialize color map for goals with rotating colors
        const colorMap = {};
        fetchedGoals.forEach((goal, index) => {
          const colorIndex = index % colorClasses.length;
          colorMap[goal.id] = colorClasses[colorIndex];
        });
        setGoalColorMap(colorMap);
      } catch (error) {
        console.error("Error fetching goals:", error);
      }
      setIsLoadingGoals(false);
    };

    if (project) {
      loadGoals();
    }
  }, [project]);

  // Load KPI categories when goals are selected
  useEffect(() => {
    const loadKpiCategories = async () => {
      if (!selectedGoals || !Array.isArray(selectedGoals) || selectedGoals.length === 0) {
        setKpiCategories([]);
        setCategoryGoalMap({});
        return;
      }

      setIsLoadingCategories(true);
      try {
        const goalIds = selectedGoals
          .filter((goal) => goal && goal.id)
          .map((goal) => goal.id);

        if (goalIds.length > 0) {
          const result = await fetchKpiCategoriesByGoal(goalIds);
          
          if (result && result.categories && result.categoryGoalMap) {
            setKpiCategories(result.categories);
            setCategoryGoalMap(result.categoryGoalMap);
          } else {
            if (Array.isArray(result)) {
              setKpiCategories(result);
              const mapping = {};
              result.forEach((category) => {
                if (category.kpi_category_id) {
                  mapping[category.kpi_category_id] = goalIds[0];
                }
              });
              setCategoryGoalMap(mapping);
            } else {
              console.error("Unexpected result format:", result);
              setKpiCategories([]);
              setCategoryGoalMap({});
            }
          }
        }
      } catch (error) {
        console.error("Error fetching KPI categories:", error);
        setKpiCategories([]);
        setCategoryGoalMap({});
      }
      setIsLoadingCategories(false);
    };

    loadKpiCategories();
  }, [selectedGoals]);

  // Load KPIs when categories are selected
  useEffect(() => {
    const loadKpis = async () => {
      if (!selectedCategories.length || !selectedGoals.length) {
        setKpis([]);
        return;
      }

      setIsLoadingKpis(true);
      const kpiToCategoryMap = {};

      try {
        const categoryIds = selectedCategories
          .map((category) => category.kpi_category_id)
          .filter((id) => id);
        
        const goalIds = selectedGoals.map((goal) => goal.id).filter((id) => id);

        if (categoryIds.length > 0 && goalIds.length > 0) {
          const fetchedKpis = await fetchKpisByCategory(categoryIds, goalIds);
          
          // Filter KPIs that match selected category-goal combinations
          const filteredKpis = fetchedKpis.filter((kpi) => {
            const matchesSelectedCategoryGoal = selectedCategories.some(
              (category) => {
                const categoryMatch = category.kpi_category_id === kpi.kpi_category_id;
                const goalMatch = category.associated_goal_id === kpi.kpi_goal_id;
                return categoryMatch && goalMatch;
              }
            );
            return matchesSelectedCategoryGoal;
          });

          // Transform the response to match expected format
          const transformedKpis = filteredKpis.map((kpi) => ({
            kpi_id: kpi.kpi_id,
            kpi_name: kpi.kpi_name,
            is_active: kpi.is_kpi_active,
            kpi_category_id: kpi.kpi_category_id,
            kpi_goal_id: kpi.kpi_goal_id,
          }));

          // Map each KPI to its parent category
          transformedKpis.forEach((kpi) => {
            if (kpi.kpi_category_id) {
              kpiToCategoryMap[kpi.kpi_id] = kpi.kpi_category_id;
            }
          });

          setKpis(transformedKpis);
          setKpiCategoryMap(kpiToCategoryMap);
        }
      } catch (error) {
        console.error("Error fetching KPIs:", error);
        setKpis([]);
      }
      setIsLoadingKpis(false);
    };

    loadKpis();
  }, [selectedCategories, selectedGoals]);

  // Load metrics and dimensions when KPIs are selected
  useEffect(() => {
    const loadMetricsAndDimensions = async () => {
      if (!selectedKPIs.length) {
        setMetrics([]);
        setDimensions([]);
        return;
      }

      setIsLoadingMetricsAndDimensions(true);
      const metricToKpiMap = {};
      const dimensionToKpiMap = {};

      try {
        const kpiIds = selectedKPIs.map((kpi) => kpi.kpi_id).filter((id) => id);
        
        if (kpiIds.length > 0) {
          const relationshipsData = await fetchKpiRelationships(kpiIds);
          
          // Store the raw relationship data
          setRelationshipDataCache(relationshipsData);

          // Process and cache the complete data structure
          const processedCompleteData = processRelationshipData(relationshipsData, selectedKPIs);
          setCompleteKpiData(processedCompleteData);

          // Extract all available events, eVars, and props
          const { allEvents, allEVars, allProps } = extractAllItemsFromRelationships(relationshipsData);

          // Process metrics and dimensions
          if (relationshipsData.metrics && relationshipsData.metrics.length > 0) {
            relationshipsData.metrics.forEach((metric) => {
              if (metric.kpi_id) {
                metricToKpiMap[metric.metric_id] = metric.kpi_id;
              }
            });
            setMetrics(relationshipsData.metrics);
            setSelectedMetrics(relationshipsData.metrics);
          } else {
            setMetrics([]);
            setSelectedMetrics([]);
          }

          if (relationshipsData.dimensions && relationshipsData.dimensions.length > 0) {
            relationshipsData.dimensions.forEach((dimension) => {
              if (dimension.kpi_id) {
                dimensionToKpiMap[dimension.dimension_id] = dimension.kpi_id;
              }
            });
            setDimensions(relationshipsData.dimensions);
            setSelectedDimensions(relationshipsData.dimensions);
          } else {
            setDimensions([]);
            setSelectedDimensions([]);
          }

          setMetricKpiMap(metricToKpiMap);
          setDimensionKpiMap(dimensionToKpiMap);

          // Update the event, evar, and prop states with all available items
          setSelectedEvents(allEvents);
          setSelectedEVars(allEVars);
          setSelectedProps(allProps);
        }
      } catch (error) {
        console.error("Error fetching metrics and dimensions:", error);
        setMetrics([]);
        setDimensions([]);
        setSelectedMetrics([]);
        setSelectedDimensions([]);
      }
      setIsLoadingMetricsAndDimensions(false);
    };

    loadMetricsAndDimensions();
  }, [selectedKPIs]);

  // Helper function to process relationship data
  const processRelationshipData = (relationshipsData, selectedKPIs) => {
    const processedData = {};
    
    selectedKPIs.forEach((kpi) => {
      const kpiId = kpi.kpi_id;
      kpiCategoryMap[kpi.kpi_id] = kpi.kpi_category_id;
      categoryGoalMap[kpi.kpi_category_id] = kpi.kpi_goal_id;
      
      processedData[kpiId] = {
        kpi_name: kpi.kpi_name,
        kpi_id: kpiId,
        metrics: {
          data: relationshipsData.metrics
            .filter((m) => m.kpi_id === kpiId)
            .map((metric) => ({
              ...metric,
              name: metric.metric_name,
              events: {
                data: metric.events.map((event) => ({
                  ...event,
                  event_name: event.name,
                  name: event.name,
                })),
              },
            })),
        },
        dimensions: {
          data: relationshipsData.dimensions
            .filter((d) => d.kpi_id === kpiId)
            .map((dimension) => ({
              ...dimension,
              name: dimension.dimension_name,
              evars: {
                data: dimension.evars.map((evar) => ({
                  ...evar,
                  evar_name: evar.name,
                  name: evar.name,
                })),
              },
              properties: {
                data: dimension.properties.map((prop) => ({
                  ...prop,
                  property_name: prop.name,
                  name: prop.name,
                })),
              },
            })),
        },
      };
    });
    
    return processedData;
  };

  // Helper function to extract all items from relationships
  const extractAllItemsFromRelationships = (relationshipsData) => {
    const allEvents = [];
    const allEVars = [];
    const allProps = [];

    // Extract events from metrics
    if (relationshipsData.metrics && Array.isArray(relationshipsData.metrics)) {
      relationshipsData.metrics.forEach((metric) => {
        if (metric.events && Array.isArray(metric.events)) {
          metric.events.forEach((event) => {
            const eventName = event.name || "";
            if (eventName && !allEvents.includes(eventName)) {
              allEvents.push(eventName);
            }
          });
        }
      });
    }

    // Extract eVars and props from dimensions
    if (relationshipsData.dimensions && Array.isArray(relationshipsData.dimensions)) {
      relationshipsData.dimensions.forEach((dimension) => {
        if (dimension.evars && Array.isArray(dimension.evars)) {
          dimension.evars.forEach((evar) => {
            const evarName = evar.name || "";
            if (evarName && !allEVars.includes(evarName)) {
              allEVars.push(evarName);
            }
          });
        }
        if (dimension.properties && Array.isArray(dimension.properties)) {
          dimension.properties.forEach((prop) => {
            const propName = prop.name || "";
            if (propName && !allProps.includes(propName)) {
              allProps.push(propName);
            }
          });
        }
      });
    }

    return { allEvents, allEVars, allProps };
  };

  return {
    // Data states
    goals,
    kpiCategories,
    kpis,
    metrics,
    dimensions,
    
    // Selection states
    selectedGoals,
    selectedCategories,
    selectedKPIs,
    selectedMetrics,
    selectedDimensions,
    selectedEvents,
    selectedEVars,
    selectedProps,
    
    // Mapping states
    goalColorMap,
    categoryGoalMap,
    kpiCategoryMap,
    metricKpiMap,
    dimensionKpiMap,
    
    // Complete data
    completeKpiData,
    relationshipDataCache,
    
    // Loading states
    isLoadingGoals,
    isLoadingCategories,
    isLoadingKpis,
    isLoadingMetricsAndDimensions,
    
    // Error states
    noIndustryId,
    
    // Setters for external updates
    setSelectedGoals,
    setSelectedCategories,
    setSelectedKPIs,
    setSelectedMetrics,
    setSelectedDimensions,
    setSelectedEvents,
    setSelectedEVars,
    setSelectedProps,
    setCompleteKpiData,
    setCategoryGoalMap,
    setKpiCategoryMap,
    setMetricKpiMap,
    setDimensionKpiMap,
  };
};