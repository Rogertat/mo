import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from '@tanstack/react-router';
import { useQuery } from '@tanstack/react-query';
import { fetchProjects } from '../../api/projectsApi';
import { projectDetailsRoute } from '../../routes/routes';
import * as XLSX from 'xlsx';

// API functions for KPI-related data
const fetchGoals = async () => {
  try {
    const response = await fetch('https://devxelera-api.xerago.com/api/goals');
    const data = await response.json();
    return data.data || [];
  } catch (error) {
    console.error('Error fetching goals:', error);
    return [];
  }
};

const fetchKpiCategoriesByGoal = async (goalId) => {
  try {
    const response = await fetch(`https://devxelera-api.xerago.com/api/goals/${goalId}/kpi-categories`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({}) // You can modify this based on what the API expects
    });

    const data = await response.json();
    return data.data || [];
  } catch (error) {
    console.error(`Error fetching KPI categories for goal ${goalId}:`, error);
    return [];
  }
};


const fetchKpisByCategory = async (categoryId) => {
  try {
    const response = await fetch(`https://devxelera-api.xerago.com/api/kpi-categories/${categoryId}/kpis`);
    const data = await response.json();
    return data.data || [];
  } catch (error) {
    console.error(`Error fetching KPIs for category ${categoryId}:`, error);
    return [];
  }
};

const fetchMetricsAndDimensions = async (kpiId) => {
  try {
    const response = await fetch(`https://devxelera-api.xerago.com/api/kpis/${kpiId}/metrics-and-dimensions`);
    const data = await response.json();
    return {
      metrics: data.metrics?.data || [],
      dimensions: data.dimensions?.data || []
    };
  } catch (error) {
    console.error(`Error fetching metrics and dimensions for KPI ${kpiId}:`, error);
    return { metrics: [], dimensions: [] };
  }
};

const fetchCompleteDetails = async (kpiId) => {
  try {
    const response = await fetch(`https://devxelera-api.xerago.com/api/kpis/${kpiId}/complete-details`);
    const data = await response.json();
    return data;
  } catch (error) {
    console.error(`Error fetching complete details for KPI ${kpiId}:`, error);
    return { metrics: { data: [] }, dimensions: { data: [] } };
  }
};

