"use client";
import React, { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate, useLocation } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { fetchProjects } from "../../api/projectsApi";
import { projectDetailsRoute } from "../../routes/routes";
import JSZip from "jszip";
import { utils as XLSXUtils, write as XLSXWrite } from "xlsx";
import { Document, Packer, Paragraph, TextRun } from "docx";
import ConfirmationDialog from "../common/ConfirmationDialog";
import useToast from "../../hooks/useToast";
import ToastContainer from "../common/ToastContainer";
const API_BASE_URL = import.meta.env.VITE_API_URL; // Added API base URL from .env

// API functions for KPI-related datas
// Replace the fetchGoals function with this updated version that uses industry_id
const fetchGoals = async (industryId) => {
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

const fetchKpiCategoriesByGoal = async (goalIds) => {
  try {
    // Ensure goalIds is an array
    const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds];
    // Filter out any undefined or null values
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
    // Transform the new response format to array format with proper goal mapping
    const allCategories = [];
    const categoryToGoalMapping = {};
    const processedCategories = new Set(); // Track unique categories
    if (data && data.goals) {
      // Iterate through each goal in the response
      Object.entries(data.goals).forEach(([goalIdStr, goalData]) => {
        const goalId = Number.parseInt(goalIdStr);
        if (goalData.kpi_categories && Array.isArray(goalData.kpi_categories)) {
          goalData.kpi_categories.forEach((category, index) => {
            const categoryKey = `${category.kpi_category_id}_${goalId}`; // Create unique key
            // Check if we've already processed this exact category-goal combination
            if (!processedCategories.has(categoryKey)) {
              processedCategories.add(categoryKey);
              // Create a unique category object for each goal-category combination
              const uniqueCategory = {
                ...category,
                // Add a unique identifier that combines category ID and goal ID
                unique_id: categoryKey,
                associated_goal_id: goalId, // Store which goal this category belongs to
                display_name: `${category.kpi_category_name} (Goal: ${goalData.goal_name || goalId
                  })`,
              };
              allCategories.push(uniqueCategory);
            } else {
            }
            // Map this category to its parent goal
            if (category.kpi_category_id) {
              const mappingKey = `${category.kpi_category_id}_${goalId}`;
              categoryToGoalMapping[mappingKey] = goalId;
              // Also keep the original mapping for backward compatibility
              // But only if it doesn't exist yet (first occurrence wins)
              if (!categoryToGoalMapping[category.kpi_category_id]) {
                categoryToGoalMapping[category.kpi_category_id] = goalId;
              } else {
              }
            }
          });
        } else {
        }
      });
    } else {
    }
    // Return both categories and their goal mapping
    return {
      categories: allCategories,
      categoryGoalMap: categoryToGoalMapping,
    };
  } catch (error) {
    console.error(`Error fetching KPI categories for goals:`, error);
    return { categories: [], categoryGoalMap: {} };
  }
};

const fetchProjectCompleteDetails = async (projectId) => {
  try {
    const response = await fetch(
      `${API_BASE_URL}/projects/${projectId}/complete-details`
    );
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }

    return data;
  } catch (error) {
    console.error("Error fetching project complete details:", error);
    throw error;
  }
};

