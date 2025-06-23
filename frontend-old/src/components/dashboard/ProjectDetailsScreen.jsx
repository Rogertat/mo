"use client";
import React, { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate, useLocation } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";

// ✅ API imports
import {
  fetchProjectCompleteDetails,
  saveProjectCompleteDetails,
  resetProject
} from "../../api/projectsApi";

import {
  fetchGoals,
  fetchKpiCategoriesByGoal,
  fetchKpisByCategory,
  fetchKpiRelationships
} from "../../api/kpiApi";

import {
  fetchEvents,
  fetchEVars,
  fetchProps
} from "../../api/analyticsApi";

// ✅ Component imports
import SearchableDropdown from "../common/SearchableDropdown";
import SelectionSummary from "./SelectionSummary";
import ConfirmationDialog from "../common/ConfirmationDialog";
import ToastContainer from "../common/ToastContainer";

// ✅ Hook imports
import { useProjectData } from "../../hooks/useProjectData";
import useToast from "../../hooks/useToast";

// ✅ Utility imports
import {
  validateSelections,
  validateStoredData,
  checkCanShowSummary
} from "../../utils/validationUtils";

import {
  generateExcelFile,
  ZipExporter
} from "../../utils/exportUtils";

import {
  ImplementationDocumentGenerator
} from "../../utils/documentGenerator";

import {
  getAllStoredProjectData,
  clearAllProjectData,
  canShowSummary
} from "../../utils/storageUtils";

import {
  processCompleteDetails,
  createUniqueCards,
  generateGoalColorMap,
  getLeftBorderClass
} from "../../utils/dataProcessingUtils";

// ✅ Keep existing imports
import { fetchProjects } from "../../api/projectsApi";
import { projectDetailsRoute } from "../../routes/routes";
import JSZip from "jszip";
import { utils as XLSXUtils, write as XLSXWrite } from "xlsx";
import { Document, Packer, Paragraph, TextRun } from "docx";

// ✅ Toast styles
const toastStyles = `
@keyframes slideInFromTop {
  from {
    opacity: 0;
    transform: translateY(-100%) translateX(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0) translateX(0);
  }
}
.animate-slideInFromTop {
  animation: slideInFromTop 0.3s ease-out;
}
`;