// Tag Input component for custom entries
const TagInput = ({ tags, setTags, placeholder, disabled }) => {
  const [inputValue, setInputValue] = useState('');

  const handleKeyDown = (e) => {
    if (disabled) return;

    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      const value = inputValue.trim();

      if (value && !tags.includes(value)) {
        setTags([...tags, value]);
        setInputValue('');
      }
    }
  };

  const removeTag = (tagToRemove) => {
    if (disabled) return;
    setTags(tags.filter(tag => tag !== tagToRemove));
  };

  return (
    <div className="border rounded p-2 bg-white w-full">
      <div className="flex flex-wrap gap-1 mb-2">
        {tags.map(tag => (
          <div key={tag} className="bg-gray-100 rounded px-2 py-1 text-xs flex items-center">
            {tag}
            {!disabled && (
              <button
                type="button"
                onClick={() => removeTag(tag)}
                className="ml-1 text-gray-500 hover:text-gray-700"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
              </svg>
              </button>
            )}
          </div>
        ))}
      </div>
      <input
        type="text"
        value={inputValue}
        onChange={(e) => setInputValue(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        disabled={disabled}
        className="w-full px-1 py-1 text-sm border-none focus:outline-none disabled:bg-transparent"
      />
    </div>
  );
};

// Improved combo input for selection popups
const ComboInput = ({
  options,
  value,
  onChange,
  onAdd,
  placeholder
}) => {
  const [inputValue, setInputValue] = useState('');
  const [filteredOptions, setFilteredOptions] = useState(options);
  const [showDropdown, setShowDropdown] = useState(false);

  // Filter options based on input
  useEffect(() => {
    if (inputValue.trim() === '') {
      setFilteredOptions(options);
    } else {
      const filtered = options.filter(option => {
        const optionName = option.name || option.metric_name || option.dimension_name || option;
        return typeof optionName === 'string' && optionName.toLowerCase().includes(inputValue.toLowerCase());
      });
      setFilteredOptions(filtered);
    }
  }, [inputValue, options]);

  const handleInputChange = (e) => {
    setInputValue(e.target.value);
    setShowDropdown(true);
  };

  const handleSelectOption = (option) => {
    const optionValue = option.name || option.metric_name || option.dimension_name || option;
    
    const isAlreadySelected = value.some(item => {
      const itemValue = item.name || item.metric_name || item.dimension_name || item;
      return itemValue === optionValue;
    });
    
    if (!isAlreadySelected) {
      onAdd(option);
    }
    setInputValue('');
    setShowDropdown(false);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && inputValue.trim() !== '') {
      e.preventDefault();
      
      // Check if input exactly matches an existing option
      const existingOption = options.find(opt => {
        const optValue = opt.name || opt.metric_name || opt.dimension_name || opt;
        return typeof optValue === 'string' && optValue.toLowerCase() === inputValue.toLowerCase();
      });
      
      if (existingOption) {
        handleSelectOption(existingOption);
      } else {
        // Add as custom option
        onAdd({ name: inputValue.trim(), is_custom: true });
        setInputValue('');
      }
    } else if (e.key === 'Escape') {
      setShowDropdown(false);
    }
  };

  return (
    <div className="relative">
      <input
        type="text"
        value={inputValue}
        onChange={handleInputChange}
        onKeyDown={handleKeyDown}
        onFocus={() => setShowDropdown(true)}
        placeholder={placeholder || "Type to search or add custom..."}
        className="w-full px-3 py-2 border rounded-md"
      />

      {showDropdown && (
        <div className="absolute z-10 w-full mt-1 bg-white border rounded-md shadow-lg max-h-60 overflow-y-auto">
          {filteredOptions.length > 0 ? (
            filteredOptions.map((option, index) => {
              const optionValue = option.name || option.metric_name || option.dimension_name || option;
              const optionId = option.id || option.metric_id || option.dimension_id || `option-${index}`;
              
              const isSelected = value.some(item => {
                const itemValue = item.name || item.metric_name || item.dimension_name || item;
                return itemValue === optionValue;
              });
              
              return (
                <div
                  key={optionId}
                  className={`px-3 py-2 cursor-pointer hover:bg-gray-100 ${
                    isSelected ? 'bg-gray-50 text-gray-500' : ''
                  }`}
                  onClick={() => handleSelectOption(option)}
                >
                  {optionValue}
                  {isSelected && ' (already selected)'}
                </div>
              );
            })
          ) : (
            <div
              className="px-3 py-2 cursor-pointer hover:bg-gray-100 text-blue-500"
              onClick={() => {
                if (inputValue.trim() !== '') {
                  onAdd({ name: inputValue.trim(), is_custom: true });
                  setInputValue('');
                  setShowDropdown(false);
                }
              }}
            >
              Add "{inputValue}" as custom option
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// Popup component for selecting metrics or dimensions
const SelectionPopup = ({
  isOpen,
  onClose,
  title,
  options,
  selectedItems,
  onSave,
  allowCustom,
  events = [],
  eVars = [],
  props = [],
  onUpdateEvents,
  onUpdateEVars,
  onUpdateProps,
  popupType
}) => {
  const [selected, setSelected] = useState([...selectedItems]);
  const [selectedEvents, setSelectedEvents] = useState([...events]);
  const [selectedEVars, setSelectedEVars] = useState([...eVars]);
  const [selectedProps, setSelectedProps] = useState([...props]);

  if (!isOpen) return null;

  const handleAddItem = (item) => {
    const itemValue = item.name || item.metric_name || item.dimension_name || item;
    
    const isAlreadySelected = selected.some(sel => {
      const selValue = sel.name || sel.metric_name || sel.dimension_name || sel;
      return selValue === itemValue;
    });
    
    if (!isAlreadySelected) {
      setSelected([...selected, item]);
    }
  };

  const handleRemoveItem = (itemToRemove) => {
    const itemValue = itemToRemove.name || itemToRemove.metric_name || itemToRemove.dimension_name || itemToRemove;
    
    setSelected(selected.filter(item => {
      const currentItemValue = item.name || item.metric_name || item.dimension_name || item;
      return currentItemValue !== itemValue;
    }));
  };

  const handleSave = () => {
    onSave(selected);
    if (onUpdateEvents) onUpdateEvents(selectedEvents);
    if (onUpdateEVars) onUpdateEVars(selectedEVars);
    if (onUpdateProps) onUpdateProps(selectedProps);
    onClose();
  };

  const getItemDisplayName = (item) => {
    return item.name || item.metric_name || item.dimension_name || item;
  };

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 w-[600px] max-h-[95vh] overflow-y-auto">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-700">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="mb-4">
          {/* Combined dropdown/custom input */}
          <ComboInput
            options={options}
            value={selected}
            onAdd={handleAddItem}
            placeholder={`Search or add ${title.toLowerCase()}`}
          />
        </div>

        <div className="mt-6">
          <p className="font-medium mb-2">Selected Items:</p>
          <div className="flex flex-wrap gap-2 max-h-40 overflow-y-auto">
            {selected.map((item, index) => {
              const itemValue = getItemDisplayName(item);
              const itemId = item.id || item.metric_id || item.dimension_id || `item-${index}`;
              
              return (
                <div key={itemId} className="bg-gray-100 px-2 py-1 rounded-md flex items-center">
                  <span className="mr-1">{itemValue}</span>
                  <button onClick={() => handleRemoveItem(item)} className="text-gray-500 hover:text-red-500">
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              );
            })}
            {selected.length === 0 && (
              <p className="text-gray-500 italic">No items selected</p>
            )}
          </div>
        </div>

        {/* Additional inputs based on popup type */}
        {popupType === 'metrics' && (
          <div className="mt-6">
            <div className="mb-4">
              <div className="flex justify-between items-center mb-2">
                <label className="block text-gray-700 text-sm font-semibold">
                  Events:
                </label>
              </div>
              <TagInput
                tags={selectedEvents}
                setTags={setSelectedEvents}
                placeholder="Type and press Enter to add events"
              />
            </div>
          </div>
        )}

        {popupType === 'dimensions' && (
          <div className="mt-6">
            <div className="mb-4">
              <div className="flex justify-between items-center mb-2">
                <label className="block text-gray-700 text-sm font-semibold">
                  eVars:
                </label>
              </div>
              <TagInput
                tags={selectedEVars}
                setTags={setSelectedEVars}
                placeholder="Type and press Enter to add eVars"
              />
            </div>

            <div className="mb-4">
              <div className="flex justify-between items-center mb-2">
                <label className="block text-gray-700 text-sm font-semibold">
                  Props:
                </label>
              </div>
              <TagInput
                tags={selectedProps}
                setTags={setSelectedProps}
                placeholder="Type and press Enter to add props"
              />
            </div>
          </div>
        )}

        <div className="flex justify-end space-x-2 mt-6">
          <button
            onClick={onClose}
            className="px-4 py-2 border rounded-md text-gray-700"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            className="px-4 py-2 bg-green-500 text-white rounded-md"
          >
            Update
          </button>
        </div>
      </div>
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
  projectTitle,
  onBack,
  onUpdateSelections,
  completeData = {}
}) => {
  // State to track which cards are in edit mode
  const [editModeCards, setEditModeCards] = useState({});

  // Card-specific state for storing changes during edit mode
  const [cardData, setCardData] = useState({});

  // State for popups
  const [metricsPopupOpen, setMetricsPopupOpen] = useState(false);
  const [dimensionsPopupOpen, setDimensionsPopupOpen] = useState(false);
  const [currentCardId, setCurrentCardId] = useState(null);
  const [popupType, setPopupType] = useState(null);

  // Helper functions to extract data from complete KPI details
  const extractEvents = (kpiData) => {
    if (!kpiData || !kpiData.metrics || !kpiData.metrics.data) return [];
    
    const allEvents = [];
    kpiData.metrics.data.forEach(metric => {
      if (metric.events && metric.events.data) {
        metric.events.data.forEach(event => {
          if (event.event_name && !allEvents.includes(event.event_name)) {
            allEvents.push(event.event_name);
          }
        });
      }
    });
    return allEvents;
  };

  const extractEVars = (kpiData) => {
    if (!kpiData || !kpiData.dimensions || !kpiData.dimensions.data) return [];
    
    const allEVars = [];
    kpiData.dimensions.data.forEach(dimension => {
      if (dimension.evars && dimension.evars.data) {
        dimension.evars.data.forEach(evar => {
          if (evar.evar_name && !allEVars.includes(evar.evar_name)) {
            allEVars.push(evar.evar_name);
          }
        });
      }
    });
    return allEVars;
  };

  const extractProps = (kpiData) => {
    if (!kpiData || !kpiData.dimensions || !kpiData.dimensions.data) return [];
    
    const allProps = [];
    kpiData.dimensions.data.forEach(dimension => {
      if (dimension.properties && dimension.properties.data) {
        dimension.properties.data.forEach(property => {
          if (property.property_name && !allProps.includes(property.property_name)) {
            allProps.push(property.property_name);
          }
        });
      }
    });
    return allProps;
  };

  // Initialize card data when component mounts or when completeData changes
  useEffect(() => {
    const initialCardData = {};
    
    goals.forEach((goal, goalIndex) => {
      categories.forEach((category, catIndex) => {
        kpis.forEach((kpi, kpiIndex) => {
          const cardId = `${goalIndex}-${catIndex}-${kpiIndex}`;
          const kpiId = kpi.kpi_id;
          
          // Check if we have complete data for this KPI
          const kpiCompleteData = kpiId && completeData[kpiId];
          
          if (kpiCompleteData) {
            // For each KPI, extract metrics, dimensions, events, eVars, and props
            const extractedEvents = extractEvents(kpiCompleteData);
            const extractedEVars = extractEVars(kpiCompleteData);
            const extractedProps = extractProps(kpiCompleteData);
            
            // Use the complete data for metrics and dimensions
            initialCardData[cardId] = {
              metrics: kpiCompleteData.metrics?.data || [],
              dimensions: kpiCompleteData.dimensions?.data || [],
              events: extractedEvents,
              eVars: extractedEVars,
              props: extractedProps
            };
          } else {
            // Fall back to the passed in data if no complete data available
            initialCardData[cardId] = {
              metrics: metrics.length > 0 ? [...metrics] : [],
              dimensions: dimensions.length > 0 ? [...dimensions] : [],
              events: events.length > 0 ? [...events] : [],
              eVars: eVars.length > 0 ? [...eVars] : [],
              props: props.length > 0 ? [...props] : []
            };
          }
        });
      });
    });
    
    setCardData(initialCardData);
  }, [goals, categories, kpis, completeData]);

  // Toggle edit mode for a specific card
  const toggleEditMode = (cardId) => {
    setEditModeCards(prev => ({
      ...prev,
      [cardId]: !prev[cardId]
    }));
  };

  // Update card data for a specific field
  const updateCardData = (cardId, field, value) => {
    setCardData(prev => ({
      ...prev,
      [cardId]: {
        ...prev[cardId],
        [field]: value
      }
    }));
  };

  // Open metrics popup
  const openMetricsPopup = (cardId) => {
    setCurrentCardId(cardId);
    setPopupType('metrics');
    setMetricsPopupOpen(true);
  };

  // Open dimensions popup
  const openDimensionsPopup = (cardId) => {
    setCurrentCardId(cardId);
    setPopupType('dimensions');
    setDimensionsPopupOpen(true);
  };

  // Handle popup saves
  const handlePopupSave = (selectedItems) => {
    if (!currentCardId) return;

    if (popupType === 'metrics') {
      updateCardData(currentCardId, 'metrics', selectedItems);
    } else if (popupType === 'dimensions') {
      updateCardData(currentCardId, 'dimensions', selectedItems);
    }
  };

  // Update events from popup
  const handleUpdateEvents = (selectedEvents) => {
    if (!currentCardId) return;
    updateCardData(currentCardId, 'events', selectedEvents);
  };

  // Update eVars from popup
  const handleUpdateEVars = (selectedEVars) => {
    if (!currentCardId) return;
    updateCardData(currentCardId, 'eVars', selectedEVars);
  };

  // Update props from popup
  const handleUpdateProps = (selectedProps) => {
    if (!currentCardId) return;
    updateCardData(currentCardId, 'props', selectedProps);
  };

  // Save changes when edit mode is turned off
  const saveChanges = (cardId) => {
    // Get the current card's data
    const currentCardData = cardData[cardId];
    if (!currentCardData) return;

    // Call the parent function to update the selections
    if (onUpdateSelections) {
      onUpdateSelections({
        metrics: [...currentCardData.metrics],
        dimensions: [...currentCardData.dimensions],
        events: [...currentCardData.events],
        eVars: [...currentCardData.eVars],
        props: [...currentCardData.props]
      });
    }

    // Turn off edit mode
    toggleEditMode(cardId);
  };

  const getDisplayName = (item) => {
    return item.name || item.metric_name || item.dimension_name || item;
  };

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-4">
        <div className="flex items-center">
          <button
            onClick={onBack}
            className="mr-4 text-gray-500 hover:text-gray-700"
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
            </svg>
          </button>
          <div>
            <h1 className="text-2xl font-bold">{projectTitle || 'Project Dashboard'}</h1>
            <p className="text-gray-600">Selection Summary</p>
          </div>
        </div>
        <button
          onClick={onExport}
          disabled={isExporting}
          className="bg-[#000000] text-white px-4 py-2 rounded-md"
        >
          {isExporting ? 'Exporting...' : 'Download Excel'}
        </button>
      </div>

      {goals.map((goal, goalIndex) => (
        categories.map((category, catIndex) => (
          kpis.map((kpi, kpiIndex) => {
            // Create a unique ID for each card
            const cardId = `${goalIndex}-${catIndex}-${kpiIndex}`;
            const isEditing = editModeCards[cardId] || false;
            const cardMetrics = cardData[cardId]?.metrics || [];
            const cardDimensions = cardData[cardId]?.dimensions || [];
            const cardEvents = cardData[cardId]?.events || [];
            const cardEVars = cardData[cardId]?.eVars || [];
            const cardProps = cardData[cardId]?.props || [];

            return (
              <div key={cardId} className="bg-white border border-gray-200 rounded-md p-6 mb-4">
                <div className="grid grid-cols-[40%,20%,20%,20%] gap-4 mb-4 border-b pb-4">
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
                    <p className="text-black text-sm ml-1">{goal.name || goal}</p>
                  </div>
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">KPI Category:</h3>
                    <p className="text-black text-sm ml-1">{category.kpi_category_name || category}</p>
                  </div>
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">KPI:</h3>
                    <p className="text-black text-sm ml-1">{kpi.kpi_name || kpi}</p>
                  </div>
                  <div className='flex flex-col items-center self-start space-y-2'>
                    {isEditing ? (
                      <div className="flex space-x-2">
                        <button
                          onClick={() => saveChanges(cardId)}
                          className="bg-green-500 text-white px-3 py-1 rounded-md text-xs"
                        >
                          Save
                        </button>
                        <button
                          onClick={() => toggleEditMode(cardId)}
                          className="bg-gray-300 text-gray-700 px-3 py-1 rounded-md text-xs"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => toggleEditMode(cardId)}
                        className="bg-black text-white px-3 py-1 rounded-md text-xs"
                      >
                        Edit
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex justify-between gap-8">

                  <div className="flex flex-col w-1/2 border-r pr-4">
                    <div className="mb-4">
                      <div className="grid grid-cols-[50%,25%,25%] items-start gap-4 pb-4">
                        <div>
                          <h4 className="text-sm font-semibold text-gray-700 mb-1">Metrics:</h4>
                          {cardMetrics.length > 0 ? (
                            <ul className="list-disc pl-5 text-sm">
                              {cardMetrics.map((metric, index) => (
                                <li key={metric.metric_id || `metric-${index}`}>
                                  {getDisplayName(metric)}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="text-gray-500 text-sm italic">No metrics selected</p>
                          )}
                        </div>
                        <div>
                          <h4 className="text-sm font-semibold text-gray-700 mb-1">Events:</h4>
                          {cardEvents.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {cardEvents.map((event, index) => (
                                <div key={index} className="bg-gray-100 rounded px-2 py-1 text-xs">
                                  {event}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-gray-500 text-sm italic">No events added</p>
                          )}
                        </div>
                        <div className="flex justify-center">
                          {isEditing && (
                            <button
                              onClick={() => openMetricsPopup(cardId)}
                              className="text-blue-500 hover:text-blue-700"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                              </svg>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col w-1/2">
                    <div className="mb-4">
                      <div className="grid grid-cols-[40%,20%,20%,20%] items-start gap-4 pb-4">
                        <div>
                          <h4 className="text-sm font-semibold text-gray-700 mb-1">Dimensions:</h4>
                          {cardDimensions.length > 0 ? (
                            <ul className="list-disc pl-5 text-sm">
                              {cardDimensions.map((dimension, index) => (
                                <li key={dimension.dimension_id || `dimension-${index}`}>
                                  {getDisplayName(dimension)}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="text-gray-500 text-sm italic">No dimensions selected</p>
                          )}
                        </div>
                        <div>
                          <h4 className="text-sm font-semibold text-gray-700 mb-1">eVars:</h4>
                          {cardEVars.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {cardEVars.map((eVar, index) => (
                                <div key={index} className="bg-gray-100 rounded px-2 py-1 text-xs">
                                  {eVar}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-gray-500 text-sm italic">No eVars added</p>
                          )}
                        </div>
                        <div>
                          <h4 className="text-sm font-semibold text-gray-700 mb-1">Props:</h4>
                          {cardProps.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {cardProps.map((prop, index) => (
                                <div key={index} className="bg-gray-100 rounded px-2 py-1 text-xs">
                                  {prop}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-gray-500 text-sm italic">No props added</p>
                          )}
                        </div>
                        <div className="flex justify-center">
                          {isEditing && (
                            <button
                              onClick={() => openDimensionsPopup(cardId)}
                              className="text-blue-500 hover:text-blue-700"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                              </svg>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>

                </div>
              </div>
            );
          })
        ))
      ))}

      {/* Metrics Popup */}
      <SelectionPopup
        isOpen={metricsPopupOpen}
        onClose={() => setMetricsPopupOpen(false)}
        title="Select Metrics, Events"
        options={currentCardId && cardData[currentCardId]?.metrics || []}
        selectedItems={currentCardId ? cardData[currentCardId]?.metrics || [] : []}
        events={currentCardId ? cardData[currentCardId]?.events || [] : []}
        onSave={handlePopupSave}
        onUpdateEvents={handleUpdateEvents}
        allowCustom={true}
        popupType="metrics"
      />

      {/* Dimensions Popup */}
      <SelectionPopup
        isOpen={dimensionsPopupOpen}
        onClose={() => setDimensionsPopupOpen(false)}
        title="Select Dimensions, eVars, Props"
        options={currentCardId && cardData[currentCardId]?.dimensions || []}
        selectedItems={currentCardId ? cardData[currentCardId]?.dimensions || [] : []}
        eVars={currentCardId ? cardData[currentCardId]?.eVars || [] : []}
        props={currentCardId ? cardData[currentCardId]?.props || [] : []}
        onSave={handlePopupSave}
        onUpdateEVars={handleUpdateEVars}
        onUpdateProps={handleUpdateProps}
        allowCustom={true}
        popupType="dimensions"
      />
    </div>
  );
};

const ProjectDetailsScreen = () => {
  const { projectId } = useParams({ from: projectDetailsRoute.id });
  const navigate = useNavigate();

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
  const [isLoadingMetricsAndDimensions, setIsLoadingMetricsAndDimensions] = useState(false);
  const [isLoadingCompleteDetails, setIsLoadingCompleteDetails] = useState(false);
  
  // Export state
  const [isExporting, setIsExporting] = useState(false);
  // Show summary state
  const [showSummary, setShowSummary] = useState(false);

  // Fetch project data
  const { data: projects = [], isLoading: isLoadingProjects } = useQuery({
    queryKey: ['projects'],
    queryFn: fetchProjects,
  });

  const project = projects.find(p => p.id?.toString() === projectId);

  // Fetch goals on component mount
  useEffect(() => {
    const loadGoals = async () => {
      setIsLoadingGoals(true);
      try {
        const fetchedGoals = await fetchGoals();
        setGoals(fetchedGoals);
        
        // Initialize color map for goals
        const colorMap = {};
        fetchedGoals.forEach((goal, index) => {
          colorMap[goal.id] = index % 2 === 0 ? 'even' : 'odd';
        });
        setGoalColorMap(colorMap);
      } catch (error) {
        console.error('Error fetching goals:', error);
      }
      setIsLoadingGoals(false);
    };
    loadGoals();
  }, []);

  // Fetch KPI categories when goals are selected
  useEffect(() => {
    const loadKpiCategories = async () => {
      if (!selectedGoals.length) {
        setKpiCategories([]);
        return;
      }

      setIsLoadingCategories(true);
      const allCategories = [];
      const categoryToGoalMap = {};

      try {
        // Fetch categories for each selected goal
        for (const goal of selectedGoals) {
          const goalId = goal.id;
          if (goalId) {
            const categories = await fetchKpiCategoriesByGoal(goalId);
            
            // Map each category to its parent goal
            categories.forEach(category => {
              categoryToGoalMap[category.kpi_category_id] = goalId;
            });
            
            allCategories.push(...categories);
          }
        }
        setKpiCategories(allCategories);
        setCategoryGoalMap(categoryToGoalMap);
      } catch (error) {
        console.error('Error fetching KPI categories:', error);
      }

      setIsLoadingCategories(false);
    };

    loadKpiCategories();
  }, [selectedGoals]);

  // Fetch KPIs when categories are selected
  useEffect(() => {
    const loadKpis = async () => {
      if (!selectedCategories.length) {
        setKpis([]);
        return;
      }

      setIsLoadingKpis(true);
      const allKpis = [];
      const kpiToCategoryMap = {};

      try {
        // Fetch KPIs for each selected category
        for (const category of selectedCategories) {
          const categoryId = category.kpi_category_id;
          if (categoryId) {
            const fetchedKpis = await fetchKpisByCategory(categoryId);
            
            // Map each KPI to its parent category
            fetchedKpis.forEach(kpi => {
              kpiToCategoryMap[kpi.kpi_id] = categoryId;
            });
            
            allKpis.push(...fetchedKpis);
          }
        }
        setKpis(allKpis);
        setKpiCategoryMap(kpiToCategoryMap);
      } catch (error) {
        console.error('Error fetching KPIs:', error);
      }

      setIsLoadingKpis(false);
    };

    loadKpis();
  }, [selectedCategories]);

  // Fetch metrics and dimensions when KPIs are selected
  useEffect(() => {
    const loadMetricsAndDimensions = async () => {
      if (!selectedKPIs.length) {
        setMetrics([]);
        setDimensions([]);
        return;
      }

      setIsLoadingMetricsAndDimensions(true);
      const allMetrics = [];
      const allDimensions = [];
      const metricToKpiMap = {};
      const dimensionToKpiMap = {};

      try {
        // Fetch metrics and dimensions for each selected KPI
        for (const kpi of selectedKPIs) {
          const kpiId = kpi.kpi_id;
          if (kpiId) {
            const { metrics: fetchedMetrics, dimensions: fetchedDimensions } = 
              await fetchMetricsAndDimensions(kpiId);
            
            // Add unique metrics and dimensions to the collections
            fetchedMetrics.forEach(metric => {
              if (!allMetrics.some(m => m.metric_id === metric.metric_id)) {
                allMetrics.push(metric);
                metricToKpiMap[metric.metric_id] = kpiId;
              }
            });
            
            fetchedDimensions.forEach(dimension => {
              if (!allDimensions.some(d => d.dimension_id === dimension.dimension_id)) {
                allDimensions.push(dimension);
                dimensionToKpiMap[dimension.dimension_id] = kpiId;
              }
            });
          }
        }
        
        // Update state with unique collections
        setMetrics(allMetrics);
        setDimensions(allDimensions);
        setMetricKpiMap(metricToKpiMap);
        setDimensionKpiMap(dimensionToKpiMap);
        
        // Automatically select all metrics and dimensions when fetched
        setSelectedMetrics(allMetrics);
        setSelectedDimensions(allDimensions);
        
      } catch (error) {
        console.error('Error fetching metrics and dimensions:', error);
      }

      setIsLoadingMetricsAndDimensions(false);
    };

    loadMetricsAndDimensions();
  }, [selectedKPIs]);

  // Extract events, eVars, and props from complete details
  const extractDetailsData = (completeData) => {
    const allEvents = [];
    const allEVars = [];
    const allProps = [];
    
    Object.values(completeData).forEach(kpiData => {
      // Extract events from metrics
      if (kpiData.metrics && kpiData.metrics.data) {
        kpiData.metrics.data.forEach(metric => {
          if (metric.events && metric.events.data) {
            metric.events.data.forEach(event => {
              if (event.event_name && !allEvents.includes(event.event_name)) {
                allEvents.push(event.event_name);
              }
            });
          }
        });
      }
      
      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach(dimension => {
          // Extract eVars
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach(evar => {
              if (evar.evar_name && !allEVars.includes(evar.evar_name)) {
                allEVars.push(evar.evar_name);
              }
            });
          }
          
          // Extract props
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach(property => {
              if (property.property_name && !allProps.includes(property.property_name)) {
                allProps.push(property.property_name);
              }
            });
          }
        });
      }
    });
    
    return { allEvents, allEVars, allProps };
  };

  // Fetch complete details for all selected KPIs
  const loadCompleteDetails = async () => {
    if (!selectedKPIs.length) return {};

    setIsLoadingCompleteDetails(true);
    const detailsData = {};

    try {
      for (const kpi of selectedKPIs) {
        const kpiId = kpi.kpi_id;
        if (kpiId) {
          const details = await fetchCompleteDetails(kpiId);
          detailsData[kpiId] = details;
        }
      }
      
      // Extract events, eVars, and props from complete details
      const { allEvents, allEVars, allProps } = extractDetailsData(detailsData);
      
      // Update state with extracted data
      setSelectedEvents(allEvents);
      setSelectedEVars(allEVars);
      setSelectedProps(allProps);
    } catch (error) {
      console.error('Error fetching complete details:', error);
    }

    setIsLoadingCompleteDetails(false);
    return detailsData;
  };

  // Get background color class based on the goal
  const getBackgroundColorClass = (itemId, itemType) => {
    let goalId;
    
    // Determine the parent goal based on the item type
    if (itemType === 'goal') {
      goalId = itemId;
    } else if (itemType === 'category') {
      goalId = categoryGoalMap[itemId];
    } else if (itemType === 'kpi') {
      const categoryId = kpiCategoryMap[itemId];
      goalId = categoryGoalMap[categoryId];
    }
    
    // Return the appropriate color class
    if (goalId && goalColorMap[goalId]) {
      return goalColorMap[goalId] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd';
    }
    
    return '';
  };

  // Toggle goal selection
  const handleGoalToggle = (goal) => {
    let newSelectedGoals;
    if (selectedGoals.some(g => g.id === goal.id)) {
      newSelectedGoals = selectedGoals.filter(g => g.id !== goal.id);
    } else {
      newSelectedGoals = [...selectedGoals, goal];
    }
    setSelectedGoals(newSelectedGoals);
  };

  // Toggle category selection
  const handleCategoryToggle = (category) => {
    let newSelectedCategories;
    if (selectedCategories.some(c => c.kpi_category_id === category.kpi_category_id)) {
      newSelectedCategories = selectedCategories.filter(c => c.kpi_category_id !== category.kpi_category_id);
    } else {
      newSelectedCategories = [...selectedCategories, category];
    }
    setSelectedCategories(newSelectedCategories);
  };

  // Toggle KPI selection
  const handleKPIToggle = (kpi) => {
    let newSelectedKPIs;
    if (selectedKPIs.some(k => k.kpi_id === kpi.kpi_id)) {
      newSelectedKPIs = selectedKPIs.filter(k => k.kpi_id !== kpi.kpi_id);
    } else {
      newSelectedKPIs = [...selectedKPIs, kpi];
    }
    setSelectedKPIs(newSelectedKPIs);
  };

  // Toggle metric selection
  const handleMetricToggle = (metric) => {
    let newSelectedMetrics;
    if (selectedMetrics.some(m => m.metric_id === metric.metric_id)) {
      newSelectedMetrics = selectedMetrics.filter(m => m.metric_id !== metric.metric_id);
    } else {
      newSelectedMetrics = [...selectedMetrics, metric];
    }
    setSelectedMetrics(newSelectedMetrics);
  };

  // Toggle dimension selection
  const handleDimensionToggle = (dimension) => {
    let newSelectedDimensions;
    if (selectedDimensions.some(d => d.dimension_id === dimension.dimension_id)) {
      newSelectedDimensions = selectedDimensions.filter(d => d.dimension_id !== dimension.dimension_id);
    } else {
      newSelectedDimensions = [...selectedDimensions, dimension];
    }
    setSelectedDimensions(newSelectedDimensions);
  };

  // Update selections from summary view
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
  };

  // Export to Excel functionality
  const handleExport = () => {
    setIsExporting(true);

    try {
      // Create workbook
      const wb = XLSX.utils.book_new();

      // Create headers for the Excel file
      const headers = [
        "Goal",
        "KPI Category",
        "KPI",
        "Type",
        "Metric",
        "Dimension",
        "Event",
        "eVar",
        "Prop",
        "Context",
        "Analytics Name"
      ];

      // Set up initial data with headers
      const mappingData = [headers];

      // Process all possible combinations of selections
      for (const goal of selectedGoals) {
        for (const category of selectedCategories) {
          for (const kpi of selectedKPIs) {
            const goalName = goal.name || goal;
            const categoryName = category.kpi_category_name || category;
            const kpiName = kpi.kpi_name || kpi;
            
            // Process metrics
            for (const metric of selectedMetrics) {
              const metricName = metric.metric_name || metric;
              // Add a row for each metric
              mappingData.push([
                goalName,
                categoryName,
                kpiName,
                "Metrics",
                metricName,
                "", // No dimension
                "", // No event
                "", // No eVar
                "", // No prop
                "", // Context (empty)
                ""  // Analytics Name (empty)
              ]);
            }

            // Add events if any
            for (const event of selectedEvents) {
              mappingData.push([
                goalName,
                categoryName,
                kpiName,
                "Metrics",
                "",
                "", // No dimension
                event,
                "", // No eVar
                "", // No prop
                "", // Context (empty)
                ""  // Analytics Name (empty)
              ]);
            }

            // Process dimensions
            for (const dimension of selectedDimensions) {
              const dimensionName = dimension.dimension_name || dimension;
              // Add a row for each dimension
              mappingData.push([
                goalName,
                categoryName,
                kpiName,
                "Dimension",
                "", // No metric
                dimensionName,
                "", // No event
                "", // No eVar
                "", // No prop
                "", // Context (empty)
                ""  // Analytics Name (empty)
              ]);
            }

            // Add eVars if any
            for (const eVar of selectedEVars) {
              mappingData.push([
                goalName,
                categoryName,
                kpiName,
                "Dimension",
                "", // No metric
                "",
                "", // No event
                eVar,
                "", // No prop
                "", // Context (empty)
                ""  // Analytics Name (empty)
              ]);
            }

            // Add props if any
            for (const prop of selectedProps) {
              mappingData.push([
                goalName,
                categoryName,
                kpiName,
                "Dimension",
                "", // No metric
                "",
                "", // No event
                "", // No eVar
                prop,
                "", // Context (empty)
                ""  // Analytics Name (empty)
              ]);
            }
          }
        }
      }

      // If no rows were added, add an empty row
      if (mappingData.length === 1) {
        mappingData.push(Array(headers.length).fill(""));
      }

      // Create worksheet from the data
      const ws = XLSX.utils.aoa_to_sheet(mappingData);

      // Add column widths for better readability
      const colWidths = [
        { wch: 25 }, // Goal
        { wch: 20 }, // KPI Category
        { wch: 25 }, // KPI
        { wch: 15 }, // Type
        { wch: 15 }, // Metric
        { wch: 25 }, // Dimension
        { wch: 15 }, // Event
        { wch: 15 }, // eVar
        { wch: 15 }, // Prop
        { wch: 15 }, // Context
        { wch: 20 }, // Analytics Name
      ];

      ws['!cols'] = colWidths;

      // Add the sheet to the workbook
      XLSX.utils.book_append_sheet(wb, ws, 'KPI Mapping');

      // Generate filename
      const fileName = `${project?.title?.replace(/\s+/g, '_') || 'Project'}_KPI_Mapping_${new Date().toISOString().split('T')[0]}.xlsx`;

      // Write and download the file
      XLSX.writeFile(wb, fileName);

      setTimeout(() => {
        setIsExporting(false);
      }, 500);
    } catch (error) {
      console.error('Error exporting to Excel:', error);
      setIsExporting(false);
      alert('Failed to export to Excel. Please try again.');
    }
  };

  // Toggle summary view
  const toggleSummary = async () => {
    // If going to summary view, fetch complete KPI details
    if (!showSummary) {
      setIsLoadingCompleteDetails(true);
      const detailsData = await loadCompleteDetails();
      setCompleteKpiData(detailsData);
      setIsLoadingCompleteDetails(false);
    }
    
    setShowSummary(!showSummary);
  };

  // Go back to projects list
  const handleBack = () => {
    navigate({ to: '/projects' });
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

  // Check if any selections have been made
  const hasSelections = selectedGoals.length > 0 &&
    selectedCategories.length > 0 &&
    selectedKPIs.length > 0 &&
    (selectedMetrics.length > 0 || selectedDimensions.length > 0 ||
      selectedEvents.length > 0 || selectedEVars.length > 0 || selectedProps.length > 0);

  // Determine which sections to show based on current selections
  const showKpiCategories = selectedGoals.length > 0;
  const showKpis = showKpiCategories && selectedCategories.length > 0;
  const showMetricsAndDimensions = showKpis && selectedKPIs.length > 0;

  if (showSummary) {
    if (isLoadingCompleteDetails) {
      return (
        <div className="p-6">
          <div className="flex items-center justify-center h-64">
            <p className="text-gray-500">Loading complete details...</p>
          </div>
        </div>
      );
    }
    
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
        projectTitle={project.title}
        onBack={toggleSummary}
        onUpdateSelections={handleUpdateSelections}
        completeData={completeKpiData}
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
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
            </svg>
          </button>
          <div>
            <h1 className="text-2xl font-bold">{project?.title || 'Project Details'}</h1>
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
      <div className="bg-white p-6 rounded-md shadow-sm mb-6">
        <div className="flex items-center justify-between border-b pb-4 mb-6">
          <h2 className="text-sm font-bold">Select KPIs and metrics</h2>
          <button
            onClick={toggleSummary}
            disabled={!hasSelections}
            className={`bg-black text-sm text-white py-2 px-3 rounded-md ${!hasSelections ? 'opacity-50 cursor-not-allowed' : ''}`}
          >
            {showSummary ? 'Back' : 'View'}
          </button>
        </div>

        {/* Grid layout for selection columns */}
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
          {/* Goal Selection */}
          <div className="md:col-span-1 border-r pr-4">
            <h3 className="font-medium mb-2">Goal</h3>
            {isLoadingGoals ? (
              <p className="text-gray-500 text-sm">Loading goals...</p>
            ) : (
              <div className="space-y-2">
                {goals.map((goal, index) => {
                  const isSelected = selectedGoals.some(g => g.id === goal.id);
                  const bgColorClass = goalColorMap[goal.id] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd';
                  
                  return (
                    <div 
                      key={goal.id} 
                      className={`flex items-start bg-flow-norm ${bgColorClass}`}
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
            )}
          </div>

          {/* KPI Category Selection - only show if goals selected */}
          {showKpiCategories && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">KPI Category</h3>
              {isLoadingCategories ? (
                <p className="text-gray-500 text-sm">Loading categories...</p>
              ) : (
                <div className="space-y-2">
                  {kpiCategories.map((category) => {
                    const isSelected = selectedCategories.some(c => c.kpi_category_id === category.kpi_category_id);
                    const parentGoalId = categoryGoalMap[category.kpi_category_id];
                    const bgColorClass = parentGoalId ? 
                      (goalColorMap[parentGoalId] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd') : '';
                    
                    return (
                      <div 
                        key={category.kpi_category_id} 
                        className={`flex items-start bg-flow-norm ${bgColorClass}`}
                      >
                        <input
                          type="checkbox"
                          id={`category-${category.kpi_category_id}`}
                          checked={isSelected}
                          onChange={() => handleCategoryToggle(category)}
                          className="mt-[2px] mr-2"
                        />
                        <label htmlFor={`category-${category.kpi_category_id}`} className="cursor-pointer text-xs">
                          {category.kpi_category_name}
                        </label>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* KPI Selection - only show if categories selected */}
          {showKpis && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">KPI</h3>
              {isLoadingKpis ? (
                <p className="text-gray-500 text-sm">Loading KPIs...</p>
              ) : (
                <div className="space-y-2">
                  {kpis.map((kpi) => {
                    const isSelected = selectedKPIs.some(k => k.kpi_id === kpi.kpi_id);
                    const categoryId = kpiCategoryMap[kpi.kpi_id];
                    const parentGoalId = categoryId ? categoryGoalMap[categoryId] : null;
                    const bgColorClass = parentGoalId ? 
                      (goalColorMap[parentGoalId] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd') : '';
                    
                    return (
                      <div 
                        key={kpi.kpi_id} 
                        className={`flex items-start bg-flow-norm ${bgColorClass}`}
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
              )}
            </div>
          )}

          {/* Show Metrics once KPIs are selected */}
          {showMetricsAndDimensions && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">Metrics</h3>
              {isLoadingMetricsAndDimensions ? (
                <p className="text-gray-500 text-sm">Loading metrics...</p>
              ) : (
                <div className="space-y-2">
                  {metrics.map((metric) => {
                    const isSelected = selectedMetrics.some(m => m.metric_id === metric.metric_id);
                    
                    // Get the parent KPI ID directly from our mapping
                    const kpiId = metricKpiMap[metric.metric_id];
                    
                    // Get the color based on the KPI's parent goal
                    let bgColorClass = '';
                    if (kpiId) {
                      const categoryId = kpiCategoryMap[kpiId];
                      const parentGoalId = categoryId ? categoryGoalMap[categoryId] : null;
                      if (parentGoalId) {
                        bgColorClass = goalColorMap[parentGoalId] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd';
                      }
                    }
                    
                    return (
                      <div 
                        key={metric.metric_id} 
                        className={`flex items-start bg-flow-norm ${bgColorClass}`}
                      >
                        <input
                          type="checkbox"
                          id={`metric-${metric.metric_id}`}
                          checked={isSelected}
                          onChange={() => handleMetricToggle(metric)}
                          className="mt-[2px] mr-2"
                        />
                        <label htmlFor={`metric-${metric.metric_id}`} className="cursor-pointer text-xs">
                          {metric.metric_name}
                        </label>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Show Dimensions once KPIs are selected */}
          {showMetricsAndDimensions && (
            <div className="md:col-span-1">
              <h3 className="font-medium mb-2">Dimensions</h3>
              {isLoadingMetricsAndDimensions ? (
                <p className="text-gray-500 text-sm">Loading dimensions...</p>
              ) : (
                <div className="space-y-2">
                  {dimensions.map((dimension) => {
                    const isSelected = selectedDimensions.some(d => d.dimension_id === dimension.dimension_id);
                    
                    // Get the parent KPI ID directly from our mapping
                    const kpiId = dimensionKpiMap[dimension.dimension_id];
                    
                    // Get the color based on the KPI's parent goal
                    let bgColorClass = '';
                    if (kpiId) {
                      const categoryId = kpiCategoryMap[kpiId];
                      const parentGoalId = categoryId ? categoryGoalMap[categoryId] : null;
                      if (parentGoalId) {
                        bgColorClass = goalColorMap[parentGoalId] === 'even' ? 'bg-flow-clr-even' : 'bg-flow-clr-odd';
                      }
                    }
                    
                    return (
                      <div 
                        key={dimension.dimension_id} 
                        className={`flex items-start bg-flow-norm ${bgColorClass}`}
                      >
                        <input
                          type="checkbox"
                          id={`dimension-${dimension.dimension_id}`}
                          checked={isSelected}
                          onChange={() => handleDimensionToggle(dimension)}
                          className="mt-[2px] mr-2"
                        />
                        <label htmlFor={`dimension-${dimension.dimension_id}`} className="cursor-pointer text-xs">
                          {dimension.dimension_name}
                        </label>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default ProjectDetailsScreen;