const fetchKpisByCategory = async (categoryIds, goalIds) => {
  try {
    // Convert single IDs to arrays if needed
    const categoryIdsArray = Array.isArray(categoryIds)
      ? categoryIds
      : [categoryIds];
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
    // Return the data array directly
    return data.data || [];
  } catch (error) {
    console.error(
      `Error fetching KPIs for categories ${categoryIds} and goals ${goalIds}:`,
      error
    );
    return [];
  }
};
const fetchKpiRelationships = async (kpiIds) => {
  try {
    // Convert single ID to array if needed
    const kpiIdsArray = Array.isArray(kpiIds) ? kpiIds : [kpiIds];
    // Filter out any undefined or null values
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
      // Iterate through each KPI ID in the response data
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
    // Convert maps to arrays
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
const saveProjectCompleteDetails = async (projectId, completeDetailsData) => {
  try {
    const response = await fetch(
      `${API_BASE_URL}/projects/${projectId}/complete-details`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(completeDetailsData),
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    return data;
  } catch (error) {
    console.error(`Error saving project complete details:`, error);
    throw error;
  }
};
const resetProject = async (projectId) => {
  try {
    const response = await fetch(
      `${API_BASE_URL}/projects/${projectId}/status`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          is_active: false,
        }),
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    return data;
  } catch (error) {
    console.error(`Error resetting project:`, error);
    throw error;
  }
};
const SearchableDropdown = ({
  value,
  onChange,
  options = [],
  selectedItems = [],
  placeholder = "Select option",
  allowClear = true,
  className = "",
  disabled = false,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [showConfirmation, setShowConfirmation] = useState(false);
  const [pendingSelection, setPendingSelection] = useState(null);
  const dropdownRef = useRef(null);
  const searchInputRef = useRef(null);
  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
        setSearchTerm("");
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);
  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      setTimeout(() => {
        searchInputRef.current.focus();
      }, 100);
    }
  }, [isOpen]);


  // Filter options based on search term - removed the alreadySelected filter
  const filteredOptions = options.filter((option) => {
    const optionValue =
      typeof option === "string"
        ? option
        : option.name ||
        option.event_name ||
        option.evar_name ||
        option.property_name ||
        "";
    const matchesSearch = optionValue
      .toLowerCase()
      .includes(searchTerm.toLowerCase());
    return matchesSearch && optionValue.trim() !== "";
  });
  const handleSelect = (option) => {
    const optionValue =
      typeof option === "string"
        ? option
        : option.name ||
        option.event_name ||
        option.evar_name ||
        option.property_name ||
        "";
    // Check if already selected
    const alreadySelected = selectedItems.some((item) => {
      const itemValue =
        typeof item === "string"
          ? item
          : item.name ||
          item.event_name ||
          item.evar_name ||
          item.property_name ||
          "";
      return itemValue === optionValue;
    });
    if (alreadySelected) {
      setPendingSelection(optionValue);
      setShowConfirmation(true);
      setIsOpen(false);
    } else {
      onChange(optionValue);
      setIsOpen(false);
      setSearchTerm("");
    }
  };
  const handleConfirmSelection = () => {
    if (pendingSelection) {
      onChange(pendingSelection);
      setPendingSelection(null);
      setShowConfirmation(false);
      setSearchTerm("");
    }
  };
  const handleCancelSelection = () => {
    setPendingSelection(null);
    setShowConfirmation(false);
  };
  const handleClear = (e) => {
    e.stopPropagation();
    onChange("");
    setIsOpen(false);
    setSearchTerm("");
  };
  const handleMainClick = () => {
    setIsOpen(!isOpen);
  };
  const handleSearchKeyDown = (e) => {
    if (e.key === "Escape") {
      setIsOpen(false);
      setSearchTerm("");
    } else if (e.key === "Enter" && filteredOptions.length > 0) {
      e.preventDefault();
      handleSelect(filteredOptions[0]);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
    }
  };
  const getDisplayValue = () => {
    if (value) return value;
    return placeholder;
  };
  if (disabled) {
    return (
      <div
        className={`px-2 py-1 text-sm border rounded bg-gray-100 text-gray-500 ${className}`}
      >
        {getDisplayValue()}
      </div>
    );
  }
  return (
    <div className="relative" ref={dropdownRef}>
      {/* FIXED: Changed from nested buttons to div with click handler */}
      <div
        onClick={handleMainClick}
        className={`text-left px-2 py-1 text-xs border rounded focus:outline-none focus:ring-1 focus:ring-blue-500 max-w-[200px] h-7 flex items-center justify-between cursor-pointer ${className}`}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleMainClick();
          }
        }}
      >
        <span
          className={value ? "text-black truncate" : "text-gray-400 truncate"}
        >
          {getDisplayValue()}
        </span>
        <div className="flex items-center ml-1 flex-shrink-0">
          {value && allowClear && (
            <div
              onClick={handleClear}
              className="text-gray-400 hover:text-gray-600 mr-1 cursor-pointer p-1 rounded hover:bg-gray-100"
              title="Clear selection"
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  handleClear(e);
                }
              }}
            >
              <svg
                className="h-3 w-3"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </div>
          )}
          <svg
            className={`h-3 w-3 text-gray-400 transition-transform ${isOpen ? "rotate-180" : ""
              }`}
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M19 9l-7 7-7-7"
            />
          </svg>
        </div>
      </div>
      {isOpen && (
        <div className="absolute z-10 mt-1 w-full bg-white border border-gray-200 rounded-md shadow-lg max-h-60 overflow-hidden">
          {/* Search input */}
          <div className="p-2 border-b border-gray-200">
            <div className="relative">
              <input
                ref={searchInputRef}
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                onKeyDown={handleSearchKeyDown}
                placeholder="Search options..."
                className="w-full p-1 text-xs border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-transparent"
              />
              <svg
                className="absolute right-2 top-1.5 h-3 w-3 text-gray-400"
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
                />
              </svg>
            </div>
          </div>
          {/* Options list */}
          <div className="max-h-48 overflow-y-auto">
            {filteredOptions.length > 0 ? (
              <>
                {filteredOptions.map((option, index) => {
                  const optionValue =
                    typeof option === "string"
                      ? option
                      : option.name ||
                      option.event_name ||
                      option.evar_name ||
                      option.property_name ||
                      "";
                  const isSelected = selectedItems.some((item) => {
                    const itemValue =
                      typeof item === "string"
                        ? item
                        : item.name ||
                        item.event_name ||
                        item.evar_name ||
                        item.property_name ||
                        "";
                    return itemValue === optionValue;
                  });
                  return (
                    <div
                      key={`option-${index}`}
                      className={`px-3 py-1.5 text-xs hover:bg-gray-100 cursor-pointer border-b border-gray-50 last:border-b-0 ${isSelected ? "bg-blue-50" : ""
                        }`}
                      onClick={() => handleSelect(option)}
                    >
                      <div className="font-medium truncate" data-id={index + 1}>
                        {optionValue}
                        {isSelected && (
                          <span className="ml-2 text-blue-600">(Selected)</span>
                        )}
                      </div>
                      {typeof option === "object" && option.description && (
                        <div className="text-xs text-gray-500 mt-0.5 truncate">
                          {option.description}
                        </div>
                      )}
                    </div>
                  );
                })}
              </>
            ) : (
              <div className="px-3 py-2 text-xs text-gray-500 text-center">
                {searchTerm
                  ? `No options found matching "${searchTerm}"`
                  : "No available options"}
              </div>
            )}
          </div>
          {/* Show count of filtered results */}
          {filteredOptions.length > 0 && (
            <div className="px-3 py-1.5 text-xs text-gray-500 bg-gray-50 border-t">
              {filteredOptions.length} options available
              {searchTerm && ` (filtered from ${options.length})`}
            </div>
          )}
        </div>
      )}
      {/* Confirmation Dialog */}
      {showConfirmation && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-4 max-w-sm w-full mx-4">
            <h3 className="text-lg font-medium mb-2">Confirm Selection</h3>
            <p className="text-sm text-gray-600 mb-4">
              The item "{pendingSelection}" is already selected. Do you still
              want to update this event?
            </p>
            <div className="flex justify-end space-x-2">
              <button
                onClick={handleCancelSelection}
                className="px-3 py-1 text-sm border border-gray-300 rounded hover:bg-gray-100"
              >
                No
              </button>
              <button
                onClick={handleConfirmSelection}
                className="px-3 py-1 text-sm bg-blue-500 text-white rounded hover:bg-blue-600"
              >
                Yes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
const SelectionSummary = ({
  goals,
  categories,
  kpis,
  metrics,
  dimensions,
  events = [],
  eVars = [],
  props = [],
  onExport,
  isExporting,
  onSaveAll,
  isSaving,
  setIsSaving,
  projectTitle,
  projectId,
  onBack,
  onUpdateSelections,
  completeData = {},
  onReset,
  categoryGoalMap = {},
  kpiCategoryMap = {},
  selectedGoals = [],
  addToast,
  navigate,
  metricKpiMap = {},
  dimensionKpiMap = {},
  toasts,
  removeToast,
}) => {
  // Initialize all cards in edit mode by default
  const [editModeCards, setEditModeCards] = useState(() => {
    const initialEditState = {};
    kpis.forEach((kpi) => {
      initialEditState[`card-${kpi.id}`] = true;
    });
    return initialEditState;
  });
  const [editingMetricIndex, setEditingMetricIndex] = useState({});
  const [editingMetricValue, setEditingMetricValue] = useState({});
  const [editingDimensionIndex, setEditingDimensionIndex] = useState({});
  const [editingDimensionValue, setEditingDimensionValue] = useState({});
  // Card-specific state for storing changes during edit mode
  const [cardData, setCardData] = useState({});
  const [apiEvents, setApiEvents] = useState([]);
  const [apiEVars, setApiEVars] = useState([]);
  const [apiProps, setApiProps] = useState([]);
  const [isLoadingApiEvents, setIsLoadingApiEvents] = useState(false);
  const [isLoadingApiEVars, setIsLoadingApiEVars] = useState(false);
  const [isLoadingApiProps, setIsLoadingApiProps] = useState(false);
  // State for confirmation dialog
  const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
  const [deleteItemType, setDeleteItemType] = useState("");
  const [deleteItemIndex, setDeleteItemIndex] = useState(null);
  const [originalCardData, setOriginalCardData] = useState({});
  // State for adding new items
  const [addingMetric, setAddingMetric] = useState(false);
  const [newMetricValue, setNewMetricValue] = useState("");
  const [newEventValue, setNewEventValue] = useState("");
  const [addingDimension, setAddingDimension] = useState(false);
  const [newDimensionValue, setNewDimensionValue] = useState("");
  const [newEVarValue, setNewEVarValue] = useState("");
  const [newPropValue, setNewPropValue] = useState("");
  // Current card being edited
  const [currentCardId, setCurrentCardId] = useState(null);
  // Available items for dropdowns
  const [availableMetrics, setAvailableMetrics] = useState([]);
  const [availableDimensions, setAvailableDimensions] = useState([]);
  const [availableEvents, setAvailableEvents] = useState([]);
  const [availableEVars, setAvailableEVars] = useState([]);
  const [availableProps, setAvailableProps] = useState([]);
  useEffect(() => {
    const loadApiEvents = async () => {
      setIsLoadingApiEvents(true);
      try {
        const events = await fetchEvents();
        setApiEvents(events);
      } catch (error) {
        console.error("Error loading API events:", error);
      } finally {
        setIsLoadingApiEvents(false);
      }
    };
    loadApiEvents();
  }, []);
  useEffect(() => {
    const loadApiEVars = async () => {
      setIsLoadingApiEVars(true);
      try {
        const evars = await fetchEVars();
        setApiEVars(evars);
      } catch (error) {
        console.error("Error loading API eVars:", error);
      } finally {
        setIsLoadingApiEVars(false);
      }
    };
    loadApiEVars();
  }, []);
  useEffect(() => {
    const loadApiProps = async () => {
      setIsLoadingApiProps(true);
      try {
        const props = await fetchProps();
        setApiProps(props);
      } catch (error) {
      } finally {
        setIsLoadingApiProps(false);
      }
    };
    loadApiProps();
  }, []);
  useEffect(() => {
    // Combine existing events with API events
    const combinedEvents = [...(events || []), ...apiEvents];
    // Remove duplicates based on name
    const uniqueEvents = combinedEvents.filter((event, index, self) => {
      const eventName =
        typeof event === "string"
          ? event
          : event.name || event.event_name || "";
      return (
        index ===
        self.findIndex((e) => {
          const eName =
            typeof e === "string" ? e : e.name || e.event_name || "";
          return eName === eventName;
        })
      );
    });
    setAvailableEvents(uniqueEvents);
    const combinedEVars = [...(eVars || []), ...apiEVars];
    // Remove duplicates based on name
    const uniqueEVars = combinedEVars.filter((evar, index, self) => {
      const evarName =
        typeof evar === "string" ? evar : evar.name || evar.evar_name || "";
      return (
        index ===
        self.findIndex((e) => {
          const eName = typeof e === "string" ? e : e.name || e.evar_name || "";
          return eName === evarName;
        })
      );
    });
    setAvailableEVars(uniqueEVars);
    // Combine existing props with API props
    const combinedProps = [...(props || []), ...apiProps];
    // Remove duplicates based on name
    const uniqueProps = combinedProps.filter((prop, index, self) => {
      const propName =
        typeof prop === "string" ? prop : prop.name || prop.property_name || "";
      return (
        index ===
        self.findIndex((p) => {
          const pName =
            typeof p === "string" ? p : p.name || p.property_name || "";
          return pName === propName;
        })
      );
    });
    setAvailableProps(uniqueProps);
    setAvailableMetrics(metrics || []);
    setAvailableDimensions(dimensions || []);
    // Extract additional events, eVars, and props from complete data
    const allEVars = [...(eVars || [])];
    const allProps = [...(props || [])];
    // Extract from complete data
    Object.values(completeData).forEach((kpiData) => {
      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          // Extract eVars (these are now handled above with API data)
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || "";
              if (
                evarName &&
                !uniqueEVars.some((e) => {
                  const eName =
                    typeof e === "string" ? e : e.name || e.evar_name || "";
                  return eName === evarName;
                })
              ) {
                uniqueEVars.push(evarName);
              }
            });
          }
          // Extract props (these are now handled above with API data)
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || "";
              if (
                propName &&
                !uniqueProps.some((p) => {
                  const pName =
                    typeof p === "string" ? p : p.name || p.property_name || "";
                  return pName === propName;
                })
              ) {
                uniqueProps.push(propName);
              }
            });
          }
        });
      }
    });
    // Update the final available arrays
    setAvailableEVars(uniqueEVars);
    setAvailableProps(uniqueProps);
  }, [
    metrics,
    dimensions,
    events,
    eVars,
    props,
    completeData,
    apiEvents,
    apiEVars,
    apiProps,
  ]);
  // Initialize available items for dropdowns
  useEffect(() => {
    setAvailableMetrics(metrics || []);
    setAvailableDimensions(dimensions || []);
    // Extract additional events, eVars, and props from complete data
    const allEvents = [...(events || [])];
    const allEVars = [...(eVars || [])];
    const allProps = [...(props || [])];
    // Extract from complete data
    Object.values(completeData).forEach((kpiData) => {
      // Extract events from metrics
      if (kpiData.metrics && kpiData.metrics.data) {
        kpiData.metrics.data.forEach((metric) => {
          if (metric.events && metric.events.data) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || "";
              if (eventName && !allEvents.includes(eventName)) {
                allEvents.push(eventName);
              }
            });
          }
        });
      }
      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          // Extract eVars
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || "";
              if (evarName && !allEVars.includes(evarName)) {
                allEVars.push(evarName);
              }
            });
          }
          // Extract props
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || "";
              if (propName && !allProps.includes(propName)) {
                allProps.push(propName);
              }
            });
          }
        });
      }
    });
    setAvailableEvents(allEvents);
    setAvailableEVars(allEVars);
    setAvailableProps(allProps);
  }, [metrics, dimensions, events, eVars, props, completeData]);
  // Create unique cards based on actual KPI data instead of combinations
  // Create unique cards based on actual KPI data instead of combinations
  // Simple fix: Use the kpi_goal_id from the KPI data to find the correct associations
  const createUniqueCards = () => {
    const uniqueCards = [];
    const processedKPIs = new Set();
    // Process each selected KPI only once
    kpis.forEach((kpi, index) => {
      const kpiId = kpi.kpi_id;
      // Skip if we've already processed this KPI
      if (processedKPIs.has(kpiId)) {
        return;
      }
      processedKPIs.add(kpiId);
      // Find the associated goal and category for this KPI
      let associatedGoal = null;
      let associatedCategory = null;
      // Method 1: Use kpi_goal_id from the KPI object (this should be the most reliable)
      if (kpi.kpi_goal_id || kpi.goal_id) {
        const goalId = kpi.kpi_goal_id || kpi.goal_id;
        // Find the goal object
        associatedGoal = goals.find((g) => g.id === goalId);
        // Find the category that belongs to this specific goal
        const categoryId = kpi.kpi_category_id || kpiCategoryMap[kpiId];
        if (categoryId) {
          // Look for the category that matches both the category ID and the goal ID
          associatedCategory = categories.find(
            (cat) =>
              cat.kpi_category_id === categoryId &&
              cat.associated_goal_id === goalId
          );
          // If no specific match, use the unique mapping key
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
      // Method 2: Fallback to mapping objects if Method 1 didn't work
      if (!associatedGoal || !associatedCategory) {
        const categoryId = kpiCategoryMap[kpiId];
        if (categoryId) {
          // Use the backward compatibility mapping (this will get the first goal)
          const goalId = categoryGoalMap[categoryId];
          if (goalId && !associatedGoal) {
            const goalObj = goals.find((goal) => goal.id === goalId);
            if (goalObj) {
              associatedGoal = goalObj;
            }
          }
          if (!associatedCategory) {
            // Try to find the category for this specific goal
            const targetCategory = categories.find(
              (cat) =>
                cat.kpi_category_id === categoryId &&
                cat.associated_goal_id === goalId
            );
            if (targetCategory) {
              associatedCategory = targetCategory;
            } else {
              // Last resort: use the first category with matching ID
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
        metrics: getMetricsForKPI(kpiId),
        dimensions: getDimensionsForKPI(kpiId),
      };
      uniqueCards.push(cardData);
    });
    return uniqueCards;
  };
  useEffect(() => { }, [kpis]);
  // Helper function to get metrics for a specific KPI
  const getMetricsForKPI = (kpiId) => {
    // First try to get from complete data
    if (
      completeData[kpiId] &&
      completeData[kpiId].metrics &&
      completeData[kpiId].metrics.data
    ) {
      return completeData[kpiId].metrics.data.map((metric) => ({
        ...metric,
        events: metric.events?.data || [],
      }));
    }
    // Fallback to selected metrics that belong to this KPI
    return metrics
      .filter((metric) => {
        // If we don't have mapping info, include all metrics
        return true;
      })
      .map((metric) => ({
        ...metric,
        events: [], // Default empty events
      }));
  };
  // Helper function to get dimensions for a specific KPI
  const getDimensionsForKPI = (kpiId) => {
    // First try to get from complete data
    if (
      completeData[kpiId] &&
      completeData[kpiId].dimensions &&
      completeData[kpiId].dimensions.data
    ) {
      return completeData[kpiId].dimensions.data.map((dimension) => ({
        ...dimension,
        evars: dimension.evars?.data || [],
        properties: dimension.properties?.data || [],
      }));
    }
    // Fallback to selected dimensions that belong to this KPI
    return dimensions
      .filter((dimension) => {
        // If we don't have mapping info, include all dimensions
        return true;
      })
      .map((dimension) => ({
        ...dimension,
        evars: [],
        properties: [],
      }));
  };
  // Initialize card data using unique cards
  useEffect(() => {
    const uniqueCards = createUniqueCards();
    const initialCardData = {};

    // Get current cardData to preserve any local changes
    const currentCardData = { ...cardData };

    // Default events, eVars, and props
    const defaultEvents = [...events];
    const defaultEVars = [...eVars];
    const defaultProps = [...props];

    // Add any additional items from completeData
    Object.values(completeData).forEach((kpiData) => {
      // Extract events from metrics
      if (kpiData.metrics && kpiData.metrics.data) {
        kpiData.metrics.data.forEach((metric) => {
          if (metric.events && metric.events.data) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || "";
              if (eventName && !defaultEvents.includes(eventName)) {
                defaultEvents.push(eventName);
              }
            });
          }
        });
      }

      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          // Extract eVars
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || "";
              if (evarName && !defaultEVars.includes(evarName)) {
                defaultEVars.push(evarName);
              }
            });
          }

          // Extract props
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || "";
              if (propName && !defaultProps.includes(propName)) {
                defaultProps.push(propName);
              }
            });
          }
        });
      }
    });

    // Also update our available items for dropdowns
    setAvailableEvents(defaultEvents);
    setAvailableEVars(defaultEVars);
    setAvailableProps(defaultProps);

    // Process each unique card
    uniqueCards.forEach((card) => {
      const cardId = `card-${card.id}`;

      // Check if we already have data for this card
      if (currentCardData[cardId]) {
        // Preserve existing card data
        initialCardData[cardId] = currentCardData[cardId];
      } else {
        // Extract additional data from complete data if available
        const kpiCompleteData = completeData[card.id];
        const extractedEvents = [...defaultEvents];
        const extractedEVars = [...defaultEVars];
        const extractedProps = [...defaultProps];

        if (kpiCompleteData) {
          // Extract events from metrics
          if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
            kpiCompleteData.metrics.data.forEach((metric) => {
              if (metric.events && metric.events.data) {
                metric.events.data.forEach((event) => {
                  const eventName = event.event_name || event.name || "";
                  if (eventName && !extractedEvents.includes(eventName)) {
                    extractedEvents.push(eventName);
                  }
                });
              }
            });
          }

          // Extract eVars and props from dimensions
          if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
            kpiCompleteData.dimensions.data.forEach((dimension) => {
              // Extract eVars
              if (dimension.evars && dimension.evars.data) {
                dimension.evars.data.forEach((evar) => {
                  const evarName = evar.name || evar.evar_name || "";
                  if (evarName && !extractedEVars.includes(evarName)) {
                    extractedEVars.push(evarName);
                  }
                });
              }

              // Extract props
              if (dimension.properties && dimension.properties.data) {
                dimension.properties.data.forEach((prop) => {
                  const propName = prop.name || prop.property_name || "";
                  if (propName && !extractedProps.includes(propName)) {
                    extractedProps.push(propName);
                  }
                });
              }
            });
          }
        }

        // Store the card data
        initialCardData[cardId] = {
          metrics: card.metrics || [],
          dimensions: card.dimensions || [],
          events: extractedEvents,
          eVars: extractedEVars,
          props: extractedProps,
        };

        // Ensure all arrays exist even if empty
        if (!initialCardData[cardId].events) initialCardData[cardId].events = [];
        if (!initialCardData[cardId].eVars) initialCardData[cardId].eVars = [];
        if (!initialCardData[cardId].props) initialCardData[cardId].props = [];
      }
    });

    // Only update if there are actual changes
    const hasChanges = JSON.stringify(initialCardData) !== JSON.stringify(cardData);
    if (hasChanges) {
      setCardData(initialCardData);
    }
  }, [kpis, completeData, events, eVars, props]); // Remove cardData from dependencies to avoid infinite loop
  // Update card data for a specific field
  const updateCardData = (cardId, field, value) => {
    setCardData((prev) => {
      // Make sure the card exists
      if (!prev[cardId]) {
        console.warn(`Card ID ${cardId} not found in cardData`);
        return prev;
      }
      // Create updated state
      const updated = {
        ...prev,
        [cardId]: {
          ...prev[cardId],
          [field]: value,
        },
      };
      return updated;
    });
  };
  // Save changes when edit mode is turned off
  // Updated saveChanges function in SelectionSummary component
  const saveChanges = (cardId) => {
    // Get the current card's data
    const currentCardData = cardData[cardId];
    if (!currentCardData) return;
    // Extract the KPI ID from the card ID
    const kpiId = cardId.replace("card-", "");
    try {
      // Update localStorage completeKpiData first
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (error) {
        console.error(
          "Error reading completeKpiData from localStorage:",
          error
        );
        updatedCompleteData = {};
      }
      // Update the completeKpiData for this KPI
      if (!updatedCompleteData[kpiId]) {
        updatedCompleteData[kpiId] = {};
      }
      // Update metrics
      if (currentCardData.metrics) {
        updatedCompleteData[kpiId].metrics = {
          data: currentCardData.metrics,
        };
      }
      // Update dimensions
      if (currentCardData.dimensions) {
        updatedCompleteData[kpiId].dimensions = {
          data: currentCardData.dimensions,
        };
      }
      // Save to localStorage
      localStorage.setItem(
        "completeKpiData",
        JSON.stringify(updatedCompleteData)
      );
      // Update the parent component's state
      if (onUpdateSelections) {
        onUpdateSelections({
          metrics: currentCardData.metrics || [],
          dimensions: currentCardData.dimensions || [],
          events: currentCardData.events || [],
          eVars: currentCardData.eVars || [],
          props: currentCardData.props || [],
          completeData: updatedCompleteData,
        });
      }
      // Show success toast
      if (addToast) {
        addToast("Changes saved successfully", "success", 3000);
      }
    } catch (error) {
      console.error("Error saving changes:", error);
      if (addToast) {
        addToast("Error saving changes: " + error.message, "error", 5000);
      }
    }
  };
  // Helper function to notify parent of changes
  const notifyParentOfChanges = () => {
    // Collect all current data from cardData
    const updatedGlobalMetrics = [];
    const updatedGlobalDimensions = [];
    const allEvents = new Set();
    const allEVars = new Set();
    const allProps = new Set();
    Object.values(cardData).forEach((card) => {
      if (card.metrics && card.metrics.length > 0) {
        updatedGlobalMetrics.push(...card.metrics);
        card.metrics.forEach((metric) => {
          if (metric.events && Array.isArray(metric.events)) {
            metric.events.forEach((event) => {
              const eventName = event.name || event.event_name || "";
              if (eventName) allEvents.add(eventName);
            });
          }
        });
      }
      if (card.dimensions && card.dimensions.length > 0) {
        updatedGlobalDimensions.push(...card.dimensions);
        card.dimensions.forEach((dimension) => {
          if (dimension.evars && Array.isArray(dimension.evars)) {
            dimension.evars.forEach((evar) => {
              const evarName = evar.name || evar.evar_name || "";
              if (evarName) allEVars.add(evarName);
            });
          }
          if (dimension.properties && Array.isArray(dimension.properties)) {
            dimension.properties.forEach((prop) => {
              const propName = prop.name || prop.property_name || "";
              if (propName) allProps.add(propName);
            });
          }
        });
      }
    });
    const updatedData = {
      metrics: updatedGlobalMetrics,
      dimensions: updatedGlobalDimensions,
      events: Array.from(allEvents),
      eVars: Array.from(allEVars),
      props: Array.from(allProps),
    };
    // Update localStorage
    localStorage.setItem(
      "selectedMetrics",
      JSON.stringify(updatedData.metrics)
    );
    localStorage.setItem(
      "selectedDimensions",
      JSON.stringify(updatedData.dimensions)
    );
    localStorage.setItem("selectedEvents", JSON.stringify(updatedData.events));
    localStorage.setItem("selectedEVars", JSON.stringify(updatedData.eVars));
    localStorage.setItem("selectedProps", JSON.stringify(updatedData.props));
    // Notify parent
    if (onUpdateSelections) {
      onUpdateSelections(updatedData);
    }
  };
  // Updated deleteMetric function to accept cardId
  const deleteMetric = (cardId, index) => {
    setCurrentCardId(cardId);
    setDeleteItemType("metric");
    setDeleteItemIndex(index);
    setShowDeleteConfirmation(true);
    setIsDirty(true);
  };
  // Function to handle confirmed metric deletion
  const handleConfirmMetricDeletion = () => {
    if (!currentCardId) return;
    const index = deleteItemIndex;
    const updatedMetrics = cardData[currentCardId].metrics.filter(
      (_, i) => i !== index
    );
    updateCardData(currentCardId, "metrics", updatedMetrics);
    // Immediately update localStorage
    try {
      const kpiId = currentCardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error(
          "Error parsing completeKpiData from localStorage:",
          parseError
        );
        updatedCompleteData = {};
      }
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].metrics) {
        updatedCompleteData[kpiId].metrics.data = updatedMetrics;
        localStorage.setItem(
          "completeKpiData",
          JSON.stringify(updatedCompleteData)
        );
      }
    } catch (error) {
      console.error(
        "Error updating localStorage after metric deletion:",
        error
      );
    }
    setShowDeleteConfirmation(false);
  };
  // Updated deleteDimension function to accept cardId
  const deleteDimension = (cardId, index) => {
    setCurrentCardId(cardId);
    setDeleteItemType("dimension");
    setDeleteItemIndex(index);
    setShowDeleteConfirmation(true);
    setIsDirty(true);
  };
  // Function to handle confirmed dimension deletion
  const handleConfirmDimensionDeletion = () => {
    if (!currentCardId) return;
    const index = deleteItemIndex;
    const updatedDimensions = cardData[currentCardId].dimensions.filter(
      (_, i) => i !== index
    );
    updateCardData(currentCardId, "dimensions", updatedDimensions);
    // Immediately update localStorage
    try {
      const kpiId = currentCardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error(
          "Error parsing completeKpiData from localStorage:",
          parseError
        );
        updatedCompleteData = {};
      }
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].dimensions) {
        updatedCompleteData[kpiId].dimensions.data = updatedDimensions;
        localStorage.setItem(
          "completeKpiData",
          JSON.stringify(updatedCompleteData)
        );
      }
    } catch (error) {
      console.error(
        "Error updating localStorage after dimension deletion:",
        error
      );
    }
    setShowDeleteConfirmation(false);
  };
  // Function to handle cancel deletion
  const handleCancelDeletion = () => {
    setShowDeleteConfirmation(false);
    setDeleteItemType("");
    setDeleteItemIndex(null);
  };
  // Updated addNewMetric function
  const addNewMetric = (cardId) => {
    const metricValue = newMetricValue[cardId]?.trim();
    const eventValue = newEventValue[cardId]?.trim();
  
    if (!cardId || !metricValue || !eventValue) {
      return;
    }
  
    const newMetric = {
      name: metricValue,
      metric_name: metricValue,
      is_custom: true,
      events: [{ name: eventValue, event_name: eventValue, is_custom: false }],
    };
  
    const updatedMetrics = [...cardData[cardId].metrics, newMetric];
    updateCardData(cardId, "metrics", updatedMetrics);
    setIsDirty(true);
  
    // Immediately update localStorage for both completeKpiData and selectedMetrics
    try {
      const kpiId = cardId.replace("card-", "");
      const storedData = localStorage.getItem("completeKpiData");
      const completeKpiData = storedData ? JSON.parse(storedData) : {};
  
      // Update completeKpiData
      if (completeKpiData[kpiId]) {
        if (!completeKpiData[kpiId].metrics) {
          completeKpiData[kpiId].metrics = { data: [] };
        }
        completeKpiData[kpiId].metrics.data = updatedMetrics;
        localStorage.setItem("completeKpiData", JSON.stringify(completeKpiData));
      }
  
      // Update selectedMetrics
      const storedMetrics = localStorage.getItem("selectedMetrics");
      if (storedMetrics) {
        const selectedMetrics = JSON.parse(storedMetrics);
        selectedMetrics.push(newMetric);
        localStorage.setItem("selectedMetrics", JSON.stringify(selectedMetrics));
      }
    } catch (error) {
      console.error("Error updating localStorage after adding new metric:", error);
    }
  
    // Clear the form for this specific card
    setAddingMetric((prev) => ({ ...prev, [cardId]: false }));
    setNewMetricValue((prev) => ({ ...prev, [cardId]: "" }));
    setNewEventValue((prev) => ({ ...prev, [cardId]: "" }));
  };

  // Updated addNewDimension function with setIsDirty
  const addNewDimension = (cardId) => {
    const dimensionValue = newDimensionValue[cardId]?.trim();
    const evarValue = newEVarValue[cardId]?.trim();
  
    if (!cardId || !dimensionValue || !evarValue) {
      return;
    }
  
    // Generate a unique ID for the new dimension
    const uniqueId = `dim_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    
    const newDimension = {
      dimension_id: uniqueId, // Add unique identifier
      name: dimensionValue,
      dimension_name: dimensionValue,
      is_custom: true,
      evars: [{ 
        id: `evar_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`, // Add unique identifier for evar
        name: evarValue, 
        evar_name: evarValue, 
        is_custom: false 
      }],
      properties: [],
      kpi_id: cardId.replace("card-", "") // Add association with specific KPI
    };
  
    const updatedDimensions = [...cardData[cardId].dimensions, newDimension];
    updateCardData(cardId, "dimensions", updatedDimensions);
    setIsDirty(true);
  
    // Immediately update localStorage for both completeKpiData and selectedDimensions
    try {
      const kpiId = cardId.replace("card-", "");
      const storedData = localStorage.getItem("completeKpiData");
      const completeKpiData = storedData ? JSON.parse(storedData) : {};
  
      // Update completeKpiData
      if (completeKpiData[kpiId]) {
        if (!completeKpiData[kpiId].dimensions) {
          completeKpiData[kpiId].dimensions = { data: [] };
        }
        completeKpiData[kpiId].dimensions.data = updatedDimensions;
        localStorage.setItem("completeKpiData", JSON.stringify(completeKpiData));
      }
  
      // Update selectedDimensions
      const storedDimensions = localStorage.getItem("selectedDimensions");
      if (storedDimensions) {
        const selectedDimensions = JSON.parse(storedDimensions);
        // Check if dimension with same name exists for this KPI
        const existingDimensionIndex = selectedDimensions.findIndex(
          d => d.name === dimensionValue && d.kpi_id === kpiId
        );
        
        if (existingDimensionIndex !== -1) {
          // Update existing dimension
          selectedDimensions[existingDimensionIndex] = newDimension;
        } else {
          // Add new dimension
          selectedDimensions.push(newDimension);
        }
        localStorage.setItem("selectedDimensions", JSON.stringify(selectedDimensions));
      }
    } catch (error) {
      console.error("Error updating localStorage after adding new dimension:", error);
    }
  
    // Clear the form for this specific card
    setAddingDimension((prev) => ({ ...prev, [cardId]: false }));
    setNewDimensionValue((prev) => ({ ...prev, [cardId]: "" }));
    setNewEVarValue((prev) => ({ ...prev, [cardId]: "" }));
    setNewPropValue((prev) => ({ ...prev, [cardId]: "" }));
  };
  // Updated updateMetricEvent function
  const updateMetricEvent = (metricIndex, eventValue) => {
    if (!currentCardId) return;
    const updatedMetrics = [...cardData[currentCardId].metrics];
    const metric = updatedMetrics[metricIndex];
    if (!metric.events) {
      metric.events = [];
    }
    // Clear existing events and set the new one, or clear if empty
    metric.events = eventValue
      ? [{ name: eventValue, event_name: eventValue, is_custom: false }]
      : [];
    updateCardData(currentCardId, "metrics", updatedMetrics);
    
    // Immediately update localStorage for both completeKpiData and selectedMetrics
    try {
      const kpiId = currentCardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error("Error parsing completeKpiData from localStorage:", parseError);
        updatedCompleteData = {};
      }
      
      // Update completeKpiData
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].metrics) {
        updatedCompleteData[kpiId].metrics.data = updatedMetrics;
        localStorage.setItem("completeKpiData", JSON.stringify(updatedCompleteData));
      }
      
      // Update selectedMetrics
      const storedMetrics = localStorage.getItem("selectedMetrics");
      if (storedMetrics) {
        const selectedMetrics = JSON.parse(storedMetrics);
        const updatedSelectedMetrics = selectedMetrics.map(m => {
          if (m.metric_id === metric.metric_id) {
            return { ...m, events: metric.events };
          }
          return m;
        });
        localStorage.setItem("selectedMetrics", JSON.stringify(updatedSelectedMetrics));
      }
    } catch (error) {
      console.error("Error updating localStorage after metric event update:", error);
    }
  };
  // Updated updateDimensionEVar function
  const updateDimensionEVar = (dimensionIndex, eVarValue) => {
    if (!currentCardId) return;
    const updatedDimensions = [...cardData[currentCardId].dimensions];
    const dimension = updatedDimensions[dimensionIndex];
    if (!dimension.evars) {
      dimension.evars = [];
    }
    // Clear existing evars and set the new one, or clear if empty
    dimension.evars = eVarValue
      ? [{ name: eVarValue, evar_name: eVarValue, is_custom: false }]
      : [];
    updateCardData(currentCardId, "dimensions", updatedDimensions);
    
    // Immediately update localStorage for both completeKpiData and selectedDimensions
    try {
      const kpiId = currentCardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error("Error parsing completeKpiData from localStorage:", parseError);
        updatedCompleteData = {};
      }
      
      // Update completeKpiData
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].dimensions) {
        updatedCompleteData[kpiId].dimensions.data = updatedDimensions;
        localStorage.setItem("completeKpiData", JSON.stringify(updatedCompleteData));
      }
      
      // Update selectedDimensions
      const storedDimensions = localStorage.getItem("selectedDimensions");
      if (storedDimensions) {
        const selectedDimensions = JSON.parse(storedDimensions);
        const updatedSelectedDimensions = selectedDimensions.map(d => {
          if (d.dimension_id === dimension.dimension_id) {
            return { ...d, evars: dimension.evars };
          }
          return d;
        });
        localStorage.setItem("selectedDimensions", JSON.stringify(updatedSelectedDimensions));
      }
    } catch (error) {
      console.error("Error updating localStorage after dimension eVar update:", error);
    }
  };
  // Updated updateDimensionProp function
  const updateDimensionProp = (dimensionIndex, propValue) => {
    if (!currentCardId) return;
    const updatedDimensions = [...cardData[currentCardId].dimensions];
    const dimension = updatedDimensions[dimensionIndex];
    if (!dimension.properties) {
      dimension.properties = [];
    }
    // Clear existing props and set the new one, or clear if empty
    dimension.properties = propValue
      ? [{ name: propValue, property_name: propValue, is_custom: false }]
      : [];
    updateCardData(currentCardId, "dimensions", updatedDimensions);
    // Immediately update localStorage
    try {
      const kpiId = currentCardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error(
          "Error parsing completeKpiData from localStorage:",
          parseError
        );
        updatedCompleteData = {};
      }
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].dimensions) {
        updatedCompleteData[kpiId].dimensions.data = updatedDimensions;
        localStorage.setItem(
          "completeKpiData",
          JSON.stringify(updatedCompleteData)
        );
      }
    } catch (error) {
      console.error(
        "Error updating localStorage after dimension prop update:",
        error
      );
    }
  };
  // Helper functions for editing
  const startMetricEdit = (cardId, index, value) => {
    setCurrentCardId(cardId); // Add this line
    setEditingMetricIndex((prev) => ({ ...prev, [cardId]: index }));
    setEditingMetricValue((prev) => ({ ...prev, [cardId]: value }));
  };

  // New function to save a specific card's data to localStorage
  const saveCardDataToLocalStorage = (cardId) => {
    // We use the `cardData` from state which is the most up-to-date
    const currentCardData = cardData[cardId];
    if (!currentCardData) {
      console.error(`Card data for ${cardId} not found.`);
      return;
    }

    try {
      const kpiId = cardId.replace("card-", "");
      let completeKpiData = {};

      // Get the entire existing dataset from localStorage
      const storedData = localStorage.getItem("completeKpiData");
      if (storedData) {
        completeKpiData = JSON.parse(storedData);
      }

      // Ensure the object for this specific KPI exists
      if (!completeKpiData[kpiId]) {
        completeKpiData[kpiId] = {};
      }

      // Update the metrics and dimensions for this KPI with the latest data from the state
      if (currentCardData.metrics) {
        completeKpiData[kpiId].metrics = { data: currentCardData.metrics };
      }
      if (currentCardData.dimensions) {
        completeKpiData[kpiId].dimensions = {
          data: currentCardData.dimensions,
        };
      }

      // Save the modified object back to localStorage
      localStorage.setItem("completeKpiData", JSON.stringify(completeKpiData));

      // Provide user feedback that the change was saved locally
      if (addToast) {
        addToast("Change saved locally.", "success", 2000);
      }
    } catch (error) {
      console.error("Error saving card data to localStorage:", error);
      if (addToast) {
        addToast("Failed to save change locally.", "error", 3000);
      }
    }
  };

  const saveMetricEdit = (cardId, index) => {
    const newValue = editingMetricValue[cardId]?.trim();
    if (!newValue) return;
  
    const updatedMetrics = [...cardData[cardId].metrics];
    updatedMetrics[index] = {
      ...updatedMetrics[index],
      name: newValue,
      metric_name: newValue
    };
    
    // Update the state
    updateCardData(cardId, "metrics", updatedMetrics);
  
    // Immediately update localStorage for both completeKpiData and selectedMetrics
    try {
      const kpiId = cardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error("Error parsing completeKpiData from localStorage:", parseError);
        updatedCompleteData = {};
      }
  
      // Update completeKpiData
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].metrics) {
        updatedCompleteData[kpiId].metrics.data = updatedMetrics;
        localStorage.setItem("completeKpiData", JSON.stringify(updatedCompleteData));
      }
  
      // Update selectedMetrics
      const storedMetrics = localStorage.getItem("selectedMetrics");
      if (storedMetrics) {
        const selectedMetrics = JSON.parse(storedMetrics);
        const updatedSelectedMetrics = selectedMetrics.map(m => {
          if (m.metric_id === updatedMetrics[index].metric_id) {
            return {
              ...m,
              name: newValue,
              metric_name: newValue
            };
          }
          return m;
        });
        localStorage.setItem("selectedMetrics", JSON.stringify(updatedSelectedMetrics));
      }
    } catch (error) {
      console.error("Error updating localStorage after metric name update:", error);
    }
  
    cancelMetricEdit(cardId);
  };

  const cancelMetricEdit = (cardId) => {
    setEditingMetricIndex((prev) => ({ ...prev, [cardId]: null }));
    setEditingMetricValue((prev) => ({ ...prev, [cardId]: "" }));
  };

  const startDimensionEdit = (cardId, index, value) => {
    setCurrentCardId(cardId); // Add this line
    setEditingDimensionIndex((prev) => ({ ...prev, [cardId]: index }));
    setEditingDimensionValue((prev) => ({ ...prev, [cardId]: value }));
  };

  const saveDimensionEdit = (cardId, index) => {
    const newValue = editingDimensionValue[cardId]?.trim();
    if (!newValue) return;
  
    const updatedDimensions = [...cardData[cardId].dimensions];
    updatedDimensions[index] = {
      ...updatedDimensions[index],
      name: newValue,
      dimension_name: newValue
    };
  
    // Update the state
    updateCardData(cardId, "dimensions", updatedDimensions);
  
    // Immediately update localStorage for both completeKpiData and selectedDimensions
    try {
      const kpiId = cardId.replace("card-", "");
      let updatedCompleteData = {};
      try {
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          updatedCompleteData = JSON.parse(storedCompleteData);
        }
      } catch (parseError) {
        console.error("Error parsing completeKpiData from localStorage:", parseError);
        updatedCompleteData = {};
      }
  
      // Update completeKpiData
      if (updatedCompleteData[kpiId] && updatedCompleteData[kpiId].dimensions) {
        updatedCompleteData[kpiId].dimensions.data = updatedDimensions;
        localStorage.setItem("completeKpiData", JSON.stringify(updatedCompleteData));
      }
  
      // Update selectedDimensions
      const storedDimensions = localStorage.getItem("selectedDimensions");
      if (storedDimensions) {
        const selectedDimensions = JSON.parse(storedDimensions);
        const updatedSelectedDimensions = selectedDimensions.map(d => {
          if (d.dimension_id === updatedDimensions[index].dimension_id) {
            return {
              ...d,
              name: newValue,
              dimension_name: newValue
            };
          }
          return d;
        });
        localStorage.setItem("selectedDimensions", JSON.stringify(updatedSelectedDimensions));
      }
    } catch (error) {
      console.error("Error updating localStorage after dimension name update:", error);
    }
  
    cancelDimensionEdit(cardId);
  };

  const cancelDimensionEdit = (cardId) => {
    setEditingDimensionIndex((prev) => ({ ...prev, [cardId]: null }));
    setEditingDimensionValue((prev) => ({ ...prev, [cardId]: "" }));
  };
  const getDisplayName = (item) => {
    if (!item) return "";
    return typeof item === "string"
      ? item
      : item.name ||
      item.metric_name ||
      item.dimension_name ||
      JSON.stringify(item);
  };
  // Helper function to get the current event for a metric
  const getCurrentEvent = (metric) => {
    if (
      metric.events &&
      Array.isArray(metric.events) &&
      metric.events.length > 0
    ) {
      return metric.events[0].name || metric.events[0].event_name || "";
    }
    return "";
  };
  // Helper function to get the current eVar for a dimension
  const getCurrentEVar = (dimension) => {
    if (
      dimension.evars &&
      Array.isArray(dimension.evars) &&
      dimension.evars.length > 0
    ) {
      return dimension.evars[0].name || dimension.evars[0].evar_name || "";
    }
    return "";
  };
  // Helper function to get the current prop for a dimension
  const getCurrentProp = (dimension) => {
    if (
      dimension.properties &&
      Array.isArray(dimension.properties) &&
      dimension.properties.length > 0
    ) {
      return (
        dimension.properties[0].name ||
        dimension.properties[0].property_name ||
        ""
      );
    }
    return "";
  };
  const fetchEvents = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/events?skip=0`);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(
          data.message || `HTTP error! status: ${response.status}`
        );
      }
      // Filter for active events and return in the expected format
      const activeEvents = (data.data || [])
        .filter((event) => event.is_active === true)
        .map((event) => ({
          id: event.id,
          name: event.name,
          event_name: event.name,
          is_active: event.is_active,
        }));
      return activeEvents;
    } catch (error) {
      console.error("Error fetching events:", error);
      return [];
    }
  };
  const fetchEVars = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/evars?skip=0`);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(
          data.message || `HTTP error! status: ${response.status}`
        );
      }
      // Filter for active eVars and return in the expected format
      const activeEVars = (data.data || [])
        .filter((evar) => evar.is_active === true)
        .map((evar) => ({
          id: evar.id,
          name: evar.name,
          evar_name: evar.name,
          is_active: evar.is_active,
        }));
      return activeEVars;
    } catch (error) {
      console.error("Error fetching eVars:", error);
      return [];
    }
  };
  const fetchProps = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/props?skip=0`);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(
          data.message || `HTTP error! status: ${response.status}`
        );
      }
      // Filter for active props and return in the expected format
      const activeProps = (data.data || [])
        .filter((prop) => prop.is_active === true)
        .map((prop) => ({
          id: prop.id,
          name: prop.name,
          property_name: prop.name,
          is_active: prop.is_active,
        }));
      return activeProps;
    } catch (error) {
      console.error("Error fetching props:", error);
      return [];
    }
  };
  // Render unique cards instead of nested loops
  const renderCards = () => {
    const uniqueCards = createUniqueCards();
    if (uniqueCards.length === 0) {
      return (
        <div className="text-center py-8">
          <p className="text-gray-500">No KPI selected</p>
        </div>
      );
    }
    return uniqueCards.map((card) => {
      const cardId = `card-${card.id}`;
      const cardMetrics = cardData[cardId]?.metrics || [];
      // console.log("cardMetrics", cardMetrics);
      const cardDimensions = cardData[cardId]?.dimensions || [];
      // console.log("cardDimensions", cardDimensions);

      return (
        <div
          key={cardId}
          className="bg-white rounded-lg shadow-md p-4 mb-4 border-2 border-gray-100 hover:border-gray-200 transition-colors duration-200"
        >
          <div className="grid grid-cols-[40%,20%,20%,20%] gap-4 mb-4 border-b pb-4">
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
              <p className="text-black text-sm ml-1">
                {card.goal?.name || card.goal?.goal_name || "No goal assigned"}
              </p>
            </div>
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">
                KPI Category:
              </h3>
              <p className="text-black text-sm ml-1">
                {card.category?.kpi_category_name ||
                  card.category?.name ||
                  "No category assigned"}
              </p>
            </div>
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">KPI:</h3>
              <p className="text-black text-sm ml-1">
                {card.kpi?.kpi_name || card.kpi?.name || "No KPI name"}
              </p>
            </div>
          </div>
          {/* <div className="flex justify-between items-start mb-4">
            <div className="flex-1">
              <h3 className="text-lg font-semibold text-gray-800">{card.name}</h3>
              <p className="text-sm text-gray-600">{card.description}</p>
            </div>
          </div> */}
          {/* Metrics and Events Section */}
          <div className="flex gap-8">
            <div className="flex flex-col w-1/2 border-r pr-4">
              <div className="mb-4 pl-[20px]">
                <div className="grid grid-cols-[40%,50%] items-start gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1 ml-[-20px]">
                      Metrics:
                    </h4>
                  </div>
                  <div className="flex justify-between items-center">
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">
                      Events:
                    </h4>
                  </div>
                  {cardMetrics.length > 0 ? (
                    cardMetrics.map((metric, index) => (
                      <React.Fragment
                        key={metric.metric_id || `metric-${index}`}
                      >
                        <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                          {editingMetricIndex[cardId] === index ? (
                            <div className="flex items-center w-full pr-2">
                              <input
                                type="text"
                                value={editingMetricValue[cardId] || ""}
                                onChange={(e) =>
                                  setEditingMetricValue((prev) => ({
                                    ...prev,
                                    [cardId]: e.target.value,
                                  }))
                                }
                                onKeyDown={(e) => {
                                  if (e.key === "Enter")
                                    saveMetricEdit(cardId, index);
                                  if (e.key === "Escape")
                                    cancelMetricEdit(cardId);
                                }}
                                className="border rounded px-1 py-0.5 text-xs flex-1 min-w-0"
                                autoFocus
                              />
                            </div>
                          ) : (
                            <span className="text-xs">
                              {getDisplayName(metric)}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center w-full">
                          {editingMetricIndex[cardId] === index ? (
                            <div className="flex items-center w-full gap-1">
                              <div className="flex-1 min-w-0">
                                <SearchableDropdown
                                  value={getCurrentEvent(metric)}
                                  onChange={(value) =>
                                    updateMetricEvent(index, value)
                                  }
                                  options={availableEvents}
                                  selectedItems={cardMetrics
                                    .flatMap((m) => m.events || [])
                                    .map((e) => e.name || e.event_name || "")}
                                  placeholder={
                                    isLoadingApiEvents
                                      ? "Loading events..."
                                      : "Select event"
                                  }
                                  allowClear={true}
                                  className="w-[200px] text-xs"
                                  disabled={isLoadingApiEvents}
                                />
                              </div>
                              <div className="flex items-center gap-0.5 flex-shrink-0">
                                <button
                                  onClick={() => saveMetricEdit(cardId, index)}
                                  className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                                  title="Save"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M5 13l4 4L19 7"
                                    />
                                  </svg>
                                </button>
                                <button
                                  onClick={() => cancelMetricEdit(cardId)}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Cancel"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M6 18L18 6M6 6l12 12"
                                    />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div className="flex items-center justify-between w-full">
                              <div
                                className="flex flex-wrap gap-1 flex-1 min-w-0"
                                data-id={index + 1}
                              >
                                {metric.events && metric.events.length > 0 ? (
                                  metric.events.map((event, eventIndex) => (
                                    <div
                                      key={`event-${eventIndex}`}
                                      className="bg-gray-100 rounded px-1.5 py-0.5 text-xs"
                                    >
                                      {event.name || event.event_name || event}
                                    </div>
                                  ))
                                ) : (
                                  <span className="text-gray-400 text-xs italic">
                                    No event
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center gap-1">
                                <button
                                  onClick={() =>
                                    startMetricEdit(
                                      cardId,
                                      index,
                                      getDisplayName(metric)
                                    )
                                  }
                                  className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0 p-1 rounded hover:bg-blue-50"
                                  title="Edit"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                                    />
                                  </svg>
                                </button>
                                <button
                                  onClick={() => deleteMetric(cardId, index)}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Delete"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                                    />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      </React.Fragment>
                    ))
                  ) : (
                    <div className="text-gray-400 text-xs italic">
                      No metrics added
                    </div>
                  )}
                  {/* Add New Metric Button */}

                  {editingMetricIndex[cardId] == null && (
                    <div className="mt-2">
                      {addingMetric[cardId] ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={newMetricValue[cardId] || ""}
                            onChange={(e) =>
                              setNewMetricValue((prev) => ({
                                ...prev,
                                [cardId]: e.target.value,
                              }))
                            }
                            placeholder="Enter metric name"
                            className="border rounded px-2 py-1 text-xs w-[200px]"
                            onKeyDown={(e) => {
                              if (e.key === "Enter") addNewMetric(cardId);
                              if (e.key === "Escape") {
                                setAddingMetric((prev) => ({
                                  ...prev,
                                  [cardId]: false,
                                }));
                                setNewMetricValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewEventValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                              }
                            }}
                          />
                          <SearchableDropdown
                            value={newEventValue[cardId] || ""}
                            onChange={(value) =>
                              setNewEventValue((prev) => ({
                                ...prev,
                                [cardId]: value,
                              }))
                            }
                            options={availableEvents}
                            selectedItems={cardMetrics
                              .flatMap((m) => m.events || [])
                              .map((e) => e.name || e.event_name || "")}
                            placeholder={
                              isLoadingApiEvents
                                ? "Loading events..."
                                : "Select event"
                            }
                            allowClear={true}
                            className="w-[200px] text-xs"
                            disabled={isLoadingApiEvents}
                          />
                          <div className="flex items-center gap-0.5 flex-shrink-0">
                            <button
                              onClick={() => addNewMetric(cardId)}
                              className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                              title="Save"
                              disabled={
                                !newMetricValue[cardId]?.trim() ||
                                !newEventValue[cardId]?.trim()
                              }
                            >
                              <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-3 w-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M5 13l4 4L19 7"
                                />
                              </svg>
                            </button>
                            <button
                              onClick={() => {
                                setAddingMetric((prev) => ({
                                  ...prev,
                                  [cardId]: false,
                                }));
                                setNewMetricValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewEventValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                              }}
                              className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                              title="Cancel"
                            >
                              <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-3 w-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M6 18L18 6M6 6l12 12"
                                />
                              </svg>
                            </button>
                          </div>
                        </div>
                      ) : (
                        <button
                          onClick={() =>
                            setAddingMetric((prev) => ({
                              ...prev,
                              [cardId]: true,
                            }))
                          }
                          className="text-blue-500 hover:text-blue-700 text-xs flex items-center gap-1"
                        >
                          <svg
                            xmlns="http://www.w3.org/2000/svg"
                            className="h-4 w-4"
                            fill="none"
                            viewBox="0 0 24 24"
                            stroke="currentColor"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M12 4v16m8-8H4"
                            />
                          </svg>
                          Add Metric
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
            {/* Dimensions, eVars, and Props Section */}
            <div className="flex flex-col w-1/2">
              <div className="mb-4">
                <div className="grid grid-cols-[45%,45%] items-start gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">
                      Dimensions:
                    </h4>
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">
                      eVars:
                    </h4>
                  </div>
                  {cardDimensions.length > 0 ? (
                    cardDimensions.map((dimension, index) => (
                      <React.Fragment
                        key={dimension.dimension_id || `dimension-${index}`}
                      >
                        <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                          {editingDimensionIndex[cardId] === index ? (
                            <div className="flex items-center w-full pr-2">
                              <input
                                type="text"
                                value={editingDimensionValue[cardId] || ""}
                                onChange={(e) =>
                                  setEditingDimensionValue((prev) => ({
                                    ...prev,
                                    [cardId]: e.target.value,
                                  }))
                                }
                                onKeyDown={(e) => {
                                  if (e.key === "Enter")
                                    saveDimensionEdit(cardId, index);
                                  if (e.key === "Escape")
                                    cancelDimensionEdit(cardId);
                                }}
                                className="border rounded px-1 py-0.5 text-xs flex-1 min-w-0"
                                autoFocus
                              />
                            </div>
                          ) : (
                            <span className="text-xs">
                              {getDisplayName(dimension)}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center w-full">
                          {editingDimensionIndex[cardId] === index ? (
                            <div className="flex items-center w-full gap-1">
                              <div className="flex-1 min-w-0">
                                <SearchableDropdown
                                  value={getCurrentEVar(dimension)}
                                  onChange={(value) =>
                                    updateDimensionEVar(index, value)
                                  }
                                  options={availableEVars}
                                  selectedItems={cardDimensions
                                    .flatMap((d) => d.evars || [])
                                    .map((e) => e.name || e.evar_name || "")}
                                  placeholder={
                                    isLoadingApiEVars
                                      ? "Loading eVars..."
                                      : "Select eVar"
                                  }
                                  allowClear={true}
                                  className="w-[200px] text-xs"
                                  disabled={isLoadingApiEVars}
                                />
                              </div>
                              <div className="flex items-center gap-0.5 flex-shrink-0">
                                <button
                                  onClick={() =>
                                    saveDimensionEdit(cardId, index)
                                  }
                                  className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                                  title="Save"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M5 13l4 4L19 7"
                                    />
                                  </svg>
                                </button>
                                <button
                                  onClick={() => cancelDimensionEdit(cardId)}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Cancel"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M6 18L18 6M6 6l12 12"
                                    />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div className="flex items-center justify-between w-full">
                              <div className="flex flex-wrap gap-1 flex-1 min-w-0">
                                {dimension.evars &&
                                  dimension.evars.length > 0 ? (
                                  dimension.evars.map((evar, evarIndex) => (
                                    <div
                                      key={`evar-${evarIndex}`}
                                      className="bg-gray-100 rounded px-1.5 py-0.5 text-xs"
                                    >
                                      {evar.name || evar.evar_name || evar}
                                    </div>
                                  ))
                                ) : (
                                  <span className="text-gray-400 text-xs italic">
                                    No eVar
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center gap-1">
                                <button
                                  onClick={() =>
                                    startDimensionEdit(
                                      cardId,
                                      index,
                                      getDisplayName(dimension)
                                    )
                                  }
                                  className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0 p-1 rounded hover:bg-blue-50"
                                  title="Edit"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                                    />
                                  </svg>
                                </button>
                                <button
                                  onClick={() => deleteDimension(cardId, index)}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Delete"
                                >
                                  <svg
                                    xmlns="http://www.w3.org/2000/svg"
                                    className="h-3 w-3"
                                    fill="none"
                                    viewBox="0 0 24 24"
                                    stroke="currentColor"
                                  >
                                    <path
                                      strokeLinecap="round"
                                      strokeLinejoin="round"
                                      strokeWidth={2}
                                      d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                                    />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      </React.Fragment>
                    ))
                  ) : (
                    <div className="text-gray-400 text-xs italic">
                      No dimensions added
                    </div>
                  )}
                  {/* Add New Dimension Button */}
                  {editingDimensionIndex[cardId] == null && (
                    <div className="mt-2 col-span-2">
                      {addingDimension[cardId] ? (
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={newDimensionValue[cardId] || ""}
                            onChange={(e) =>
                              setNewDimensionValue((prev) => ({
                                ...prev,
                                [cardId]: e.target.value,
                              }))
                            }
                            placeholder="Enter dimension name"
                            className="border rounded px-2 py-1 text-xs w-[200px]"
                            onKeyDown={(e) => {
                              if (e.key === "Enter") addNewDimension(cardId);
                              if (e.key === "Escape") {
                                setAddingDimension((prev) => ({
                                  ...prev,
                                  [cardId]: false,
                                }));
                                setNewDimensionValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewEVarValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewPropValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                              }
                            }}
                          />
                          <SearchableDropdown
                            value={newEVarValue[cardId] || ""}
                            onChange={(value) =>
                              setNewEVarValue((prev) => ({
                                ...prev,
                                [cardId]: value,
                              }))
                            }
                            options={availableEVars}
                            selectedItems={cardDimensions
                              .flatMap((d) => d.evars || [])
                              .map((e) => e.name || e.evar_name || "")}
                            placeholder={
                              isLoadingApiEVars
                                ? "Loading eVars..."
                                : "Select eVar"
                            }
                            allowClear={true}
                            className="w-[200px] text-xs"
                            disabled={isLoadingApiEVars}
                          />
                          <div className="flex items-center gap-0.5 flex-shrink-0">
                            <button
                              onClick={() => addNewDimension(cardId)}
                              className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                              title="Save"
                              disabled={
                                !newDimensionValue[cardId]?.trim() ||
                                !newEVarValue[cardId]?.trim()
                              }
                            >
                              <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-3 w-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M5 13l4 4L19 7"
                                />
                              </svg>
                            </button>
                            <button
                              onClick={() => {
                                setAddingDimension((prev) => ({
                                  ...prev,
                                  [cardId]: false,
                                }));
                                setNewDimensionValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewEVarValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                                setNewPropValue((prev) => ({
                                  ...prev,
                                  [cardId]: "",
                                }));
                              }}
                              className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                              title="Cancel"
                            >
                              <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-3 w-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M6 18L18 6M6 6l12 12"
                                />
                              </svg>
                            </button>
                          </div>
                        </div>
                      ) : (
                        <button
                          onClick={() =>
                            setAddingDimension((prev) => ({
                              ...prev,
                              [cardId]: true,
                            }))
                          }
                          className="text-blue-500 hover:text-blue-700 text-xs flex items-center gap-1"
                        >
                          <svg
                            xmlns="http://www.w3.org/2000/svg"
                            className="h-4 w-4"
                            fill="none"
                            viewBox="0 0 24 24"
                            stroke="currentColor"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M12 4v16m8-8H4"
                            />
                          </svg>
                          Add Dimension
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      );
    });
  };
  const isAnyCardEditing =
    Object.values(editingMetricIndex).some(
      (idx) => idx !== null && idx !== undefined
    ) ||
    Object.values(editingDimensionIndex).some(
      (idx) => idx !== null && idx !== undefined
    ) ||
    Object.values(addingMetric).some((adding) => adding === true) ||
    Object.values(addingDimension).some((adding) => adding === true);
  // --- Add these lines ---
  const [isDirty, setIsDirty] = useState(false);
  const [isValid, setIsValid] = useState(false);
  useEffect(() => {
    const errors = validateSelections(
      goals,
      categories,
      kpis,
      metrics,
      dimensions
    );
    setIsValid(errors.length === 0);
  }, [goals, categories, kpis, metrics, dimensions]);
  const handleEdit = () => setIsDirty(true);
  const handleSave = async () => {
    setIsSaving(true);
    try {
      // Get the complete KPI data from localStorage which includes all updates
      const storedCompleteData = localStorage.getItem("completeKpiData");
      const completeKpiData = storedCompleteData
        ? JSON.parse(storedCompleteData)
        : {};

      // Build the complete details data structure using the stored data
      const completeDetailsData = {
        project_title: projectTitle || "Project",
        goals: goals.map((goal) => {
          const goalId = goal.id || goal.goal_id;

          return {
            goal_id: goalId,
            goal_name: goal.name || goal.goal_name,
            is_custom: goal.is_custom || false,
            kpi_categories: categories
              .filter((cat) => categoryGoalMap[cat.kpi_category_id] === goalId)
              .map((category) => ({
                kpi_category_id: category.kpi_category_id,
                kpi_category_name: category.kpi_category_name,
                is_custom: category.is_custom || false,
                kpis: kpis
                  .filter(
                    (kpi) =>
                      kpiCategoryMap[kpi.kpi_id] === category.kpi_category_id
                  )
                  .map((kpi) => {
                    const kpiId = kpi.kpi_id;

                    // Get the updated data from completeKpiData if it exists
                    const storedKpiData = completeKpiData[kpiId] || {};

                    // Use stored metrics if available, otherwise use original
                    const kpiMetrics =
                      storedKpiData.metrics?.data ||
                      metrics.filter(
                        (metric) => metricKpiMap[metric.metric_id] === kpiId
                      );

                    // Use stored dimensions if available, otherwise use original
                    const kpiDimensions =
                      storedKpiData.dimensions?.data ||
                      dimensions.filter(
                        (dimension) =>
                          dimensionKpiMap[dimension.dimension_id] === kpiId
                      );

                    return {
                      kpi_id: kpiId,
                      kpi_name: kpi.kpi_name,
                      is_custom: kpi.is_custom || false,
                      metrics: kpiMetrics.map((metric) => ({
                        metric_id: metric.metric_id || Date.now(),
                        metric_name: metric.name || metric.metric_name,
                        is_custom: metric.is_custom || false,
                        events: Array.isArray(metric.events)
                          ? metric.events.map((event, index) => ({
                            event_id: event.event_id || event.id || Date.now() + index,
                            event_name: event.name || event.event_name,
                            is_custom: event.is_custom || false,
                          }))
                          : Array.isArray(metric.events?.data)
                            ? metric.events.data.map((event, index) => ({
                              event_id: event.event_id || event.id || Date.now() + index,
                              event_name: event.name || event.event_name,
                              is_custom: event.is_custom || false,
                            }))
                            : [], // Empty array if no events
                      })),
                      dimensions: kpiDimensions.map((dimension, dimIndex) => ({
                        dimension_id:
                          dimension.dimension_id ||
                          Date.now() + dimIndex * 1000,
                        dimension_name:
                          dimension.name || dimension.dimension_name,
                        is_custom: dimension.is_custom || false,
                        evars: (Array.isArray(dimension.evars)
                          ? dimension.evars
                          : Array.isArray(dimension.evars?.data)
                            ? dimension.evars.data
                            : []
                        ).map((evar, index) => ({
                          evar_id:
                            evar.evar_id ||
                            evar.id ||
                            Date.now() + dimIndex * 1000 + index,
                          evar_name: evar.name || evar.evar_name,
                          is_custom: evar.is_custom || false,
                        })),
                        properties: (Array.isArray(dimension.properties)
                          ? dimension.properties
                          : Array.isArray(dimension.properties?.data)
                            ? dimension.properties.data
                            : []
                        ).map((prop, index) => ({
                          property_id:
                            prop.property_id ||
                            prop.id ||
                            Date.now() + dimIndex * 2000 + index,
                          property_name: prop.name || prop.property_name,
                          is_custom: prop.is_custom || false,
                        })),
                      })),
                    };
                  }),
              })),
          };
        }),
      };

      console.log("Sending data to API:", completeDetailsData); // Debug log

      // Send to API
      const response = await saveProjectCompleteDetails(projectId, completeDetailsData);

      // Show success message
      addToast("Project details saved successfully!", "success", 3000);

      // Reset dirty state
      setIsDirty(false);

      // Navigate after a delay
      setTimeout(() => {
        navigate({ to: "/projects" });
      }, 1000);
    } catch (error) {
      console.error("Error saving project details:", error);
      addToast(
        `Failed to save project details: ${error.message}`,
        "error",
        5000
      );
    } finally {
      setIsSaving(false);
    }
  };
  // --- End add ---
  // --- Add: Ensure Download XDR is enabled after initial load if valid ---
  useEffect(() => {
    // Only run if all selection data is loaded (not empty)
    if (
      goals.length &&
      categories.length &&
      kpis.length &&
      metrics.length &&
      dimensions.length
    ) {
      const errors = validateSelections(
        goals,
        categories,
        kpis,
        metrics,
        dimensions
      );
      setIsValid(errors.length === 0);
      setIsDirty(false);
      setEditModeCards((prev) => {
        const newState = { ...prev };
        Object.keys(newState).forEach((k) => {
          newState[k] = false;
        });
        return newState;
      });
    }
  }, [goals, categories, kpis, metrics, dimensions]);
  return (
    <div className="p-6">
      {/* Confirmation Dialog */}
      <ConfirmationDialog
        isOpen={showDeleteConfirmation}
        message={`Are you sure you want to delete this ${deleteItemType}?`}
        onConfirm={
          deleteItemType === "metric"
            ? handleConfirmMetricDeletion
            : handleConfirmDimensionDeletion
        }
        onCancel={handleCancelDeletion}
      />
      <div className="flex justify-between items-center mb-4">
        {/* Left side: Back button and title */}
        <div className="flex items-center">
          <button
            onClick={onBack}
            className="mr-4 text-gray-500 hover:text-gray-700"
          >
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
            <h1 className="text-2xl font-bold">
              {projectTitle || "Project Dashboard"}
            </h1>
            <p className="text-gray-600">Selection Summary</p>
          </div>
        </div>
        {/* Right side: Save All and Download XDR buttons */}
        <div className="flex space-x-2">
          <button
            onClick={onReset}
            disabled={isSaving || isAnyCardEditing}
            className={`px-4 py-2 rounded-md ${isSaving || isAnyCardEditing
              ? "bg-red-400 text-gray-600 cursor-not-allowed"
              : "bg-red-600 text-white hover:bg-red-700"
              }`}
          >
            {isSaving ? "Resetting..." : "Reset"}
          </button>
          <button
            onClick={() => {
              // onSaveAll()
              handleSave();
            }}
            // disabled={!isDirty || !isValid || isSaving || isAnyCardEditing}
            disabled={isSaving || isAnyCardEditing}
            // className={`px-4 py-2 rounded-md ${!isDirty || !isValid || isSaving || isAnyCardEditing
            className={`px-4 py-2 rounded-md ${isSaving || isAnyCardEditing
              ? "bg-gray-400 text-gray-600 cursor-not-allowed"
              : "bg-green-600 text-white hover:bg-green-700"
              }`}
          >
            {isSaving ? "Saving..." : "Save My Goals"}
          </button>
          <button
            onClick={onExport}
            // disabled={!isValid || isDirty || isExporting || isAnyCardEditing}
            disabled={isSaving || isAnyCardEditing}
            // className={`px-4 py-2 rounded-md ${!isValid || isDirty || isExporting || isAnyCardEditing
            className={`px-4 py-2 rounded-md ${isSaving || isAnyCardEditing
              ? "bg-gray-400 text-gray-600 cursor-not-allowed"
              : "bg-[#000000] text-white hover:bg-gray-800"
              }`}
          >
            {isExporting ? "Exporting..." : "Download XDR"}
          </button>
        </div>
      </div>
      {/* Render the deduplicated cards */}
      {renderCards()}
      <ToastContainer toasts={toasts} removeToast={removeToast} />
    </div>
  );
};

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
const validateSelections = (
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
const ProjectDetailsScreen = () => {
  const { projectId } = useParams({ from: projectDetailsRoute.id });
  const navigate = useNavigate();
  const location = useLocation();
  const navigationState = location.state || {};
  const hasPreloadedData = navigationState.preloadedData === true;
  const preloadedCompleteDetails = navigationState.completeDetails;
  // State for API data
  const [goals, setGoals] = useState([]);
  const [kpiCategories, setKpiCategories] = useState([]);
  const [kpis, setKpis] = useState([]);
  const [metrics, setMetrics] = useState([]);
  const [dimensions, setDimensions] = useState([]);
  // State for selections (without localStorage persistence)
  const [selectedGoals, setSelectedGoals] = useState([]);
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [selectedKPIs, setSelectedKPIs] = useState([]);
  const [selectedMetrics, setSelectedMetrics] = useState([]);
  const [selectedDimensions, setSelectedDimensions] = useState([]);
  const [selectedEvents, setSelectedEvents] = useState([]);
  const [selectedEVars, setSelectedEVars] = useState([]);
  const [selectedProps, setSelectedProps] = useState([]);
  // Track which goal each KPI category, KPI, etc. belongs to for consistent coloring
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
  const [isLoadingMetricsAndDimensions, setIsLoadingMetricsAndDimensions] =
    useState(false);
  const [isLoadingCompleteDetails, setIsLoadingCompleteDetails] =
    useState(false);
  // Export state
  const [isExporting, setIsExporting] = useState(false);
  // Show summary state
  const [showSummary, setShowSummary] = useState(false);
  const { toasts, addToast, removeToast } = useToast();
  const [relationshipDataCache, setRelationshipDataCache] = useState({});
  const [isSaving, setIsSaving] = useState(false);
  // Fetch project data
  const [noIndustryId, setNoIndustryId] = useState(false);
  const { data: projects = [], isLoading: isLoadingProjects } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });
  const project = projects.find((p) => p.id?.toString() === projectId);
  const areAllKPIsSelected = () => {
    return kpis.length > 0 && selectedKPIs.length === kpis.length;
  };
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
          // Process categories and build mapping
          const allCategories = [];
          const categoryGoalMapping = {};
          const kpiCategoryMapping = {};
          const completeData = {};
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
                allCategories.push(categoryWithGoal);
                // Build category-goal mapping
                categoryGoalMapping[category.kpi_category_id] = goal.goal_id;
                categoryGoalMapping[
                  `${category.kpi_category_id}_${goal.goal_id}`
                ] = goal.goal_id;
                // Process KPIs
                if (category.kpis && Array.isArray(category.kpis)) {
                  category.kpis.forEach((kpi) => {
                    kpiCategoryMapping[kpi.kpi_id] = category.kpi_category_id;
                    // Build complete data structure for each KPI
                    completeData[kpi.kpi_id] = {
                      kpi_id: kpi.kpi_id,
                      kpi_name: kpi.kpi_name,
                      metrics: {
                        data: kpi.metrics
                          ? kpi.metrics.map((metric) => ({
                            metric_id: metric.metric_id,
                            metric_name: metric.metric_name,
                            name: metric.metric_name,
                            events: {
                              data: metric.events
                                ? metric.events.map((event) => ({
                                  id: event.event_id,
                                  event_id: event.event_id,
                                  name: event.event_name,
                                  event_name: event.event_name,
                                }))
                                : [],
                            },
                          }))
                          : [],
                      },
                      dimensions: {
                        data: kpi.dimensions
                          ? kpi.dimensions.map((dimension) => ({
                            dimension_id: dimension.dimension_id,
                            dimension_name: dimension.dimension_name,
                            name: dimension.dimension_name,
                            evars: {
                              data: dimension.evars
                                ? dimension.evars.map((evar) => ({
                                  id: evar.evar_id,
                                  evar_id: evar.evar_id,
                                  name: evar.evar_name,
                                  evar_name: evar.evar_name,
                                }))
                                : [],
                            },
                            properties: {
                              data: dimension.properties
                                ? dimension.properties.map((prop) => ({
                                  id: prop.property_id,
                                  property_id: prop.property_id,
                                  name: prop.property_name,
                                  property_name: prop.property_name,
                                }))
                                : [],
                            },
                          }))
                          : [],
                      },
                    };
                  });
                }
              });
            }
          });
          // Set all the processed data
          setSelectedCategories(allCategories);
          setCategoryGoalMap(categoryGoalMapping);
          setKpiCategoryMap(kpiCategoryMapping);
          setCompleteKpiData(completeData);
          // Store in localStorage
          localStorage.setItem(
            "selectedCategories",
            JSON.stringify(allCategories)
          );
          localStorage.setItem(
            "categoryGoalMap",
            JSON.stringify(categoryGoalMapping)
          );
          localStorage.setItem(
            "kpiCategoryMap",
            JSON.stringify(kpiCategoryMapping)
          );
          localStorage.setItem("completeKpiData", JSON.stringify(completeData));
          // Extract all KPIs, metrics, dimensions, events, evars, props
          const allKPIs = [];
          const allMetrics = [];
          const allDimensions = [];
          const allEvents = new Set();
          const allEVars = new Set();
          const allProps = new Set();
          const metricKpiMapping = {};
          const dimensionKpiMapping = {};
          Object.entries(completeData).forEach(([kpiId, kpiData]) => {
            // Find the original KPI details
            let kpiDetails = null;
            details.goals.forEach((goal) => {
              goal.kpi_categories?.forEach((category) => {
                const foundKpi = category.kpis?.find(
                  (k) => k.kpi_id === Number.parseInt(kpiId)
                );
                if (foundKpi) {
                  kpiDetails = {
                    ...foundKpi,
                    kpi_goal_id: goal.goal_id,
                    kpi_category_id: category.kpi_category_id,
                  };
                }
              });
            });
            if (kpiDetails) {
              allKPIs.push({
                kpi_id: Number.parseInt(kpiId),
                kpi_name: kpiData.kpi_name,
                kpi_goal_id: kpiDetails.kpi_goal_id,
                kpi_category_id: kpiDetails.kpi_category_id,
              });
            }
            // Process metrics
            kpiData.metrics.data.forEach((metric) => {
              allMetrics.push(metric);
              metricKpiMapping[metric.metric_id] = Number.parseInt(kpiId);
              // Collect events
              metric.events.data.forEach((event) => {
                allEvents.add(event.event_name || event.name);
              });
            });
            // Process dimensions
            kpiData.dimensions.data.forEach((dimension) => {
              allDimensions.push(dimension);
              dimensionKpiMapping[dimension.dimension_id] =
                Number.parseInt(kpiId);
              // Collect eVars
              dimension.evars.data.forEach((evar) => {
                allEVars.add(evar.evar_name || evar.name);
              });
              // Collect props
              dimension.properties.data.forEach((prop) => {
                allProps.add(prop.property_name || prop.name);
              });
            });
          });
          // Set all the extracted data
          setSelectedKPIs(allKPIs);
          setSelectedMetrics(allMetrics);
          setSelectedDimensions(allDimensions);
          setSelectedEvents(Array.from(allEvents));
          setSelectedEVars(Array.from(allEVars));
          setSelectedProps(Array.from(allProps));
          setMetricKpiMap(metricKpiMapping);
          setDimensionKpiMap(dimensionKpiMapping);
          // Also set the base arrays for display
          setKpis(allKPIs);
          setMetrics(allMetrics);
          setDimensions(allDimensions);
          // Store in localStorage
          localStorage.setItem("selectedKPIs", JSON.stringify(allKPIs));
          localStorage.setItem("selectedMetrics", JSON.stringify(allMetrics));
          localStorage.setItem(
            "selectedDimensions",
            JSON.stringify(allDimensions)
          );
          localStorage.setItem(
            "selectedEvents",
            JSON.stringify(Array.from(allEvents))
          );
          localStorage.setItem(
            "selectedEVars",
            JSON.stringify(Array.from(allEVars))
          );
          localStorage.setItem(
            "selectedProps",
            JSON.stringify(Array.from(allProps))
          );
          localStorage.setItem(
            "metricKpiMap",
            JSON.stringify(metricKpiMapping)
          );
          localStorage.setItem(
            "dimensionKpiMap",
            JSON.stringify(dimensionKpiMapping)
          );
        }
      } catch (error) {
        console.error("Error processing pre-loaded data:", error);
        // Optionally show an error message to the user
        addToast(
          "Error loading saved configuration. Starting fresh.",
          "error",
          5000
        );
        // Reset to normal flow
        setShowSummary(false);
      }
    }
  }, [hasPreloadedData, preloadedCompleteDetails]);
  // Fetch goals on component mount
  // Update the useEffect for loading goals to pass the industry_id
  useEffect(() => {
    const loadGoals = async () => {
      setIsLoadingGoals(true);
      try {
        // Get the industry_id from the selected project
        const industryId = project?.project_industry_id;
        if (!industryId) {
          console.error("No industry ID available for the project");
          setGoals([]);
          setIsLoadingGoals(false);
          setNoIndustryId(true);
          return;
        }
        setNoIndustryId(false);
        const fetchedGoals = await fetchGoals(industryId);
        setGoals(fetchedGoals);
        // Define professional colors for left border indicators
        const colorClasses = [
          "blue",
          "indigo",
          "purple",
          "pink",
          "rose",
          "orange",
          "amber",
          "yellow",
          "lime",
          "green",
          "emerald",
          "teal",
          "cyan",
          "sky",
          "violet",
        ];
        // Initialize color map for goals with rotating colors
        const colorMap = {};
        fetchedGoals.forEach((goal, index) => {
          // Use modulo to cycle through the colors for unlimited goals
          const colorIndex = index % colorClasses.length;
          colorMap[goal.id] = colorClasses[colorIndex];
        });
        setGoalColorMap(colorMap);
      } catch (error) {
        console.error("Error fetching goals:", error);
      }
      setIsLoadingGoals(false);
    };

    // Only load goals when project data is available
    if (project) {
      loadGoals();
    }
  }, [project]);
  // Fetch KPI categories when goals are selected
  useEffect(() => {
    const loadKpiCategories = async () => {
      if (
        !selectedGoals ||
        !Array.isArray(selectedGoals) ||
        selectedGoals.length === 0
      ) {
        setKpiCategories([]);
        setCategoryGoalMap({});
        return;
      }
      setIsLoadingCategories(true);
      try {
        // Extract goal IDs from selected goals with safe access
        const goalIds = selectedGoals
          .filter((goal) => goal && goal.id) // Ensure goal exists and has an id
          .map((goal) => goal.id);
        if (goalIds.length > 0) {
          // Make single API call with all goal IDs
          const result = await fetchKpiCategoriesByGoal(goalIds);
          // Check if result has the expected structure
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
  // Updated useEffect for fetching KPIs when categories are selected
  useEffect(() => {
    const loadKpis = async () => {
      if (!selectedCategories.length || !selectedGoals.length) {
        setKpis([]);
        return;
      }
      setIsLoadingKpis(true);
      const kpiToCategoryMap = {};
      try {
        // Extract category IDs from selected categories
        const categoryIds = selectedCategories
          .map((category) => category.kpi_category_id)
          .filter((id) => id);
        // Extract goal IDs from selected goals
        const goalIds = selectedGoals.map((goal) => goal.id).filter((id) => id);
        if (categoryIds.length > 0 && goalIds.length > 0) {
          const fetchedKpis = await fetchKpisByCategory(categoryIds, goalIds);
          // CORRECT FILTERING: Match both category AND goal
          const filteredKpis = fetchedKpis.filter((kpi) => {
            // Find if this KPI matches any selected category-goal combination
            const matchesSelectedCategoryGoal = selectedCategories.some(
              (category) => {
                const categoryMatch =
                  category.kpi_category_id === kpi.kpi_category_id;
                const goalMatch =
                  category.associated_goal_id === kpi.kpi_goal_id;
                if (categoryMatch && goalMatch) {
                  return true;
                }
                if (categoryMatch && !goalMatch) {
                }
                return false;
              }
            );
            return matchesSelectedCategoryGoal;
          });
          // Transform the response to match our expected format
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
  // ADD this new function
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
          // Process and cache the complete data structure FIRST
          const processedCompleteData = processRelationshipData(
            relationshipsData,
            selectedKPIs
          );
          setCompleteKpiData(processedCompleteData);
          // Extract ALL available events, eVars, and props from complete relationship data
          const { allEvents, allEVars, allProps } =
            extractAllItemsFromRelationships(relationshipsData);
          // Process metrics and dimensions (existing code)
          if (
            relationshipsData.metrics &&
            relationshipsData.metrics.length > 0
          ) {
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
          if (
            relationshipsData.dimensions &&
            relationshipsData.dimensions.length > 0
          ) {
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
          // Update the event, evar, and prop states with ALL available items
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
  const getLeftBorderClass = (itemId, itemType, contextGoalId) => {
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
    // If a contextGoalId is provided, use it instead of the derived goalId
    if (contextGoalId) {
      goalId = contextGoalId;
    }
    // If we found a valid goalId and it has a color in the map
    if (goalId && goalColorMap[goalId]) {
      // Get the color class
      const colorName = goalColorMap[goalId];
      // Use a switch statement to return hardcoded Tailwind classes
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
          return "border-l-4 border-gray-500 bg-gray-50 pl-2"; // Fallback color
      }
    }
    return "border-l-4 border-transparent pl-2"; // Default border
  };
  // Toggle goal selection
  const handleGoalToggle = (goal) => {
    const goalColor = goalColorMap[goal.id];
    let newSelectedGoals;
    // Check if we're unchecking
    const isUnchecking = selectedGoals.some((g) => g.id === goal.id);
    if (isUnchecking) {
      // Remove this goal
      newSelectedGoals = selectedGoals.filter((g) => g.id !== goal.id);
      // Find categories that belong to this goal and filter them out
      const categoriesToRemove = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id];
        return categoryGoalId === goal.id;
      });
      const categoryIdsToRemove = categoriesToRemove.map(
        (c) => c.kpi_category_id
      );
      // Remove categories
      const newSelectedCategories = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id];
        return categoryGoalId !== goal.id;
      });
      // Find KPIs that belong to the removed categories
      const kpisToRemove = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id];
        return categoryIdsToRemove.includes(categoryId);
      });
      const kpiIdsToRemove = kpisToRemove.map((k) => k.kpi_id);
      // Remove KPIs
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id];
        return !categoryIdsToRemove.includes(categoryId);
      });
      // Remove metrics that belong to removed KPIs
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id];
        return !kpiIdsToRemove.includes(kpiId);
      });
      // Remove dimensions that belong to removed KPIs
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id];
        return !kpiIdsToRemove.includes(kpiId);
      });
      // Clear events, eVars, and props related to removed items
      const newSelectedEvents = [];
      const newSelectedEVars = [];
      const newSelectedProps = [];
      // Update all states
      setSelectedCategories(newSelectedCategories);
      setSelectedKPIs(newSelectedKPIs);
      setSelectedMetrics(newSelectedMetrics);
      setSelectedDimensions(newSelectedDimensions);
      setSelectedEvents(newSelectedEvents);
      setSelectedEVars(newSelectedEVars);
      setSelectedProps(newSelectedProps);
      // Clear from localStorage
      try {
        localStorage.setItem(
          "selectedCategories",
          JSON.stringify(newSelectedCategories)
        );
        localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs));
      } catch (error) {
        console.error("Error updating localStorage:", error);
      }
    } else {
      // Just add this goal to selection
      newSelectedGoals = [...selectedGoals, goal];
    }
    // Update goals selection
    setSelectedGoals(newSelectedGoals);
    // Store selected goals in localStorage
    try {
      localStorage.setItem("selectedGoals", JSON.stringify(newSelectedGoals));
    } catch (error) {
      console.error("Error storing goals in localStorage:", error);
    }
  };
  // Store metrics in localStorage
  useEffect(() => {
    if (selectedMetrics.length > 0) {
      try {
        localStorage.setItem(
          "selectedMetrics",
          JSON.stringify(selectedMetrics)
        );
      } catch (error) {
        console.error("Error storing metrics in localStorage:", error);
      }
    }
  }, [selectedMetrics]);
  // Store dimensions in localStorage
  useEffect(() => {
    if (selectedDimensions.length > 0) {
      try {
        localStorage.setItem(
          "selectedDimensions",
          JSON.stringify(selectedDimensions)
        );
      } catch (error) {
        console.error("Error storing dimensions in localStorage:", error);
      }
    }
  }, [selectedDimensions]);
  // Store events in localStorage
  useEffect(() => {
    if (selectedEvents.length > 0) {
      try {
        localStorage.setItem("selectedEvents", JSON.stringify(selectedEvents));
      } catch (error) {
        console.error("Error storing events in localStorage:", error);
      }
    }
  }, [selectedEvents]);
  // Store eVars in localStorage
  useEffect(() => {
    if (selectedEVars.length > 0) {
      try {
        localStorage.setItem("selectedEVars", JSON.stringify(selectedEVars));
      } catch (error) {
        console.error("Error storing eVars in localStorage:", error);
      }
    }
  }, [selectedEVars]);
  // Store props in localStorage
  useEffect(() => {
    if (selectedProps.length > 0) {
      try {
        localStorage.setItem("selectedProps", JSON.stringify(selectedProps));
      } catch (error) {
        console.error("Error storing props in localStorage:", error);
      }
    }
  }, [selectedProps]);
  // Store complete KPI data in localStorage
  useEffect(() => {
    if (Object.keys(completeKpiData).length > 0) {
      try {
        localStorage.setItem(
          "completeKpiData",
          JSON.stringify(completeKpiData)
        );
      } catch (error) {
        console.error(
          "Error storing complete KPI data in localStorage:",
          error
        );
      }
    }
  }, [completeKpiData]);
  // Load stored data on component mount
  useEffect(() => {
    const loadStoredData = () => {
      try {
        // Load stored metrics
        const storedMetrics = localStorage.getItem("selectedMetrics");
        if (storedMetrics) {
          const parsedMetrics = JSON.parse(storedMetrics);
          if (
            validateStoredData("metrics", parsedMetrics, [
              "metric_id",
              "metric_name",
            ])
          ) {
            setSelectedMetrics(parsedMetrics);
            setMetrics(parsedMetrics);
          }
        }
        // Load stored dimensions
        const storedDimensions = localStorage.getItem("selectedDimensions");
        if (storedDimensions) {
          const parsedDimensions = JSON.parse(storedDimensions);
          if (
            validateStoredData("dimensions", parsedDimensions, [
              "dimension_id",
              "dimension_name",
            ])
          ) {
            setSelectedDimensions(parsedDimensions);
            setDimensions(parsedDimensions);
          }
        }
        // Load stored events
        const storedEvents = localStorage.getItem("selectedEvents");
        if (storedEvents) {
          const parsedEvents = JSON.parse(storedEvents);
          setSelectedEvents(parsedEvents);
        }
        // Load stored eVars
        const storedEVars = localStorage.getItem("selectedEVars");
        if (storedEVars) {
          const parsedEVars = JSON.parse(storedEVars);
          setSelectedEVars(parsedEVars);
        }
        // Load stored props
        const storedProps = localStorage.getItem("selectedProps");
        if (storedProps) {
          const parsedProps = JSON.parse(storedProps);
          setSelectedProps(parsedProps);
        }
        // Load stored complete KPI data
        const storedCompleteData = localStorage.getItem("completeKpiData");
        if (storedCompleteData) {
          const parsedCompleteData = JSON.parse(storedCompleteData);
          setCompleteKpiData(parsedCompleteData);
        }
        // Load stored mapping data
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
  const handleSaveAll = async () => {
    setIsSaving(true);
    try {
      // Get data from localStorage instead of state
      const getStoredData = (key, fallback = []) => {
        try {
          const stored = localStorage.getItem(key);
          return stored ? JSON.parse(stored) : fallback;
        } catch (error) {
          console.error(`Error getting ${key} from localStorage:`, error);
          return fallback;
        }
      };
      // Retrieve all data from localStorage
      const storedGoals = getStoredData("selectedGoals", selectedGoals);
      const storedCategories = getStoredData(
        "selectedCategories",
        selectedCategories
      );
      const storedKPIs = getStoredData("selectedKPIs", selectedKPIs);
      const storedMetrics = getStoredData("selectedMetrics", selectedMetrics);
      const storedDimensions = getStoredData(
        "selectedDimensions",
        selectedDimensions
      );
      const storedEvents = getStoredData("selectedEvents", selectedEvents);
      const storedEVars = getStoredData("selectedEVars", selectedEVars);
      const storedProps = getStoredData("selectedProps", selectedProps);
      const storedCompleteData = getStoredData(
        "completeKpiData",
        completeKpiData
      );
      // ✅ FIXED: Helper function to get original IDs from completeKpiData
      const getOriginalEventId = (eventName, kpiId) => {
        // Try from stored data first
        // Fallback: Try from DOM (assuming `eventName` appears as text and `data-id` is set)
        const eventDivs = document.querySelectorAll("[data-id]");
        for (const div of eventDivs) {
          if (div.textContent.trim() === eventName) {
            const domId = div.getAttribute("data-id");
            return domId ? Number.parseInt(domId, 10) : null;
          }
        }
        if (
          storedCompleteData[kpiId] &&
          storedCompleteData[kpiId].metrics?.data
        ) {
          for (const metric of storedCompleteData[kpiId].metrics.data) {
            if (metric.events?.data) {
              const event = metric.events.data.find(
                (e) => e.name === eventName || e.event_name === eventName
              );
              if (event) return event.id || event.event_id || domId;
            }
          }
        }
        return null;
      };
      const getOriginalEVarId = (evarName, kpiId) => {
        const evarDivs = document.querySelectorAll("[data-id]");
        let domId = "";
        for (const div of evarDivs) {
          if (div.textContent.trim() === evarName) {
            domId = div.getAttribute("data-id");
            return domId ? Number.parseInt(domId, 10) : null;
          }
        }
        if (storedCompleteData[kpiId]?.dimensions?.data) {
          for (const dimension of storedCompleteData[kpiId].dimensions.data) {
            if (dimension.evars?.data) {
              const evar = dimension.evars.data.find(
                (e) => e.name === evarName || e.evar_name === evarName
              );
              if (evar) return evar.id || evar.evar_id || domId;
            }
          }
        }
        return null;
      };
      const getOriginalPropId = (propName, kpiId) => {
        const elements = document.querySelectorAll("[data-id]");
        for (const el of elements) {
          if (el.textContent.trim() === propName) {
            const id = el.getAttribute("data-id");
            return id ? Number.parseInt(id, 10) : null;
          }
        }
        if (storedCompleteData[kpiId]?.dimensions?.data) {
          for (const dimension of storedCompleteData[kpiId].dimensions.data) {
            if (dimension.properties?.data) {
              const prop = dimension.properties.data.find(
                (p) => p.name === propName || p.property_name === propName
              );
              if (prop) return prop.id || prop.property_id || id;
            }
          }
        }
        // 2. Fallback: try from DOM
        return null;
      };
      // Build the complete details structure using localStorage data with preserved IDs
      const completeDetailsData = {
        project_title: project?.title || "",
        goals: storedGoals.map((goal) => ({
          goal_id: goal.id,
          goal_name: goal.name || goal.goal_name || "",
          kpi_categories: storedCategories
            .filter((category) => {
              const categoryGoalId = categoryGoalMap[category.kpi_category_id];
              return categoryGoalId === goal.id;
            })
            .map((category) => ({
              kpi_category_id: category.kpi_category_id,
              kpi_category_name: category.kpi_category_name,
              kpis: storedKPIs
                .filter((kpi) => {
                  const kpiCategoryId = kpiCategoryMap[kpi.kpi_id];
                  return kpiCategoryId === category.kpi_category_id;
                })
                .map((kpi) => ({
                  kpi_id: kpi.kpi_id,
                  kpi_name: kpi.kpi_name,
                  metrics: storedMetrics
                    .filter((metric) => {
                      const metricKpiId = metricKpiMap[metric.metric_id];
                      return metricKpiId === kpi.kpi_id;
                    })
                    .map((metric) => {
                      // ✅ FIXED: Preserve event IDs from completeKpiData
                      let metricEvents = [];
                      if (metric.events && Array.isArray(metric.events)) {
                        metricEvents = metric.events.map((event) => {
                          const eventName =
                            event.name || event.event_name || "";
                          return {
                            event_id: getOriginalEventId(eventName, kpi.kpi_id),
                            event_name: eventName,
                          };
                        });
                      }
                      return {
                        metric_id: metric.metric_id,
                        metric_name: metric.metric_name,
                        events: metricEvents,
                      };
                    }),
                  dimensions: storedDimensions
                    .filter((dimension) => {
                      const dimensionKpiId =
                        dimensionKpiMap[dimension.dimension_id];
                      return dimensionKpiId === kpi.kpi_id;
                    })
                    .map((dimension) => {
                      // ✅ FIXED: Preserve eVar and prop IDs from completeKpiData
                      let dimensionEvars = [];
                      let dimensionProps = [];
                      if (dimension.evars && Array.isArray(dimension.evars)) {
                        dimensionEvars = dimension.evars.map((evar) => {
                          const evarName = evar.name || evar.evar_name || "";
                          return {
                            evar_id: getOriginalEVarId(evarName, kpi.kpi_id),
                            evar_name: evarName,
                          };
                        });
                      }
                      if (
                        dimension.properties &&
                        Array.isArray(dimension.properties)
                      ) {
                        dimensionProps = dimension.properties.map(
                          (property) => {
                            const propName =
                              property.name || property.property_name || "";
                            return {
                              property_id: getOriginalPropId(
                                propName,
                                kpi.kpi_id
                              ),
                              property_name: propName,
                            };
                          }
                        );
                      }
                      return {
                        dimension_id: dimension.dimension_id,
                        dimension_name: dimension.dimension_name,
                        evars: dimensionEvars,
                        properties: dimensionProps,
                      };
                    }),
                })),
            })),
        })),
      };
      // Make the API call
      const response = await saveProjectCompleteDetails(
        projectId,
        completeDetailsData
      );
      // const savedProjects = JSON.parse(sessionStorage.getItem('lastSavedProjectIds') || '[]')
      // if (!savedProjects.includes(projectId)) {
      //   savedProjects.push(projectId)
      //   sessionStorage.setItem('lastSavedProjectIds', JSON.stringify(savedProjects))
      // }
      // Show success message
      addToast(`Project details saved successfully!`, "success", 3000);
      setTimeout(() => {
        navigate({ to: "/projects" });
      }, 1000);
    } catch (error) {
      console.error("Error saving project details:", error);
      addToast(
        `Failed to save project details: ${error.message}`,
        "error",
        5000
      );
    } finally {
      setIsSaving(false);
    }
  };
  const handleReset = async () => {
    // Show confirmation dialog
    const confirmed = window.confirm(
      "Are you sure you want to reset this project? This will clear all selected data and mark the project as inactive."
    );
    if (!confirmed) return;
    setIsSaving(true); // Reuse existing loading state
    try {
      // Call the reset API
      await resetProject(projectId);
      // Clear all localStorage data
      const keysToRemove = [
        "selectedGoals",
        "selectedCategories",
        "selectedKPIs",
        "selectedMetrics",
        "selectedDimensions",
        "selectedEvents",
        "selectedEVars",
        "selectedProps",
        "completeKpiData",
        "categoryGoalMap",
        "kpiCategoryMap",
        "metricKpiMap",
        "dimensionKpiMap",
      ];
      keysToRemove.forEach((key) => {
        try {
          localStorage.removeItem(key);
        } catch (error) {
          console.error(`Error removing ${key} from localStorage:`, error);
        }
      });
      // Reset all state variables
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
      // Show success message
      addToast("Project has been reset successfully!", "success", 3000);
      // If currently showing summary, go back to main view
      if (showSummary) {
        setShowSummary(false);
      }
    } catch (error) {
      console.error("Error resetting project:", error);
      addToast(`Failed to reset project: ${error.message}`, "error", 5000);
    } finally {
      setIsSaving(false);
    }
  };
  // Load stored KPI categories from localStorage on component mount
  useEffect(() => {
    const loadStoredCategories = () => {
      try {
        const storedCategories = localStorage.getItem("selectedCategories");
        if (storedCategories) {
          const parsedCategories = JSON.parse(storedCategories);
          setSelectedCategories(parsedCategories);
        }
      } catch (error) {
        console.error("Error loading categories from localStorage:", error);
        localStorage.removeItem("selectedCategories");
      }
    };
    loadStoredCategories();
  }, []);
  // Load stored KPIs from localStorage on component mount
  useEffect(() => {
    const loadStoredKPIs = () => {
      try {
        const storedKPIs = localStorage.getItem("selectedKPIs");
        if (storedKPIs) {
          const parsedKPIs = JSON.parse(storedKPIs);
          setSelectedKPIs(parsedKPIs);
        }
      } catch (error) {
        console.error("Error loading KPIs from localStorage:", error);
        // Clear corrupted data
        localStorage.removeItem("selectedKPIs");
      }
    };
    loadStoredKPIs();
  }, []);
  kpiCategories.map((category) => {
    // Use unique_id for comparison if available, otherwise fall back to kpi_category_id
    const categoryIdentifier = category.unique_id || category.kpi_category_id;
    const isSelected = selectedCategories.some((c) => {
      const cIdentifier = c.unique_id || c.kpi_category_id;
      return cIdentifier === categoryIdentifier;
    });
    // Get associated goal name for display
    const associatedGoal = goals.find(
      (g) => g.id === category.associated_goal_id
    );
    const goalName = associatedGoal
      ? associatedGoal.name || associatedGoal.goal_name
      : "";
    // Determine the goal ID for coloring the KPI category
    const goalIdForColor = associatedGoal ? associatedGoal.id : null;
    return (
      <div
        key={categoryIdentifier}
        data-id={category.kpi_category_id}
        className={`flex items-start ${getLeftBorderClass(
          category.kpi_category_id,
          "category",
          goalIdForColor
        )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
      >
        <input
          type="checkbox"
          id={`category-${categoryIdentifier}`}
          checked={isSelected}
          onChange={() => handleCategoryToggle(category)}
          className="mt-[2px] mr-2"
        />
        <label
          htmlFor={`category-${categoryIdentifier}`}
          className="cursor-pointer text-xs"
        >
          <div>{category.kpi_category_name}</div>
          {goalName && (
            <div className="text-xs text-gray-500 mt-1">
              {goalName.length > 60
                ? `${goalName.substring(0, 60)}...`
                : goalName}
            </div>
          )}
        </label>
      </div>
    );
  });
  // Also update your handleCategoryToggle function:
  const handleCategoryToggle = (category) => {
    let newSelectedCategories;
    const categoryIdentifier =
      category.unique_id ||
      `${category.kpi_category_id}_${category.associated_goal_id}`;
    // Check if we're unchecking by comparing the unique identifier
    const isUnchecking = selectedCategories.some((c) => {
      const cIdentifier =
        c.unique_id || `${c.kpi_category_id}_${c.associated_goal_id}`;
      return cIdentifier === categoryIdentifier;
    });
    if (isUnchecking) {
      // Remove this specific category-goal combination
      newSelectedCategories = selectedCategories.filter((c) => {
        const cIdentifier =
          c.unique_id || `${c.kpi_category_id}_${c.associated_goal_id}`;
        return cIdentifier !== categoryIdentifier;
      });
      // Remove KPIs that belong to this specific category-goal combination
      const kpisToRemove = selectedKPIs.filter((kpi) => {
        return (
          kpi.kpi_category_id === category.kpi_category_id &&
          kpi.kpi_goal_id === category.associated_goal_id
        );
      });
      const kpiIdsToRemove = kpisToRemove.map((k) => k.kpi_id);
      // Update selected KPIs
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        return !(
          kpi.kpi_category_id === category.kpi_category_id &&
          kpi.kpi_goal_id === category.associated_goal_id
        );
      });
      // Remove dependent metrics and dimensions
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
      // Add this category to selection
      newSelectedCategories = [...selectedCategories, category];
    }
    setSelectedCategories(newSelectedCategories);
    try {
      localStorage.setItem(
        "selectedCategories",
        JSON.stringify(newSelectedCategories)
      );
    } catch (error) {
      console.error("Error storing categories in localStorage:", error);
    }
  };
  const checkKpiGoalAssociation = (kpiId, goalId) => {
    // Check through the complete data if available
    if (completeKpiData[kpiId] && completeKpiData[kpiId].goals) {
      return completeKpiData[kpiId].goals.data.some(
        (goal) => goal.id === goalId
      );
    }
    // Fallback to mapping check
    const categoryId = kpiCategoryMap[kpiId];
    const mappingKey = `${categoryId}_${goalId}`;
    return categoryGoalMap[mappingKey] === goalId;
  };
  kpiCategories.map((category) => {
    // Use unique_id for comparison if available, otherwise fall back to kpi_category_id
    const categoryIdentifier = category.unique_id || category.kpi_category_id;
    const isSelected = selectedCategories.some((c) => {
      const cIdentifier = c.unique_id || c.kpi_category_id;
      return cIdentifier === categoryIdentifier;
    });
    // Get associated goal name for display
    const associatedGoal = goals.find(
      (g) => g.id === category.associated_goal_id
    );
    const goalName = associatedGoal
      ? associatedGoal.name || associatedGoal.goal_name
      : "";
    // Determine the goal ID for coloring the KPI category
    const goalIdForColor = associatedGoal ? associatedGoal.id : null;
    return (
      <div
        key={categoryIdentifier}
        data-id={category.kpi_category_id}
        className={`flex items-start ${getLeftBorderClass(
          category.kpi_category_id,
          "category",
          goalIdForColor
        )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
      >
        <input
          type="checkbox"
          id={`category-${categoryIdentifier}`}
          checked={isSelected}
          onChange={() => handleCategoryToggle(category)}
          className="mt-[2px] mr-2"
        />
        <label
          htmlFor={`category-${categoryIdentifier}`}
          className="cursor-pointer text-xs"
        >
          <div>{category.kpi_category_name}</div>
          {goalName && (
            <div className="text-xs text-gray-500 mt-1">
              {goalName.length > 60
                ? `${goalName.substring(0, 60)}...`
                : goalName}
            </div>
          )}
        </label>
      </div>
    );
  });
  // Updated handleKPIToggle function with localStorage persistence
  const handleKPIToggle = (kpi) => {
    let newSelectedKPIs;
    // Check if we're unchecking
    const isUnchecking = selectedKPIs.some((k) => k.kpi_id === kpi.kpi_id);
    if (isUnchecking) {
      // Remove this KPI
      newSelectedKPIs = selectedKPIs.filter((k) => k.kpi_id !== kpi.kpi_id);
      // Remove metrics that belong to this KPI
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        return metricKpiMap[metric.metric_id] !== kpi.kpi_id;
      });
      // Remove dimensions that belong to this KPI
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        return dimensionKpiMap[dimension.dimension_id] !== kpi.kpi_id;
      });
      // Update metric and dimension states
      setSelectedMetrics(newSelectedMetrics);
      setSelectedDimensions(newSelectedDimensions);
      // Clear events, eVars, and props if no KPIs remain
      if (newSelectedKPIs.length === 0) {
        setSelectedEvents([]);
        setSelectedEVars([]);
        setSelectedProps([]);
      }
    } else {
      // Just add this KPI to selection
      newSelectedKPIs = [...selectedKPIs, kpi];
    }
    // Update KPIs selection
    setSelectedKPIs(newSelectedKPIs);
    // Store selected KPIs in localStorage
    try {
      localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs));
    } catch (error) {
      console.error("Error storing KPIs in localStorage:", error);
    }
  };
  const hasRequiredDataInStorage = () => {
    return checkCanShowSummary();
  };
  // Optional: Add localStorage data validation
  const validateStoredData = (key, data, requiredFields = []) => {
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
  // Enhanced loading functions with validation (replace the basic ones above)
  useEffect(() => {
    const loadStoredCategoriesWithValidation = () => {
      try {
        const storedCategories = localStorage.getItem("selectedCategories");
        if (storedCategories) {
          const parsedCategories = JSON.parse(storedCategories);
          // Validate the data structure
          if (
            validateStoredData("categories", parsedCategories, [
              "kpi_category_id",
              "kpi_category_name",
            ])
          ) {
            setSelectedCategories(parsedCategories);
          } else {
            console.warn(
              "Invalid categories data found, clearing localStorage"
            );
            localStorage.removeItem("selectedCategories");
          }
        }
      } catch (error) {
        console.error("Error loading categories from localStorage:", error);
        localStorage.removeItem("selectedCategories");
      }
    };
    loadStoredCategoriesWithValidation();
  }, []);
  useEffect(() => {
    const loadStoredKPIsWithValidation = () => {
      try {
        const storedKPIs = localStorage.getItem("selectedKPIs");
        if (storedKPIs) {
          const parsedKPIs = JSON.parse(storedKPIs);
          // Validate the data structure
          if (validateStoredData("KPIs", parsedKPIs, ["kpi_id", "kpi_name"])) {
            setSelectedKPIs(parsedKPIs);
          } else {
            console.warn("Invalid KPIs data found, clearing localStorage");
            localStorage.removeItem("selectedKPIs");
          }
        }
      } catch (error) {
        console.error("Error loading KPIs from localStorage:", error);
        localStorage.removeItem("selectedKPIs");
      }
    };
    loadStoredKPIsWithValidation();
  }, []);
  // Update selections from summary view
  // Update selections from summary view
  const handleUpdateSelections = (updates) => {
    if (updates.metrics) {
      setSelectedMetrics(updates.metrics);
      setMetrics(updates.metrics); // Also update the base metrics state
    }
    if (updates.dimensions) {
      setSelectedDimensions(updates.dimensions);
      setDimensions(updates.dimensions); // Also update the base dimensions state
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
    // Also update the complete KPI data if provided
    if (updates.completeData) {
      setCompleteKpiData(updates.completeData);
    }
  };
  function getFieldDisplayName(fieldName, context = "") {
    // Clean and format the field name
    let displayName = fieldName
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/([a-zA-Z])(\d)/g, "$1 $2")
      .replace(/(\d)([a-zA-Z])/g, "$1 $2")
      .replace(/[_-]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    // Convert to proper title case
    displayName = displayName
      .toLowerCase()
      .split(" ")
      .map((word) => {
        // Handle common abbreviations that should stay uppercase
        const upperWords = [
          "id",
          "url",
          "api",
          "ui",
          "ux",
          "css",
          "html",
          "js",
        ];
        if (upperWords.includes(word.toLowerCase())) {
          return word.toUpperCase();
        }
        return word.charAt(0).toUpperCase() + word.slice(1);
      })
      .join(" ");
    // Add context-based prefixes or suffixes if needed
    if (context) {
      const contextFormatted = formatFieldName(context);
      if (!displayName.toLowerCase().includes(contextFormatted.toLowerCase())) {
        displayName = `${contextFormatted} ${displayName}`;
      }
    }
    return displayName;
  }
  function buildObjectFromPaths(paths, contextInfo = null) {
    if (!paths || !Array.isArray(paths) || paths.length === 0) {
      return {};
    }
    const result = {};
    paths.forEach((path) => {
      if (typeof path !== "string" || !path.trim()) return;
      const parts = path.split(".");
      let current = result;
      const pathContext = contextInfo?.context || "";
      // Build nested structure
      parts.forEach((part, index) => {
        const isLast = index === parts.length - 1;
        if (isLast) {
          // Use enhanced dynamic formatting with context
          const displayName = getFieldDisplayName(part, pathContext);
          current[part] = `<${displayName}>`;
        } else {
          // For intermediate parts, create nested objects if they don't exist
          if (!current[part] || typeof current[part] !== "object") {
            current[part] = {};
          }
          current = current[part];
        }
      });
    });
    return result;
  }
  function formatFieldName(fieldName) {
    // Pure dynamic formatting - no static values
    // Handle common word patterns dynamically
    let formatted = fieldName
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .replace(/([a-zA-Z])(\d)/g, "$1 $2")
      .replace(/(\d)([a-zA-Z])/g, "$1 $2")
      .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
      .replace(/\s+/g, " ")
      .trim();
    // Convert to Title Case
    formatted = formatted
      .split(" ")
      .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
      .join(" ");
    return formatted;
  }
  function formatObjectForDatalayer(obj, indent = 1) {
    const lines = [];
    const indentStr = "    ".repeat(indent);
    const entries = Object.entries(obj);
    entries.forEach(([key, value], index) => {
      const isLast = index === entries.length - 1;
      const comma = isLast ? "" : ",";
      if (
        typeof value === "object" &&
        value !== null &&
        !Array.isArray(value)
      ) {
        // Nested object
        lines.push(`${indentStr}"${key}": {`);
        lines.push(...formatObjectForDatalayer(value, indent + 1));
        lines.push(`${indentStr}}${comma}`);
      } else {
        // Leaf value
        lines.push(`${indentStr}"${key}": "${value}"${comma}`);
      }
    });
    return lines;
  }
  class ImplementationDocumentGenerator {
    constructor(project, selectedKPIs, completeKpiData) {
      this.project = project;
      this.selectedKPIs = selectedKPIs;
      this.completeKpiData = completeKpiData;
    }
    async generateDocument() {
      const children = [];
      // Title
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "Adobe Analytics Tech Spec",
              bold: true,
              size: 48,
              color: "000000",
            }),
          ],
          alignment: "center",
          spacing: { after: 400 },
        })
      );
      // Project Title
      if (this.project?.title) {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: this.project.title,
                bold: true,
                size: 36,
                color: "000000",
              }),
            ],
            alignment: "center",
            spacing: { after: 200 },
          })
        );
      }
      // Underline
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "_".repeat(80),
              color: "000000",
            }),
          ],
          alignment: "center",
          spacing: { after: 600 },
        })
      );
      // Implementation details sections
      const implementationSections = this.generateImplementationSections();
      children.push(...implementationSections);
      const doc = new Document({
        sections: [
          {
            properties: {},
            children: children,
          },
        ],
      });
      return await Packer.toBlob(doc);
    }
    // Generate implementation sections dynamically from API data
    generateImplementationSections() {
      const sections = [];
      // Build a comprehensive data structure from the API response
      const eventImplementations = new Map();
      // First, collect all events and their details
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id;
        if (!kpiId || !this.completeKpiData[kpiId]) continue;
        const kpiCompleteData = this.completeKpiData[kpiId];
        // Process metrics and their events
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || "";
                const whereWhenToSet = event.tech_spec_trigger || "";
                const description = event.description || "";
                if (eventName && whereWhenToSet) {
                  if (!eventImplementations.has(whereWhenToSet)) {
                    eventImplementations.set(whereWhenToSet, {
                      eventName: eventName,
                      description: description,
                      metricName: metric.name || "",
                      techSpecDimension: event.tech_spec_dimension || "",
                      dimensions: new Map(),
                    });
                  }
                }
              });
            }
          });
        }
      }
      // Create dynamic order based on API response
      const createDynamicOrderMap = () => {
        const orderMap = {};
        let orderIndex = 1;
        // First, collect all unique event types from the API response in their natural order
        const uniqueEventTypes = new Map();
        for (const kpi of this.selectedKPIs) {
          const kpiId = kpi.kpi_id;
          if (!kpiId || !this.completeKpiData[kpiId]) continue;
          const kpiCompleteData = this.completeKpiData[kpiId];
          if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
            kpiCompleteData.metrics.data.forEach((metric, metricIndex) => {
              if (metric.events && metric.events.data) {
                metric.events.data.forEach((event, eventIndex) => {
                  const whereWhenToSet = event.tech_spec_trigger || "";
                  if (whereWhenToSet && !uniqueEventTypes.has(whereWhenToSet)) {
                    // Store with metric and event indices to maintain order
                    uniqueEventTypes.set(whereWhenToSet, {
                      metricOrder: metricIndex,
                      eventOrder: eventIndex,
                      eventId: event.id || 0,
                    });
                  }
                });
              }
            });
          }
        }
        // Sort by metric order first, then by event order
        const sortedEventTypes = Array.from(uniqueEventTypes.entries()).sort(
          (a, b) => {
            const aOrder = a[1];
            const bOrder = b[1];
            // First sort by metric order
            if (aOrder.metricOrder !== bOrder.metricOrder) {
              return aOrder.metricOrder - bOrder.metricOrder;
            }
            // Then by event order within the same metric
            if (aOrder.eventOrder !== bOrder.eventOrder) {
              return aOrder.eventOrder - bOrder.eventOrder;
            }
            // Finally by event ID as a fallback
            return aOrder.eventId - bOrder.eventId;
          }
        );
        // Assign order numbers
        sortedEventTypes.forEach(([eventType, _]) => {
          orderMap[eventType] = orderIndex++;
        });
        return orderMap;
      };
      const dynamicOrderMap = createDynamicOrderMap();
      // Sort implementations using the dynamic order
      const sortedImplementations = Array.from(
        eventImplementations.entries()
      ).sort((a, b) => {
        const orderA = dynamicOrderMap[a[0]] || 99;
        const orderB = dynamicOrderMap[b[0]] || 99;
        return orderA - orderB;
      });
      // Generate sections with dynamic numbering
      let sectionNumber = 1;
      sortedImplementations.forEach(([whereWhenToSet, implementation]) => {
        // Section Title with number
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `${sectionNumber}. ${whereWhenToSet}`,
                bold: true,
                size: 24,
                color: "000000",
              }),
            ],
            spacing: { before: 300, after: 200 },
          })
        );
        // Add s.pageName line with description
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `s.pageName = <"${implementation.description}">`,
                size: 22,
                font: "Courier New",
              }),
            ],
            spacing: { after: 100 },
          })
        );
        // Event line
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `s.events = "${implementation.eventName}";`,
                size: 22,
                font: "Courier New",
              }),
            ],
            spacing: { after: 100 },
          })
        );
        const dimensionsToInclude = this.getDimensionsForEvent(
          implementation.eventName,
          implementation.metricName,
          implementation.techSpecDimension
        );
        // Add dimension lines
        dimensionsToInclude.forEach((dimensionName, evarName) => {
          sections.push(
            new Paragraph({
              children: [
                new TextRun({
                  text: `s.${evarName} = "<${dimensionName}>";`,
                  size: 22,
                  font: "Courier New",
                }),
              ],
              spacing: { after: 100 },
            })
          );
        });
        // Add spacing between sections
        sections.push(
          new Paragraph({
            children: [new TextRun({ text: "", size: 12 })],
            spacing: { after: 200 },
          })
        );
        sectionNumber++;
      });
      return sections;
    }
    // Analyze patterns to determine event-dimension relationships
    analyzeEventDimensionPatterns() {
      const patterns = new Map();
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id;
        if (!kpiId || !this.completeKpiData[kpiId]) continue;
        const kpiCompleteData = this.completeKpiData[kpiId];
        // Look for patterns in the tech_spec_dimension field
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || "";
                const techSpecDimension = event.tech_spec_dimension || "";
                if (eventName && techSpecDimension) {
                  if (!patterns.has(eventName)) {
                    patterns.set(eventName, new Set());
                  }
                  // Extract eVar references from tech_spec_dimension
                  const evarMatches = techSpecDimension.match(/eVar\d+/g);
                  if (evarMatches) {
                    evarMatches.forEach((evar) =>
                      patterns.get(eventName).add(evar)
                    );
                  }
                }
              });
            }
          });
        }
      }
      return patterns;
    }
    // Determine which dimensions to include for a specific event
    getDimensionsForEvent(eventName, metricName, techSpecDimension) {
      const dimensionsToInclude = new Map();
      const allAvailableDimensions = this.getAllDimensionsFromAPI();
      allAvailableDimensions.forEach((dim) => { });
      const commonDimensions = this.getCommonDimensions(allAvailableDimensions);
      commonDimensions.forEach((dim) => {
        dimensionsToInclude.set(dim.evarName, dim.dimensionName);
      });
      const metricLower = metricName.toLowerCase();
      if (
        metricLower.includes("abandonment") ||
        metricLower.includes("field abandonment")
      ) {
        const abandonmentEVar = this.findEVarByContext(allAvailableDimensions, [
          "abandonment",
          "step progress",
          "form progress",
          "field abandonment",
        ]);
        if (abandonmentEVar) {
          const temp = new Map([
            [abandonmentEVar.evarName, abandonmentEVar.dimensionName],
          ]);
          dimensionsToInclude.forEach((value, key) => {
            if (key !== abandonmentEVar.evarName) {
              temp.set(key, value);
            }
          });
          return temp;
        }
      }
      // Handle validation error cases - should add eVar47 first
      if (
        metricLower.includes("validation error") ||
        metricLower.includes("error")
      ) {
        const errorEVar = this.findEVarByContext(allAvailableDimensions, [
          "validation error",
          "error",
          "sign-up mode",
          "signup mode",
        ]);
        if (errorEVar) {
          const temp = new Map([[errorEVar.evarName, errorEVar.dimensionName]]);
          dimensionsToInclude.forEach((value, key) => {
            if (key !== errorEVar.evarName) {
              temp.set(key, value);
            }
          });
          return temp;
        }
      }
      const evarMatches = (techSpecDimension || "").match(/eVar\d+/g) || [];
      evarMatches.forEach((evarName) => {
        const matchingEVar = allAvailableDimensions.find(
          (item) => item.evarName === evarName
        );
        if (matchingEVar && !dimensionsToInclude.has(evarName)) {
          dimensionsToInclude.set(evarName, matchingEVar.dimensionName);
        }
      });
      return dimensionsToInclude;
    }
    getAllDimensionsFromAPI() {
      const allDimensions = [];
      Object.values(this.completeKpiData).forEach((kpiData, kpiIndex) => {
        if (kpiData.dimensions?.data) {
          kpiData.dimensions.data.forEach((dimension, dimIndex) => {
            const dimensionName =
              dimension.name || dimension.dimension_name || "";
            if (dimension.evars?.data) {
              dimension.evars.data.forEach((evar, evarIndex) => {
                const evarData = {
                  evarName: evar.name || "", // e.g., "eVar41"
                  dimensionName: dimensionName, // e.g., "Form Name"
                  context: (evar.context || "").toLowerCase(),
                  description: (evar.description || "").toLowerCase(),
                  adobeAnalyticsName: evar.adobe_analytics_name || "",
                  status: evar.status || "",
                  expiration: evar.expiration || "",
                  allocation: evar.allocation || "",
                  type: evar.type || "",
                  whereWhenToSet: evar.where_when_to_set || "",
                  keyNotes: evar.key_notes || "",
                };
                allDimensions.push(evarData);
              });
            } else {
              console.log(`No eVars found for this dimension`);
            }
          });
        } else {
          console.log(`No dimensions data found`);
        }
      });
      return allDimensions;
    }
    getCommonDimensions(allAvailableDimensions) {
      const commonPatterns = [
        { pattern: "form identification", priority: 1 },
        { pattern: "form name", priority: 1 },
        { pattern: "product category", priority: 2 },
        { pattern: "form category", priority: 2 },
        { pattern: "flow tracking", priority: 3 },
        { pattern: "application status", priority: 3 },
      ];
      const foundDimensions = [];
      commonPatterns.forEach(({ pattern, priority }) => {
        const matchingDimension = allAvailableDimensions.find(
          (item) =>
            item.context.includes(pattern) ||
            item.description.includes(pattern) ||
            item.dimensionName.toLowerCase().includes(pattern) ||
            item.adobeAnalyticsName.toLowerCase().includes(pattern)
        );
        if (matchingDimension) {
          foundDimensions.push({ ...matchingDimension, priority });
        }
      });
      foundDimensions.sort((a, b) => a.priority - b.priority);
      // If no pattern matches found, return first 3 dimensions as fallback
      if (foundDimensions.length === 0) {
        return allAvailableDimensions.slice(0, 3);
      }
      return foundDimensions;
    }
    findEVarByContext(allAvailableDimensions, contextKeywords) {
      for (const keyword of contextKeywords) {
        const matchingEVar = allAvailableDimensions.find(
          (item) =>
            item.context.includes(keyword.toLowerCase()) ||
            item.description.includes(keyword.toLowerCase()) ||
            item.adobeAnalyticsName
              .toLowerCase()
              .includes(keyword.toLowerCase()) ||
            item.dimensionName.toLowerCase().includes(keyword.toLowerCase())
        );
        if (matchingEVar) {
          return matchingEVar;
        }
      }
      return null;
    }
    getEventSpecificDimensions(eventName, allAvailableDimensions) {
      const eventSpecificDimensions = [];
      const eventLower = eventName.toLowerCase();
      const eventDimensionMap = {
        form: ["form name", "form category", "form identification"],
        error: ["validation error", "error", "sign-up mode"],
        abandonment: ["step progress", "form progress", "field abandonment"],
        completion: ["form name", "application status", "flow tracking"],
        validation: ["validation error", "error name", "field name"],
      };
      // Find matching patterns for the event
      Object.entries(eventDimensionMap).forEach(
        ([eventPattern, dimensionPatterns]) => {
          if (eventLower.includes(eventPattern)) {
            dimensionPatterns.forEach((pattern) => {
              const matchingDimension = allAvailableDimensions.find(
                (item) =>
                  item.context.includes(pattern) ||
                  item.description.includes(pattern) ||
                  item.dimensionName.toLowerCase().includes(pattern)
              );
              if (
                matchingDimension &&
                !eventSpecificDimensions.includes(matchingDimension)
              ) {
                eventSpecificDimensions.push(matchingDimension);
              }
            });
          }
        }
      );
      return eventSpecificDimensions;
    }
    getDimensionNameByEVar(completeKpiData, evarName) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData);
      const matchingDimension = allDimensions.find(
        (item) => item.evarName === evarName
      );
      return matchingDimension ? matchingDimension.dimensionName : "";
    }
    getAllEVarNames(completeKpiData) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData);
      return allDimensions.map((item) => item.evarName).filter((name) => name);
    }
    getEVarInfo(completeKpiData, evarName) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData);
      return allDimensions.find((item) => item.evarName === evarName) || null;
    }
    async generateDatalayerDocument() {
      const children = [];
      // Title
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "Datalayer Documentation",
              bold: true,
              size: 48,
              color: "2E5F99",
            }),
          ],
          alignment: "center",
          spacing: { after: 400 },
        })
      );
      // Project Title
      if (this.project?.title) {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: this.project.title,
                bold: true,
                size: 32,
                color: "333333",
              }),
            ],
            alignment: "center",
            spacing: { after: 200 },
          })
        );
      }
      // Underline
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "_".repeat(80),
              color: "2E5F99",
            }),
          ],
          alignment: "center",
          spacing: { after: 600 },
        })
      );
      // Generate Datalayer sections
      const datalayerSections = this.generateDatalayerSections();
      children.push(...datalayerSections);
      const doc = new Document({
        sections: [
          {
            properties: {},
            children: children,
          },
        ],
      });
      return await Packer.toBlob(doc);
    }
    // Generate Datalayer sections
    generateDatalayerSections() {
      const sections = [];
      const eventMap = new Map();
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id;
        if (!kpiId || !this.completeKpiData[kpiId]) continue;
        const kpiCompleteData = this.completeKpiData[kpiId];
        // Process metrics to find events and their datalayer_path
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || "";
                const whereWhenToSet = event.datalayer_trigger || "";
                const datalayerPath = event.datalayer_path || [];
                const datalayerEventName =
                  event.datalayer_event_name || eventName;
                if (eventName && whereWhenToSet) {
                  // Build dynamic structure from datalayer_path
                  const structure = buildObjectFromPaths(datalayerPath);
                  if (!eventMap.has(whereWhenToSet)) {
                    eventMap.set(whereWhenToSet, {
                      // eventName: eventName,
                      eventName: datalayerEventName,
                      structure: structure,
                      paths: new Set(datalayerPath),
                    });
                  } else {
                    // Merge paths if the same trigger exists
                    const existing = eventMap.get(whereWhenToSet);
                    datalayerPath.forEach((path) => existing.paths.add(path));
                    // Rebuild structure with all paths
                    existing.structure = buildObjectFromPaths(
                      Array.from(existing.paths),
                      { context: whereWhenToSet }
                    );
                  }
                }
              });
            }
          });
        }
      }
      // Add title
      sections.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "Datalayer Structure",
              bold: true,
              size: 28,
              color: "000000",
            }),
          ],
          spacing: { before: 300, after: 400 },
        })
      );
      // Create dynamic order based on API response
      const createDynamicOrderMap = () => {
        const orderMap = {};
        let orderIndex = 1;
        // Collect all unique event types from the API response in their natural order
        const uniqueEventTypes = new Map();
        for (const kpi of this.selectedKPIs) {
          const kpiId = kpi.kpi_id;
          if (!kpiId || !this.completeKpiData[kpiId]) continue;
          const kpiCompleteData = this.completeKpiData[kpiId];
          if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
            kpiCompleteData.metrics.data.forEach((metric, metricIndex) => {
              if (metric.events && metric.events.data) {
                metric.events.data.forEach((event, eventIndex) => {
                  const whereWhenToSet = event.datalayer_trigger || "";
                  if (whereWhenToSet && !uniqueEventTypes.has(whereWhenToSet)) {
                    uniqueEventTypes.set(whereWhenToSet, {
                      metricOrder: metricIndex,
                      eventOrder: eventIndex,
                      eventId: event.id || 0,
                    });
                  }
                });
              }
            });
          }
        }
        // Sort by metric order first, then by event order
        const sortedEventTypes = Array.from(uniqueEventTypes.entries()).sort(
          (a, b) => {
            const aOrder = a[1];
            const bOrder = b[1];
            if (aOrder.metricOrder !== bOrder.metricOrder) {
              return aOrder.metricOrder - bOrder.metricOrder;
            }
            if (aOrder.eventOrder !== bOrder.eventOrder) {
              return aOrder.eventOrder - bOrder.eventOrder;
            }
            return aOrder.eventId - bOrder.eventId;
          }
        );
        // Assign order numbers
        sortedEventTypes.forEach(([eventType, _]) => {
          orderMap[eventType] = orderIndex++;
        });
        return orderMap;
      };
      const dynamicOrderMap = createDynamicOrderMap();
      // Convert event map to sorted array using dynamic order
      const sortedEvents = Array.from(eventMap.entries()).sort((a, b) => {
        const orderA = dynamicOrderMap[a[0]] || 99;
        const orderB = dynamicOrderMap[b[0]] || 99;
        return orderA - orderB;
      });
      // Generate sections for each event
      sortedEvents.forEach(([whereWhenToSet, eventData], index) => {
        // Add section title (without "On" prefix if it exists)
        const sectionTitle = whereWhenToSet.replace(/^On\s+/, "");
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: sectionTitle,
                bold: true,
                size: 20,
                color: "000000",
              }),
            ],
            spacing: { before: index === 0 ? 200 : 400, after: 200 },
          })
        );
        // Start window.dataLayer.push
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: "window.dataLayer.push({",
                size: 18,
                font: "Courier New",
                color: "000080",
              }),
            ],
            spacing: { after: 100 },
          })
        );
        // Add event line
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `    "event": "${eventData.eventName}",`,
                size: 18,
                font: "Courier New",
                color: "000080",
              }),
            ],
            spacing: { after: 100 },
          })
        );
        const structureLines = formatObjectForDatalayer(eventData.structure);
        structureLines.forEach((line, lineIndex) => {
          let formattedLine = line;
          if (lineIndex === structureLines.length - 1 && line.endsWith(",")) {
            formattedLine = line.slice(0, -1);
          }
          sections.push(
            new Paragraph({
              children: [
                new TextRun({
                  text: formattedLine,
                  size: 18,
                  font: "Courier New",
                  color: "000080",
                }),
              ],
              spacing: { after: 100 },
            })
          );
        });
        // Close window.dataLayer.push
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: "});",
                size: 18,
                font: "Courier New",
                color: "000080",
              }),
            ],
            spacing: { after: 200 },
          })
        );
      });
      // If no events found, add a note
      if (sortedEvents.length === 0) {
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: "No events with datalayer configuration found in the selected KPIs.",
                italic: true,
                size: 16,
                color: "666666",
              }),
            ],
            spacing: { before: 200 },
          })
        );
      }
      return sections;
    }
    generateDataLayerJson(datalayerPath) {
      if (!datalayerPath) return {};
      try {
        const pathParts = datalayerPath.split(".");
        const result = {};
        let current = result;
        for (let i = 0; i < pathParts.length; i++) {
          const part = pathParts[i].trim();
          if (i === pathParts.length - 1) {
            current[part] = "";
          } else {
            current[part] = {};
            current = current[part];
          }
        }
        return result;
      } catch (error) {
        console.error("Error generating JSON from datalayer_path:", error);
        return { [datalayerPath]: "" };
      }
    }
    formatJsonForDocument(jsonObj) {
      return JSON.stringify(jsonObj, null, 2)
        .split("\n")
        .map((line) => {
          return line;
        })
        .join("\n");
    }
  }
  class ZipExporter {
    constructor() {
      if (typeof JSZip === "undefined") {
        throw new Error(
          "JSZip library is required for ZIP export functionality"
        );
      }
      this.zip = new JSZip();
    }
    addExcelFile(filename, excelBlob) {
      this.zip.file(filename, excelBlob);
    }
    addDocxFile(filename, docxBlob) {
      this.zip.file(filename, docxBlob);
    }
    async generateZip() {
      return await this.zip.generateAsync({ type: "blob" });
    }
    static downloadBlob(blob, filename) {
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    }
  }
  // Enhanced Excel export function with improved formatting and rowspan approach
  const handleExport = async () => {
    setIsExporting(true);
    try {
      // Check if required libraries are available
      if (typeof JSZip === "undefined") {
        alert(
          "JSZip library is not loaded. Please include JSZip to enable ZIP export functionality."
        );
        setIsExporting(false);
        return;
      }
      // Create ZIP exporter
      const zipExporter = new ZipExporter();
      // Generate Excel file
      const excelBlob = await generateExcelFile();
      const documentGenerator = new ImplementationDocumentGenerator(
        project,
        selectedKPIs,
        completeKpiData,
        selectedGoals
      );
      const docxBlob = await documentGenerator.generateDocument();
      // Generate Datalayer DOCX document
      const datalayerBlob = await documentGenerator.generateDatalayerDocument();
      // Create filenames
      const now = new Date();
      const formattedDate =
        now.getFullYear() +
        "_" +
        String(now.getMonth() + 1).padStart(2, "0") +
        "_" +
        String(now.getDate()).padStart(2, "0") +
        "_" +
        String(now.getHours()).padStart(2, "0") +
        "_" +
        String(now.getMinutes()).padStart(2, "0");
      const baseFileName = `${project?.title?.replace(/\s+/g, "_") || "Project"
        }_${formattedDate}`;
      const excelFileName = `${baseFileName}_XDR.xlsx`;
      const docxFileName = `${baseFileName}_Adobe_Analytics_Tech_Spec.docx`;
      const datalayerFileName = `${baseFileName}_Datalayer.docx`;
      const zipFileName = `${baseFileName}_Export.zip`;
      // Add files to ZIP
      zipExporter.addExcelFile(excelFileName, excelBlob);
      zipExporter.addDocxFile(docxFileName, docxBlob);
      zipExporter.addDocxFile(datalayerFileName, datalayerBlob);
      // Generate and download ZIP
      const zipBlob = await zipExporter.generateZip();
      ZipExporter.downloadBlob(zipBlob, zipFileName);
      setTimeout(() => {
        setIsExporting(false);
      }, 500);
    } catch (error) {
      console.error("Detailed error creating ZIP export:", error);
      console.error("Error stack:", error.stack);
      setIsExporting(false);
      alert(
        `Failed to create ZIP export: ${error.message}. Check console for details.`
      );
    }
  };
  const generateExcelFile = async () => {
    try {
      const wb = XLSXUtils.book_new();
      // Create the three sheets (using your existing functions)
      createEvarsSheet(wb);
      createPropsSheet(wb);
      createEventsSheet(wb);
      // Convert workbook to array buffer
      const excelBuffer = XLSXWrite(wb, { bookType: "xlsx", type: "array" });
      // Create blob from buffer
      return new Blob([excelBuffer], {
        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      });
    } catch (error) {
      console.error("Error generating Excel file:", error);
      throw error;
    }
  };
  // Create eVars sheet with complete details data and rowspan approach
  // Fixed createEvarsSheet function - prints all data on each row
  // Fixed createEvarsSheet function
  const createEvarsSheet = (wb) => {
    const headers = [
      "Goal",
      "KPI Category",
      "KPI",
      "Dimension",
      "eVar",
      "Adobe Analytics Name",
      "Status",
      "Expiration",
      "Allocation",
      "Type",
      "Description",
    ];
    const allRows = [];
    const processedEVars = new Set();
    // Get stored data with better error handling
    const getStoredData = (key, fallback = []) => {
      try {
        const stored = localStorage.getItem(key);
        return stored ? JSON.parse(stored) : fallback;
      } catch (error) {
        console.error(`Error getting ${key} from localStorage:`, error);
        return fallback;
      }
    };
    const storedGoals = getStoredData("selectedGoals", selectedGoals);
    const storedCategories = getStoredData(
      "selectedCategories",
      selectedCategories
    );
    const storedKPIs = getStoredData("selectedKPIs", selectedKPIs);
    const storedCompleteData = getStoredData(
      "completeKpiData",
      completeKpiData
    );
    // Create a mapping for easier lookup
    const goalMap = new Map();
    storedGoals.forEach((goal) => {
      goalMap.set(goal.id, goal.name || goal.goal_name || "");
    });
    const categoryMap = new Map();
    storedCategories.forEach((category) => {
      categoryMap.set(
        category.kpi_category_id,
        category.kpi_category_name || category.name || ""
      );
    });
    // Process each KPI
    for (const kpi of storedKPIs) {
      const kpiId = kpi.kpi_id;
      if (!kpiId || !storedCompleteData[kpiId]) continue;
      const kpiCompleteData = storedCompleteData[kpiId];
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || "";
      // Get goal and category names using direct mapping
      const goalId = kpi.kpi_goal_id || kpi.goal_id;
      const categoryId = kpi.kpi_category_id;
      const goalName =
        goalMap.get(goalId) ||
        storedGoals[0]?.name ||
        storedGoals[0]?.goal_name ||
        "";
      const categoryName =
        categoryMap.get(categoryId) ||
        storedCategories[0]?.kpi_category_name ||
        storedCategories[0]?.name ||
        "";
      // Process dimensions for eVars
      if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
        kpiCompleteData.dimensions.data.forEach((dimension) => {
          const dimensionName =
            dimension.dimension_name || dimension.name || "";
          if (
            dimension.evars &&
            dimension.evars.data &&
            dimension.evars.data.length > 0
          ) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || "";
              if (evarName && !processedEVars.has(evarName)) {
                processedEVars.add(evarName);
                const row = {
                  goal: goalName,
                  category: categoryName,
                  kpi: kpiName,
                  dimension: dimensionName,
                  eVar: evarName,
                  adobe_analytics_name: evar.adobe_analytics_name || "",
                  status: evar.status || "",
                  expiration: evar.expiration || "",
                  allocation: evar.allocation || "",
                  type: evar.type || "",
                  description: evar.description || "",
                };
                allRows.push(row);
              }
            });
          }
        });
      }
    }
    // Add manually added eVars
    if (selectedEVars && selectedEVars.length > 0) {
      selectedEVars.forEach((evarName) => {
        const evarNameStr =
          typeof evarName === "string"
            ? evarName
            : evarName.name || evarName.evar_name || "";
        if (evarNameStr && !processedEVars.has(evarNameStr)) {
          processedEVars.add(evarNameStr);
          allRows.push({
            goal: storedGoals[0]?.name || storedGoals[0]?.goal_name || "",
            category:
              storedCategories[0]?.kpi_category_name ||
              storedCategories[0]?.name ||
              "",
            kpi: storedKPIs[0]?.kpi_name || "",
            dimension: "",
            eVar: evarNameStr,
            adobe_analytics_name: "",
            status: "Custom",
            expiration: "",
            allocation: "",
            type: "",
            description: "",
          });
        }
      });
    }
    // Sort rows
    allRows.sort((a, b) => {
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal);
      if (a.category !== b.category)
        return a.category.localeCompare(b.category);
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi);
      if (a.dimension !== b.dimension)
        return a.dimension.localeCompare(b.dimension);
      return a.eVar.localeCompare(b.eVar);
    });
    // Set up initial data with headers
    const data = [headers];
    // Convert structured data to array format
    allRows.forEach((row) => {
      const rowArray = [
        row.goal || "",
        row.category || "",
        row.kpi || "",
        row.dimension || "",
        row.eVar || "",
        row.adobe_analytics_name || "",
        row.status || "",
        row.expiration || "",
        row.allocation || "",
        row.type || "",
        row.description || "",
      ];
      data.push(rowArray);
    });
    // If no data, add an empty row with a message
    if (data.length === 1) {
      data.push([
        "No eVars data found",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
      ]);
    }
    // Create worksheet
    const ws = XLSXUtils.aoa_to_sheet(data);
    // Set column widths
    ws["!cols"] = [
      { wch: 25 }, // Goal
      { wch: 20 }, // KPI Category
      { wch: 25 }, // KPI
      { wch: 20 }, // Dimension
      { wch: 15 }, // eVar
      { wch: 25 }, // Adobe Analytics Name
      { wch: 15 }, // Status
      { wch: 15 }, // Expiration
      { wch: 15 }, // Allocation
      { wch: 15 }, // Type
      { wch: 30 }, // Description
    ];
    // Apply simplified styles
    applySimpleWorksheetStyles(ws, data.length);
    // Add the sheet to the workbook
    XLSXUtils.book_append_sheet(wb, ws, "XDR-Evar");
  };
  // Fixed createPropsSheet function
  const createPropsSheet = (wb) => {
    const headers = [
      "Goal",
      "KPI Category",
      "KPI",
      "Dimension",
      "prop",
      "Context",
      "Adobe Analytics Name",
      "Status",
      "Path",
      "Platforms",
      "Description",
      "Where & When to Set",
      "Set Example",
      "Reports & Analytics",
      "Key Notes",
    ];
    const allRows = [];
    const processedProps = new Set();
    // Get stored data with better error handling
    const getStoredData = (key, fallback = []) => {
      try {
        const stored = localStorage.getItem(key);
        return stored ? JSON.parse(stored) : fallback;
      } catch (error) {
        console.error(`Error getting ${key} from localStorage:`, error);
        return fallback;
      }
    };
    const storedGoals = getStoredData("selectedGoals", selectedGoals);
    const storedCategories = getStoredData(
      "selectedCategories",
      selectedCategories
    );
    const storedKPIs = getStoredData("selectedKPIs", selectedKPIs);
    const storedCompleteData = getStoredData(
      "completeKpiData",
      completeKpiData
    );
    // Create mappings for easier lookup
    const goalMap = new Map();
    storedGoals.forEach((goal) => {
      goalMap.set(goal.id, goal.name || goal.goal_name || "");
    });
    const categoryMap = new Map();
    storedCategories.forEach((category) => {
      categoryMap.set(
        category.kpi_category_id,
        category.kpi_category_name || category.name || ""
      );
    });
    // Process each KPI
    for (const kpi of storedKPIs) {
      const kpiId = kpi.kpi_id;
      if (!kpiId || !storedCompleteData[kpiId]) continue;
      const kpiCompleteData = storedCompleteData[kpiId];
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || "";
      // Get goal and category names using direct mapping
      const goalId = kpi.kpi_goal_id || kpi.goal_id;
      const categoryId = kpi.kpi_category_id;
      const goalName =
        goalMap.get(goalId) ||
        storedGoals[0]?.name ||
        storedGoals[0]?.goal_name ||
        "";
      const categoryName =
        categoryMap.get(categoryId) ||
        storedCategories[0]?.kpi_category_name ||
        storedCategories[0]?.name ||
        "";
      // Process dimensions for props
      if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
        kpiCompleteData.dimensions.data.forEach((dimension) => {
          const dimensionName =
            dimension.dimension_name || dimension.name || "";
          if (
            dimension.properties &&
            dimension.properties.data &&
            dimension.properties.data.length > 0
          ) {
            dimension.properties.data.forEach((prop) => {
              const propName = prop.property_name || prop.name || "";
              if (propName && !processedProps.has(propName)) {
                processedProps.add(propName);
                allRows.push({
                  goal: goalName,
                  category: categoryName,
                  kpi: kpiName,
                  dimension: dimensionName,
                  prop: propName,
                  context: prop.context || "",
                  adobe_analytics_name: prop.adobe_analytics_name || "",
                  status: prop.status || "",
                  path: prop.path || "",
                  platforms: prop.platforms || "",
                  description: prop.description || "",
                  where_when_to_set: prop.where_when_to_set || "",
                  setExample: prop.set_example || "",
                  reportsAnalytics: prop.reports_and_analytics || "",
                  keyNotes: prop.key_notes || "",
                });
              }
            });
          }
        });
      }
    }
    // Add manually added props
    if (selectedProps && selectedProps.length > 0) {
      selectedProps.forEach((propName) => {
        const propNameStr =
          typeof propName === "string"
            ? propName
            : propName.name || propName.property_name || "";
        if (propNameStr && !processedProps.has(propNameStr)) {
          processedProps.add(propNameStr);
          allRows.push({
            goal: storedGoals[0]?.name || storedGoals[0]?.goal_name || "",
            category:
              storedCategories[0]?.kpi_category_name ||
              storedCategories[0]?.name ||
              "",
            kpi: storedKPIs[0]?.kpi_name || "",
            dimension: "",
            prop: propNameStr,
            context: "",
            adobe_analytics_name: "",
            status: "Custom",
            path: "",
            platforms: project?.project_platform || "",
            description: "",
            where_when_to_set: "",
            setExample: "",
            reportsAnalytics: "",
            keyNotes: "",
          });
        }
      });
    }
    // Sort rows
    allRows.sort((a, b) => {
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal);
      if (a.category !== b.category)
        return a.category.localeCompare(b.category);
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi);
      if (a.dimension !== b.dimension)
        return a.dimension.localeCompare(b.dimension);
      return a.prop.localeCompare(b.prop);
    });
    // Set up initial data with headers
    const data = [headers];
    // Convert structured data to array format
    allRows.forEach((row) => {
      const rowArray = [
        row.goal || "",
        row.category || "",
        row.kpi || "",
        row.dimension || "",
        row.prop || "",
        row.context || "",
        row.adobe_analytics_name || "",
        row.status || "",
        row.path || "",
        row.platforms || "",
        row.description || "",
        row.where_when_to_set || "",
        row.setExample || "",
        row.reportsAnalytics || "",
        row.keyNotes || "",
      ];
      data.push(rowArray);
    });
    // If no data, add an empty row with a message
    if (data.length === 1) {
      data.push([
        "No props data found",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
      ]);
    }
    // Create worksheet
    const ws = XLSXUtils.aoa_to_sheet(data);
    // Set column widths
    ws["!cols"] = [
      { wch: 25 }, // Goal
      { wch: 20 }, // KPI Category
      { wch: 25 }, // KPI
      { wch: 20 }, // Dimension
      { wch: 15 }, // prop
      { wch: 20 }, // Context
      { wch: 25 }, // Adobe Analytics Name
      { wch: 15 }, // Status
      { wch: 15 }, // Path
      { wch: 15 }, // Platforms
      { wch: 30 }, // Description
      { wch: 30 }, // Where & When to Set
      { wch: 20 }, // Set Example
      { wch: 25 }, // Reports & Analytics
      { wch: 25 }, // Key Notes
    ];
    // Apply simplified styles
    applySimpleWorksheetStyles(ws, data.length);
    // Add the sheet to the workbook
    // XLSX.utils.book_append_sheet(wb, ws, "props")
  };
  // Fixed createEventsSheet function
  const createEventsSheet = (wb) => {
    const headers = [
      "Goal",
      "KPI Category",
      "KPI",
      "Metric",
      "Event",
      "Name",
      "Type",
      "Visibility",
      "Unique Event Recording",
      "Description",
    ];
    const allRows = [];
    const processedEvents = new Set();
    // Get stored data with better error handling
    const getStoredData = (key, fallback = []) => {
      try {
        const stored = localStorage.getItem(key);
        return stored ? JSON.parse(stored) : fallback;
      } catch (error) {
        console.error(`Error getting ${key} from localStorage:`, error);
        return fallback;
      }
    };
    const storedGoals = getStoredData("selectedGoals", selectedGoals);
    const storedCategories = getStoredData(
      "selectedCategories",
      selectedCategories
    );
    const storedKPIs = getStoredData("selectedKPIs", selectedKPIs);
    const storedCompleteData = getStoredData(
      "completeKpiData",
      completeKpiData
    );
    // Create mappings for easier lookup
    const goalMap = new Map();
    storedGoals.forEach((goal) => {
      goalMap.set(goal.id, goal.name || goal.goal_name || "");
    });
    const categoryMap = new Map();
    storedCategories.forEach((category) => {
      categoryMap.set(
        category.kpi_category_id,
        category.kpi_category_name || category.name || ""
      );
    });
    // Process each KPI
    for (const kpi of storedKPIs) {
      const kpiId = kpi.kpi_id;
      if (!kpiId || !storedCompleteData[kpiId]) continue;
      const kpiCompleteData = storedCompleteData[kpiId];
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || "";
      // Get goal and category names using direct mapping
      const goalId = kpi.kpi_goal_id || kpi.goal_id;
      const categoryId = kpi.kpi_category_id;
      const goalName =
        goalMap.get(goalId) ||
        storedGoals[0]?.name ||
        storedGoals[0]?.goal_name ||
        "";
      const categoryName =
        categoryMap.get(categoryId) ||
        storedCategories[0]?.kpi_category_name ||
        storedCategories[0]?.name ||
        "";
      // Process metrics for events
      if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
        kpiCompleteData.metrics.data.forEach((metric) => {
          const metricName = metric.name || metric.metric_name || "";
          if (
            metric.events &&
            metric.events.data &&
            metric.events.data.length > 0
          ) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || "";
              if (eventName && !processedEvents.has(eventName)) {
                processedEvents.add(eventName);
                allRows.push({
                  goal: goalName,
                  category: categoryName,
                  kpi: kpiName,
                  metric: metricName,
                  event: eventName,
                  name: event.adobe_analytics_name || event.name || eventName,
                  type: event.type || "",
                  visibility:
                    event.visibility !== undefined
                      ? String(event.visibility)
                      : "N/A",
                  unique_event_recording:
                    event.unique_event_recording !== undefined
                      ? String(event.unique_event_recording)
                      : "N/A",
                  description: event.description || "",
                });
              }
            });
          }
        });
      }
    }
    // Add manually added events
    if (selectedEvents && selectedEvents.length > 0) {
      selectedEvents.forEach((eventName) => {
        const eventNameStr =
          typeof eventName === "string"
            ? eventName
            : eventName.name || eventName.event_name || "";
        if (eventNameStr && !processedEvents.has(eventNameStr)) {
          processedEvents.add(eventNameStr);
          allRows.push({
            goal: storedGoals[0]?.name || storedGoals[0]?.goal_name || "",
            category:
              storedCategories[0]?.kpi_category_name ||
              storedCategories[0]?.name ||
              "",
            kpi: storedKPIs[0]?.kpi_name || "",
            metric: "",
            event: eventNameStr,
            name: eventNameStr,
            type: "Custom",
            visibility: "N/A",
            unique_event_recording: "N/A",
            description: "",
          });
        }
      });
    }
    // Sort rows
    allRows.sort((a, b) => {
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal);
      if (a.category !== b.category)
        return a.category.localeCompare(b.category);
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi);
      if (a.metric !== b.metric) return a.metric.localeCompare(b.metric);
      return a.event.localeCompare(b.event);
    });
    // Set up initial data with headers
    const data = [headers];
    // Convert structured data to array format
    allRows.forEach((row) => {
      const rowArray = [
        row.goal || "",
        row.category || "",
        row.kpi || "",
        row.metric || "",
        row.event || "",
        row.name || "",
        row.type || "",
        row.visibility || "",
        row.unique_event_recording || "",
        row.description || "",
      ];
      data.push(rowArray);
    });
    // If no data, add an empty row with a message
    if (data.length === 1) {
      data.push(["No events data found", "", "", "", "", "", "", "", "", ""]);
    }
    // Create worksheet
    const ws = XLSXUtils.aoa_to_sheet(data);
    // Set column widths
    ws["!cols"] = [
      { wch: 25 }, // Goal
      { wch: 20 }, // KPI Category
      { wch: 25 }, // KPI
      { wch: 20 }, // Metric
      { wch: 15 }, // Event
      { wch: 25 }, // Name
      { wch: 15 }, // Type
      { wch: 15 }, // Visibility
      { wch: 20 }, // Unique Event Recording
      { wch: 30 }, // Description
    ];
    // Apply simplified styles
    applySimpleWorksheetStyles(ws, data.length);
    // Add the sheet to the workbook
    XLSXUtils.book_append_sheet(wb, ws, "XDR-Events");
  };
  // Simplified styling function without rowspan effects
  const applySimpleWorksheetStyles = (ws, rowCount) => {
    if (!ws["!rows"]) ws["!rows"] = [];
    // Set header row height
    ws["!rows"][0] = { hpt: 24 }; // Header row height (24pt)
    // Get the range of cells in the worksheet
    const range = XLSXUtils.decode_range(ws["!ref"]);
    // Style all cells in the worksheet
    for (let R = 0; R <= range.e.r; ++R) {
      // Add row height for data rows
      if (R > 0) {
        ws["!rows"][R] = { hpt: 18 }; // Data row height (18pt)
      }
      for (let C = 0; C <= range.e.c; ++C) {
        const cell_address = { c: C, r: R };
        const cell_ref = XLSXUtils.encode_cell(cell_address);
        if (!ws[cell_ref]) {
          ws[cell_ref] = { v: "", t: "s" };
        }
        // Create style object if it doesn't exist
        if (!ws[cell_ref].s) ws[cell_ref].s = {};
        // Apply default cell styling
        ws[cell_ref].s = {
          ...ws[cell_ref].s,
          border: {
            top: { style: "thin", color: { rgb: "D3D3D3" } },
            bottom: { style: "thin", color: { rgb: "D3D3D3" } },
            left: { style: "thin", color: { rgb: "D3D3D3" } },
            right: { style: "thin", color: { rgb: "D3D3D3" } },
          },
          alignment: {
            vertical: "center",
            wrapText: true,
          },
          font: { name: "Calibri", sz: 11 },
        };
        // Header row - Apply special styling
        if (R === 0) {
          ws[cell_ref].s = {
            ...ws[cell_ref].s,
            fill: { fgColor: { rgb: "4F81BD" } }, // Dark blue background
            font: {
              name: "Calibri",
              sz: 12,
              bold: true,
              color: { rgb: "FFFFFF" }, // White text
            },
            alignment: {
              horizontal: "center",
              vertical: "center",
            },
          };
        }
        // Simple alternating row colors for better readability
        else if (R % 2 === 1) {
          ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } }; // Light blue for odd rows
        } else {
          ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } }; // White for even rows
        }
      }
    }
  };
  // Modified applyEnhancedWorksheetStyles function to handle different column counts
  // const applyEnhancedWorksheetStyles = (ws, rowCount) => {
  //   if (!ws["!rows"]) ws["!rows"] = []
  //   // Set header row height
  //   ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)
  //   // Get the range of cells in the worksheet
  //   const range = XLSXUtils.decode_range(ws["!ref"])
  //   // We need to track the cell content to determine rowspan visually
  //   const cellContent = {}
  //   const isEmptyCell = {}
  //   // For eVars sheet: Goal, KPI Category, KPI, Dimension (columns 0-3)
  //   const rowspanColumns = 4
  //   // First pass: capture cell content for rowspan columns
  //   for (let R = 1; R <= range.e.r; ++R) {
  //     for (let C = 0; C < rowspanColumns; ++C) {
  //       const cell_address = { c: C, r: R }
  //       const cell_ref = XLSXUtils.encode_cell(cell_address)
  //       if (ws[cell_ref]) {
  //         // Store cell content
  //         cellContent[cell_ref] = ws[cell_ref].v || ""
  //         isEmptyCell[cell_ref] = !cellContent[cell_ref]
  //       } else {
  //         isEmptyCell[cell_ref] = true
  //       }
  //     }
  //   }
  //   // Style all cells in the worksheet
  //   for (let R = 0; R <= range.e.r; ++R) {
  //     // Add row height for data rows
  //     if (R > 0) {
  //       ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
  //     }
  //     for (let C = 0; C <= range.e.c; ++C) {
  //       const cell_address = { c: C, r: R }
  //       const cell_ref = XLSX.utils.encode_cell(cell_address)
  //       if (!ws[cell_ref]) {
  //         ws[cell_ref] = { v: "", t: "s" }
  //       }
  //       // Create style object if it doesn't exist
  //       if (!ws[cell_ref].s) ws[cell_ref].s = {}
  //       // Apply default cell styling
  //       ws[cell_ref].s = {
  //         ...ws[cell_ref].s,
  //         border: {
  //           top: { style: "thin", color: { rgb: "D3D3D3" } },
  //           bottom: { style: "thin", color: { rgb: "D3D3D3" } },
  //           left: { style: "thin", color: { rgb: "D3D3D3" } },
  //           right: { style: "thin", color: { rgb: "D3D3D3" } },
  //         },
  //         alignment: {
  //           vertical: "center",
  //           wrapText: true,
  //         },
  //         font: { name: "Calibri", sz: 11 },
  //       }
  //       // Header row - Apply special styling
  //       if (R === 0) {
  //         ws[cell_ref].s = {
  //           ...ws[cell_ref].s,
  //           fill: { fgColor: { rgb: "4F81BD" } }, // Dark blue background
  //           font: {
  //             name: "Calibri",
  //             sz: 12,
  //             bold: true,
  //             color: { rgb: "FFFFFF" }, // White text
  //           },
  //           alignment: {
  //             horizontal: "center",
  //             vertical: "center",
  //           },
  //         }
  //       }
  //       // For rowspan columns (0 to rowspanColumns-1)
  //       else if (C < rowspanColumns && R > 0) {
  //         // For empty cells that are part of rowspan
  //         if (isEmptyCell[cell_ref]) {
  //           // Make them visually part of the previous cell with same value
  //           ws[cell_ref].s.fill = { fgColor: { rgb: "F5F5F5" } } // Light gray for rowspanned cells
  //           // Add subtle middle border to show continuity
  //           ws[cell_ref].s.border.top = { style: "none" }
  //           if (R < range.e.r) {
  //             const cell_ref_below = XLSX.utils.encode_cell({ c: C, r: R + 1 })
  //             if (isEmptyCell[cell_ref_below]) {
  //               ws[cell_ref].s.border.bottom = { style: "none" }
  //             }
  //           }
  //         }
  //         // For cells that contain values
  //         else {
  //           // Highlight the grouped headers
  //           ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for group headers
  //           ws[cell_ref].s.font = { name: "Calibri", sz: 11, bold: true }
  //         }
  //       }
  //       // Alternating row colors for better readability (for non-rowspan columns)
  //       else if (R % 2 === 1) {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
  //       } else {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
  //       }
  //     }
  //   }
  // }
  // const applyEnhancedWorksheetStylesForEvents = (ws, rowCount) => {
  //   if (!ws["!rows"]) ws["!rows"] = []
  //   // Set header row height
  //   ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)
  //   // Get the range of cells in the worksheet
  //   const range = XLSX.utils.decode_range(ws["!ref"])
  //   // We need to track the cell content to determine rowspan visually
  //   const cellContent = {}
  //   const isEmptyCell = {}
  //   // For events sheet: Goal, KPI Category, KPI, Metric (columns 0-3)
  //   const rowspanColumns = 4
  //   // First pass: capture cell content for rowspan columns
  //   for (let R = 1; R <= range.e.r; ++R) {
  //     for (let C = 0; C < rowspanColumns; ++C) {
  //       const cell_address = { c: C, r: R }
  //       const cell_ref = XLSX.utils.encode_cell(cell_address)
  //       if (ws[cell_ref]) {
  //         // Store cell content
  //         cellContent[cell_ref] = ws[cell_ref].v || ""
  //         isEmptyCell[cell_ref] = !cellContent[cell_ref]
  //       } else {
  //         isEmptyCell[cell_ref] = true
  //       }
  //     }
  //   }
  //   // Style all cells in the worksheet
  //   for (let R = 0; R <= range.e.r; ++R) {
  //     // Add row height for data rows
  //     if (R > 0) {
  //       ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
  //     }
  //     for (let C = 0; C <= range.e.c; ++C) {
  //       const cell_address = { c: C, r: R }
  //       const cell_ref = XLSX.utils.encode_cell(cell_address)
  //       if (!ws[cell_ref]) {
  //         ws[cell_ref] = { v: "", t: "s" }
  //       }
  //       // Create style object if it doesn't exist
  //       if (!ws[cell_ref].s) ws[cell_ref].s = {}
  //       // Apply default cell styling
  //       ws[cell_ref].s = {
  //         ...ws[cell_ref].s,
  //         border: {
  //           top: { style: "thin", color: { rgb: "D3D3D3" } },
  //           bottom: { style: "thin", color: { rgb: "D3D3D3" } },
  //           left: { style: "thin", color: { rgb: "D3D3D3" } },
  //           right: { style: "thin", color: { rgb: "D3D3D3" } },
  //         },
  //         alignment: {
  //           vertical: "center",
  //           wrapText: true,
  //         },
  //         font: { name: "Calibri", sz: 11 },
  //       }
  //       // Header row - Apply special styling
  //       if (R === 0) {
  //         ws[cell_ref].s = {
  //           ...ws[cell_ref].s,
  //           fill: { fgColor: { rgb: "4F81BD" } }, // Dark blue background
  //           font: {
  //             name: "Calibri",
  //             sz: 12,
  //             bold: true,
  //             color: { rgb: "FFFFFF" }, // White text
  //           },
  //           alignment: {
  //             horizontal: "center",
  //             vertical: "center",
  //           },
  //         }
  //       }
  //       // For rowspan columns (0 to rowspanColumns-1)
  //       else if (C < rowspanColumns && R > 0) {
  //         // For empty cells that are part of rowspan
  //         if (isEmptyCell[cell_ref]) {
  //           // Make them visually part of the previous cell with same value
  //           ws[cell_ref].s.fill = { fgColor: { rgb: "F5F5F5" } } // Light gray for rowspanned cells
  //           // Add subtle middle border to show continuity
  //           ws[cell_ref].s.border.top = { style: "none" }
  //           if (R < range.e.r) {
  //             const cell_ref_below = XLSX.utils.encode_cell({ c: C, r: R + 1 })
  //             if (isEmptyCell[cell_ref_below]) {
  //               ws[cell_ref].s.border.bottom = { style: "none" }
  //             }
  //           }
  //         }
  //         // For cells that contain values
  //         else {
  //           // Highlight the grouped headers
  //           ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for group headers
  //           ws[cell_ref].s.font = { name: "Calibri", sz: 11, bold: true }
  //         }
  //       }
  //       // Alternating row colors for better readability (for non-rowspan columns)
  //       else if (R % 2 === 1) {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
  //       } else {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
  //       }
  //     }
  //   }
  // }
  // // Enhanced function to apply styles to worksheet cells
  // const applyWorksheetStyles = (ws, rowCount) => {
  //   if (!ws["!rows"]) ws["!rows"] = []
  //   // Set header row height
  //   ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)
  //   // Get the range of cells in the worksheet
  //   const range = XLSX.utils.decode_range(ws["!ref"])
  //   // Style all cells in the worksheet
  //   for (let R = 0; R <= range.e.r; ++R) {
  //     // Add row height for data rows
  //     if (R > 0) {
  //       ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
  //     }
  //     for (let C = 0; C <= range.e.c; ++C) {
  //       const cell_address = { c: C, r: R }
  //       const cell_ref = XLSX.utils.encode_cell(cell_address)
  //       if (!ws[cell_ref]) continue
  //       // Create style object if it doesn't exist
  //       if (!ws[cell_ref].s) ws[cell_ref].s = {}
  //       // Apply default cell styling
  //       ws[cell_ref].s = {
  //         ...ws[cell_ref].s,
  //         border: {
  //           top: { style: "thin", color: { rgb: "D3D3D3" } },
  //           bottom: { style: "thin", color: { rgb: "D3D3D3" } },
  //           left: { style: "thin", color: { rgb: "D3D3D3" } },
  //           right: { style: "thin", color: { rgb: "D3D3D3" } },
  //         },
  //         alignment: {
  //           vertical: "center",
  //           wrapText: true,
  //         },
  //         font: { name: "Calibri", sz: 11 },
  //       }
  //       // Header row - Apply special styling
  //       if (R === 0) {
  //         ws[cell_ref].s = {
  //           ...ws[cell_ref].s,
  //           fill: { fgColor: { rgb: "4F81BD" } }, // Dark blue background
  //           font: {
  //             name: "Calibri",
  //             sz: 12,
  //             bold: true,
  //             color: { rgb: "FFFFFF" }, // White text
  //           },
  //           alignment: {
  //             horizontal: "center",
  //             vertical: "center",
  //           },
  //         }
  //       }
  //       // Alternating row colors for better readability
  //       else if (R % 2 === 1) {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
  //       } else {
  //         ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
  //       }
  //     }
  //   }
  // }
  // // Helper function to check if a value is empty/null
  // const isEmpty = (value) => {
  //   return value === undefined || value === null || value === ""
  // }
  // // Style header row
  // const styleHeaderRow = (ws) => {
  //   if (!ws["!rows"]) ws["!rows"] = []
  //   ws["!rows"][0] = { hpt: 20 } // Set header row height
  //   const range = XLSX.utils.decode_range(ws["!ref"])
  //   for (let C = range.s.c; C <= range.e.c; ++C) {
  //     const cell_address = { c: C, r: 0 }
  //     const cell_ref = XLSX.utils.encode_cell(cell_address)
  //     if (!ws[cell_ref]) continue
  //     ws[cell_ref].s = {
  //       fill: { fgColor: { rgb: "EAEAEA" } },
  //       font: { bold: true },
  //       alignment: { horizontal: "center", vertical: "center" },
  //     }
  //   }
  // }
  // ADD this new function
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
    if (
      relationshipsData.dimensions &&
      Array.isArray(relationshipsData.dimensions)
    ) {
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
  const checkCanShowSummary = () => {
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

  const processCompleteDetails = (completeDetailsResponse) => {
    try {
      const details = completeDetailsResponse.details;
  
      // Get existing data from localStorage to preserve any locally added items
      const existingCompleteData = localStorage.getItem("completeKpiData");
      const existingData = existingCompleteData ? JSON.parse(existingCompleteData) : {};
  
      // Process goals
      if (details.goals && Array.isArray(details.goals)) {
        const processedGoals = details.goals.map((goal) => ({
          id: goal.goal_id,
          name: goal.goal_name,
          goal_name: goal.goal_name,
        }));
        setSelectedGoals(processedGoals);
        localStorage.setItem("selectedGoals", JSON.stringify(processedGoals));
  
        // Process categories and build mapping
        const allCategories = [];
        const categoryGoalMapping = {};
        const kpiCategoryMapping = {};
        const completeData = {};
  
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
              allCategories.push(categoryWithGoal);
  
              // Build category-goal mapping
              categoryGoalMapping[category.kpi_category_id] = goal.goal_id;
              categoryGoalMapping[`${category.kpi_category_id}_${goal.goal_id}`] = goal.goal_id;
  
              // Process KPIs
              if (category.kpis && Array.isArray(category.kpis)) {
                category.kpis.forEach((kpi) => {
                  kpiCategoryMapping[kpi.kpi_id] = category.kpi_category_id;
  
                  // Get existing data for this KPI to preserve locally added items
                  const existingKpiData = existingData[kpi.kpi_id];
  
                  // Process metrics from API - handle both array and object with data structure
                  const apiMetrics = Array.isArray(kpi.metrics)
                  ? kpi.metrics.map((metric) => {
                      // Try to get the full metric details from existing localStorage data
                      let eventsData = [];
                      
                      if (existingKpiData && existingKpiData.metrics && existingKpiData.metrics.data) {
                        const existingMetric = existingKpiData.metrics.data.find(m => m.metric_id === metric.metric_id);
                        if (existingMetric && existingMetric.events && existingMetric.events.data) {
                          // Use the full event data from localStorage
                          eventsData = existingMetric.events.data;
                        } else if (Array.isArray(metric.events)) {
                          // Fallback to API events if no localStorage data
                          eventsData = metric.events.map((event) => ({
                            id: event.event_id,
                            event_id: event.event_id,
                            name: event.event_name,
                            event_name: event.event_name,
                            is_custom: event.is_custom || false,
                            event_details: event.event_details || null,
                          }));
                        }
                      } else if (Array.isArray(metric.events)) {
                        // No existing data, use API events
                        eventsData = metric.events.map((event) => ({
                          id: event.event_id,
                          event_id: event.event_id,
                          name: event.event_name,
                          event_name: event.event_name,
                          is_custom: event.is_custom || false,
                          event_details: event.event_details || null,
                        }));
                      }
                      
                      return {
                        metric_id: metric.metric_id,
                        metric_name: metric.metric_name,
                        name: metric.metric_name,
                        is_custom: metric.is_custom || false,
                        events: {
                          data: eventsData
                        },
                      };
                    })
                  : [];
  
                  // Process dimensions from API - handle both array and object with data structure
                  const apiDimensions = Array.isArray(kpi.dimensions)
                  ? kpi.dimensions.map((dimension) => {
                      let evarsData = [];
                      let propertiesData = [];
                      
                      if (existingKpiData && existingKpiData.dimensions && existingKpiData.dimensions.data) {
                        const existingDimension = existingKpiData.dimensions.data.find(d => d.dimension_id === dimension.dimension_id);
                        if (existingDimension) {
                          // Use the full evar and property data from localStorage
                          if (existingDimension.evars && existingDimension.evars.data) {
                            evarsData = existingDimension.evars.data;
                          } else if (Array.isArray(dimension.evars)) {
                            evarsData = dimension.evars.map((evar) => ({
                              id: evar.evar_id,
                              evar_id: evar.evar_id,
                              name: evar.evar_name,
                              evar_name: evar.evar_name,
                              is_custom: evar.is_custom || false,
                              evar_details: evar.evar_details || null,
                            }));
                          }
                          
                          if (existingDimension.properties && existingDimension.properties.data) {
                            propertiesData = existingDimension.properties.data;
                          } else if (Array.isArray(dimension.properties)) {
                            propertiesData = dimension.properties.map((prop) => ({
                              id: prop.property_id,
                              property_id: prop.property_id,
                              name: prop.property_name,
                              property_name: prop.property_name,
                              is_custom: prop.is_custom || false,
                              property_details: prop.property_details || null,
                            }));
                          }
                        } else {
                          // No existing data, use API data
                          if (Array.isArray(dimension.evars)) {
                            evarsData = dimension.evars.map((evar) => ({
                              id: evar.evar_id,
                              evar_id: evar.evar_id,
                              name: evar.evar_name,
                              evar_name: evar.evar_name,
                              is_custom: evar.is_custom || false,
                              evar_details: evar.evar_details || null,
                            }));
                          }
                          
                          if (Array.isArray(dimension.properties)) {
                            propertiesData = dimension.properties.map((prop) => ({
                              id: prop.property_id,
                              property_id: prop.property_id,
                              name: prop.property_name,
                              property_name: prop.property_name,
                              is_custom: prop.is_custom || false,
                              property_details: prop.property_details || null,
                            }));
                          }
                        }
                      } else {
                        // No existing data, use API data
                        if (Array.isArray(dimension.evars)) {
                          evarsData = dimension.evars.map((evar) => ({
                            id: evar.evar_id,
                            evar_id: evar.evar_id,
                            name: evar.evar_name,
                            evar_name: evar.evar_name,
                            is_custom: evar.is_custom || false,
                            evar_details: evar.evar_details || null,
                          }));
                        }
                        
                        if (Array.isArray(dimension.properties)) {
                          propertiesData = dimension.properties.map((prop) => ({
                            id: prop.property_id,
                            property_id: prop.property_id,
                            name: prop.property_name,
                            property_name: prop.property_name,
                            is_custom: prop.is_custom || false,
                            property_details: prop.property_details || null,
                          }));
                        }
                      }
                      
                      return {
                        dimension_id: dimension.dimension_id,
                        dimension_name: dimension.dimension_name,
                        name: dimension.dimension_name,
                        is_custom: dimension.is_custom || false,
                        evars: {
                          data: evarsData
                        },
                        properties: {
                          data: propertiesData
                        },
                        dimension_details: dimension.dimension_details || null,
                      };
                    })
                  : [];
  
                  // Merge with existing locally added metrics
                  let finalMetrics = [...apiMetrics];
                  if (existingKpiData && existingKpiData.metrics && existingKpiData.metrics.data) {
                    // Find locally added metrics (those marked as is_custom or without metric_id from API)
                    const locallyAddedMetrics = existingKpiData.metrics.data.filter(existingMetric => {
                      // Check if this metric exists in API response
                      const existsInApi = apiMetrics.some(apiMetric =>
                        apiMetric.metric_id === existingMetric.metric_id && !existingMetric.is_custom
                      );
                      return !existsInApi || existingMetric.is_custom;
                    });
  
                    // Add locally added metrics to the final list
                    finalMetrics = [...apiMetrics, ...locallyAddedMetrics];
                  }
  
                  // Merge with existing locally added dimensions
                  let finalDimensions = [...apiDimensions];
                  if (existingKpiData && existingKpiData.dimensions && existingKpiData.dimensions.data) {
                    // Find locally added dimensions
                    const locallyAddedDimensions = existingKpiData.dimensions.data.filter(existingDimension => {
                      // Check if this dimension exists in API response
                      const existsInApi = apiDimensions.some(apiDimension =>
                        apiDimension.dimension_id === existingDimension.dimension_id && !existingDimension.is_custom
                      );
                      return !existsInApi || existingDimension.is_custom;
                    });
  
                    // Add locally added dimensions to the final list
                    finalDimensions = [...apiDimensions, ...locallyAddedDimensions];
                  }
  
                  // Build complete data structure for each KPI
                  completeData[kpi.kpi_id] = {
                    kpi_id: kpi.kpi_id,
                    kpi_name: kpi.kpi_name,
                    metrics: {
                      data: finalMetrics,
                    },
                    dimensions: {
                      data: finalDimensions,
                    },
                  };
                });
              }
            });
          }
        });
  
        // Set all the processed data
        setSelectedCategories(allCategories);
        setCategoryGoalMap(categoryGoalMapping);
        setKpiCategoryMap(kpiCategoryMapping);
        setCompleteKpiData(completeData);
  
        // Store in localStorage - This is the key update
        localStorage.setItem("selectedCategories", JSON.stringify(allCategories));
        localStorage.setItem("categoryGoalMap", JSON.stringify(categoryGoalMapping));
        localStorage.setItem("kpiCategoryMap", JSON.stringify(kpiCategoryMapping));
        localStorage.setItem("completeKpiData", JSON.stringify(completeData));
  
        // Extract all KPIs, metrics, dimensions, events, evars, props
        const allKPIs = [];
        const allMetrics = [];
        const allDimensions = [];
        const allEvents = new Set();
        const allEVars = new Set();
        const allProps = new Set();
        const metricKpiMapping = {};
        const dimensionKpiMapping = {};
  
        Object.entries(completeData).forEach(([kpiId, kpiData]) => {
          // Find the original KPI details
          let kpiDetails = null;
          details.goals.forEach((goal) => {
            goal.kpi_categories?.forEach((category) => {
              const foundKpi = category.kpis?.find(
                (k) => k.kpi_id === Number.parseInt(kpiId)
              );
              if (foundKpi) {
                kpiDetails = {
                  ...foundKpi,
                  kpi_goal_id: goal.goal_id,
                  kpi_category_id: category.kpi_category_id,
                };
              }
            });
          });
  
          if (kpiDetails) {
            allKPIs.push({
              kpi_id: Number.parseInt(kpiId),
              kpi_name: kpiData.kpi_name,
              kpi_goal_id: kpiDetails.kpi_goal_id,
              kpi_category_id: kpiDetails.kpi_category_id,
            });
          }
  
          // Process metrics
          kpiData.metrics.data.forEach((metric) => {
            // Store the metric with the correct structure
            const processedMetric = {
              ...metric,
              metric_id: metric.metric_id,
              metric_name: metric.metric_name || metric.name,
              name: metric.metric_name || metric.name,
              is_custom: metric.is_custom || false,
              // Ensure events maintains the same structure
              events: metric.events || { data: [] },
            };
  
            allMetrics.push(processedMetric);
            metricKpiMapping[metric.metric_id] = Number.parseInt(kpiId);
  
            // Collect events
            if (metric.events && metric.events.data && Array.isArray(metric.events.data)) {
              metric.events.data.forEach((event) => {
                allEvents.add(event.event_name || event.name);
              });
            }
          });
  
          // Process dimensions
          kpiData.dimensions.data.forEach((dimension) => {
            // Store the dimension with the correct structure
            const processedDimension = {
              ...dimension,
              dimension_id: dimension.dimension_id,
              dimension_name: dimension.dimension_name || dimension.name,
              name: dimension.dimension_name || dimension.name,
              is_custom: dimension.is_custom || false,
              // Ensure evars and properties maintain the same structure
              evars: dimension.evars || { data: [] },
              properties: dimension.properties || { data: [] },
            };
  
            allDimensions.push(processedDimension);
            dimensionKpiMapping[dimension.dimension_id] = Number.parseInt(kpiId);
  
            // Collect eVars
            if (dimension.evars && dimension.evars.data && Array.isArray(dimension.evars.data)) {
              dimension.evars.data.forEach((evar) => {
                allEVars.add(evar.evar_name || evar.name);
              });
            }
  
            // Collect props
            if (dimension.properties && dimension.properties.data && Array.isArray(dimension.properties.data)) {
              dimension.properties.data.forEach((prop) => {
                allProps.add(prop.property_name || prop.name);
              });
            }
          });
        });
  
        // Set all the extracted data
        setSelectedKPIs(allKPIs);
        setSelectedMetrics(allMetrics);
        setSelectedDimensions(allDimensions);
        setSelectedEvents(Array.from(allEvents));
        setSelectedEVars(Array.from(allEVars));
        setSelectedProps(Array.from(allProps));
        setMetricKpiMap(metricKpiMapping);
        setDimensionKpiMap(dimensionKpiMapping);
  
        // Also set the base arrays for display
        setKpis(allKPIs);
        setMetrics(allMetrics);
        setDimensions(allDimensions);
  
        // Store in localStorage
        localStorage.setItem("selectedKPIs", JSON.stringify(allKPIs));
        localStorage.setItem("selectedMetrics", JSON.stringify(allMetrics));
        localStorage.setItem("selectedDimensions", JSON.stringify(allDimensions));
        localStorage.setItem("selectedEvents", JSON.stringify(Array.from(allEvents)));
        localStorage.setItem("selectedEVars", JSON.stringify(Array.from(allEVars)));
        localStorage.setItem("selectedProps", JSON.stringify(Array.from(allProps)));
        localStorage.setItem("metricKpiMap", JSON.stringify(metricKpiMapping));
        localStorage.setItem("dimensionKpiMap", JSON.stringify(dimensionKpiMapping));
        setTimeout(() => {
          localStorage.setItem("completeKpiData", JSON.stringify(completeData));
        }, 2000);

        console.log("Complete details processed and stored in localStorage:", completeData);
      }
    } catch (error) {
      console.error("Error processing complete details:", error);
      addToast("Error processing project details", "error", 5000);
    }
  };