const ProjectDetailsScreen = () => {
  const { projectId } = useParams({ from: projectDetailsRoute.id });
  const navigate = useNavigate();
  const location = useLocation();
  const navigationState = location.state || {};
  const hasPreloadedData = navigationState.preloadedData === true;
  const preloadedCompleteDetails = navigationState.completeDetails;

  // ✅ Project query (must be before useProjectData)
  const { data: projects = [], isLoading: isLoadingProjects } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });

  const project = projects.find((p) => p.id?.toString() === projectId);

  // ✅ Use the custom hook for project data
  const {
    goals,
    kpiCategories,
    kpis,
    metrics,
    dimensions,
    selectedGoals,
    selectedCategories,
    selectedKPIs,
    selectedMetrics,
    selectedDimensions,
    selectedEvents,
    selectedEVars,
    selectedProps,
    goalColorMap,
    categoryGoalMap,
    kpiCategoryMap,
    metricKpiMap,
    dimensionKpiMap,
    completeKpiData,
    isLoadingGoals,
    isLoadingCategories,
    isLoadingKpis,
    isLoadingMetricsAndDimensions,
    noIndustryId,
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
  } = useProjectData(project);

  // ✅ Additional state
  const [isExporting, setIsExporting] = useState(false);
  const [showSummary, setShowSummary] = useState(false);
  const { toasts, addToast, removeToast } = useToast();
  const [isSaving, setIsSaving] = useState(false);
  const [isLoadingCompleteDetails, setIsLoadingCompleteDetails] = useState(false);

  // ✅ Helper functions
  const areAllKPIsSelected = () => {
    return kpis.length > 0 && selectedKPIs.length === kpis.length;
  };

  // ✅ Handle preloaded data - FIXED VERSION
  useEffect(() => {
    if (
      hasPreloadedData &&
      preloadedCompleteDetails &&
      preloadedCompleteDetails.details
    ) {
      try {
        const details = preloadedCompleteDetails.details;

        // Process goals
        if (details.goals && Array.isArray(details.goals)) {
          const processedGoals = details.goals.map((goal) => ({
            id: goal.goal_id,
            name: goal.goal_name,
            goal_name: goal.goal_name,
          }));
          setSelectedGoals(processedGoals);
          localStorage.setItem("selectedGoals", JSON.stringify(processedGoals));

          // Process categories, KPIs, and build mappings
          const allCategories = [];
          const allKPIs = [];
          const categoryGoalMapping = {};
          const kpiCategoryMapping = {};
          const metricKpiMapping = {};
          const dimensionKpiMapping = {};
          const completeData = {};

          details.goals.forEach((goal) => {
            if (goal.kpi_categories && Array.isArray(goal.kpi_categories)) {
              goal.kpi_categories.forEach((category) => {
                const categoryWithGoal = {
                  kpi_category_id: category.kpi_category_id,
                  kpi_category_name: category.kpi_category_name,
                  name: category.kpi_category_name,
                  associated_goal_id: goal.goal_id,
                  unique_id: `${category.kpi_category_id}_${goal.goal_id}`,
                };
                allCategories.push(categoryWithGoal);

                categoryGoalMapping[category.kpi_category_id] = goal.goal_id;
                categoryGoalMapping[`${category.kpi_category_id}_${goal.goal_id}`] = goal.goal_id;

                if (category.kpis && Array.isArray(category.kpis)) {
                  category.kpis.forEach((kpi) => {
                    // ✅ CHECK if KPI already exists to avoid duplicates
                    const existingKPI = allKPIs.find(existing => existing.kpi_id === kpi.kpi_id);

                    if (!existingKPI) {
                      // ✅ ADD KPIs to the selection list only if not already present
                      const kpiWithDetails = {
                        kpi_id: kpi.kpi_id,
                        kpi_name: kpi.kpi_name,
                        name: kpi.kpi_name,
                        kpi_category_id: category.kpi_category_id,
                        kpi_goal_id: goal.goal_id,
                      };
                      allKPIs.push(kpiWithDetails);
                    }

                    kpiCategoryMapping[kpi.kpi_id] = category.kpi_category_id;

                    // Process metrics and dimensions for mapping
                    if (kpi.metrics && Array.isArray(kpi.metrics)) {
                      kpi.metrics.forEach((metric) => {
                        metricKpiMapping[metric.metric_id] = kpi.kpi_id;
                      });
                    }

                    if (kpi.dimensions && Array.isArray(kpi.dimensions)) {
                      kpi.dimensions.forEach((dimension) => {
                        dimensionKpiMapping[dimension.dimension_id] = kpi.kpi_id;
                      });
                    }

                    // ✅ Only create completeData if it doesn't exist or update if needed
                    if (!completeData[kpi.kpi_id]) {
                      completeData[kpi.kpi_id] = {
                        kpi_id: kpi.kpi_id,
                        kpi_name: kpi.kpi_name,
                        metrics: {
                          data: kpi.metrics ? kpi.metrics.map((metric) => ({
                            metric_id: metric.metric_id,
                            metric_name: metric.metric_name,
                            name: metric.metric_name,
                            events: {
                              data: metric.events ? metric.events.map((event) => ({
                                id: event.event_id,
                                event_id: event.event_id,
                                name: event.event_name,
                                event_name: event.event_name,
                              })) : [],
                            },
                          })) : [],
                        },
                        dimensions: {
                          data: kpi.dimensions ? kpi.dimensions.map((dimension) => ({
                            dimension_id: dimension.dimension_id,
                            dimension_name: dimension.dimension_name,
                            name: dimension.dimension_name,
                            evars: {
                              data: dimension.evars ? dimension.evars.map((evar) => ({
                                id: evar.evar_id,
                                evar_id: evar.evar_id,
                                name: evar.evar_name,
                                evar_name: evar.evar_name,
                              })) : [],
                            },
                            properties: {
                              data: dimension.properties ? dimension.properties.map((prop) => ({
                                id: prop.property_id,
                                property_id: prop.property_id,
                                name: prop.property_name,
                                property_name: prop.property_name,
                              })) : [],
                            },
                          })) : [],
                        },
                      };
                    }
                  });
                }
              });
            }
          });

          // ✅ Set all the processed data
          setSelectedCategories(allCategories);
          setSelectedKPIs(allKPIs); // This is the key fix - actually set the KPIs
          setCategoryGoalMap(categoryGoalMapping);
          setKpiCategoryMap(kpiCategoryMapping);
          setMetricKpiMap(metricKpiMapping);
          setDimensionKpiMap(dimensionKpiMapping);
          setCompleteKpiData(completeData);

          // ✅ Store in localStorage
          localStorage.setItem("selectedCategories", JSON.stringify(allCategories));
          localStorage.setItem("selectedKPIs", JSON.stringify(allKPIs)); // Store KPIs
          localStorage.setItem("categoryGoalMap", JSON.stringify(categoryGoalMapping));
          localStorage.setItem("kpiCategoryMap", JSON.stringify(kpiCategoryMapping));
          localStorage.setItem("metricKpiMap", JSON.stringify(metricKpiMapping));
          localStorage.setItem("dimensionKpiMap", JSON.stringify(dimensionKpiMapping));
          localStorage.setItem("completeKpiData", JSON.stringify(completeData));

        }
      } catch (error) {
        console.error("Error processing pre-loaded data:", error);
        addToast(
          "Error loading saved configuration. Starting fresh.",
          "error",
          5000
        );
        setShowSummary(false);
      }
    }
  }, [hasPreloadedData, preloadedCompleteDetails, setSelectedGoals, setSelectedCategories, setSelectedKPIs, setCategoryGoalMap, setKpiCategoryMap, setMetricKpiMap, setDimensionKpiMap, setCompleteKpiData, addToast, setShowSummary]);

  // ✅ Clear stored selections on reload
  useEffect(() => {
    const clearStoredSelectionsOnReload = () => {
      try {
        localStorage.removeItem("selectedGoals");
        localStorage.removeItem("selectedCategories");
        localStorage.removeItem("selectedKPIs");
        localStorage.removeItem("selectedMetrics");
        localStorage.removeItem("selectedDimensions");
        localStorage.removeItem("selectedEvents");
        localStorage.removeItem("selectedEVars");
        localStorage.removeItem("selectedProps");
        localStorage.removeItem("completeKpiData");
      } catch (error) {
        console.error("Error clearing localStorage on reload:", error);
      }
    };
    clearStoredSelectionsOnReload();
  }, []);

  // ✅ Store data in localStorage
  useEffect(() => {
    if (selectedMetrics.length > 0) {
      try {
        localStorage.setItem("selectedMetrics", JSON.stringify(selectedMetrics));
      } catch (error) {
        console.error("Error storing metrics in localStorage:", error);
      }
    }
  }, [selectedMetrics]);

  useEffect(() => {
    if (selectedDimensions.length > 0) {
      try {
        localStorage.setItem("selectedDimensions", JSON.stringify(selectedDimensions));
      } catch (error) {
        console.error("Error storing dimensions in localStorage:", error);
      }
    }
  }, [selectedDimensions]);

  useEffect(() => {
    if (selectedEvents.length > 0) {
      try {
        localStorage.setItem("selectedEvents", JSON.stringify(selectedEvents));
      } catch (error) {
        console.error("Error storing events in localStorage:", error);
      }
    }
  }, [selectedEvents]);

  useEffect(() => {
    if (selectedEVars.length > 0) {
      try {
        localStorage.setItem("selectedEVars", JSON.stringify(selectedEVars));
      } catch (error) {
        console.error("Error storing eVars in localStorage:", error);
      }
    }
  }, [selectedEVars]);

  useEffect(() => {
    if (selectedProps.length > 0) {
      try {
        localStorage.setItem("selectedProps", JSON.stringify(selectedProps));
      } catch (error) {
        console.error("Error storing props in localStorage:", error);
      }
    }
  }, [selectedProps]);

  useEffect(() => {
    if (Object.keys(completeKpiData).length > 0) {
      try {
        localStorage.setItem("completeKpiData", JSON.stringify(completeKpiData));
      } catch (error) {
        console.error("Error storing complete KPI data in localStorage:", error);
      }
    }
  }, [completeKpiData]);

  // ✅ Load stored data
  useEffect(() => {
    const loadStoredData = () => {
      try {
        const storedMetrics = localStorage.getItem("selectedMetrics");
        if (storedMetrics) {
          const parsedMetrics = JSON.parse(storedMetrics);
          if (validateStoredData("metrics", parsedMetrics, ["metric_id", "metric_name"])) {
            setSelectedMetrics(parsedMetrics);
          }
        }

        const storedDimensions = localStorage.getItem("selectedDimensions");
        if (storedDimensions) {
          const parsedDimensions = JSON.parse(storedDimensions);
          if (validateStoredData("dimensions", parsedDimensions, ["dimension_id", "dimension_name"])) {
            setSelectedDimensions(parsedDimensions);
          }
        }

        const storedEvents = localStorage.getItem("selectedEvents");
        if (storedEvents) {
          const parsedEvents = JSON.parse(storedEvents);
          setSelectedEvents(parsedEvents);
        }

        const storedEVars = localStorage.getItem("selectedEVars");
        if (storedEVars) {
          const parsedEVars = JSON.parse(storedEVars);
          setSelectedEVars(parsedEVars);
        }

        const storedProps = localStorage.getItem("selectedProps");
        if (storedProps) {
          const parsedProps = JSON.parse(storedProps);
          setSelectedProps(parsedProps);
        }

        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          const parsedCompleteData = JSON.parse(storedCompleteData);
          setCompleteKpiData(parsedCompleteData);
        }

        const storedCategoryGoalMap = localStorage.getItem("categoryGoalMap");
        if (storedCategoryGoalMap) {
          const parsedCategoryGoalMap = JSON.parse(storedCategoryGoalMap);
          setCategoryGoalMap(parsedCategoryGoalMap);
        }

        const storedKpiCategoryMap = localStorage.getItem("kpiCategoryMap");
        if (storedKpiCategoryMap) {
          const parsedKpiCategoryMap = JSON.parse(storedKpiCategoryMap);
          setKpiCategoryMap(parsedKpiCategoryMap);
        }

        const storedMetricKpiMap = localStorage.getItem("metricKpiMap");
        if (storedMetricKpiMap) {
          const parsedMetricKpiMap = JSON.parse(storedMetricKpiMap);
          setMetricKpiMap(parsedMetricKpiMap);
        }

        const storedDimensionKpiMap = localStorage.getItem("dimensionKpiMap");
        if (storedDimensionKpiMap) {
          const parsedDimensionKpiMap = JSON.parse(storedDimensionKpiMap);
          setDimensionKpiMap(parsedDimensionKpiMap);
        }
      } catch (error) {
        console.error("Error loading stored data:", error);
      }
    };
    loadStoredData();
  }, []);

  // ✅ Load stored KPIs
  useEffect(() => {
    const loadStoredKPIs = () => {
      try {
        const storedKPIs = localStorage.getItem("selectedKPIs");
        if (storedKPIs) {
          const parsedKPIs = JSON.parse(storedKPIs);
          if (Array.isArray(parsedKPIs) && parsedKPIs.length > 0) {
            setSelectedKPIs(parsedKPIs);
          }
        }
      } catch (error) {
        console.error("Error loading stored KPIs:", error);
      }
    };

    loadStoredKPIs();
  }, []);

  // ✅ Toggle functions
  const handleGoalToggle = (goal) => {
    let newSelectedGoals;
    const isUnchecking = selectedGoals.some((g) => g.id === goal.id);

    if (isUnchecking) {
      newSelectedGoals = selectedGoals.filter((g) => g.id !== goal.id);

      const categoriesToRemove = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id];
        return categoryGoalId === goal.id;
      });
      const categoryIdsToRemove = categoriesToRemove.map((c) => c.kpi_category_id);

      const newSelectedCategories = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id];
        return categoryGoalId !== goal.id;
      });

      const kpisToRemove = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id];
        return categoryIdsToRemove.includes(categoryId);
      });
      const kpiIdsToRemove = kpisToRemove.map((k) => k.kpi_id);

      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id];
        return !categoryIdsToRemove.includes(categoryId);
      });

      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id];
        return !kpiIdsToRemove.includes(kpiId);
      });

      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id];
        return !kpiIdsToRemove.includes(kpiId);
      });

      setSelectedCategories(newSelectedCategories);
      setSelectedKPIs(newSelectedKPIs);
      setSelectedMetrics(newSelectedMetrics);
      setSelectedDimensions(newSelectedDimensions);
      setSelectedEvents([]);
      setSelectedEVars([]);
      setSelectedProps([]);

      try {
        localStorage.setItem("selectedCategories", JSON.stringify(newSelectedCategories));
        localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs));
      } catch (error) {
        console.error("Error updating localStorage:", error);
      }
    } else {
      newSelectedGoals = [...selectedGoals, goal];
    }

    setSelectedGoals(newSelectedGoals);
    try {
      localStorage.setItem("selectedGoals", JSON.stringify(newSelectedGoals));
    } catch (error) {
      console.error("Error storing goals in localStorage:", error);
    }
  };

  const handleCategoryToggle = (category) => {
    let newSelectedCategories;
    const categoryIdentifier = category.unique_id || `${category.kpi_category_id}_${category.associated_goal_id}`;

    const isUnchecking = selectedCategories.some((c) => {
      const cIdentifier = c.unique_id || `${c.kpi_category_id}_${c.associated_goal_id}`;
      return cIdentifier === categoryIdentifier;
    });

    if (isUnchecking) {
      newSelectedCategories = selectedCategories.filter((c) => {
        const cIdentifier = c.unique_id || `${c.kpi_category_id}_${c.associated_goal_id}`;
        return cIdentifier !== categoryIdentifier;
      });

      const kpisToRemove = selectedKPIs.filter((kpi) => {
        return (
          kpi.kpi_category_id === category.kpi_category_id &&
          kpi.kpi_goal_id === category.associated_goal_id
        );
      });
      const kpiIdsToRemove = kpisToRemove.map((k) => k.kpi_id);

      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        return !(
          kpi.kpi_category_id === category.kpi_category_id &&
          kpi.kpi_goal_id === category.associated_goal_id
        );
      });

      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id];
        return !kpiIdsToRemove.includes(kpiId);
      });

      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id];
        return !kpiIdsToRemove.includes(kpiId);
      });

      setSelectedKPIs(newSelectedKPIs);
      setSelectedMetrics(newSelectedMetrics);
      setSelectedDimensions(newSelectedDimensions);

      if (newSelectedKPIs.length === 0) {
        setSelectedEvents([]);
        setSelectedEVars([]);
        setSelectedProps([]);
      }

      try {
        localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs));
      } catch (error) {
        console.error("Error storing KPIs in localStorage:", error);
      }
    } else {
      newSelectedCategories = [...selectedCategories, category];
    }

    setSelectedCategories(newSelectedCategories);
    try {
      localStorage.setItem("selectedCategories", JSON.stringify(newSelectedCategories));
    } catch (error) {
      console.error("Error storing categories in localStorage:", error);
    }
  };

  const handleKPIToggle = (kpi) => {
    let newSelectedKPIs;
    const isUnchecking = selectedKPIs.some((k) => k.kpi_id === kpi.kpi_id);

    if (isUnchecking) {
      newSelectedKPIs = selectedKPIs.filter((k) => k.kpi_id !== kpi.kpi_id);

      // Also remove associated metrics and dimensions
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        return metricKpiMap[metric.metric_id] !== kpi.kpi_id;
      });

      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        return dimensionKpiMap[dimension.dimension_id] !== kpi.kpi_id;
      });

      setSelectedMetrics(newSelectedMetrics);
      setSelectedDimensions(newSelectedDimensions);

      if (newSelectedKPIs.length === 0) {
        setSelectedEvents([]);
        setSelectedEVars([]);
        setSelectedProps([]);
      }
    } else {
      newSelectedKPIs = [...selectedKPIs, kpi];
    }

    setSelectedKPIs(newSelectedKPIs);
    try {
      localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs));
    } catch (error) {
      console.error("Error storing KPIs in localStorage:", error);
    }
  };

  // ✅ Helper functions
  const checkKpiGoalAssociation = (kpiId, goalId) => {
    if (completeKpiData[kpiId] && completeKpiData[kpiId].goals) {
      return completeKpiData[kpiId].goals.data.some((goal) => goal.id === goalId);
    }
    const categoryId = kpiCategoryMap[kpiId];
    const mappingKey = `${categoryId}_${goalId}`;
    return categoryGoalMap[mappingKey] === goalId;
  };

  const handleUpdateSelections = (updates) => {
    if (updates.metrics) {
      setSelectedMetrics(updates.metrics);
    }
    if (updates.dimensions) {
      setSelectedDimensions(updates.dimensions);
    }
    if (updates.events) {
      setSelectedEvents(updates.events);
    }
    if (updates.eVars) {
      setSelectedEVars(updates.eVars);
    }
    if (updates.props) {
      setSelectedProps(updates.props);
    }
    if (updates.completeData) {
      setCompleteKpiData(updates.completeData);
    }
  };

  // ✅ Export function
  const handleExport = async () => {
    setIsExporting(true);
    try {
      const zipExporter = new ZipExporter();

      const excelBlob = await generateExcelFile(
        selectedGoals, selectedCategories, selectedKPIs,
        completeKpiData, categoryGoalMap, kpiCategoryMap,
        selectedEvents, selectedEVars
      );

      const documentGenerator = new ImplementationDocumentGenerator(
        project, selectedKPIs, completeKpiData
      );
      const docxBlob = await documentGenerator.generateDocument();
      const datalayerBlob = await documentGenerator.generateDatalayerDocument();

      const now = new Date();
      const formattedDate = `${now.getFullYear()}_${(now.getMonth() + 1).toString().padStart(2, '0')}_${now.getDate().toString().padStart(2, '0')}_${now.getHours().toString().padStart(2, '0')}_${now.getMinutes().toString().padStart(2, '0')}`;
      const baseFileName = `${project?.title?.replace(/\s+/g, "_") || "Project"}_${formattedDate}`;

      zipExporter.addExcelFile(`${baseFileName}_XDR.xlsx`, excelBlob);
      zipExporter.addDocxFile(`${baseFileName}_Adobe_Analytics_Tech_Spec.docx`, docxBlob);
      zipExporter.addDocxFile(`${baseFileName}_Datalayer.docx`, datalayerBlob);

      const zipBlob = await zipExporter.generateZip();
      ZipExporter.downloadBlob(zipBlob, `${baseFileName}_Export.zip`);

      setTimeout(() => setIsExporting(false), 500);
    } catch (error) {
      console.error("Error creating ZIP export:", error);
      addToast(`Failed to create ZIP export: ${error.message}`, "error", 5000);
      setIsExporting(false);
    }
  };

  // ✅ Reset function
  const handleReset = async () => {
    const confirmed = window.confirm(
      "Are you sure you want to reset this project? This will clear all selected data and mark the project as inactive."
    );
    if (!confirmed) return;

    setIsSaving(true);
    try {
      await resetProject(projectId);
      clearAllProjectData();

      setSelectedGoals([]);
      setSelectedCategories([]);
      setSelectedKPIs([]);
      setSelectedMetrics([]);
      setSelectedDimensions([]);
      setSelectedEvents([]);
      setSelectedEVars([]);
      setSelectedProps([]);
      setCompleteKpiData({});
      setCategoryGoalMap({});
      setKpiCategoryMap({});
      setMetricKpiMap({});
      setDimensionKpiMap({});

      addToast("Project has been reset successfully!", "success", 3000);
      if (showSummary) setShowSummary(false);
    } catch (error) {
      console.error("Error resetting project:", error);
      addToast(`Failed to reset project: ${error.message}`, "error", 5000);
    } finally {
      setIsSaving(false);
    }
  };

  // ✅ Save function
  const handleSaveAll = async () => {
    setIsSaving(true);

    try {
      // ✅ Helper function to check if an item is custom and should be excluded
      const isCustomItem = (item) => {
        // Get the ID to determine if this is a newly created item
        const id = item.metric_id || item.dimension_id || item.event_id || item.evar_id || item.property_id || item.id;

        // If the item has a numeric ID, it's either an existing item or an edited item - include it
        if (typeof id === 'number' || (typeof id === 'string' && !isNaN(parseInt(id)))) {
          return false; // Include all items with numeric IDs (existing or edited)
        }

        // If the item has a string ID with underscores (like "dim_1750273550342_yhw4j78cv"), 
        // it's a newly created custom item - exclude it
        if (typeof id === 'string' && id.includes('_')) {
          return true; // Exclude newly created custom items
        }

        // For all other cases, include the item
        return false;
      };

      // ✅ Helper function to ensure all IDs are integers
      const ensureIntegerId = (id) => {
        if (id === null || id === undefined) return null;
        const parsed = parseInt(id);
        return isNaN(parsed) ? null : parsed;
      };

      // ✅ Helper function to check if an item is an edited version of an existing item
      const isEditedItem = (item, originalData) => {
        const id = item.metric_id || item.dimension_id || item.event_id || item.evar_id || item.property_id || item.id;

        // If it has a numeric ID, it's likely an existing or edited item
        if (typeof id === 'number' || (typeof id === 'string' && !isNaN(parseInt(id)))) {
          return true;
        }

        // Check if this item exists in the original data (indicating it's an edited item)
        if (originalData) {
          const name = item.metric_name || item.dimension_name || item.event_name || item.evar_name || item.property_name || item.name;
          const existsInOriginal = originalData.some(originalItem => {
            const originalName = originalItem.metric_name || originalItem.dimension_name || originalItem.event_name || originalItem.evar_name || originalItem.property_name || originalItem.name;
            return originalName === name;
          });
          return existsInOriginal;
        }

        return false;
      };

      // ✅ Get the most up-to-date data from localStorage directly
      const storedCompleteData = localStorage.getItem("completeKpiData");
      const dataToUse = storedCompleteData ? JSON.parse(storedCompleteData) : completeKpiData;

      // Build the API payload structure to match the expected format
      const completeDetailsData = {
        project_title: project?.title || "",
        goals: selectedGoals.map((goal) => {
          const goalId = goal.id || goal.goal_id;

          // Get all categories for this goal - FIXED: Check both mapping keys
          const goalCategories = selectedCategories.filter(category => {
            const categoryId = category.kpi_category_id;
            const isAssociated = category.associated_goal_id === goalId;
            const isMapped = categoryGoalMap[categoryId] === goalId;
            const isComboMapped = categoryGoalMap[`${categoryId}_${goalId}`] === goalId;

            const result = isAssociated || isMapped || isComboMapped;
            return result;
          });

          // ✅ DEDUPLICATE categories by kpi_category_id to avoid duplicates
          const uniqueCategories = goalCategories.reduce((acc, category) => {
            const categoryId = category.kpi_category_id;
            if (!acc.find(cat => cat.kpi_category_id === categoryId)) {
              acc.push(category);
            }
            return acc;
          }, []);

          // Build kpi_categories array for this goal
          const kpi_categories = uniqueCategories.map(category => {
            const categoryId = category.kpi_category_id;

            // Get all KPIs for this category - FIXED: Better filtering logic with deduplication
            const categoryKPIs = selectedKPIs.filter(kpi => {
              const kpiCategoryId = kpi.kpi_category_id || kpiCategoryMap[kpi.kpi_id];
              const kpiGoalId = kpi.kpi_goal_id;

              // Check if KPI belongs to this category and goal
              const belongsToCategory = kpiCategoryId === categoryId;
              const belongsToGoal = kpiGoalId === goalId;

              const result = belongsToCategory && belongsToGoal;
              return result;
            });

            // ✅ DEDUPLICATE KPIs by kpi_id to avoid duplicates
            const uniqueCategoryKPIs = categoryKPIs.reduce((acc, kpi) => {
              if (!acc.find(existing => existing.kpi_id === kpi.kpi_id)) {
                acc.push(kpi);
              }
              return acc;
            }, []);

            // Build KPIs array with metrics and dimensions from completeKpiData
            const kpis = uniqueCategoryKPIs.map(kpi => {
              const kpiId = kpi.kpi_id || kpi.id;

              // ✅ Use the data we determined at the start (either localStorage or state)
              const kpiCompleteData = dataToUse[kpiId] || {};

              // ✅ Process metrics from completeKpiData
              const metrics = [];
              if (kpiCompleteData.metrics?.data && Array.isArray(kpiCompleteData.metrics.data)) {
                kpiCompleteData.metrics.data.forEach(metric => {
                  // ✅ FIXED: Handle both numeric IDs and custom items without IDs
                  const metricId = ensureIntegerId(metric.metric_id || metric.id);
                  const metricName = metric.metric_name || metric.name;

                  // ✅ Check if this is a valid custom item (has name but no ID)
                  const isCustomWithoutId = !metricId && metricName && metric.is_custom === true;

                  if (!metricId && !isCustomWithoutId) {
                    return;
                  }

                  // ✅ Include all items with numeric IDs (existing or edited)
                  // ✅ Include custom items without IDs (newly created by users)
                  // Only exclude newly created custom items with string IDs containing underscores
                  if (isCustomItem(metric)) {
                    return;
                  }

                  // ✅ FIXED: Declare events array at the beginning of metric processing
                  const events = [];

                  // ✅ Process events, filter out custom ones
                  if (metric.events?.data && Array.isArray(metric.events.data)) {
                    metric.events.data.forEach(event => {
                      const eventId = ensureIntegerId(event.event_id || event.id);
                      const eventName = event.event_name || event.name;

                      // ✅ FIXED: Include events with IDs OR events with names but no IDs
                      if ((eventId && !isCustomItem(event)) || (!eventId && eventName && !isCustomItem(event))) {
                        // Generate ID for events without one
                        const finalEventId = eventId || Math.abs(eventName.split('').reduce((hash, char) => {
                          return ((hash << 5) - hash + char.charCodeAt(0)) & 0xffffffff;
                        }, 0)) % 100000 + 30000;

                        events.push({
                          event_id: finalEventId,
                          event_name: eventName
                        });
                      }
                    });
                  } else if (Array.isArray(metric.events)) {
                    metric.events.forEach(event => {
                      const eventId = ensureIntegerId(event.event_id || event.id);
                      const eventName = event.event_name || event.name;

                      // ✅ FIXED: Include events with IDs OR events with names but no IDs
                      if ((eventId && !isCustomItem(event)) || (!eventId && eventName && !isCustomItem(event))) {
                        // Generate ID for events without one
                        const finalEventId = eventId || Math.abs(eventName.split('').reduce((hash, char) => {
                          return ((hash << 5) - hash + char.charCodeAt(0)) & 0xffffffff;
                        }, 0)) % 100000 + 30000;

                        events.push({
                          event_id: finalEventId,
                          event_name: eventName
                        });
                      }
                    });
                  }

                  // ✅ Add metric to array with integer ID or generated ID for custom items
                  const finalMetricId = metricId || Math.floor(Math.random() * 100000) + 10000; // Generate ID for custom items
                  metrics.push({
                    metric_id: finalMetricId,
                    metric_name: metricName,
                    events: events
                  });

                });
              }

              // ✅ Filter the metrics array to remove any that ended up empty
              const validMetrics = metrics.filter(metric => metric.metric_id && !isNaN(metric.metric_id));

              // ✅ Process dimensions from completeKpiData
              const dimensions = [];
              if (kpiCompleteData.dimensions?.data && Array.isArray(kpiCompleteData.dimensions.data)) {
                kpiCompleteData.dimensions.data.forEach(dimension => {
                  // ✅ FIXED: Handle both numeric IDs and custom items without IDs
                  const dimensionId = ensureIntegerId(dimension.dimension_id || dimension.id);
                  const dimensionName = dimension.dimension_name || dimension.name;

                  // ✅ Check if this is a valid custom item (has name but no ID)
                  const isCustomWithoutId = !dimensionId && dimensionName && dimension.is_custom === true;

                  if (!dimensionId && !isCustomWithoutId) {
                    return;
                  }

                  // ✅ Include all items with numeric IDs (existing or edited)
                  // ✅ Include custom items without IDs (newly created by users)
                  // Only exclude newly created custom items with string IDs containing underscores
                  if (isCustomItem(dimension)) {
                    return;
                  }

                  // ✅ Process eVars, filter out custom ones
                  const dimensionEVars = [];
                  if (dimension.evars?.data && Array.isArray(dimension.evars.data)) {
                    dimension.evars.data.forEach(evar => {
                      const evarId = ensureIntegerId(evar.evar_id || evar.id);
                      const evarName = evar.evar_name || evar.name;

                      // ✅ FIXED: Include eVars with IDs OR eVars with names but no IDs
                      if ((evarId && !isCustomItem(evar)) || (!evarId && evarName && !isCustomItem(evar))) {
                        // Generate ID for eVars without one
                        const finalEvarId = evarId || Math.abs(evarName.split('').reduce((hash, char) => {
                          return ((hash << 5) - hash + char.charCodeAt(0)) & 0xffffffff;
                        }, 0)) % 100000 + 40000;

                        dimensionEVars.push({
                          evar_id: finalEvarId,
                          evar_name: evarName
                        });
                      }
                    });
                  } else if (Array.isArray(dimension.evars)) {
                    dimension.evars.forEach(evar => {
                      const evarId = ensureIntegerId(evar.evar_id || evar.id);
                      const evarName = evar.evar_name || evar.name;

                      // ✅ FIXED: Include eVars with IDs OR eVars with names but no IDs
                      if ((evarId && !isCustomItem(evar)) || (!evarId && evarName && !isCustomItem(evar))) {
                        // Generate ID for eVars without one
                        const finalEvarId = evarId || Math.abs(evarName.split('').reduce((hash, char) => {
                          return ((hash << 5) - hash + char.charCodeAt(0)) & 0xffffffff;
                        }, 0)) % 100000 + 40000;

                        dimensionEVars.push({
                          evar_id: finalEvarId,
                          evar_name: evarName
                        });
                      }
                    });
                  }

                  // ✅ Process properties, filter out custom ones
                  const dimensionProps = [];
                  if (dimension.properties?.data && Array.isArray(dimension.properties.data)) {
                    dimension.properties.data.forEach(prop => {
                      const propId = ensureIntegerId(prop.property_id || prop.id);
                      if (propId && !isCustomItem(prop)) {
                        dimensionProps.push({
                          property_id: propId,
                          property_name: prop.property_name || prop.name
                        });
                      }
                    });
                  } else if (Array.isArray(dimension.properties)) {
                    dimension.properties.forEach(prop => {
                      const propId = ensureIntegerId(prop.property_id || prop.id);
                      if (propId && !isCustomItem(prop)) {
                        dimensionProps.push({
                          property_id: propId,
                          property_name: prop.property_name || prop.name
                        });
                      }
                    });
                  }

                  // ✅ Add dimension to array with integer ID or generated ID for custom items
                  const finalDimensionId = dimensionId || Math.floor(Math.random() * 100000) + 20000; // Generate ID for custom items
                  dimensions.push({
                    dimension_id: finalDimensionId,
                    dimension_name: dimensionName,
                    evars: dimensionEVars,
                    properties: dimensionProps
                  });
                });
              }

              // ✅ Filter the dimensions array to remove any that ended up empty
              const validDimensions = dimensions.filter(dimension => dimension.dimension_id && !isNaN(dimension.dimension_id));

              return {
                kpi_id: parseInt(kpiId),
                kpi_name: kpiCompleteData.kpi_name || kpi.kpi_name || kpi.name,
                metrics: validMetrics,
                dimensions: validDimensions
              };
            });

            return {
              kpi_category_id: parseInt(categoryId),
              kpi_category_name: category.kpi_category_name || category.name,
              kpis
            };
          });

          return {
            goal_id: parseInt(goalId),
            goal_name: goal.name || goal.goal_name,
            kpi_categories
          };
        })
      };


      // Make the API call
      await saveProjectCompleteDetails(projectId, completeDetailsData);
      addToast(`Project details saved successfully!`, "success", 3000);

    } catch (error) {

      addToast(`Failed to save project: ${error.message}`, "error", 5000);
    } finally {
      setIsSaving(false);
    }
  };

  // Helper function to remove empty fields
  const removeEmptyFields = (obj) => {
    if (Array.isArray(obj)) {
      return obj.filter(item => item != null).map(removeEmptyFields);
    } else if (obj !== null && typeof obj === 'object') {
      const cleaned = {};
      Object.keys(obj).forEach(key => {
        const value = removeEmptyFields(obj[key]);
        if (value != null && (!Array.isArray(value) || value.length > 0)) {
          cleaned[key] = value;
        }
      });
      return cleaned;
    }
    return obj;
  };

  // ✅ Toggle summary - FIXED VERSION
  const toggleSummary = async () => {
    if (!showSummary) {
      if (project?.has_details) {
        setIsLoadingCompleteDetails(true);
        try {
          const completeDetails = await fetchProjectCompleteDetails(projectId);
          if (completeDetails && completeDetails.details) {
            const processedData = processCompleteDetails(completeDetails);

            console.log('🔄 Processing complete details and merging with current selections...');
            console.log('📊 Raw processed data:', processedData);

            // ✅ Get current selected data
            console.log('📋 Current selected goals:', selectedGoals);
            console.log('📋 Current selected categories:', selectedCategories);
            console.log('📋 Current selected KPIs:', selectedKPIs);
            console.log('📋 Current selected metrics:', selectedMetrics);
            console.log('📋 Current selected dimensions:', selectedDimensions);
            console.log('📋 Current complete KPI data:', completeKpiData);

            // ✅ Merge goals: Combine processed data with current selections
            const mergedGoals = mergeGoals(processedData.goals, selectedGoals);
            console.log('🎯 Merged goals:', mergedGoals);
            setSelectedGoals(mergedGoals);

            // ✅ Merge categories: Combine processed data with current selections
            const mergedCategories = mergeCategories(processedData.categories, selectedCategories);
            console.log('📂 Merged categories:', mergedCategories);
            setSelectedCategories(mergedCategories);

            // ✅ Merge KPIs: Combine processed data with current selections
            const mergedKPIs = mergeKPIs(processedData.kpis, selectedKPIs);
            console.log('📈 Merged KPIs:', mergedKPIs);
            setSelectedKPIs(mergedKPIs);

            // ✅ Merge metrics and dimensions from complete data
            const mergedCompleteData = mergeCompleteData(processedData.completeData, completeKpiData);
            console.log('📋 Merged complete data:', mergedCompleteData);
            setCompleteKpiData(mergedCompleteData);

            // ✅ Extract and merge metrics from complete data
            const mergedMetrics = extractAndMergeMetrics(mergedCompleteData, selectedMetrics);
            console.log('📏 Merged metrics:', mergedMetrics);
            setSelectedMetrics(mergedMetrics);

            // ✅ Extract and merge dimensions from complete data
            const mergedDimensions = extractAndMergeDimensions(mergedCompleteData, selectedDimensions);
            console.log('📐 Merged dimensions:', mergedDimensions);
            setSelectedDimensions(mergedDimensions);

            // ✅ Update mappings
            console.log('🔗 Setting mappings...');
            if (processedData.mappings?.categoryGoalMapping) {
              setCategoryGoalMap(processedData.mappings.categoryGoalMapping);
            }
            if (processedData.mappings?.kpiCategoryMapping) {
              setKpiCategoryMap(processedData.mappings.kpiCategoryMapping);
            }
            if (processedData.mappings?.metricKpiMapping) {
              setMetricKpiMap(processedData.mappings.metricKpiMapping);
            }
            if (processedData.mappings?.dimensionKpiMapping) {
              setDimensionKpiMap(processedData.mappings.dimensionKpiMapping);
            }

            // ✅ Store merged data in localStorage
            try {
              localStorage.setItem("selectedGoals", JSON.stringify(mergedGoals));
              localStorage.setItem("selectedCategories", JSON.stringify(mergedCategories));
              localStorage.setItem("selectedKPIs", JSON.stringify(mergedKPIs));
              localStorage.setItem("selectedMetrics", JSON.stringify(mergedMetrics));
              localStorage.setItem("selectedDimensions", JSON.stringify(mergedDimensions));
              localStorage.setItem("completeKpiData", JSON.stringify(mergedCompleteData));
              console.log('💾 Merged data stored in localStorage successfully');
            } catch (error) {
              console.error("❌ Error storing merged data in localStorage:", error);
            }

            console.log('✅ All state updates and merges completed successfully');

            setTimeout(() => {
              setShowSummary(true);
              console.log('🎉 Switching to summary view');
              addToast("Project details loaded and merged successfully!", "success", 3000);
            }, 100);
          } else {
            console.log('⚠️ No complete details found, proceeding with normal flow');
            proceedWithNormalFlow();
          }
        } catch (error) {
          console.error('❌ Error loading project details:', error);
          addToast("Failed to load project details. Please try again.", "error", 5000);
          proceedWithNormalFlow();
        } finally {
          setIsLoadingCompleteDetails(false);
          console.log('🔄 Loading state reset');
        }
      } else {
        console.log('📝 No saved details found, proceeding with normal flow');
        proceedWithNormalFlow();
      }
    } else {
      console.log('⬅️ Going back to selection view');
      setShowSummary(false);
    }
  };

  // ✅ Helper functions for merging data

  const mergeGoals = (processedGoals, currentGoals) => {
    if (!processedGoals || processedGoals.length === 0) {
      return currentGoals;
    }
    if (!currentGoals || currentGoals.length === 0) {
      return processedGoals;
    }

    // Create a map of current goals by ID
    const currentGoalsMap = new Map(currentGoals.map(goal => [goal.id, goal]));

    // Merge processed goals with current goals
    const mergedGoals = processedGoals.map(processedGoal => {
      const currentGoal = currentGoalsMap.get(processedGoal.id);
      if (currentGoal) {
        // If goal exists in current selection, merge properties
        return {
          ...processedGoal,
          ...currentGoal,
          // Preserve any custom properties from current selection
          isSelected: true
        };
      }
      return processedGoal;
    });

    // Add any current goals that aren't in processed data
    processedGoals.forEach(processedGoal => {
      currentGoalsMap.delete(processedGoal.id);
    });

    // Add remaining current goals
    currentGoalsMap.forEach(currentGoal => {
      mergedGoals.push(currentGoal);
    });

    return mergedGoals;
  };

  const mergeCategories = (processedCategories, currentCategories) => {
    if (!processedCategories || processedCategories.length === 0) {
      return currentCategories;
    }
    if (!currentCategories || currentCategories.length === 0) {
      return processedCategories;
    }

    // Create a map of current categories by unique identifier
    const currentCategoriesMap = new Map(
      currentCategories.map(category => [
        category.unique_id || `${category.kpi_category_id}_${category.associated_goal_id}`,
        category
      ])
    );

    // Merge processed categories with current categories
    const mergedCategories = processedCategories.map(processedCategory => {
      const categoryKey = processedCategory.unique_id || `${processedCategory.kpi_category_id}_${processedCategory.associated_goal_id}`;
      const currentCategory = currentCategoriesMap.get(categoryKey);
      if (currentCategory) {
        return {
          ...processedCategory,
          ...currentCategory,
          isSelected: true
        };
      }
      return processedCategory;
    });

    // Add any current categories that aren't in processed data
    processedCategories.forEach(processedCategory => {
      const categoryKey = processedCategory.unique_id || `${processedCategory.kpi_category_id}_${processedCategory.associated_goal_id}`;
      currentCategoriesMap.delete(categoryKey);
    });

    currentCategoriesMap.forEach(currentCategory => {
      mergedCategories.push(currentCategory);
    });

    return mergedCategories;
  };

  const mergeKPIs = (processedKPIs, currentKPIs) => {
    if (!processedKPIs || processedKPIs.length === 0) {
      return currentKPIs;
    }
    if (!currentKPIs || currentKPIs.length === 0) {
      return processedKPIs;
    }

    // Create a map of current KPIs by ID
    const currentKPIsMap = new Map(currentKPIs.map(kpi => [kpi.kpi_id, kpi]));

    // Merge processed KPIs with current KPIs
    const mergedKPIs = processedKPIs.map(processedKPI => {
      const currentKPI = currentKPIsMap.get(processedKPI.kpi_id);
      if (currentKPI) {
        return {
          ...processedKPI,
          ...currentKPI,
          isSelected: true
        };
      }
      return processedKPI;
    });

    // Add any current KPIs that aren't in processed data
    processedKPIs.forEach(processedKPI => {
      currentKPIsMap.delete(processedKPI.kpi_id);
    });

    currentKPIsMap.forEach(currentKPI => {
      mergedKPIs.push(currentKPI);
    });

    return mergedKPIs;
  };

  const mergeCompleteData = (processedCompleteData, currentCompleteData) => {
    if (!processedCompleteData || Object.keys(processedCompleteData).length === 0) {
      return currentCompleteData;
    }
    if (!currentCompleteData || Object.keys(currentCompleteData).length === 0) {
      return processedCompleteData;
    }

    const mergedData = { ...processedCompleteData };

    // Merge each KPI's data
    Object.keys(currentCompleteData).forEach(kpiId => {
      if (mergedData[kpiId]) {
        // Merge metrics
        if (currentCompleteData[kpiId].metrics && mergedData[kpiId].metrics) {
          const currentMetrics = currentCompleteData[kpiId].metrics.data || currentCompleteData[kpiId].metrics;
          const processedMetrics = mergedData[kpiId].metrics.data || mergedData[kpiId].metrics;
          mergedData[kpiId].metrics = {
            data: mergeMetricsData(processedMetrics, currentMetrics)
          };
        }

        // Merge dimensions
        if (currentCompleteData[kpiId].dimensions && mergedData[kpiId].dimensions) {
          const currentDimensions = currentCompleteData[kpiId].dimensions.data || currentCompleteData[kpiId].dimensions;
          const processedDimensions = mergedData[kpiId].dimensions.data || mergedData[kpiId].dimensions;
          mergedData[kpiId].dimensions = {
            data: mergeDimensionsData(processedDimensions, currentDimensions)
          };
        }
      } else {
        // Add KPI data that exists only in current selection
        mergedData[kpiId] = currentCompleteData[kpiId];
      }
    });

    return mergedData;
  };

  const mergeMetricsData = (processedMetrics, currentMetrics) => {
    if (!processedMetrics || processedMetrics.length === 0) return currentMetrics;
    if (!currentMetrics || currentMetrics.length === 0) return processedMetrics;

    const currentMetricsMap = new Map(currentMetrics.map(metric => [metric.metric_id, metric]));
    const mergedMetrics = [...processedMetrics];

    currentMetricsMap.forEach(currentMetric => {
      const exists = mergedMetrics.some(metric => metric.metric_id === currentMetric.metric_id);
      if (!exists) {
        mergedMetrics.push(currentMetric);
      }
    });

    return mergedMetrics;
  };

  const mergeDimensionsData = (processedDimensions, currentDimensions) => {
    if (!processedDimensions || processedDimensions.length === 0) return currentDimensions;
    if (!currentDimensions || currentDimensions.length === 0) return processedDimensions;

    const currentDimensionsMap = new Map(currentDimensions.map(dimension => [dimension.dimension_id, dimension]));
    const mergedDimensions = [...processedDimensions];

    currentDimensionsMap.forEach(currentDimension => {
      const exists = mergedDimensions.some(dimension => dimension.dimension_id === currentDimension.dimension_id);
      if (!exists) {
        mergedDimensions.push(currentDimension);
      }
    });

    return mergedDimensions;
  };

  const extractAndMergeMetrics = (completeData, currentMetrics) => {
    const extractedMetrics = [];

    // Extract metrics from complete data
    Object.values(completeData).forEach(kpiData => {
      if (kpiData.metrics && kpiData.metrics.data) {
        extractedMetrics.push(...kpiData.metrics.data);
      }
    });

    // Merge with current metrics
    if (!currentMetrics || currentMetrics.length === 0) {
      return extractedMetrics;
    }

    const currentMetricsMap = new Map(currentMetrics.map(metric => [metric.metric_id, metric]));
    const mergedMetrics = [...extractedMetrics];

    currentMetricsMap.forEach(currentMetric => {
      const exists = mergedMetrics.some(metric => metric.metric_id === currentMetric.metric_id);
      if (!exists) {
        mergedMetrics.push(currentMetric);
      }
    });

    return mergedMetrics;
  };

  const extractAndMergeDimensions = (completeData, currentDimensions) => {
    const extractedDimensions = [];

    // Extract dimensions from complete data
    Object.values(completeData).forEach(kpiData => {
      if (kpiData.dimensions && kpiData.dimensions.data) {
        extractedDimensions.push(...kpiData.dimensions.data);
      }
    });

    // Merge with current dimensions
    if (!currentDimensions || currentDimensions.length === 0) {
      return extractedDimensions;
    }

    const currentDimensionsMap = new Map(currentDimensions.map(dimension => [dimension.dimension_id, dimension]));
    const mergedDimensions = [...extractedDimensions];

    currentDimensionsMap.forEach(currentDimension => {
      const exists = mergedDimensions.some(dimension => dimension.dimension_id === currentDimension.dimension_id);
      if (!exists) {
        mergedDimensions.push(currentDimension);
      }
    });

    return mergedDimensions;
  };

  const proceedWithNormalFlow = () => {
    if (kpis.length === 0) {
      addToast(
        "No KPIs are available. Please ensure you have selected goals and KPI categories first.",
        "error",
        5000
      );
      return;
    }

    if (!areAllKPIsSelected()) {
      const message =
        selectedKPIs.length === 0
          ? `Select all ${kpis.length} KPI to continue`
          : `Select all KPI to continue - (${selectedKPIs.length}/${kpis.length} selected)`;
      addToast(message, "error", 5000);
      return;
    }

    const validationErrors = validateSelections(
      selectedGoals,
      selectedCategories,
      selectedKPIs,
      selectedMetrics,
      selectedDimensions
    );

    if (validationErrors.length > 0) {
      validationErrors.forEach((error, index) => {
        setTimeout(() => {
          addToast(error, "warning", 5000);
        }, index * 200);
      });
      return;
    }

    setShowSummary(true);
  };

  const handleBack = () => {
    navigate({ to: "/projects" });
  };

  // ✅ Loading and error checks
  if (isLoadingProjects) {
    return (
      <div className="p-6">
        <div className="flex items-center justify-center h-64">
          <p className="text-gray-500">Loading project details...</p>
        </div>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="p-6">
        <div className="flex items-center justify-center h-64">
          <p className="text-red-500">Project not found</p>
        </div>
      </div>
    );
  }

  // ✅ Selection state checks
  const allMetricsSelected = metrics.length > 0 && selectedMetrics.length === metrics.length;
  const allDimensionsSelected = dimensions.length > 0 && selectedDimensions.length === dimensions.length;
  const allKPIsSelected = kpis.length > 0 && selectedKPIs.length === kpis.length;
  const hasSelections = selectedGoals.length > 0 && selectedCategories.length > 0 && allKPIsSelected;
  const showKpiCategories = selectedGoals.length > 0;
  const showKpis = showKpiCategories && selectedCategories.length > 0;
  const showMetricsAndDimensions = showKpis && selectedKPIs.length > 0;

  // ✅ Show summary view
  if (showSummary) {
    return (
      <SelectionSummary
        goals={selectedGoals}
        categories={selectedCategories}
        kpis={selectedKPIs}
        metrics={selectedMetrics}
        dimensions={selectedDimensions}
        events={selectedEvents}
        eVars={selectedEVars}
        props={selectedProps}
        onExport={handleExport}
        isExporting={isExporting}
        onSaveAll={handleSaveAll}
        isSaving={isSaving}
        setIsSaving={setIsSaving}
        projectTitle={project.title}
        projectId={projectId}
        onBack={toggleSummary}
        onUpdateSelections={handleUpdateSelections}
        completeData={completeKpiData}
        onReset={handleReset}
        categoryGoalMap={categoryGoalMap}
        kpiCategoryMap={kpiCategoryMap}
        selectedGoals={selectedGoals}
        addToast={addToast}
        navigate={navigate}
        metricKpiMap={metricKpiMap}
        dimensionKpiMap={dimensionKpiMap}
        toasts={toasts}
        removeToast={removeToast}
      />
    );
  }

  // ✅ Main component JSX
  return (
    <div className="p-6">
      {/* Header with back button and project info */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center">
          <button onClick={handleBack} className="mr-4 text-gray-500 hover:text-gray-700">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-5 w-5"
              viewBox="0 0 20 20"
              fill="currentColor"
            >
              <path
                fillRule="evenodd"
                d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z"
                clipRule="evenodd"
              />
            </svg>
          </button>
          <div>
            <h1 className="text-2xl font-bold">{project?.title || "Project Details"}</h1>
            <p className="text-gray-600">{project?.description}</p>
            <div className="flex space-x-2 mt-1">
              <span className="bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded">
                {project?.project_platform}
              </span>
              <span className="bg-purple-100 text-purple-800 text-xs px-2 py-1 rounded">
                {project?.project_industry}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Selection Form */}
      <div className="bg-white p-6 rounded-md shadow-sm mb-6 flex flex-col h-[75vh]">
        {noIndustryId || goals.length === 0 ? (
          <div className="flex flex-1 items-center justify-center h-full">
            <p className="text-gray-500 text-sm italic">
              No Goal Mapping is available for this project
            </p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between border-b pb-4 mb-6">
              <h2 className="text-sm font-bold">Select KPIs and metrics</h2>
              <button
                onClick={toggleSummary}
                disabled={isLoadingCompleteDetails}
                className={`bg-black text-sm text-white py-2 px-3 rounded-md hover:bg-gray-800 transition-colors ${isLoadingCompleteDetails ? 'opacity-50 cursor-not-allowed' : ''
                  }`}
              >
                {isLoadingCompleteDetails ? "Loading..." : showSummary ? "Back" : "Preview"}
              </button>
            </div>

            {/* Grid layout for selection columns */}
            <div className="grid grid-cols-1 md:grid-cols-5 gap-4 flex-1 min-h-0">
              {/* Goal Selection */}
              <div className="md:col-span-1 border-r pr-4 flex flex-col overflow-hidden">
                <h3 className="font-medium mb-2 flex-none">Goal</h3>
                {isLoadingGoals ? (
                  <p className="text-gray-500 text-sm">Loading goals...</p>
                ) : (
                  <div className="flex-1 overflow-y-auto cst-scroll-thin">
                    <div className="space-y-2 py-1">
                      {goals.map((goal) => {
                        const isSelected = selectedGoals.some((g) => g.id === goal.id);
                        return (
                          <div
                            key={goal.id}
                            data-id={goal.id}
                            className={`flex items-start ${getLeftBorderClass(
                              goal.id,
                              "goal",
                              null,
                              goalColorMap,
                              categoryGoalMap,
                              kpiCategoryMap,
                              metricKpiMap,
                              dimensionKpiMap
                            )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
                          >
                            <input
                              type="checkbox"
                              id={`goal-${goal.id}`}
                              checked={isSelected}
                              onChange={() => handleGoalToggle(goal)}
                              className="mt-[2px] mr-2"
                            />
                            <label htmlFor={`goal-${goal.id}`} className="cursor-pointer text-xs">
                              {goal.name}
                            </label>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* KPI Category Selection */}
              {showKpiCategories && (
                <div className="md:col-span-1 border-r pr-4 flex flex-col overflow-hidden">
                  <h3 className="font-medium mb-2 flex-none">KPI Category</h3>
                  {isLoadingCategories ? (
                    <p className="text-gray-500 text-sm">Loading categories...</p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {goals.map((goal) => (
                          <React.Fragment key={`goal-category-group-${goal.id}`}>
                            {kpiCategories
                              .filter((category) => category.associated_goal_id === goal.id)
                              .map((category) => {
                                const categoryIdentifier = category.unique_id || category.kpi_category_id;
                                const isSelected = selectedCategories.some((c) => {
                                  const cIdentifier = c.unique_id || c.kpi_category_id;
                                  return cIdentifier === categoryIdentifier;
                                });
                                return (
                                  <div
                                    key={`${categoryIdentifier}-${goal.id}`}
                                    data-id={category.kpi_category_id}
                                    className={`flex items-start ${getLeftBorderClass(
                                      category.kpi_category_id,
                                      "category",
                                      goal.id,
                                      goalColorMap,
                                      categoryGoalMap,
                                      kpiCategoryMap,
                                      metricKpiMap,
                                      dimensionKpiMap
                                    )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
                                  >
                                    <input
                                      type="checkbox"
                                      id={`category-${categoryIdentifier}-${goal.id}`}
                                      checked={isSelected}
                                      onChange={() => handleCategoryToggle(category)}
                                      className="mt-[2px] mr-2"
                                    />
                                    <label
                                      htmlFor={`category-${categoryIdentifier}-${goal.id}`}
                                      className="cursor-pointer text-xs"
                                    >
                                      <div>{category.kpi_category_name}</div>
                                      <div className="text-xs text-gray-500 mt-1">
                                        Goal: {goal.name || goal.goal_name}
                                      </div>
                                    </label>
                                  </div>
                                );
                              })}
                          </React.Fragment>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* KPI Selection */}
              {showKpis && (
                <div className="md:col-span-1 border-r pr-4 flex flex-col overflow-hidden">
                  <div className="flex items-center justify-between mb-2 flex-none">
                    <h3 className="font-medium">KPI</h3>
                  </div>
                  {isLoadingKpis ? (
                    <p className="text-gray-500 text-sm">Loading KPIs...</p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {kpis.map((kpi) => {
                          const isSelected = selectedKPIs.some(
                            (selectedKpi) => selectedKpi.kpi_id === kpi.kpi_id
                          );

                          const goalIdForColor = kpi.kpi_goal_id;
                          return (
                            <div
                              key={kpi.kpi_id}
                              data-id={kpi.kpi_id}
                              className={`flex items-start ${getLeftBorderClass(
                                kpi.kpi_id,
                                "kpi",
                                goalIdForColor,
                                goalColorMap,
                                categoryGoalMap,
                                kpiCategoryMap,
                                metricKpiMap,
                                dimensionKpiMap
                              )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
                            >
                              <input
                                type="checkbox"
                                id={`kpi-${kpi.kpi_id}`}
                                checked={isSelected}
                                onChange={() => handleKPIToggle(kpi)}
                                className="mt-[2px] mr-2"
                              />
                              <label htmlFor={`kpi-${kpi.kpi_id}`} className="cursor-pointer text-xs">
                                {kpi.kpi_name}
                              </label>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Metrics Column */}
              {showMetricsAndDimensions && (
                <div className="md:col-span-1 border-r pr-4 flex flex-col min-h-0">
                  <div className="flex items-center justify-between mb-2 flex-none">
                    <h3 className="font-medium">Metrics</h3>
                  </div>
                  {isLoadingMetricsAndDimensions ? (
                    <p className="text-gray-500 text-sm">Loading metrics...</p>
                  ) : metrics.length === 0 ? (
                    <p className="text-gray-500 text-sm">No metrics available</p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {metrics.map((metric) => {
                          const kpiId = metricKpiMap[metric.metric_id];
                          let goalIdForColor = null;
                          if (kpiId) {
                            const kpiObj = selectedKPIs.find((k) => k.kpi_id === kpiId);
                            if (kpiObj && kpiObj.kpi_goal_id) {
                              goalIdForColor = kpiObj.kpi_goal_id;
                            } else {
                              const categoryId = kpiCategoryMap[kpiId];
                              if (categoryId) {
                                goalIdForColor = categoryGoalMap[categoryId];
                              }
                            }
                          }
                          return (
                            <div
                              key={metric.metric_id}
                              data-id={metric.metric_id}
                              className={`flex items-start ${getLeftBorderClass(
                                metric.metric_id,
                                "metric",
                                goalIdForColor,
                                goalColorMap,
                                categoryGoalMap,
                                kpiCategoryMap,
                                metricKpiMap,
                                dimensionKpiMap
                              )} rounded-r-md my-1 transition-colors duration-150 p-2`}
                            >
                              <label
                                htmlFor={`metric-${metric.metric_id || metric.metric_name}`}
                                className="cursor-pointer text-xs"
                              >
                                {metric.metric_name}
                              </label>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Dimensions Column */}
              {showMetricsAndDimensions && (
                <div className="md:col-span-1 flex flex-col min-h-0">
                  <div className="flex items-center justify-between mb-2 flex-none">
                    <h3 className="font-medium">Dimensions</h3>
                  </div>
                  {isLoadingMetricsAndDimensions ? (
                    <p className="text-gray-500 text-sm">Loading dimensions...</p>
                  ) : dimensions.length === 0 ? (
                    <p className="text-gray-500 text-sm">No dimensions available</p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {dimensions.map((dimension) => {
                          const kpiId = dimensionKpiMap[dimension.dimension_id];
                          let goalIdForColor = null;
                          if (kpiId) {
                            const kpiObj = selectedKPIs.find((k) => k.kpi_id === kpiId);
                            if (kpiObj && kpiObj.kpi_goal_id) {
                              goalIdForColor = kpiObj.kpi_goal_id;
                            } else {
                              const categoryId = kpiCategoryMap[kpiId];
                              if (categoryId) {
                                goalIdForColor = categoryGoalMap[categoryId];
                              }
                            }
                          }
                          return (
                            <div
                              key={dimension.dimension_id}
                              data-id={dimension.dimension_id}
                              className={`flex items-start ${getLeftBorderClass(
                                dimension.dimension_id,
                                "dimension",
                                goalIdForColor,
                                goalColorMap,
                                categoryGoalMap,
                                kpiCategoryMap,
                                metricKpiMap,
                                dimensionKpiMap
                              )} rounded-r-md my-1 transition-colors duration-150 p-2`}
                            >
                              <label
                                htmlFor={`dimension-${dimension.dimension_id || dimension.dimension_name}`}
                                className="cursor-pointer text-xs"
                              >
                                {dimension.dimension_name}
                              </label>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>

      <ToastContainer toasts={toasts} removeToast={removeToast} />
      <style dangerouslySetInnerHTML={{ __html: toastStyles }} />
    </div>
  );
};

export default ProjectDetailsScreen;