import React, { useState, useEffect } from 'react';
import SearchableDropdown from '../common/SearchableDropdown';

const KpiCard = ({
  card,
  cardId,
  cardData,
  editingMetricIndex,
  editingMetricValue,
  editingDimensionIndex,
  editingDimensionValue,
  // addingMetric,
  // addingDimension,
  // newMetricValue,
  // newEventValue,
  // newDimensionValue,
  // newEVarValue,
  availableEvents,
  availableEVars,
  isLoadingApiEvents,
  isLoadingApiEVars,
  onStartMetricEdit,
  onSaveMetricEdit,
  onCancelMetricEdit,
  onStartDimensionEdit,
  onSaveDimensionEdit,
  onCancelDimensionEdit,
  onUpdateMetricEvent,
  onUpdateDimensionEVar,
  onDeleteMetric,
  onDeleteDimension,
  onAddNewMetric,
  onAddNewDimension,
  onSetEditingMetricValue,
  onSetEditingDimensionValue,
  // onSetAddingMetric,
  // onSetAddingDimension,
  // onSetNewMetricValue,
  // onSetNewEventValue,
  // onSetNewDimensionValue,
  // onSetNewEVarValue,
}) => {
  const cardMetrics = cardData?.metrics || [];
  const cardDimensions = cardData?.dimensions || [];

  // Add state for highlighted items
  const [highlightedItems, setHighlightedItems] = useState(new Set());

  // Function to handle highlighting duplicates
  const handleHighlightDuplicate = (itemValue) => {
    setHighlightedItems(prev => new Set([...prev, itemValue]));
    
    // Remove highlight after 3 seconds
    setTimeout(() => {
      setHighlightedItems(prev => {
        const newSet = new Set(prev);
        newSet.delete(itemValue);
        return newSet;
      });
    }, 3000);
  };

  // Function to check if an item should be highlighted
  const isHighlighted = (itemValue) => {
    return highlightedItems.has(itemValue);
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

  return (
    <div className="bg-white rounded-lg shadow-md p-4 mb-4 border-2 border-gray-100 hover:border-gray-200 transition-colors duration-200">
      {/* Card Header */}
      <div className="grid grid-cols-[40%,20%,20%,20%] gap-4 mb-4 border-b pb-4">
        <div className="flex">
          <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
          <p className="text-black text-sm ml-1">
            {card.goal?.name || card.goal?.goal_name || "No goal assigned"}
          </p>
        </div>
        <div className="flex">
          <h3 className="font-semibold text-gray-700 text-sm">KPI Category:</h3>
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

              {/* Metrics List */}
              {cardMetrics.length > 0 ? (
                cardMetrics.map((metric, index) => (
                  <React.Fragment key={metric.metric_id || `metric-${index}`}>
                    {/* Metric Name */}
                    <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                      {editingMetricIndex[cardId] === index ? (
                        <div className="flex items-center w-full pr-2">
                          <input
                            type="text"
                            value={editingMetricValue[cardId] || ""}
                            onChange={(e) =>
                              onSetEditingMetricValue(cardId, e.target.value)
                            }
                            onKeyDown={(e) => {
                              if (e.key === "Enter")
                                onSaveMetricEdit(cardId, index);
                              if (e.key === "Escape")
                                onCancelMetricEdit(cardId);
                            }}
                            className="border rounded px-1 py-0.5 text-xs flex-1 min-w-0"
                            autoFocus
                          />
                        </div>
                      ) : (
                        <span className="text-xs">{getDisplayName(metric)}</span>
                      )}
                    </div>

                    {/* Events */}
                    <div className="flex items-center w-full">
                      {editingMetricIndex[cardId] === index ? (
                        <div className="flex items-center w-full gap-1">
                          <div className="flex-1 min-w-0">
                            <SearchableDropdown
                              value={getCurrentEvent(metric)}
                              onChange={(value) =>
                                onUpdateMetricEvent(index, value)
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
                              onHighlightDuplicate={handleHighlightDuplicate}
                            />
                          </div>
                          <div className="flex items-center gap-0.5 flex-shrink-0">
                            <button
                              onClick={() => onSaveMetricEdit(cardId, index)}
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
                              onClick={() => onCancelMetricEdit(cardId)}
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
                            className={`flex flex-wrap gap-1 flex-1 min-w-0 transition-all duration-500 ease-in-out ${
                              metric.events && metric.events.length > 0 && 
                              isHighlighted(metric.events[0].name || metric.events[0].event_name || "")
                                ? 'bg-amber-50 border-2 border-amber-300 rounded-lg p-2 shadow-lg animate-pulse'
                                : ''
                            }`}
                            data-id={index + 1}
                          >
                            {metric.events && metric.events.length > 0 ? (
                              metric.events.map((event, eventIndex) => (
                                <div
                                  key={`event-${eventIndex}`}
                                  className={`rounded-md px-2 py-1 text-xs font-medium transition-all duration-300 ease-in-out ${
                                    isHighlighted(event.name || event.event_name || event)
                                      ? 'bg-amber-200 border border-amber-500 shadow-md transform scale-105 ring-2 ring-amber-300'
                                      : 'bg-gray-100 hover:bg-gray-200'
                                  }`}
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
                                onStartMetricEdit(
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
                              onClick={() => onDeleteMetric(cardId, index)}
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
              {/* {editingMetricIndex[cardId] == null && (
                <div className="mt-2">
                  {addingMetric[cardId] ? (
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={newMetricValue[cardId] || ""}
                        onChange={(e) =>
                          onSetNewMetricValue(cardId, e.target.value)
                        }
                        placeholder="Enter metric name"
                        className="border rounded px-2 py-1 text-xs w-[200px]"
                        onKeyDown={(e) => {
                          if (e.key === "Enter") onAddNewMetric(cardId);
                          if (e.key === "Escape") {
                            // onSetAddingMetric(cardId, false);
                            onSetNewMetricValue(cardId, "");
                            onSetNewEventValue(cardId, "");
                          }
                        }}
                      />
                      <SearchableDropdown
                        value={newEventValue[cardId] || ""}
                        onChange={(value) => onSetNewEventValue(cardId, value)}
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
                          onClick={() => onAddNewMetric(cardId)}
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
                            // onSetAddingMetric(cardId, false);
                            onSetNewMetricValue(cardId, "");
                            onSetNewEventValue(cardId, "");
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
                      onClick={() => onSetAddingMetric(cardId, true)}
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
              )} */}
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

              {/* Dimensions List */}
              {cardDimensions.length > 0 ? (
                cardDimensions.map((dimension, index) => (
                  <React.Fragment
                    key={dimension.dimension_id || `dimension-${index}`}
                  >
                    {/* Dimension Name */}
                    <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                      {editingDimensionIndex[cardId] === index ? (
                        <div className="flex items-center w-full pr-2">
                          <input
                            type="text"
                            value={editingDimensionValue[cardId] || ""}
                            onChange={(e) =>
                              onSetEditingDimensionValue(cardId, e.target.value)
                            }
                            onKeyDown={(e) => {
                              if (e.key === "Enter")
                                onSaveDimensionEdit(cardId, index);
                              if (e.key === "Escape")
                                onCancelDimensionEdit(cardId);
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

                    {/* eVars */}
                    <div className="flex items-center w-full">
                      {editingDimensionIndex[cardId] === index ? (
                        <div className="flex items-center w-full gap-1">
                          <div className="flex-1 min-w-0">
                            <SearchableDropdown
                              value={getCurrentEVar(dimension)}
                              onChange={(value) =>
                                onUpdateDimensionEVar(index, value)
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
                              onHighlightDuplicate={handleHighlightDuplicate}
                            />
                          </div>
                          <div className="flex items-center gap-0.5 flex-shrink-0">
                            <button
                              onClick={() =>
                                onSaveDimensionEdit(cardId, index)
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
                              onClick={() => onCancelDimensionEdit(cardId)}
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
                          <div className={`flex flex-wrap gap-1 flex-1 min-w-0 transition-all duration-500 ease-in-out ${
                            dimension.evars && dimension.evars.length > 0 && 
                            isHighlighted(dimension.evars[0].name || dimension.evars[0].evar_name || "")
                              ? 'bg-amber-50 border-2 border-amber-300 rounded-lg p-2 shadow-lg animate-pulse'
                              : ''
                          }`}>
                            {dimension.evars && dimension.evars.length > 0 ? (
                              dimension.evars.map((evar, evarIndex) => (
                                <div
                                  key={`evar-${evarIndex}`}
                                  className={`rounded-md px-2 py-1 text-xs font-medium transition-all duration-300 ease-in-out ${
                                    isHighlighted(evar.name || evar.evar_name || evar)
                                      ? 'bg-amber-200 border border-amber-500 shadow-md transform scale-105 ring-2 ring-amber-300'
                                      : 'bg-gray-100 hover:bg-gray-200'
                                  }`}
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
                                onStartDimensionEdit(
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
                              onClick={() => onDeleteDimension(cardId, index)}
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
              {/* {editingDimensionIndex[cardId] == null && (
                <div className="mt-2 col-span-2">
                  {addingDimension[cardId] ? (
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={newDimensionValue[cardId] || ""}
                        onChange={(e) =>
                          onSetNewDimensionValue(cardId, e.target.value)
                        }
                        placeholder="Enter dimension name"
                        className="border rounded px-2 py-1 text-xs w-[200px]"
                        onKeyDown={(e) => {
                          if (e.key === "Enter") onAddNewDimension(cardId);
                          if (e.key === "Escape") {
                            onSetAddingDimension(cardId, false);
                            onSetNewDimensionValue(cardId, "");
                            onSetNewEVarValue(cardId, "");
                          }
                        }}
                      />
                      <SearchableDropdown
                        value={newEVarValue[cardId] || ""}
                        onChange={(value) => onSetNewEVarValue(cardId, value)}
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
                          onClick={() => onAddNewDimension(cardId)}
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
                            onSetAddingDimension(cardId, false);
                            onSetNewDimensionValue(cardId, "");
                            onSetNewEVarValue(cardId, "");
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
                      onClick={() => onSetAddingDimension(cardId, true)}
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
              )} */}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default KpiCard;