// Toggle summary view
const toggleSummary = async () => {
  if (!showSummary) {
    // Check if project has details
    if (project?.has_details) {
      console.log("Project has saved details, loading from API...");
      setIsLoadingCompleteDetails(true);
      try {
        // Fetch complete details from API
        const completeDetails = await fetchProjectCompleteDetails(projectId);
        console.log("API Response:", completeDetails);

        if (completeDetails && completeDetails.details) {
          // Process the complete details and update localStorage
          processCompleteDetails(completeDetails);

          // Add a small delay to ensure state updates are processed
          setTimeout(() => {
            // Navigate to summary view
            setShowSummary(true);
            addToast("Project details loaded successfully!", "success", 3000);
          }, 100);
        } else {
          console.log("No details found in API response, proceeding with normal flow");
          // If no details found, fall back to normal flow
          proceedWithNormalFlow();
        }
      } catch (error) {
        console.error("Error fetching complete details:", error);
        addToast("Failed to load project details. Please try again.", "error", 5000);
        // Fall back to normal flow on error
        proceedWithNormalFlow();
      } finally {
        setIsLoadingCompleteDetails(false);
      }
    } else {
      // Normal flow when has_details is false
      console.log("Project has no saved details, proceeding with normal flow");
      proceedWithNormalFlow();
    }
  } else {
    // Going back from summary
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

    // Check if all KPIs are selected
    if (!areAllKPIsSelected()) {
      const unselectedCount = kpis.length - selectedKPIs.length;
      const message =
        selectedKPIs.length === 0
          ? `Select all ${kpis.length} KPI to continue`
          : `Select all KPI to continue - (${selectedKPIs.length}/${kpis.length} selected)`;
      addToast(message, "error", 5000);
      return;
    }

    // Run the existing validation for other requirements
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


  // Go back to projects list
  const handleBack = () => {
    navigate({ to: "/projects" });
  };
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
  // Check if ALL metrics and dimensions are selected (not just some)
  const allMetricsSelected =
    metrics.length > 0 && selectedMetrics.length === metrics.length;
  const allDimensionsSelected =
    dimensions.length > 0 && selectedDimensions.length === dimensions.length;
  const allKPIsSelected =
    kpis.length > 0 && selectedKPIs.length === kpis.length;
  // Check if preview should be enabled (all metrics and dimensions must be selected)
  const hasSelections =
    selectedGoals.length > 0 &&
    selectedCategories.length > 0 &&
    allKPIsSelected;
  // Determine which sections to show based on current selections
  const showKpiCategories = selectedGoals.length > 0;
  const showKpis = showKpiCategories && selectedCategories.length > 0;
  const showMetricsAndDimensions = showKpis && selectedKPIs.length > 0;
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
        addToast={addToast}
        navigate={navigate}
        toasts={toasts}
        removeToast={removeToast}
      />
    );
  }
  return (
    <div className="p-6">
      {/* Header with back button and project info */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center">
          <button
            onClick={handleBack}
            className="mr-4 text-gray-500 hover:text-gray-700"
          >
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
            <h1 className="text-2xl font-bold">
              {project?.title || "Project Details"}
            </h1>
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
      {/* Selection Form - Using flex for proper height distribution */}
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
            {/* Grid layout for selection columns - using flex-1 to take remaining space */}
            <div className="grid grid-cols-1 md:grid-cols-5 gap-4 flex-1 min-h-0">
              {/* Goal Selection - Properly constrained height */}
              <div className="md:col-span-1 border-r pr-4 flex flex-col overflow-hidden">
                <h3 className="font-medium mb-2 flex-none">Goal</h3>
                {isLoadingGoals ? (
                  <p className="text-gray-500 text-sm">Loading goals...</p>
                ) : (
                  <div className="flex-1 overflow-y-auto cst-scroll-thin">
                    <div className="space-y-2 py-1">
                      {goals.map((goal) => {
                        const isSelected = selectedGoals.some(
                          (g) => g.id === goal.id
                        );
                        return (
                          <div
                            key={goal.id}
                            data-id={goal.id}
                            className={`flex items-start ${getLeftBorderClass(
                              goal.id,
                              "goal"
                            )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
                          >
                            <input
                              type="checkbox"
                              id={`goal-${goal.id}`}
                              checked={isSelected}
                              onChange={() => handleGoalToggle(goal)}
                              className="mt-[2px] mr-2"
                            />
                            <label
                              htmlFor={`goal-${goal.id}`}
                              className="cursor-pointer text-xs"
                            >
                              {goal.name}
                            </label>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
              {/* KPI Category Selection - only show if goals selected */}
              {showKpiCategories && (
                <div className="md:col-span-1 border-r pr-4 flex flex-col overflow-hidden">
                  <h3 className="font-medium mb-2 flex-none">KPI Category</h3>
                  {isLoadingCategories ? (
                    <p className="text-gray-500 text-sm">
                      Loading categories...
                    </p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {/* Loop through goals to ensure categories are grouped and colored by their parent goal */}
                        {goals.map((goal) => (
                          <React.Fragment
                            key={`goal-category-group-${goal.id}`}
                          >
                            {/* Optional: Display the goal name as a heading for this group of categories */}
                            {/* {kpiCategories.filter(cat => cat.associated_goal_id === goal.id).length > 0 && (
                              <h4 className={`font-semibold mt-2 text-${goalColorMap[goal.id]}-700`}>{goal.name || goal.goal_name}</h4>
                            )} */}
                            {kpiCategories
                              .filter((category) => {
                                // Filter categories that are associated with the current goal
                                // This assumes 'category' objects in your state have an 'associated_goal_id' property.
                                return category.associated_goal_id === goal.id;
                              })
                              .map((category) => {
                                const categoryIdentifier =
                                  category.unique_id ||
                                  category.kpi_category_id;
                                const isSelected = selectedCategories.some(
                                  (c) => {
                                    const cIdentifier =
                                      c.unique_id || c.kpi_category_id;
                                    return cIdentifier === categoryIdentifier;
                                  }
                                );
                                return (
                                  <div
                                    key={`${categoryIdentifier}-${goal.id}`} // Use a composite key to ensure uniqueness when a category appears multiple times
                                    data-id={category.kpi_category_id}
                                    className={`flex items-start ${getLeftBorderClass(
                                      category.kpi_category_id,
                                      "category",
                                      goal.id
                                    )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`} // Pass goal.id as contextGoalId
                                  >
                                    <input
                                      type="checkbox"
                                      id={`category-${categoryIdentifier}-${goal.id}`} // Unique ID for checkbox
                                      checked={isSelected}
                                      onChange={() =>
                                        handleCategoryToggle(category)
                                      }
                                      className="mt-[2px] mr-2"
                                    />
                                    <label
                                      htmlFor={`category-${categoryIdentifier}-${goal.id}`}
                                      className="cursor-pointer text-xs"
                                    >
                                      <div>{category.kpi_category_name}</div>
                                      {/* Display the associated goal name for context */}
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
              {/* KPI Selection - only show if categories selected */}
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
                            (k) => k.kpi_id === kpi.kpi_id
                          );
                          // Determine the category ID and then the goal ID for coloring
                          // const categoryId = kpi.kpi_category_id;
                          // const goalIdForColor = categoryGoalMap[categoryId];
                          const goalIdForColor = kpi.kpi_goal_id;
                          return (
                            <div
                              key={kpi.kpi_id}
                              data-id={kpi.kpi_id}
                              className={`flex items-start ${getLeftBorderClass(
                                kpi.kpi_id,
                                "kpi",
                                goalIdForColor
                              )} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
                            >
                              <input
                                type="checkbox"
                                id={`kpi-${kpi.kpi_id}`}
                                checked={isSelected}
                                onChange={() => handleKPIToggle(kpi)}
                                className="mt-[2px] mr-2"
                              />
                              <label
                                htmlFor={`kpi-${kpi.kpi_id}`}
                                className="cursor-pointer text-xs"
                              >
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
              {/* Show Metrics once KPIs are selected */}
              {showMetricsAndDimensions && (
                <div className="md:col-span-1 border-r pr-4 flex flex-col min-h-0">
                  <div className="flex items-center justify-between mb-2 flex-none">
                    <h3 className="font-medium">Metrics</h3>
                  </div>
                  {isLoadingMetricsAndDimensions ? (
                    <p className="text-gray-500 text-sm">Loading metrics...</p>
                  ) : metrics.length === 0 ? (
                    <p className="text-gray-500 text-sm">
                      No metrics available
                    </p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {metrics.map((metric) => {
                          // FIXED: Proper goal ID determination for metrics
                          const kpiId = metricKpiMap[metric.metric_id];
                          let goalIdForColor = null;
                          if (kpiId) {
                            // Find the KPI object to get its goal ID
                            const kpiObj = selectedKPIs.find(
                              (k) => k.kpi_id === kpiId
                            );
                            if (kpiObj && kpiObj.kpi_goal_id) {
                              goalIdForColor = kpiObj.kpi_goal_id;
                            } else {
                              // Fallback to category mapping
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
                                goalIdForColor
                              )} rounded-r-md my-1 transition-colors duration-150 p-2`}
                            >
                              <label
                                htmlFor={`metric-${metric.metric_id || metric.metric_name
                                  }`}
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
              {/* Show Dimensions once KPIs are selected */}
              {showMetricsAndDimensions && (
                <div className="md:col-span-1 flex flex-col min-h-0">
                  <div className="flex items-center justify-between mb-2 flex-none">
                    <h3 className="font-medium">Dimensions</h3>
                  </div>
                  {isLoadingMetricsAndDimensions ? (
                    <p className="text-gray-500 text-sm">
                      Loading dimensions...
                    </p>
                  ) : dimensions.length === 0 ? (
                    <p className="text-gray-500 text-sm">
                      No dimensions available
                    </p>
                  ) : (
                    <div className="flex-1 overflow-y-auto cst-scroll-thin">
                      <div className="space-y-2 py-1">
                        {dimensions.map((dimension) => {
                          // FIXED: Proper goal ID determination for dimensions
                          const kpiId = dimensionKpiMap[dimension.dimension_id];
                          let goalIdForColor = null;
                          if (kpiId) {
                            // Find the KPI object to get its goal ID
                            const kpiObj = selectedKPIs.find(
                              (k) => k.kpi_id === kpiId
                            );
                            if (kpiObj && kpiObj.kpi_goal_id) {
                              goalIdForColor = kpiObj.kpi_goal_id;
                            } else {
                              // Fallback to category mapping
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
                                goalIdForColor
                              )} rounded-r-md my-1 transition-colors duration-150 p-2`}
                            >
                              <label
                                htmlFor={`dimension-${dimension.dimension_id ||
                                  dimension.dimension_name
                                  }`}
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
