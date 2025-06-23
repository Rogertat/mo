import React, { useState, useEffect } from 'react';
import SelectionSummaryHeader from './SelectionSummaryHeader';
import KpiCard from './KpiCard';
import ConfirmationDialog from '../common/ConfirmationDialog';
import ToastContainer from '../common/ToastContainer';
import { useAnalyticsData } from '../../hooks/useAnalyticsData';
import { createUniqueCards } from '../../utils/dataProcessingUtils';
import { updateCompleteKpiData, getStoredData, STORAGE_KEYS } from '../../utils/storageUtils';
import { saveProjectCompleteDetails } from '../../api/projectsApi';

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
  // Load analytics data (events, eVars, props)
  const { 
    apiEvents, 
    apiEVars, 
    apiProps, 
    isLoadingApiEvents, 
    isLoadingApiEVars 
  } = useAnalyticsData();

  // Initialize all cards in edit mode by default
  const [editModeCards, setEditModeCards] = useState(() => {
    const initialEditState = {};
    kpis.forEach((kpi) => {
      initialEditState[`card-${kpi.id}`] = true;
    });
    return initialEditState;
  });

  // Card editing states
  const [editingMetricIndex, setEditingMetricIndex] = useState({});
  const [editingMetricValue, setEditingMetricValue] = useState({});
  const [editingDimensionIndex, setEditingDimensionIndex] = useState({});
  const [editingDimensionValue, setEditingDimensionValue] = useState({});

  // Card-specific state for storing changes during edit mode
  const [cardData, setCardData] = useState({});

  // Available items for dropdowns
  const [availableEvents, setAvailableEvents] = useState([]);
  const [availableEVars, setAvailableEVars] = useState([]);
  const [availableProps, setAvailableProps] = useState([]);

  // State for confirmation dialog
  const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
  const [deleteItemType, setDeleteItemType] = useState("");
  const [deleteItemIndex, setDeleteItemIndex] = useState(null);
  const [currentCardId, setCurrentCardId] = useState(null);

  // State for adding new items
  // const [addingMetric, setAddingMetric] = useState({});
  // const [newMetricValue, setNewMetricValue] = useState({});
  // const [newEventValue, setNewEventValue] = useState({});
  // const [addingDimension, setAddingDimension] = useState({});
  // const [newDimensionValue, setNewDimensionValue] = useState({});
  // const [newEVarValue, setNewEVarValue] = useState({});
  // const [newPropValue, setNewPropValue] = useState({});

  // Dirty state tracking
  const [isDirty, setIsDirty] = useState(false);
  const [isValid, setIsValid] = useState(false);

  // Combine available items from different sources
  useEffect(() => {
    // Combine existing events with API events
    const combinedEvents = [...(events || []), ...apiEvents];
    const uniqueEvents = combinedEvents.filter((event, index, self) => {
      const eventName = typeof event === "string" ? event : event.name || event.event_name || "";
      return index === self.findIndex((e) => {
        const eName = typeof e === "string" ? e : e.name || e.event_name || "";
        return eName === eventName;
      });
    });
    setAvailableEvents(uniqueEvents);

    // Combine existing eVars with API eVars
    const combinedEVars = [...(eVars || []), ...apiEVars];
    const uniqueEVars = combinedEVars.filter((evar, index, self) => {
      const evarName = typeof evar === "string" ? evar : evar.name || evar.evar_name || "";
      return index === self.findIndex((e) => {
        const eName = typeof e === "string" ? e : e.name || e.evar_name || "";
        return eName === evarName;
      });
    });
    setAvailableEVars(uniqueEVars);

    // Combine existing props with API props
    const combinedProps = [...(props || []), ...apiProps];
    const uniqueProps = combinedProps.filter((prop, index, self) => {
      const propName = typeof prop === "string" ? prop : prop.name || prop.property_name || "";
      return index === self.findIndex((p) => {
        const pName = typeof p === "string" ? p : p.name || p.property_name || "";
        return pName === propName;
      });
    });
    setAvailableProps(uniqueProps);

    // Extract additional items from complete data
    Object.values(completeData).forEach((kpiData) => {
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || "";
              if (evarName && !uniqueEVars.some((e) => {
                const eName = typeof e === "string" ? e : e.name || e.evar_name || "";
                return eName === evarName;
              })) {
                uniqueEVars.push(evarName);
              }
            });
          }
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || "";
              if (propName && !uniqueProps.some((p) => {
                const pName = typeof p === "string" ? p : p.name || p.property_name || "";
                return pName === propName;
              })) {
                uniqueProps.push(propName);
              }
            });
          }
        });
      }
    });

    setAvailableEVars(uniqueEVars);
    setAvailableProps(uniqueProps);
  }, [metrics, dimensions, events, eVars, props, completeData, apiEvents, apiEVars, apiProps]);

  // Initialize card data
  useEffect(() => {
    const uniqueCards = createUniqueCards(kpis, goals, categories, categoryGoalMap, kpiCategoryMap);
    
    const initialCardData = {};
    const currentCardData = { ...cardData };

    uniqueCards.forEach((card) => {
      const cardId = `card-${card.id}`;
      
      if (currentCardData[cardId]) {
        initialCardData[cardId] = currentCardData[cardId];
      } else {
        const kpiCompleteData = completeData[card.id];
        
        const extractedEvents = [...events];
        const extractedEVars = [...eVars];
        const extractedProps = [...props];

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
              if (dimension.evars && dimension.evars.data) {
                dimension.evars.data.forEach((evar) => {
                  const evarName = evar.name || evar.evar_name || "";
                  if (evarName && !extractedEVars.includes(evarName)) {
                    extractedEVars.push(evarName);
                  }
                });
              }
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

        const metricsForKPI = getMetricsForKPI(card.id);
        const dimensionsForKPI = getDimensionsForKPI(card.id);
        
        initialCardData[cardId] = {
          metrics: metricsForKPI,
          dimensions: dimensionsForKPI,
          events: extractedEvents,
          eVars: extractedEVars,
          props: extractedProps,
        };

        // Ensure all arrays exist
        if (!initialCardData[cardId].events) initialCardData[cardId].events = [];
        if (!initialCardData[cardId].eVars) initialCardData[cardId].eVars = [];
        if (!initialCardData[cardId].props) initialCardData[cardId].props = [];
        
      }
    });

    const hasChanges = JSON.stringify(initialCardData) !== JSON.stringify(cardData);
    
    if (hasChanges) {
      setCardData(initialCardData);
    }
  }, [kpis, completeData, events, eVars, props]);

  // Helper function to get metrics for a specific KPI
  const getMetricsForKPI = (kpiId) => {
    if (completeData[kpiId] && completeData[kpiId].metrics && completeData[kpiId].metrics.data) {
      return completeData[kpiId].metrics.data.map((metric) => ({
        ...metric,
        events: metric.events?.data || [],
      }));
    }
    return metrics.map((metric) => ({
      ...metric,
      events: [],
    }));
  };

  // Helper function to get dimensions for a specific KPI
  const getDimensionsForKPI = (kpiId) => {
    if (completeData[kpiId] && completeData[kpiId].dimensions && completeData[kpiId].dimensions.data) {
      return completeData[kpiId].dimensions.data.map((dimension) => ({
        ...dimension,
        evars: dimension.evars?.data || [],
        properties: dimension.properties?.data || [],
      }));
    }
    return dimensions.map((dimension) => ({
      ...dimension,
      evars: [],
      properties: [],
    }));
  };

  // Update card data for a specific field
  const updateCardData = (cardId, field, value) => {
    setCardData((prev) => {
      if (!prev[cardId]) {
        console.warn(`Card ID ${cardId} not found in cardData`);
        return prev;
      }
      return {
        ...prev,
        [cardId]: {
          ...prev[cardId],
          [field]: value,
        },
      };
    });
  };

  // Check if any card is currently being edited
  const isAnyCardEditing = 
    Object.values(editingMetricIndex).some((idx) => idx !== null && idx !== undefined) ||
    Object.values(editingDimensionIndex).some((idx) => idx !== null && idx !== undefined);
    // Object.values(addingMetric).some((adding) => adding === true) ||
    // Object.values(addingDimension).some((adding) => adding === true);

  // Card event handlers
  const handleStartMetricEdit = (cardId, index, value) => {
    setCurrentCardId(cardId);
    setEditingMetricIndex((prev) => ({ ...prev, [cardId]: index }));
    setEditingMetricValue((prev) => ({ ...prev, [cardId]: value }));
  };

  const handleSaveMetricEdit = (cardId, index) => {
    const newValue = editingMetricValue[cardId]?.trim();
    if (!newValue) return;

    const updatedMetrics = [...cardData[cardId].metrics];
    updatedMetrics[index] = {
      ...updatedMetrics[index],
      name: newValue,
      metric_name: newValue
    };
    
    updateCardData(cardId, "metrics", updatedMetrics);
    updateLocalStorage(cardId, { metrics: { data: updatedMetrics } });
    handleCancelMetricEdit(cardId);
  };

  const handleCancelMetricEdit = (cardId) => {
    setEditingMetricIndex((prev) => ({ ...prev, [cardId]: null }));
    setEditingMetricValue((prev) => ({ ...prev, [cardId]: "" }));
  };

  const handleStartDimensionEdit = (cardId, index, value) => {
    setCurrentCardId(cardId);
    setEditingDimensionIndex((prev) => ({ ...prev, [cardId]: index }));
    setEditingDimensionValue((prev) => ({ ...prev, [cardId]: value }));
  };

  const handleSaveDimensionEdit = (cardId, index) => {
    const newValue = editingDimensionValue[cardId]?.trim();
    if (!newValue) return;

    const updatedDimensions = [...cardData[cardId].dimensions];
    updatedDimensions[index] = {
      ...updatedDimensions[index],
      name: newValue,
      dimension_name: newValue
    };
    
    updateCardData(cardId, "dimensions", updatedDimensions);
    updateLocalStorage(cardId, { dimensions: { data: updatedDimensions } });
    handleCancelDimensionEdit(cardId);
  };

  const handleCancelDimensionEdit = (cardId) => {
    setEditingDimensionIndex((prev) => ({ ...prev, [cardId]: null }));
    setEditingDimensionValue((prev) => ({ ...prev, [cardId]: "" }));
  };

  const handleUpdateMetricEvent = (metricIndex, eventValue) => {
    if (!currentCardId) return;
    
    const updatedMetrics = [...cardData[currentCardId].metrics];
    const metric = updatedMetrics[metricIndex];
    
    if (!metric.events) metric.events = [];
    
    metric.events = eventValue
      ? [{ name: eventValue, event_name: eventValue, is_custom: false }]
      : [];
    
    updateCardData(currentCardId, "metrics", updatedMetrics);
    updateLocalStorage(currentCardId, { metrics: { data: updatedMetrics } });
  };

  const handleUpdateDimensionEVar = (dimensionIndex, eVarValue) => {
    if (!currentCardId) return;
    
    const updatedDimensions = [...cardData[currentCardId].dimensions];
    const dimension = updatedDimensions[dimensionIndex];
    
    if (!dimension.evars) dimension.evars = [];
    
    dimension.evars = eVarValue
      ? [{ name: eVarValue, evar_name: eVarValue, is_custom: false }]
      : [];
    
    updateCardData(currentCardId, "dimensions", updatedDimensions);
    updateLocalStorage(currentCardId, { dimensions: { data: updatedDimensions } });
  };

  const handleDeleteMetric = (cardId, index) => {
    setCurrentCardId(cardId);
    setDeleteItemType("metric");
    setDeleteItemIndex(index);
    setShowDeleteConfirmation(true);
    setIsDirty(true);
  };

  const handleDeleteDimension = (cardId, index) => {
    setCurrentCardId(cardId);
    setDeleteItemType("dimension");
    setDeleteItemIndex(index);
    setShowDeleteConfirmation(true);
    setIsDirty(true);
  };

  const handleConfirmMetricDeletion = () => {
    if (!currentCardId) return;
    
    const index = deleteItemIndex;
    const updatedMetrics = cardData[currentCardId].metrics.filter((_, i) => i !== index);
    
    updateCardData(currentCardId, "metrics", updatedMetrics);
    updateLocalStorage(currentCardId, { metrics: { data: updatedMetrics } });
    setShowDeleteConfirmation(false);
  };

  const handleConfirmDimensionDeletion = () => {
    if (!currentCardId) return;
    
    const index = deleteItemIndex;
    const updatedDimensions = cardData[currentCardId].dimensions.filter((_, i) => i !== index);
    
    updateCardData(currentCardId, "dimensions", updatedDimensions);
    updateLocalStorage(currentCardId, { dimensions: { data: updatedDimensions } });
    setShowDeleteConfirmation(false);
  };

  const handleCancelDeletion = () => {
    setShowDeleteConfirmation(false);
    setDeleteItemType("");
    setDeleteItemIndex(null);
  };

  // const handleAddNewMetric = (cardId) => {
  //   const metricValue = newMetricValue[cardId]?.trim();
  //   const eventValue = newEventValue[cardId]?.trim();

  //   if (!cardId || !metricValue || !eventValue) return;

  //   const newMetric = {
  //     name: metricValue,
  //     metric_name: metricValue,
  //     is_custom: true,
  //     events: [{ name: eventValue, event_name: eventValue, is_custom: false }],
  //   };

  //   const updatedMetrics = [...cardData[cardId].metrics, newMetric];
  //   updateCardData(cardId, "metrics", updatedMetrics);
  //   updateLocalStorage(cardId, { metrics: { data: updatedMetrics } });
  //   setIsDirty(true);

  //   // Clear the form
  //   // setAddingMetric((prev) => ({ ...prev, [cardId]: false }));
  //   // setNewMetricValue((prev) => ({ ...prev, [cardId]: "" }));
  //   // setNewEventValue((prev) => ({ ...prev, [cardId]: "" }));
  // };

  const handleAddNewDimension = (cardId) => {
    const dimensionValue = newDimensionValue[cardId]?.trim();
    const evarValue = newEVarValue[cardId]?.trim();

    if (!cardId || !dimensionValue || !evarValue) return;

    // ✅ Generate integer IDs for backend compatibility
    const uniqueDimensionId = Math.floor(Date.now() / 1000) + Math.floor(Math.random() * 10000);
    const uniqueEvarId = Math.floor(Date.now() / 1000) + Math.floor(Math.random() * 10000) + 1000;
    
    const newDimension = {
      dimension_id: uniqueDimensionId, // Integer ID
      name: dimensionValue,
      dimension_name: dimensionValue,
      is_custom: true,
      evars: [{ 
        id: uniqueEvarId, // Integer ID
        evar_id: uniqueEvarId, // Integer ID
        name: evarValue, 
        evar_name: evarValue, 
        is_custom: true 
      }],
      properties: [],
      kpi_id: cardId.replace("card-", "")
    };

    const updatedDimensions = [...cardData[cardId].dimensions, newDimension];
    updateCardData(cardId, "dimensions", updatedDimensions);
    updateLocalStorage(cardId, { dimensions: { data: updatedDimensions } });
    setIsDirty(true);

    // Clear the form
    // setAddingDimension((prev) => ({ ...prev, [cardId]: false }));
    // setNewDimensionValue((prev) => ({ ...prev, [cardId]: "" }));
    // setNewEVarValue((prev) => ({ ...prev, [cardId]: "" }));
    // setNewPropValue((prev) => ({ ...prev, [cardId]: "" }));
  };

  // Helper function to update localStorage
  const updateLocalStorage = (cardId, updates) => {
    const kpiId = cardId.replace("card-", "");
    updateCompleteKpiData(kpiId, updates);
  };

  // Handle save functionality
  const handleSave = async () => {
    setIsSaving(true);
    try {
      const storedCompleteData = getStoredData(STORAGE_KEYS.COMPLETE_KPI_DATA, {});
      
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
                  .filter((kpi) => kpiCategoryMap[kpi.kpi_id] === category.kpi_category_id)
                  .map((kpi) => {
                    const kpiId = kpi.kpi_id;
                    const storedKpiData = storedCompleteData[kpiId] || {};
                    const kpiMetrics = storedKpiData.metrics?.data || [];
                    const kpiDimensions = storedKpiData.dimensions?.data || [];

                    return {
                      kpi_id: kpiId,
                      kpi_name: kpi.kpi_name,
                      is_custom: kpi.is_custom || false,
                      metrics: kpiMetrics.map((metric) => ({
                        metric_id: metric.metric_id || Math.floor(Math.random() * 100000) + 1000,
                        metric_name: metric.name || metric.metric_name,
                        is_custom: metric.is_custom || false,
                        events: Array.isArray(metric.events)
                          ? metric.events.map((event, index) => ({
                              event_id: event.event_id || event.id || Math.floor(Math.random() * 100000) + 2000 + index,
                              event_name: event.name || event.event_name,
                              is_custom: event.is_custom || false,
                            }))
                          : [],
                      })),
                      dimensions: kpiDimensions.map((dimension, dimIndex) => ({
                        dimension_id: dimension.dimension_id || Math.floor(Math.random() * 100000) + 3000 + dimIndex * 100,
                        dimension_name: dimension.name || dimension.dimension_name,
                        is_custom: dimension.is_custom || false,
                        evars: (Array.isArray(dimension.evars) ? dimension.evars : []).map((evar, index) => ({
                          evar_id: evar.evar_id || evar.id || Math.floor(Math.random() * 100000) + 4000 + dimIndex * 100 + index,
                          evar_name: evar.name || evar.evar_name,
                          is_custom: evar.is_custom || false,
                        })),
                        properties: (Array.isArray(dimension.properties) ? dimension.properties : []).map((prop, index) => ({
                          property_id: prop.property_id || prop.id || Math.floor(Math.random() * 100000) + 5000 + dimIndex * 100 + index,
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

      await saveProjectCompleteDetails(projectId, completeDetailsData);
      addToast("Project details saved successfully!", "success", 3000);
      setIsDirty(false);
    } catch (error) {
      console.error("Error saving project details:", error);
      addToast(`Failed to save project details: ${error.message}`, "error", 5000);
    } finally {
      setIsSaving(false);
    }
  };

  // Render cards
  const renderCards = () => {
    const uniqueCards = createUniqueCards(kpis, goals, categories, categoryGoalMap, kpiCategoryMap);
    
    if (uniqueCards.length === 0) {
      return (
        <div className="text-center py-8">
          <p className="text-gray-500">No KPI selected</p>
        </div>
      );
    }

    return uniqueCards.map((card) => {
      const cardId = `card-${card.id}`;
      
      return (
        <KpiCard
          key={cardId}
          card={card}
          cardId={cardId}
          cardData={cardData[cardId] || {}}
          editingMetricIndex={editingMetricIndex}
          editingMetricValue={editingMetricValue}
          editingDimensionIndex={editingDimensionIndex}
          editingDimensionValue={editingDimensionValue}
          // addingMetric={addingMetric}
          // addingDimension={addingDimension}
          // newMetricValue={newMetricValue}
          // newEventValue={newEventValue}
          // newDimensionValue={newDimensionValue}
          // newEVarValue={newEVarValue}
          availableEvents={availableEvents}
          availableEVars={availableEVars}
          isLoadingApiEvents={isLoadingApiEvents}
          isLoadingApiEVars={isLoadingApiEVars}
          onStartMetricEdit={handleStartMetricEdit}
          onSaveMetricEdit={handleSaveMetricEdit}
          onCancelMetricEdit={handleCancelMetricEdit}
          onStartDimensionEdit={handleStartDimensionEdit}
          onSaveDimensionEdit={handleSaveDimensionEdit}
          onCancelDimensionEdit={handleCancelDimensionEdit}
          onUpdateMetricEvent={handleUpdateMetricEvent}
          onUpdateDimensionEVar={handleUpdateDimensionEVar}
          onDeleteMetric={handleDeleteMetric}
          onDeleteDimension={handleDeleteDimension}
          // onAddNewMetric={handleAddNewMetric}
          onAddNewDimension={handleAddNewDimension}
          onSetEditingMetricValue={(cardId, value) => 
            setEditingMetricValue(prev => ({ ...prev, [cardId]: value }))
          }
          onSetEditingDimensionValue={(cardId, value) => 
            setEditingDimensionValue(prev => ({ ...prev, [cardId]: value }))
          }
          // onSetAddingMetric={(cardId, value) => 
          //   setAddingMetric(prev => ({ ...prev, [cardId]: value }))
          // }
          // onSetAddingDimension={(cardId, value) => 
          //   setAddingDimension(prev => ({ ...prev, [cardId]: value }))
          // }
          // onSetNewMetricValue={(cardId, value) => 
          //   setNewMetricValue(prev => ({ ...prev, [cardId]: value }))
          // }
          // onSetNewEventValue={(cardId, value) => 
          //   setNewEventValue(prev => ({ ...prev, [cardId]: value }))
          // }
          // onSetNewDimensionValue={(cardId, value) => 
          //   setNewDimensionValue(prev => ({ ...prev, [cardId]: value }))
          // }
          // onSetNewEVarValue={(cardId, value) => 
          //   setNewEVarValue(prev => ({ ...prev, [cardId]: value }))
          // }
        />
      );
    });
  };

  return (
    <div className="p-6">
      <ConfirmationDialog
        isOpen={showDeleteConfirmation}
        message={`Are you sure you want to delete this ${deleteItemType}?`}
        onConfirm={deleteItemType === "metric" ? handleConfirmMetricDeletion : handleConfirmDimensionDeletion}
        onCancel={handleCancelDeletion}
      />
      
      <SelectionSummaryHeader
        projectTitle={projectTitle}
        onBack={onBack}
        onReset={onReset}
        onSave={handleSave}
        onSaveAll={onSaveAll}
        onExport={onExport}
        isSaving={isSaving}
        isExporting={isExporting}
        isAnyCardEditing={isAnyCardEditing}
      />
      
      {renderCards()}
      
      <ToastContainer toasts={toasts} removeToast={removeToast} />
    </div>
  );
};

export default SelectionSummary;