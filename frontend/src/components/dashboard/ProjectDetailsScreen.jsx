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
        console.log("Details", details);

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
                    // ✅ ADD KPIs to the selection list
                    const kpiWithDetails = {
                      kpi_id: kpi.kpi_id,
                      kpi_name: kpi.kpi_name,
                      name: kpi.kpi_name,
                      kpi_category_id: category.kpi_category_id,
                      kpi_goal_id: goal.goal_id,
                    };
                    allKPIs.push(kpiWithDetails);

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

          console.log("✅ Processed KPIs:", allKPIs);
          console.log("✅ Selected KPIs after processing:", allKPIs.length);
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
      const storedCompleteData = getAllStoredProjectData().completeKpiData;

      const completeDetailsData = {
        project_title: project?.title || "",
        goals: selectedGoals.map((goal) => ({
          goal_id: goal.id,
          goal_name: goal.name || goal.goal_name || "",
          kpi_categories: selectedCategories
            .filter((category) => {
              const categoryGoalId = categoryGoalMap[category.kpi_category_id];
              return categoryGoalId === goal.id;
            })
            .map((category) => ({
              kpi_category_id: category.kpi_category_id,
              kpi_category_name: category.kpi_category_name,
              kpis: selectedKPIs
                .filter((kpi) => {
                  const kpiCategoryId = kpiCategoryMap[kpi.kpi_id];
                  return kpiCategoryId === category.kpi_category_id;
                })
                .map((kpi) => ({
                  kpi_id: kpi.kpi_id,
                  kpi_name: kpi.kpi_name,
                  metrics: selectedMetrics
                    .filter((metric) => {
                      const metricKpiId = metricKpiMap[metric.metric_id];
                      return metricKpiId === kpi.kpi_id;
                    })
                    .map((metric) => ({
                      metric_id: metric.metric_id,
                      metric_name: metric.metric_name,
                      events: metric.events || [],
                    })),
                  dimensions: selectedDimensions
                    .filter((dimension) => {
                      const dimensionKpiId = dimensionKpiMap[dimension.dimension_id];
                      return dimensionKpiId === kpi.kpi_id;
                    })
                    .map((dimension) => ({
                      dimension_id: dimension.dimension_id,
                      dimension_name: dimension.dimension_name,
                      evars: dimension.evars || [],
                      properties: dimension.properties || [],
                    })),
                })),
            })),
        })),
      };

      console.log("Sending data to API:", JSON.stringify(completeDetailsData, null, 2));

      await saveProjectCompleteDetails(projectId, completeDetailsData);
      addToast(`Project details saved successfully!`, "success", 3000);
    } catch (error) {
      console.error("Error saving project details:", error);
      addToast(`Failed to save project details: ${error.message}`, "error", 5000);
    } finally {
      setIsSaving(false);
    }
  };

  // ✅ Toggle summary
  // ✅ Toggle summary - FIXED VERSION
  const toggleSummary = async () => {
    if (!showSummary) {
      if (project?.has_details) {
        setIsLoadingCompleteDetails(true);
        try {
          const completeDetails = await fetchProjectCompleteDetails(projectId);
          if (completeDetails && completeDetails.details) {
            const processedData = processCompleteDetails(completeDetails);

            // ✅ Set all states including KPIs with proper structure
            setSelectedGoals(processedData.goals);
            setSelectedCategories(processedData.categories);

            // ✅ Ensure KPIs are properly structured and selected
            if (processedData.kpis && processedData.kpis.length > 0) {
              setSelectedKPIs(processedData.kpis);

              // Store in localStorage to persist the selection
              try {
                localStorage.setItem("selectedKPIs", JSON.stringify(processedData.kpis));
                console.log("✅ KPIs stored in localStorage:", processedData.kpis.length);
              } catch (error) {
                console.error("Error storing KPIs in localStorage:", error);
              }
            }

            // Set other mappings and data
            if (processedData.categoryGoalMap) {
              setCategoryGoalMap(processedData.categoryGoalMap);
            }
            if (processedData.kpiCategoryMap) {
              setKpiCategoryMap(processedData.kpiCategoryMap);
            }
            if (processedData.metricKpiMap) {
              setMetricKpiMap(processedData.metricKpiMap);
            }
            if (processedData.dimensionKpiMap) {
              setDimensionKpiMap(processedData.dimensionKpiMap);
            }
            if (processedData.completeKpiData) {
              setCompleteKpiData(processedData.completeKpiData);
            }

            setTimeout(() => {
              setShowSummary(true);
              addToast("Project details loaded successfully!", "success", 3000);
            }, 100);
          } else {
            proceedWithNormalFlow();
          }
        } catch (error) {
          console.error("Error fetching complete details:", error);
          addToast("Failed to load project details. Please try again.", "error", 5000);
          proceedWithNormalFlow();
        } finally {
          setIsLoadingCompleteDetails(false);
        }
      } else {
        proceedWithNormalFlow();
      }
    } else {
      setShowSummary(false);
    }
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