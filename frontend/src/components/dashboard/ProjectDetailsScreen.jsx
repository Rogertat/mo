"use client"

import React, { useState, useEffect, useRef, useCallback } from "react"
import { useParams, useNavigate } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { fetchProjects } from "../../api/projectsApi"
import { projectDetailsRoute } from "../../routes/routes"
import JSZip from 'jszip'
import { Document, Packer, Paragraph, TextRun, HeadingLevel, Table, TableRow, TableCell, WidthType, AlignmentType } from 'docx'
import * as XLSX from "xlsx"

const API_BASE_URL = import.meta.env.VITE_API_URL // Added API base URL from .env

// API functions for KPI-related data
const fetchGoals = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/goals`)
    const data = await response.json()
    const activeGoals = (data.data || []).filter(goal => goal.is_active === true)
    return activeGoals
  } catch (error) {
    console.error("Error fetching goals:", error)
    return []
  }
}


const fetchKpiCategoriesByGoal = async (goalIds) => {
  try {
    // Ensure goalIds is an array
    const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds]

    // Filter out any undefined or null values
    const validGoalIds = goalIdsArray.filter(id => id != null)

    if (validGoalIds.length === 0) {
      return { categories: [], categoryGoalMap: {} }
    }

    const response = await fetch(`${API_BASE_URL}/goals/kpi-categories`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        goalIds: validGoalIds
      }),
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`)
    }

    // Transform the new response format to array format with proper goal mapping
    const allCategories = []
    const categoryToGoalMapping = {}

    if (data && data.goals) {
      // Iterate through each goal in the response
      Object.entries(data.goals).forEach(([goalIdStr, goalData]) => {
        const goalId = parseInt(goalIdStr)

        console.log(`Processing goal ${goalId}:`, goalData.goal_name)

        if (goalData.kpi_categories && Array.isArray(goalData.kpi_categories)) {
          goalData.kpi_categories.forEach(category => {
            console.log(`  - Category: ${category.kpi_category_name} (ID: ${category.kpi_category_id})`)

            // Check if category already exists to avoid duplicates
            if (!allCategories.some(existing => existing && existing.kpi_category_id === category.kpi_category_id)) {
              allCategories.push(category)
            }

            // Map this category to its parent goal
            if (category.kpi_category_id) {
              categoryToGoalMapping[category.kpi_category_id] = goalId
              console.log(`  - Mapped category ${category.kpi_category_id} to goal ${goalId}`)
            }
          })
        }
      })
    }

    console.log('Final Category to Goal Mapping:', categoryToGoalMapping)

    // Return both categories and their goal mapping
    return { categories: allCategories, categoryGoalMap: categoryToGoalMapping }
  } catch (error) {
    console.error(`Error fetching KPI categories for goals:`, error)
    return { categories: [], categoryGoalMap: {} }
  }
}

const fetchKpisByCategory = async (categoryIds, goalIds) => {
  try {
    // Convert single IDs to arrays if needed
    const categoryIdsArray = Array.isArray(categoryIds) ? categoryIds : [categoryIds]
    const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds]

    const response = await fetch(`${API_BASE_URL}/kpi-categories/kpis`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        kpi_category_ids: categoryIdsArray,
        kpi_goal_id: goalIdsArray,
        is_active: true
      }),
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`)
    }

    // Return the data array directly
    return data.data || []
  } catch (error) {
    console.error(`Error fetching KPIs for categories ${categoryIds} and goals ${goalIds}:`, error)
    return []
  }
}

const fetchKpiRelationships = async (kpiIds) => {
  try {
    // Convert single ID to array if needed
    const kpiIdsArray = Array.isArray(kpiIds) ? kpiIds : [kpiIds]

    // Filter out any undefined or null values
    const validKpiIds = kpiIdsArray.filter(id => id != null)

    if (validKpiIds.length === 0) {
      console.log('No valid KPI IDs provided')
      return { kpis: [], metrics: [], dimensions: [] }
    }

    console.log('Fetching KPI relationships for KPI IDs:', validKpiIds)

    const response = await fetch(`${API_BASE_URL}/kpis/relationships`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        kpi_ids: validKpiIds,
        is_active: true
      }),
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`)
    }

    console.log('KPI relationships response:', data)

    // Extract KPIs, metrics, and dimensions from the response
    const kpiList = []
    const metricsList = []
    const dimensionsList = []
    const metricsMap = new Map() // To avoid duplicates
    const dimensionsMap = new Map() // To avoid duplicates

    if (data.success && data.data) {
      // Iterate through each KPI ID in the response data
      Object.entries(data.data).forEach(([kpiIdStr, kpiData]) => {
        const kpiId = parseInt(kpiIdStr)

        // Extract KPI info
        if (kpiData.kpi) {
          const kpiItem = {
            kpi_id: kpiData.kpi.id || kpiId,
            kpi_name: kpiData.kpi.name || '',
            is_active: kpiData.kpi.is_active || true,
            kpi_category_id: null // This will need to be set from the selected categories
          }
          kpiList.push(kpiItem)
        }

        // Extract metrics with their events
        if (kpiData.metrics && Array.isArray(kpiData.metrics)) {
          kpiData.metrics.forEach(metric => {
            if (!metricsMap.has(metric.id)) {
              metricsMap.set(metric.id, {
                metric_id: metric.id,
                metric_name: metric.name || '',
                is_active: metric.is_active || true,
                kpi_id: kpiId, // Track which KPI this metric belongs to
                events: metric.events || [] // Include the events array
              })
            }
          })
        }

        // Extract dimensions with their evars and properties
        if (kpiData.dimensions && Array.isArray(kpiData.dimensions)) {
          kpiData.dimensions.forEach(dimension => {
            if (!dimensionsMap.has(dimension.id)) {
              dimensionsMap.set(dimension.id, {
                dimension_id: dimension.id,
                dimension_name: dimension.name || '',
                is_active: dimension.is_active || true,
                kpi_id: kpiId, // Track which KPI this dimension belongs to
                evars: dimension.evars || [], // Include the evars array
                properties: dimension.properties || [] // Include the properties array
              })
            }
          })
        }
      })
    }

    // Convert maps to arrays
    metricsList.push(...metricsMap.values())
    dimensionsList.push(...dimensionsMap.values())

    console.log(`Returning ${kpiList.length} KPIs, ${metricsList.length} metrics, ${dimensionsList.length} dimensions from relationships API`)

    return {
      kpis: kpiList,
      metrics: metricsList,
      dimensions: dimensionsList
    }

  } catch (error) {
    console.error(`Error fetching KPI relationships for IDs ${kpiIds}:`, error)
    return { kpis: [], metrics: [], dimensions: [] }
  }
}


const saveProjectCompleteDetails = async (projectId, completeDetailsData) => {
  try {
    const response = await fetch(`${API_BASE_URL}/projects/${projectId}/complete-details`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(completeDetailsData),
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`)
    }

    return data
  } catch (error) {
    console.error(`Error saving project complete details:`, error)
    throw error
  }
}


const fetchMetricsAndDimensions = async (kpiIds) => {
  try {
    // Convert single kpiId to array if needed
    const kpiIdsArray = Array.isArray(kpiIds) ? kpiIds : [kpiIds]

    const response = await fetch(`${API_BASE_URL}/kpis/metrics-and-dimensions`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(kpiIdsArray),
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`)
    }

    // Transform the new response format - extract from each KPI ID key
    const allMetrics = []
    const allDimensions = []

    // Iterate through each KPI ID in the response
    kpiIdsArray.forEach(kpiId => {
      const kpiData = data[kpiId.toString()] // API returns string keys

      if (kpiData) {
        // Extract metrics
        if (kpiData.metrics && kpiData.metrics.data && Array.isArray(kpiData.metrics.data)) {
          kpiData.metrics.data.forEach(metric => {
            // Check if metric already exists to avoid duplicates
            if (!allMetrics.some(existing => existing.metric_id === metric.metric_id)) {
              allMetrics.push(metric)
            }
          })
        }

        // Extract dimensions
        if (kpiData.dimensions && kpiData.dimensions.data && Array.isArray(kpiData.dimensions.data)) {
          kpiData.dimensions.data.forEach(dimension => {
            // Check if dimension already exists to avoid duplicates
            if (!allDimensions.some(existing => existing.dimension_id === dimension.dimension_id)) {
              allDimensions.push(dimension)
            }
          })
        }
      }
    })

    return {
      metrics: allMetrics,
      dimensions: allDimensions,
    }
  } catch (error) {
    console.error(`Error fetching metrics and dimensions for KPIs ${kpiIds}:`, error)
    return { metrics: [], dimensions: [] }
  }
}



// Enhanced TagInput component with dropdown support and synchronized deletion
const TagInput = ({
  tags = [],
  setTags,
  placeholder,
  disabled,
  options = [], // List of available options for dropdown
  useDropdown = false, // Whether to use dropdown mode
  onDeleteTag = null, // Callback for tag deletion with index
  dataType = "", // Type of data (metrics, dimensions, events, etc.)
}) => {
  const [inputValue, setInputValue] = useState("")
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const dropdownRef = useRef(null)
  const inputRef = useRef(null)
  const ensuredTags = Array.isArray(tags) ? tags : []

  // Handle outside click to close dropdown
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target) &&
        inputRef.current &&
        !inputRef.current.contains(event.target)
      ) {
        setDropdownOpen(false)
      }
    }

    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Filter options based on input value
  const filteredOptions = options.filter((option) => {

    const optionValue =
      typeof option === "string" ? option : option.name || option.metric_name || option.dimension_name || ""

    // Check if this option already exists in the tags
    const alreadyExists = ensuredTags.some((tag) => {
      if (typeof tag === "string") return tag === optionValue
      return tag.name === optionValue || tag.metric_name === optionValue || tag.dimension_name === optionValue
    })

    return optionValue.toLowerCase().includes(inputValue.toLowerCase()) && !alreadyExists
  })

  // Handle key down events (Enter, comma)
  const handleKeyDown = (e) => {
    if (disabled) return

    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault()
      addTag()
    } else if (e.key === "ArrowDown" && useDropdown) {
      e.preventDefault()
      setDropdownOpen(true)
    } else if (e.key === "Escape") {
      setDropdownOpen(false)
    }
  }

  // Add tag function - properly handling custom data
  const addTag = () => {
    if (disabled) return

    const value = inputValue.trim()
    if (value) {
      // Check if the tag doesn't already exist
      const tagExists = ensuredTags.some((tag) => {
        if (typeof tag === "string") return tag === value
        return tag.name === value || tag.metric_name === value || tag.dimension_name === value
      })

      if (!tagExists) {
        // Create a new custom tag object with is_custom flag
        const newTag = { name: value, is_custom: true }

        // Use immutable update pattern
        const updatedTags = [...ensuredTags, newTag]
        setTags(updatedTags)
        console.log(`Added custom tag: ${value}`, newTag)
      }
      setInputValue("")
      setDropdownOpen(false)
    }
  }

  // Handle blur event to add tag when focus leaves the input
  const handleBlur = () => {
    if (!disabled && inputValue.trim()) {
      addTag()
    }
  }

  // Remove a tag with synchronization
  const removeTag = (tagToRemove, index) => {
    if (disabled) return

    // Call the parent callback if provided
    if (onDeleteTag && typeof onDeleteTag === "function") {
      onDeleteTag(index, dataType)
    } else {
      // Default behavior if no callback is provided
      const newTags = ensuredTags.filter((_, i) => i !== index)
      setTags(newTags)
    }
  }

  // Select an option from dropdown
  const selectOption = (option) => {
    // For objects, use them directly; for strings, create custom objects
    const newTag = typeof option === "string" ? { name: option, is_custom: true } : { ...option } // Create a copy to avoid reference issues

    // Check if tag already exists
    const tagExists = ensuredTags.some((tag) => {
      if (typeof tag === "string") return tag === (typeof option === "string" ? option : option.name)
      if (typeof option === "string") return tag.name === option
      return (
        (tag.name && option.name && tag.name === option.name) ||
        (tag.metric_id && option.metric_id && tag.metric_id === option.metric_id) ||
        (tag.dimension_id && option.dimension_id && tag.dimension_id === option.dimension_id)
      )
    })

    if (!tagExists) {
      // Use immutable update pattern
      const updatedTags = [...ensuredTags, newTag]
      setTags(updatedTags)
      console.log(`Selected option:`, newTag)
    }

    setInputValue("")
    setDropdownOpen(false)
  }

  // Focus input and open dropdown
  const handleFocus = () => {
    if (useDropdown && options.length > 0) {
      setDropdownOpen(true)
    }
  }

  // Helper function
  function getDisplayName(tag) {
    if (typeof tag === "string") return tag
    return tag.name || tag.metric_name || tag.dimension_name || JSON.stringify(tag)
  }

  return (
    <div className="border rounded p-2 bg-white w-full relative">
      <div className="flex flex-wrap gap-1 mb-2">
        {ensuredTags.map((tag, index) => (
          <div
            key={`${dataType}-${index}`}
            className="bg-gray-100 rounded px-2 py-1 text-xs flex items-center"
            data-index={index}
            data-type={dataType}
          >
            {getDisplayName(tag)}
            {!disabled && (
              <button
                type="button"
                onClick={() => removeTag(tag, index)}
                className="ml-1 text-gray-500 hover:text-gray-700"
                aria-label={`Remove ${getDisplayName(tag)}`}
                data-index={index}
                data-type={dataType}
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" viewBox="0 0 20 20" fill="currentColor">
                  <path
                    fillRule="evenodd"
                    d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                    clipRule="evenodd"
                  />
                </svg>
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="flex">
        <input
          type="text"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={handleBlur}
          onFocus={handleFocus}
          placeholder={placeholder}
          disabled={disabled}
          className="w-full px-1 py-1 text-sm border-none focus:outline-none disabled:bg-transparent"
          ref={inputRef}
        />
        {useDropdown && (
          <button
            type="button"
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className="text-gray-500 hover:text-gray-700"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </button>
        )}
      </div>

      {/* Dropdown options */}
      {useDropdown && dropdownOpen && filteredOptions.length > 0 && (
        <div
          className="absolute z-10 mt-1 w-full bg-white border border-gray-200 rounded-md shadow-lg max-h-60 overflow-y-auto"
          ref={dropdownRef}
        >
          {filteredOptions.map((option, index) => {
            const value =
              typeof option === "string" ? option : option.name || option.metric_name || option.dimension_name || ""
            return (
              <div
                key={`option-${index}`}
                className="px-4 py-2 text-sm hover:bg-gray-100 cursor-pointer"
                onClick={() => selectOption(option)}
              >
                {value}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

const EnhancedTagInput = ({
  tags = [],
  setTags,
  placeholder,
  disabled,
  options = [],
  useDropdown = false,
  onDeleteTag = null,
  dataType = "",
}) => {
  const [inputValue, setInputValue] = useState("")
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const dropdownRef = useRef(null)
  const inputRef = useRef(null)
  const ensuredTags = Array.isArray(tags) ? tags : []

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target) &&
        inputRef.current &&
        !inputRef.current.contains(event.target)
      ) {
        setDropdownOpen(false)
      }
    }

    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Filter options based on input value
  const filteredOptions = options.filter((option) => {
    const optionValue =
      typeof option === "string" ? option : option.name || option.metric_name || option.dimension_name || ""

    // Check if this option already exists in the tags
    const alreadyExists = ensuredTags.some((tag) => {
      if (typeof tag === "string") return tag === optionValue
      return tag.name === optionValue || tag.metric_name === optionValue || tag.dimension_name === optionValue
    })

    return optionValue.toLowerCase().includes(inputValue.toLowerCase()) && !alreadyExists
  })

  // Improved addTag function with better state update
  const addTag = () => {
    if (disabled) return

    const value = inputValue.trim()
    if (value) {
      // Check if the tag doesn't already exist
      const tagExists = ensuredTags.some((tag) => {
        if (typeof tag === "string") return tag === value
        return tag.name === value || tag.metric_name === value || tag.dimension_name === value
      })

      if (!tagExists) {
        // Create a new custom tag object with is_custom flag
        const newTag = { name: value, is_custom: true }
        console.log(`Adding custom tag: ${value}`, newTag)

        // Create a new array and call the parent setTags function
        const newTags = [...ensuredTags, newTag]
        setTags(newTags)
      }
      setInputValue("")
      setDropdownOpen(false)
    }
  }

  // Improved handleKeyDown function
  const handleKeyDown = (e) => {
    if (disabled) return

    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault()
      addTag()
    } else if (e.key === "ArrowDown" && useDropdown) {
      e.preventDefault()
      setDropdownOpen(true)
    } else if (e.key === "Escape") {
      setDropdownOpen(false)
    }
  }

  // Improved handleBlur function
  const handleBlur = () => {
    if (!disabled && inputValue.trim()) {
      addTag()
    }
  }

  // Improved removeTag function
  const removeTag = (tagToRemove, index) => {
    if (disabled) return

    console.log(`Removing tag at index ${index}, type: ${dataType}`)

    // Call the parent callback if provided
    if (onDeleteTag && typeof onDeleteTag === "function") {
      onDeleteTag(index, dataType)
    } else {
      // Default behavior if no callback is provided
      const newTags = ensuredTags.filter((_, i) => i !== index)
      setTags(newTags)
    }
  }

  // Improved selectOption function
  const selectOption = (option) => {
    // For objects, create a deep copy; for strings, create custom objects
    const newTag = typeof option === "string" ? { name: option, is_custom: true } : JSON.parse(JSON.stringify(option)) // Deep copy

    // Check if tag already exists
    const tagExists = ensuredTags.some((tag) => {
      if (typeof tag === "string") return tag === (typeof option === "string" ? option : option.name)
      if (typeof option === "string") return tag.name === option
      return (
        (tag.name && option.name && tag.name === option.name) ||
        (tag.metric_id && option.metric_id && tag.metric_id === option.metric_id) ||
        (tag.dimension_id && option.dimension_id && tag.dimension_id === option.dimension_id)
      )
    })

    if (!tagExists) {
      console.log(`Selected option:`, newTag)
      const newTags = [...ensuredTags, newTag]
      setTags(newTags)
    }

    setInputValue("")
    setDropdownOpen(false)
  }

  // The rest of the component remains the same...
  // Helper function
  function getDisplayName(tag) {
    if (typeof tag === "string") return tag
    return tag.name || tag.metric_name || tag.dimension_name || JSON.stringify(tag)
  }
  return (
    <div className="border rounded p-2 bg-white w-full relative">
      {/* Tags display */}
      <div className="flex flex-wrap gap-1 mb-2">
        {ensuredTags.map((tag, index) => (
          <div
            key={`${dataType}-${index}`}
            className="bg-gray-100 rounded px-2 py-1 text-xs flex items-center"
            data-index={index}
            data-type={dataType}
          >
            {getDisplayName(tag)}
            {!disabled && (
              <button
                type="button"
                onClick={() => removeTag(tag, index)}
                className="ml-1 text-gray-500 hover:text-gray-700"
                aria-label={`Remove ${getDisplayName(tag)}`}
                data-index={index}
                data-type={dataType}
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" viewBox="0 0 20 20" fill="currentColor">
                  <path
                    fillRule="evenodd"
                    d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                    clipRule="evenodd"
                  />
                </svg>
              </button>
            )}
          </div>
        ))}
      </div>

      {/* Input field */}
      <div className="flex">
        <input
          type="text"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={handleBlur}
          onFocus={() => useDropdown && options.length > 0 && setDropdownOpen(true)}
          placeholder={placeholder}
          disabled={disabled}
          className="w-full px-1 py-1 text-sm border-none focus:outline-none disabled:bg-transparent"
          ref={inputRef}
        />
        {useDropdown && (
          <button
            type="button"
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className="text-gray-500 hover:text-gray-700"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </button>
        )}
      </div>

      {/* Dropdown options */}
      {useDropdown && dropdownOpen && filteredOptions.length > 0 && (
        <div
          className="absolute z-10 mt-1 w-full bg-white border border-gray-200 rounded-md shadow-lg max-h-60 overflow-y-auto"
          ref={dropdownRef}
        >
          {filteredOptions.map((option, index) => {
            const value =
              typeof option === "string" ? option : option.name || option.metric_name || option.dimension_name || ""
            return (
              <div
                key={`option-${index}`}
                className="px-4 py-2 text-sm hover:bg-gray-100 cursor-pointer"
                onClick={() => selectOption(option)}
              >
                {value}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// Improved SelectionPopup component with multi-column layout and synchronized deletion
const SelectionPopup = ({
  isOpen,
  onClose,
  title,
  selectedItems = [],
  onSave,
  events = [],
  eVars = [],
  props = [],
  onUpdateEvents,
  onUpdateEVars,
  onUpdateProps,
  popupType,
  allMetrics = [],
  allDimensions = [],
  allEvents = [],
  allEVars = [],
  allProps = [],
}) => {
  // Use refs to track initial data loading
  const initializedRef = React.useRef(false)
  const [selectedNames, setSelectedNames] = useState([])
  const [selectedEvents, setSelectedEvents] = useState([])
  const [selectedEVars, setSelectedEVars] = useState([])
  const [selectedProps, setSelectedProps] = useState([])

  // Initialize data when popup opens
  useEffect(() => {
    if (isOpen && !initializedRef.current) {
      // Deep copy arrays to avoid reference issues
      setSelectedNames(JSON.parse(JSON.stringify(selectedItems || [])))
      setSelectedEvents(JSON.parse(JSON.stringify(events || [])))
      setSelectedEVars(JSON.parse(JSON.stringify(eVars || [])))
      setSelectedProps(JSON.parse(JSON.stringify(props || [])))

      initializedRef.current = true
    }

    // Reset the initialization flag when popup closes
    if (!isOpen) {
      initializedRef.current = false
    }
  }, [isOpen])

  // Simplified handleDeleteTag function with better logging
  const handleDeleteTag = (index, type) => {
    console.log(`Attempting to delete ${type} at index ${index}`)

    // Get the tag being deleted to check if it's custom
    let tagToDelete

    if (type === "metrics") {
      tagToDelete = selectedNames[index]
    } else if (type === "events") {
      tagToDelete = selectedEvents[index]
    } else if (type === "dimensions") {
      tagToDelete = selectedNames[index]
    } else if (type === "eVars") {
      tagToDelete = selectedEVars[index]
    } else if (type === "props") {
      tagToDelete = selectedProps[index]
    }

    const isCustom = tagToDelete && typeof tagToDelete === "object" && tagToDelete.is_custom
    console.log("Tag to delete:", tagToDelete, "Is custom:", isCustom)

    // Handle different tag types
    if (type === "metrics") {
      setSelectedNames((prev) => {
        const newArray = [...prev]
        newArray.splice(index, 1)
        console.log("New metrics array after deletion:", newArray)
        return newArray
      })

      // Only delete the corresponding event if it exists and this isn't a custom tag
      if (!isCustom && selectedEvents.length > index) {
        setSelectedEvents((prev) => {
          const newArray = [...prev]
          newArray.splice(index, 1)
          console.log("New events array after deletion:", newArray)
          return newArray
        })
      }
    } else if (type === "events") {
      setSelectedEvents((prev) => {
        const newArray = [...prev]
        newArray.splice(index, 1)
        console.log("New events array after deletion:", newArray)
        return newArray
      })
    } else if (type === "dimensions") {
      setSelectedNames((prev) => {
        const newArray = [...prev]
        newArray.splice(index, 1)
        console.log("New dimensions array after deletion:", newArray)
        return newArray
      })

      // Only delete corresponding eVars and props if this isn't a custom tag
      if (!isCustom) {
        if (selectedEVars.length > index) {
          setSelectedEVars((prev) => {
            const newArray = [...prev]
            newArray.splice(index, 1)
            return newArray
          })
        }

        if (selectedProps.length > index) {
          setSelectedProps((prev) => {
            const newArray = [...prev]
            newArray.splice(index, 1)
            return newArray
          })
        }
      }
    } else if (type === "eVars") {
      setSelectedEVars((prev) => {
        const newArray = [...prev]
        newArray.splice(index, 1)
        console.log("New eVars array after deletion:", newArray)
        return newArray
      })
    } else if (type === "props") {
      setSelectedProps((prev) => {
        const newArray = [...prev]
        newArray.splice(index, 1)
        return newArray
      })
    }
  }

  // Simplified handleSave with proper error handling
  const handleSave = () => {
    try {
      // Create deep copies to avoid reference issues
      const namesCopy = JSON.parse(JSON.stringify(selectedNames))

      // Handle events, eVars, and props - convert to strings if needed
      const eventsCopy = selectedEvents.map((event) =>
        typeof event === "object" ? event.name || JSON.stringify(event) : event,
      )

      const eVarsCopy = selectedEVars.map((eVar) =>
        typeof eVar === "object" ? eVar.name || JSON.stringify(eVar) : eVar,
      )

      const propsCopy = selectedProps.map((prop) =>
        typeof prop === "object" ? prop.name || JSON.stringify(prop) : prop,
      )

      // Save the data with the processed arrays
      onSave(namesCopy)
      if (onUpdateEvents) onUpdateEvents(eventsCopy)
      if (onUpdateEVars) onUpdateEVars(eVarsCopy)
      if (onUpdateProps) onUpdateProps(propsCopy)

      onClose()
    } catch (error) {
      console.error("Error saving popup data:", error)
    }
  }

  if (!isOpen) return null

  // The rest of the component remains the same...

  // But the TagInput component needs to be updated too - pass better handlers
  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 w-[800px] max-h-[95vh] overflow-y-auto">
        {/* Header */}
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="text-gray-500 hover:text-gray-700">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-6 w-6"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {popupType === "metrics" ? (
          /* Metrics Popup - 2 Column Layout */
          <div className="grid grid-cols-2 gap-6">
            <div className="col-span-1">
              <div className="mb-4">
                <div className="flex justify-between items-center mb-2">
                  <label className="block text-gray-700 text-sm font-semibold">Metrics:</label>
                </div>
                <EnhancedTagInput
                  tags={selectedNames}
                  setTags={(newTags) => {
                    console.log("Setting new metrics:", newTags)
                    setSelectedNames(newTags)
                  }}
                  placeholder="Type and press Enter to add metrics"
                  options={allMetrics}
                  useDropdown={true}
                  onDeleteTag={handleDeleteTag}
                  dataType="metrics"
                />
              </div>
            </div>

            <div className="col-span-1">
              <div className="mb-4">
                <div className="flex justify-between items-center mb-2">
                  <label className="block text-gray-700 text-sm font-semibold">Events:</label>
                </div>
                <EnhancedTagInput
                  tags={selectedEvents}
                  setTags={(newTags) => {
                    console.log("Setting new events:", newTags)
                    setSelectedEvents(newTags)
                  }}
                  placeholder="Type and press Enter to add events"
                  options={allEvents}
                  useDropdown={true}
                  onDeleteTag={handleDeleteTag}
                  dataType="events"
                />
              </div>
            </div>
          </div>
        ) : (
          <div>
            <div className="grid grid-cols-3 gap-4">
              <div className="col-span-1">
                <div className="mb-4">
                  <div className="flex justify-between items-center mb-2">
                    <label className="block text-gray-700 text-sm font-semibold">Dimensions:</label>
                  </div>
                  <EnhancedTagInput
                    tags={selectedNames}
                    setTags={(newTags) => {
                      console.log("Setting new dimensions:", newTags)
                      setSelectedNames(newTags)
                    }}
                    placeholder="Type and press Enter to add dimensions"
                    options={allDimensions}
                    useDropdown={true}
                    onDeleteTag={handleDeleteTag}
                    dataType="dimensions"
                  />
                </div>
              </div>

              <div className="col-span-1">
                <div className="mb-4">
                  <div className="flex justify-between items-center mb-2">
                    <label className="block text-gray-700 text-sm font-semibold">eVars:</label>
                  </div>
                  <EnhancedTagInput
                    tags={selectedEVars}
                    setTags={(newTags) => {
                      console.log("Setting new eVars:", newTags)
                      setSelectedEVars(newTags)
                    }}
                    placeholder="Type and press Enter to add eVars"
                    options={allEVars}
                    useDropdown={true}
                    onDeleteTag={handleDeleteTag}
                    dataType="eVars"
                  />
                </div>
              </div>

              <div className="col-span-1">
                <div className="mb-4">
                  <div className="flex justify-between items-center mb-2">
                    <label className="block text-gray-700 text-sm font-semibold">Props:</label>
                  </div>
                  <EnhancedTagInput
                    tags={selectedProps}
                    setTags={(newTags) => {
                      console.log("Setting new props:", newTags)
                      setSelectedProps(newTags)
                    }}
                    placeholder="Type and press Enter to add props"
                    options={allProps}
                    useDropdown={true}
                    onDeleteTag={handleDeleteTag}
                    dataType="props"
                  />
                </div>
              </div>
            </div>
          </div>
        )}

        <div className="flex justify-end space-x-2 mt-6">
          <button onClick={onClose} className="px-4 py-2 border rounded-md text-gray-700">
            Cancel
          </button>
          <button onClick={handleSave} className="px-4 py-2 bg-green-500 text-white rounded-md">
            Update
          </button>
        </div>
      </div>
    </div>
  )
}

const SearchableDropdown = ({
  value,
  onChange,
  options = [],
  selectedItems = [], // Items already selected to filter out
  placeholder = "Select option",
  allowClear = true,
  className = "",
  disabled = false
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const [searchTerm, setSearchTerm] = useState("")
  const dropdownRef = useRef(null)
  const searchInputRef = useRef(null)

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false)
        setSearchTerm("")
      }
    }

    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      setTimeout(() => {
        searchInputRef.current.focus()
      }, 100)
    }
  }, [isOpen])

  // Filter options based on search term and exclude already selected items
  const filteredOptions = options.filter((option) => {
    const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")

    // Check if already selected
    const alreadySelected = selectedItems.some(item => {
      const itemValue = typeof item === "string" ? item : (item.name || item.event_name || item.evar_name || item.property_name || "")
      return itemValue === optionValue
    })

    // Filter by search term and exclude already selected
    const matchesSearch = optionValue.toLowerCase().includes(searchTerm.toLowerCase())
    return matchesSearch && !alreadySelected && optionValue.trim() !== ""
  })

  const handleSelect = (option) => {
    const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")
    onChange(optionValue)
    setIsOpen(false)
    setSearchTerm("")
  }

  const handleClear = () => {
    onChange("")
    setIsOpen(false)
    setSearchTerm("")
  }

  const handleSearchKeyDown = (e) => {
    if (e.key === "Escape") {
      setIsOpen(false)
      setSearchTerm("")
    } else if (e.key === "Enter" && filteredOptions.length > 0) {
      e.preventDefault()
      handleSelect(filteredOptions[0])
    } else if (e.key === "ArrowDown") {
      e.preventDefault()
      // Focus first option (could be enhanced with keyboard navigation)
    }
  }

  const getDisplayValue = () => {
    if (value) return value
    return placeholder
  }

  if (disabled) {
    return (
      <div className={`px-2 py-1 text-sm border rounded bg-gray-100 text-gray-500 ${className}`}>
        {getDisplayValue()}
      </div>
    )
  }

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={`text-left px-2 py-1 text-xs border rounded focus:outline-none focus:ring-1 focus:ring-blue-500 w-full max-w-[140px] h-7 flex items-center justify-between ${className}`}
      >
        <span className={value ? "text-black truncate" : "text-gray-400 truncate"}>
          {getDisplayValue()}
        </span>
        <div className="flex items-center ml-1 flex-shrink-0">
          {value && allowClear && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                handleClear()
              }}
              className="text-gray-400 hover:text-gray-600 mr-1"
              title="Clear selection"
            >
              <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          )}
          <svg
            className={`h-3 w-3 text-gray-400 transition-transform ${isOpen ? "rotate-180" : ""}`}
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </div>
      </button>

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
            {/* Clear option */}
            {/* {value && allowClear && (
              <div
                className="px-3 py-1.5 text-xs hover:bg-gray-100 cursor-pointer border-b border-gray-50 text-red-600 font-medium"
                onClick={handleClear}
              >
                <div className="flex items-center">
                  <svg className="h-3 w-3 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                  Clear selection
                </div>
              </div>
            )} */}

            {filteredOptions.length > 0 ? (
              <>
                {filteredOptions.map((option, index) => {
                  const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")
                  return (
                    <div
                      key={`option-${index}`}
                      className="px-3 py-1.5 text-xs hover:bg-gray-100 cursor-pointer border-b border-gray-50 last:border-b-0"
                      onClick={() => handleSelect(option)}
                    >
                      <div className="font-medium truncate">{optionValue}</div>
                      {/* Show additional info if available */}
                      {typeof option === "object" && option.description && (
                        <div className="text-xs text-gray-500 mt-0.5 truncate">{option.description}</div>
                      )}
                    </div>
                  )
                })}
              </>
            ) : (
              <div className="px-3 py-2 text-xs text-gray-500 text-center">
                {searchTerm ? `No options found matching "${searchTerm}"` : "No available options"}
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
    </div>
  )
}

// Complete Updated SelectionSummary Component - REPLACE ENTIRE COMPONENT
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
  projectTitle,
  onBack,
  onUpdateSelections,
  completeData = {},
}) => {
  // State to track which cards are in edit mode
  const [editModeCards, setEditModeCards] = useState({})

  // Card-specific state for storing changes during edit mode
  const [cardData, setCardData] = useState({})

  // State for inline editing
  const [editingMetricIndex, setEditingMetricIndex] = useState(null)
  const [editingMetricValue, setEditingMetricValue] = useState("")
  const [editingDimensionIndex, setEditingDimensionIndex] = useState(null)
  const [editingDimensionValue, setEditingDimensionValue] = useState("")

  // State for adding new items
  const [addingMetric, setAddingMetric] = useState(false)
  const [newMetricValue, setNewMetricValue] = useState("")
  const [newEventValue, setNewEventValue] = useState("")
  const [addingDimension, setAddingDimension] = useState(false)
  const [newDimensionValue, setNewDimensionValue] = useState("")
  const [newEVarValue, setNewEVarValue] = useState("")
  const [newPropValue, setNewPropValue] = useState("")

  // Current card being edited
  const [currentCardId, setCurrentCardId] = useState(null)

  // Available items for dropdowns
  const [availableMetrics, setAvailableMetrics] = useState([])
  const [availableDimensions, setAvailableDimensions] = useState([])
  const [availableEvents, setAvailableEvents] = useState([])
  const [availableEVars, setAvailableEVars] = useState([])
  const [availableProps, setAvailableProps] = useState([])

  // Initialize available items for dropdowns
  useEffect(() => {
    setAvailableMetrics(metrics || [])
    setAvailableDimensions(dimensions || [])

    // Extract additional events, eVars, and props from complete data
    const allEvents = [...(events || [])]
    const allEVars = [...(eVars || [])]
    const allProps = [...(props || [])]

    // Extract from complete data
    Object.values(completeData).forEach((kpiData) => {
      // Extract events from metrics
      if (kpiData.metrics && kpiData.metrics.data) {
        kpiData.metrics.data.forEach((metric) => {
          if (metric.events && metric.events.data) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || ""
              if (eventName && !allEvents.includes(eventName)) {
                allEvents.push(eventName)
              }
            })
          }
        })
      }

      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          // Extract eVars
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || ""
              if (evarName && !allEVars.includes(evarName)) {
                allEVars.push(evarName)
              }
            })
          }

          // Extract props
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || ""
              if (propName && !allProps.includes(propName)) {
                allProps.push(propName)
              }
            })
          }
        })
      }
    })

    setAvailableEvents(allEvents)
    setAvailableEVars(allEVars)
    setAvailableProps(allProps)
  }, [metrics, dimensions, events, eVars, props, completeData])

  // Create unique cards based on actual KPI data instead of combinations
  const createUniqueCards = () => {
    const uniqueCards = []
    const processedKPIs = new Set()

    // Process each selected KPI only once
    kpis.forEach((kpi) => {
      const kpiId = kpi.kpi_id

      // Skip if we've already processed this KPI
      if (processedKPIs.has(kpiId)) {
        return
      }
      processedKPIs.add(kpiId)

      // Find the associated goal and category for this KPI
      let associatedGoal = null
      let associatedCategory = null

      // Method 1: Try to get from complete data first
      if (completeData[kpiId]) {
        const kpiCompleteData = completeData[kpiId]

        // Get goal from complete data or find matching goal
        if (kpiCompleteData.goals && kpiCompleteData.goals.data && kpiCompleteData.goals.data.length > 0) {
          const goalFromComplete = kpiCompleteData.goals.data[0]
          associatedGoal = goals.find(g => g.id === goalFromComplete.id) || goalFromComplete
        }

        // Get category from complete data
        if (kpiCompleteData.kpi_categories && kpiCompleteData.kpi_categories.data && kpiCompleteData.kpi_categories.data.length > 0) {
          associatedCategory = kpiCompleteData.kpi_categories.data[0]
        }
      }

      // Method 2: Final fallback - use first available goal/category
      if (!associatedGoal && goals.length > 0) {
        associatedGoal = goals[0]
      }
      if (!associatedCategory && categories.length > 0) {
        associatedCategory = categories[0]
      }

      // Create the card data
      const cardData = {
        id: kpiId,
        goal: associatedGoal,
        category: associatedCategory,
        kpi: kpi,
        // Get metrics and dimensions specific to this KPI
        metrics: getMetricsForKPI(kpiId),
        dimensions: getDimensionsForKPI(kpiId)
      }

      uniqueCards.push(cardData)
    })

    return uniqueCards
  }

  // Helper function to get metrics for a specific KPI
  const getMetricsForKPI = (kpiId) => {
    // First try to get from complete data
    if (completeData[kpiId] && completeData[kpiId].metrics && completeData[kpiId].metrics.data) {
      return completeData[kpiId].metrics.data.map(metric => ({
        ...metric,
        events: metric.events?.data || []
      }))
    }

    // Fallback to selected metrics that belong to this KPI
    return metrics.filter(metric => {
      // If we don't have mapping info, include all metrics
      return true
    }).map(metric => ({
      ...metric,
      events: [] // Default empty events
    }))
  }

  // Helper function to get dimensions for a specific KPI
  const getDimensionsForKPI = (kpiId) => {
    // First try to get from complete data
    if (completeData[kpiId] && completeData[kpiId].dimensions && completeData[kpiId].dimensions.data) {
      return completeData[kpiId].dimensions.data.map(dimension => ({
        ...dimension,
        evars: dimension.evars?.data || [],
        properties: dimension.properties?.data || []
      }))
    }

    // Fallback to selected dimensions that belong to this KPI
    return dimensions.filter(dimension => {
      // If we don't have mapping info, include all dimensions
      return true
    }).map(dimension => ({
      ...dimension,
      evars: [],
      properties: []
    }))
  }

  // Initialize card data using unique cards
  useEffect(() => {
    const uniqueCards = createUniqueCards()
    const initialCardData = {}

    // Default events, eVars, and props
    const defaultEvents = [...events]
    const defaultEVars = [...eVars]
    const defaultProps = [...props]

    // Add any additional items from completeData
    Object.values(completeData).forEach((kpiData) => {
      // Extract events from metrics
      if (kpiData.metrics && kpiData.metrics.data) {
        kpiData.metrics.data.forEach((metric) => {
          if (metric.events && metric.events.data) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || ""
              if (eventName && !defaultEvents.includes(eventName)) {
                defaultEvents.push(eventName)
              }
            })
          }
        })
      }

      // Extract eVars and props from dimensions
      if (kpiData.dimensions && kpiData.dimensions.data) {
        kpiData.dimensions.data.forEach((dimension) => {
          // Extract eVars
          if (dimension.evars && dimension.evars.data) {
            dimension.evars.data.forEach((evar) => {
              const evarName = evar.evar_name || evar.name || ""
              if (evarName && !defaultEVars.includes(evarName)) {
                defaultEVars.push(evarName)
              }
            })
          }

          // Extract props
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((property) => {
              const propName = property.property_name || property.name || ""
              if (propName && !defaultProps.includes(propName)) {
                defaultProps.push(propName)
              }
            })
          }
        })
      }
    })

    // Also update our available items for dropdowns
    setAvailableEvents(defaultEvents)
    setAvailableEVars(defaultEVars)
    setAvailableProps(defaultProps)

    // Process each unique card
    uniqueCards.forEach((card) => {
      const cardId = `card-${card.id}` // Use KPI ID as unique identifier

      // Extract additional data from complete data if available
      const kpiCompleteData = completeData[card.id]
      let extractedEvents = [...defaultEvents]
      let extractedEVars = [...defaultEVars]
      let extractedProps = [...defaultProps]

      if (kpiCompleteData) {
        // Extract events from metrics
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.event_name || event.name || ""
                if (eventName && !extractedEvents.includes(eventName)) {
                  extractedEvents.push(eventName)
                }
              })
            }
          })
        }

        // Extract eVars and props from dimensions
        if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
          kpiCompleteData.dimensions.data.forEach((dimension) => {
            // Extract eVars
            if (dimension.evars && dimension.evars.data) {
              dimension.evars.data.forEach((evar) => {
                const evarName = evar.name || evar.evar_name || ""
                if (evarName && !extractedEVars.includes(evarName)) {
                  extractedEVars.push(evarName)
                }
              })
            }

            // Extract props
            if (dimension.properties && dimension.properties.data) {
              dimension.properties.data.forEach((prop) => {
                const propName = prop.name || prop.property_name || ""
                if (propName && !extractedProps.includes(propName)) {
                  extractedProps.push(propName)
                }
              })
            }
          })
        }
      }

      // Store the card data
      initialCardData[cardId] = {
        metrics: card.metrics || [],
        dimensions: card.dimensions || [],
        events: extractedEvents,
        eVars: extractedEVars,
        props: extractedProps,
      }

      // Ensure all arrays exist even if empty
      if (!initialCardData[cardId].events) initialCardData[cardId].events = []
      if (!initialCardData[cardId].eVars) initialCardData[cardId].eVars = []
      if (!initialCardData[cardId].props) initialCardData[cardId].props = []
    })

    setCardData(initialCardData)
  }, [kpis, completeData, events, eVars, props])

  // Toggle edit mode for a specific card
  const toggleEditMode = (cardId) => {
    setCurrentCardId(cardId)
    setEditModeCards((prev) => ({
      ...prev,
      [cardId]: !prev[cardId],
    }))
    // Reset all editing states when toggling edit mode
    setAddingMetric(false)
    setAddingDimension(false)
    setNewMetricValue("")
    setNewEventValue("")
    setNewDimensionValue("")
    setNewEVarValue("")
    setNewPropValue("")
    setEditingMetricIndex(null)
    setEditingDimensionIndex(null)
  }

  // Update card data for a specific field
  const updateCardData = (cardId, field, value) => {
    setCardData((prev) => {
      // Make sure the card exists
      if (!prev[cardId]) {
        console.warn(`Card ID ${cardId} not found in cardData`)
        return prev
      }
      // Create updated state
      const updated = {
        ...prev,
        [cardId]: {
          ...prev[cardId],
          [field]: value,
        },
      }
      return updated
    })
  }

  // Save changes when edit mode is turned off
  const saveChanges = (cardId) => {
    // Get the current card's data
    const currentCardData = cardData[cardId]
    if (!currentCardData) return

    // Call the parent function to update the selections
    if (onUpdateSelections) {
      onUpdateSelections({
        metrics: [...(currentCardData.metrics || [])],
        dimensions: [...(currentCardData.dimensions || [])],
        events: [...(currentCardData.events || [])],
        eVars: [...(currentCardData.eVars || [])],
        props: [...(currentCardData.props || [])],
      })
    }

    // Turn off edit mode
    toggleEditMode(cardId)
  }

  // Helper functions for editing
  const startMetricEdit = (index, value) => {
    setEditingMetricIndex(index)
    setEditingMetricValue(value)
  }

  const saveMetricEdit = (index) => {
    if (!currentCardId || !editingMetricValue.trim()) {
      cancelMetricEdit()
      return
    }

    const updatedMetrics = [...cardData[currentCardId].metrics]
    if (typeof updatedMetrics[index] === "object") {
      updatedMetrics[index] = { ...updatedMetrics[index], name: editingMetricValue }
    } else {
      updatedMetrics[index] = editingMetricValue
    }

    updateCardData(currentCardId, "metrics", updatedMetrics)
    cancelMetricEdit()
  }

  const cancelMetricEdit = () => {
    setEditingMetricIndex(null)
    setEditingMetricValue("")
  }

  const startDimensionEdit = (index, value) => {
    setEditingDimensionIndex(index)
    setEditingDimensionValue(value)
  }

  const saveDimensionEdit = (index) => {
    if (!currentCardId || !editingDimensionValue.trim()) {
      cancelDimensionEdit()
      return
    }

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    if (typeof updatedDimensions[index] === "object") {
      updatedDimensions[index] = { ...updatedDimensions[index], name: editingDimensionValue }
    } else {
      updatedDimensions[index] = editingDimensionValue
    }

    updateCardData(currentCardId, "dimensions", updatedDimensions)
    cancelDimensionEdit()
  }

  const cancelDimensionEdit = () => {
    setEditingDimensionIndex(null)
    setEditingDimensionValue("")
  }

  // Update metric's event with enhanced dropdown
  const updateMetricEvent = (metricIndex, eventValue) => {
    if (!currentCardId) return

    const updatedMetrics = [...cardData[currentCardId].metrics]
    const metric = updatedMetrics[metricIndex]

    if (!metric.events) {
      metric.events = []
    }

    // Clear existing events and set the new one, or clear if empty
    metric.events = eventValue ? [{ name: eventValue, is_custom: false }] : []
    updateCardData(currentCardId, "metrics", updatedMetrics)
  }

  // Update dimension's eVar with enhanced dropdown
  const updateDimensionEVar = (dimensionIndex, eVarValue) => {
    if (!currentCardId) return

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]

    if (!dimension.evars) {
      dimension.evars = []
    }

    // Clear existing evars and set the new one, or clear if empty
    dimension.evars = eVarValue ? [{ name: eVarValue, is_custom: false }] : []
    updateCardData(currentCardId, "dimensions", updatedDimensions)
  }

  // Update dimension's prop with enhanced dropdown
  const updateDimensionProp = (dimensionIndex, propValue) => {
    if (!currentCardId) return

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]

    if (!dimension.properties) {
      dimension.properties = []
    }

    // Clear existing props and set the new one, or clear if empty
    dimension.properties = propValue ? [{ name: propValue, is_custom: false }] : []
    updateCardData(currentCardId, "dimensions", updatedDimensions)
  }

  // Functions for adding new items - simplified without custom input
  const addNewMetric = () => {
    if (!currentCardId || !newMetricValue.trim() || !newEventValue.trim()) {
      return
    }

    const newMetric = {
      name: newMetricValue,
      is_custom: true,
      events: [{ name: newEventValue, is_custom: false }]
    }
    const updatedMetrics = [...cardData[currentCardId].metrics, newMetric]

    updateCardData(currentCardId, "metrics", updatedMetrics)
    setAddingMetric(false)
    setNewMetricValue("")
    setNewEventValue("")
  }

  const addNewDimension = () => {
    if (!currentCardId || !newDimensionValue.trim() || !newEVarValue.trim() || !newPropValue.trim()) {
      return
    }

    const newDimension = {
      name: newDimensionValue,
      is_custom: true,
      evars: [{ name: newEVarValue, is_custom: false }],
      properties: [{ name: newPropValue, is_custom: false }]
    }
    const updatedDimensions = [...cardData[currentCardId].dimensions, newDimension]

    updateCardData(currentCardId, "dimensions", updatedDimensions)
    setAddingDimension(false)
    setNewDimensionValue("")
    setNewEVarValue("")
    setNewPropValue("")
  }

  const getDisplayName = (item) => {
    if (!item) return ""
    return typeof item === "string"
      ? item
      : item.name || item.metric_name || item.dimension_name || JSON.stringify(item)
  }

  // Helper function to get the current event for a metric
  const getCurrentEvent = (metric) => {
    if (metric.events && Array.isArray(metric.events) && metric.events.length > 0) {
      return metric.events[0].name || metric.events[0].event_name || ""
    }
    return ""
  }

  // Helper function to get the current eVar for a dimension
  const getCurrentEVar = (dimension) => {
    if (dimension.evars && Array.isArray(dimension.evars) && dimension.evars.length > 0) {
      return dimension.evars[0].name || dimension.evars[0].evar_name || ""
    }
    return ""
  }

  // Helper function to get the current prop for a dimension
  const getCurrentProp = (dimension) => {
    if (dimension.properties && Array.isArray(dimension.properties) && dimension.properties.length > 0) {
      return dimension.properties[0].name || dimension.properties[0].property_name || ""
    }
    return ""
  }

  // Render unique cards instead of nested loops
  const renderCards = () => {
    const uniqueCards = createUniqueCards()

    if (uniqueCards.length === 0) {
      return (
        <div className="text-center py-8">
          <p className="text-gray-500">No KPI selected</p>
        </div>
      )
    }

    return uniqueCards.map((card) => {
      const cardId = `card-${card.id}`
      const isEditing = editModeCards[cardId] || false
      const cardMetrics = cardData[cardId]?.metrics || []
      const cardDimensions = cardData[cardId]?.dimensions || []

      return (
        <div key={cardId} className="bg-white border border-gray-200 rounded-md p-4 mb-4">
          <div className="grid grid-cols-[40%,20%,20%,20%] gap-4 mb-4 border-b pb-4">
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
              <p className="text-black text-sm ml-1">
                {card.goal?.name || card.goal?.goal_name || 'No goal assigned'}
              </p>
            </div>
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">KPI Category:</h3>
              <p className="text-black text-sm ml-1">
                {card.category?.kpi_category_name || card.category?.name || 'No category assigned'}
              </p>
            </div>
            <div className="flex">
              <h3 className="font-semibold text-gray-700 text-sm">KPI:</h3>
              <p className="text-black text-sm ml-1">
                {card.kpi?.kpi_name || card.kpi?.name || 'No KPI name'}
              </p>
            </div>
            {/* <div className="flex flex-col items-end self-start mr-12 space-y-2">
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
            </div> */}
          </div>

          {/* Metrics and Events Section */}
          <div className="flex gap-8">
            <div className="flex flex-col w-[40%] border-r pr-4">
              <div className="mb-4 pl-[20px]">
                <div className="grid grid-cols-[40%,50%] items-start gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1 ml-[-20px]">Metrics:</h4>
                  </div>
                  <div className="flex justify-between items-center">
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">Events:</h4>
                  </div>

                  {cardMetrics.length > 0 ? (
                    cardMetrics.map((metric, index) => (
                      <React.Fragment key={metric.metric_id || `metric-${index}`}>
                        {/* Metric column */}
                        <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                          {isEditing && editingMetricIndex === index ? (
                            <div className="flex items-center w-full pr-2">
                              <input
                                type="text"
                                value={editingMetricValue}
                                onChange={(e) => setEditingMetricValue(e.target.value)}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') saveMetricEdit(index);
                                  if (e.key === 'Escape') cancelMetricEdit();
                                }}
                                className="border rounded px-1 py-0.5 text-xs flex-1 min-w-0"
                                autoFocus
                              />
                            </div>
                          ) : (
                            <span className="text-xs">{getDisplayName(metric)}</span>
                          )}
                        </div>

                        {/* Events column */}
                        {/* Events column */}
                        <div className="flex items-center  w-full">
                          {isEditing && editingMetricIndex === index ? (
                            <div className="flex items-center w-full gap-1">
                              <div className="flex-1 min-w-0">
                                <SearchableDropdown
                                  value={getCurrentEvent(metric)}
                                  onChange={(value) => updateMetricEvent(index, value)}
                                  options={availableEvents}
                                  selectedItems={cardMetrics.flatMap(m => m.events || []).map(e => e.name || e.event_name || "")}
                                  placeholder="Select event"
                                  allowClear={true}
                                  className="w-full text-xs"
                                />
                              </div>
                              <div className="flex items-center gap-0.5 flex-shrink-0">
                                <button
                                  onClick={() => saveMetricEdit(index)}
                                  className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                                  title="Save"
                                >
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                  </svg>
                                </button>
                                <button
                                  onClick={cancelMetricEdit}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Cancel"
                                >
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div className="flex items-center justify-between w-full">
                              <div className="flex flex-wrap gap-1 flex-1 min-w-0">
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
                                  <span className="text-gray-400 text-xs italic">No event</span>
                                )}
                              </div>
                              {isEditing && (
                                <button
                                  onClick={() => startMetricEdit(index, getDisplayName(metric))}
                                  className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0 p-1 rounded hover:bg-blue-50"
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
                              )}
                            </div>
                          )}
                        </div>
                      </React.Fragment>
                    ))
                  ) : (
                    <React.Fragment>
                      <div>
                        <p className="text-gray-500 text-sm italic">No metrics selected</p>
                      </div>
                      <div>
                        <p className="text-gray-500 text-sm italic">No events added</p>
                      </div>
                    </React.Fragment>
                  )}

                  {/* Add new metric row */}
                  {isEditing && (
                    <>
                      {addingMetric ? (
                        <>
                          <div className="text-sm">
                            <input
                              type="text"
                              value={newMetricValue}
                              onChange={(e) => setNewMetricValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' && newMetricValue.trim() && newEventValue.trim()) addNewMetric();
                                if (e.key === 'Escape') {
                                  setAddingMetric(false);
                                  setNewMetricValue("");
                                  setNewEventValue("");
                                }
                              }}
                              placeholder="Enter metric name*"
                              className="border rounded px-2 py-1 text-sm w-full"
                              autoFocus
                            />
                          </div>
                          <div className="text-sm flex items-center">
                            <SearchableDropdown
                              value={newEventValue}
                              onChange={(value) => setNewEventValue(value)}
                              options={availableEvents}
                              selectedItems={cardMetrics.flatMap(m => m.events || []).map(e => e.name || e.event_name || "")}
                              placeholder="Select event"
                              allowClear={false}
                              className="w-[180px] mr-2"
                            />
                            <button
                              onClick={addNewMetric}
                              disabled={!newMetricValue.trim() || !newEventValue.trim()}
                              className={`${newMetricValue.trim() && newEventValue.trim()
                                ? 'text-green-500 hover:text-green-700'
                                : 'text-gray-300 cursor-not-allowed'
                                } mr-1`}
                              title="Save"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                              </svg>
                            </button>
                            <button
                              onClick={() => {
                                setAddingMetric(false);
                                setNewMetricValue("");
                                setNewEventValue("");
                              }}
                              className="text-red-500 hover:text-red-700"
                              title="Cancel"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                              </svg>
                            </button>
                          </div>
                        </>
                      ) : (
                        <div className="col-span-2 mt-2">
                          {/* <button
                            onClick={() => setAddingMetric(true)}
                            className="text-blue-600 hover:text-blue-800 text-sm flex items-center"
                          >
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                            </svg>
                            Add Metric
                          </button> */}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>

            {/* Dimensions, eVars, and Props Section */}
            <div className="flex flex-col w-[60%]">
              <div className="mb-4 pl-[20px]">
                <div className="grid grid-cols-[30%,28%,28%] items-start gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1 ml-[-20px]">Dimensions:</h4>
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">eVars:</h4>
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-gray-700 mb-1">Props:</h4>
                  </div>

                  {cardDimensions.length > 0 ? (
                    cardDimensions.map((dimension, index) => (
                      <React.Fragment key={dimension.dimension_id || `dimension-${index}`}>
                        {/* Dimension column */}
                        <div className="text-xs list-item list-disc flex justify-between items-center min-h-[24px]">
                          {isEditing && editingDimensionIndex === index ? (
                            <div className="flex items-center w-full pr-2">
                              <input
                                type="text"
                                value={editingDimensionValue}
                                onChange={(e) => setEditingDimensionValue(e.target.value)}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') saveDimensionEdit(index);
                                  if (e.key === 'Escape') cancelDimensionEdit();
                                }}
                                className="border rounded px-1 py-0.5 text-xs flex-1 min-w-0"
                                autoFocus
                              />
                            </div>
                          ) : (
                            <span className="text-xs">{getDisplayName(dimension)}</span>
                          )}
                        </div>

                        {/* eVars column */}
                        {/* eVars column */}
                        <div className="flex items-center  w-full">
                          {isEditing && editingDimensionIndex === index ? (
                            <div className="flex items-center w-full gap-1">
                              <div className="flex-1 min-w-0">
                                <SearchableDropdown
                                  value={getCurrentEVar(dimension)}
                                  onChange={(value) => updateDimensionEVar(index, value)}
                                  options={availableEVars}
                                  selectedItems={cardDimensions.flatMap(d => d.evars || []).map(e => e.name || e.evar_name || "")}
                                  placeholder="Select eVar"
                                  allowClear={true}
                                  className="w-full text-xs"
                                />
                              </div>
                            </div>
                          ) : (
                            <div className="flex items-center justify-between w-full">
                              <div className="flex flex-wrap gap-1 flex-1 min-w-0">
                                {dimension.evars && dimension.evars.length > 0 ? (
                                  dimension.evars.map((eVar, eVarIndex) => (
                                    <div
                                      key={`evar-${eVarIndex}`}
                                      className="bg-gray-100 rounded px-1.5 py-0.5 text-xs"
                                    >
                                      {eVar.name || eVar.evar_name || eVar}
                                    </div>
                                  ))
                                ) : (
                                  <span className="text-gray-400 text-xs italic">No eVar</span>
                                )}
                              </div>
                            </div>
                          )}
                        </div>

                        {/* Props column */}
                        <div className="flex items-center  w-full">
                          {isEditing && editingDimensionIndex === index ? (
                            <div className="flex items-center w-full gap-1">
                              <div className="flex-1 min-w-0">
                                <SearchableDropdown
                                  value={getCurrentProp(dimension)}
                                  onChange={(value) => updateDimensionProp(index, value)}
                                  options={availableProps}
                                  selectedItems={cardDimensions.flatMap(d => d.properties || []).map(p => p.name || p.property_name || "")}
                                  placeholder="Select prop"
                                  allowClear={true}
                                  className="w-full text-xs"
                                />
                              </div>
                              <div className="flex items-center gap-0.5 flex-shrink-0">
                                <button
                                  onClick={() => saveDimensionEdit(index)}
                                  className="text-green-500 hover:text-green-700 p-1 rounded hover:bg-green-50"
                                  title="Save"
                                >
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                  </svg>
                                </button>
                                <button
                                  onClick={cancelDimensionEdit}
                                  className="text-red-500 hover:text-red-700 p-1 rounded hover:bg-red-50"
                                  title="Cancel"
                                >
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                  </svg>
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div className="flex items-center justify-between w-full">
                              <div className="flex flex-wrap gap-1 flex-1 min-w-0">
                                {dimension.properties && dimension.properties.length > 0 ? (
                                  dimension.properties.map((prop, propIndex) => (
                                    <div
                                      key={`prop-${propIndex}`}
                                      className="bg-gray-100 rounded px-1.5 py-0.5 text-xs"
                                    >
                                      {prop.name || prop.property_name || prop}
                                    </div>
                                  ))
                                ) : (
                                  <span className="text-gray-400 text-xs italic">No prop</span>
                                )}
                              </div>
                              {isEditing && (
                                <button
                                  onClick={() => startDimensionEdit(index, getDisplayName(dimension))}
                                  className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0 p-1 rounded hover:bg-blue-50"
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
                              )}
                            </div>
                          )}
                        </div>
                      </React.Fragment>
                    ))
                  ) : (
                    <React.Fragment>
                      <div>
                        <p className="text-gray-500 text-sm italic">No dimensions selected</p>
                      </div>
                      <div>
                        <p className="text-gray-500 text-sm italic">No eVars added</p>
                      </div>
                      <div>
                        <p className="text-gray-500 text-sm italic">No props added</p>
                      </div>
                    </React.Fragment>
                  )}

                  {/* Add new dimension row */}
                  {isEditing && (
                    <>
                      {addingDimension ? (
                        <>
                          <div className="text-sm">
                            <input
                              type="text"
                              value={newDimensionValue}
                              onChange={(e) => setNewDimensionValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' && newDimensionValue.trim() && newEVarValue.trim() && newPropValue.trim()) addNewDimension();
                                if (e.key === 'Escape') {
                                  setAddingDimension(false);
                                  setNewDimensionValue("");
                                  setNewEVarValue("");
                                  setNewPropValue("");
                                }
                              }}
                              placeholder="Enter dimension*"
                              className="border rounded px-2 py-1 text-sm w-full"
                              autoFocus
                            />
                          </div>
                          <div className="text-sm">
                            <SearchableDropdown
                              value={newEVarValue}
                              onChange={(value) => setNewEVarValue(value)}
                              options={availableEVars}
                              selectedItems={cardDimensions.flatMap(d => d.evars || []).map(e => e.name || e.evar_name || "")}
                              placeholder="Select eVar"
                              allowClear={false}
                              className="w-full"
                            />
                          </div>
                          <div className="text-sm flex items-center">
                            <SearchableDropdown
                              value={newPropValue}
                              onChange={(value) => setNewPropValue(value)}
                              options={availableProps}
                              selectedItems={cardDimensions.flatMap(d => d.properties || []).map(p => p.name || p.property_name || "")}
                              placeholder="Select prop"
                              allowClear={false}
                              className="w-[140px] mr-2"
                            />
                            <button
                              onClick={addNewDimension}
                              disabled={!newDimensionValue.trim() || !newEVarValue.trim() || !newPropValue.trim()}
                              className={`${newDimensionValue.trim() && newEVarValue.trim() && newPropValue.trim()
                                ? 'text-green-500 hover:text-green-700'
                                : 'text-gray-300 cursor-not-allowed'
                                } mr-1`}
                              title="Save"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                              </svg>
                            </button>
                            <button
                              onClick={() => {
                                setAddingDimension(false);
                                setNewDimensionValue("");
                                setNewEVarValue("");
                                setNewPropValue("");
                              }}
                              className="text-red-500 hover:text-red-700"
                              title="Cancel"
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                              </svg>
                            </button>
                          </div>
                        </>
                      ) : (
                        <div className="col-span-3 mt-2">
                          {/* <button
                            onClick={() => setAddingDimension(true)}
                            className="text-blue-600 hover:text-blue-800 text-sm flex items-center"
                          >
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                            </svg>
                            Add Dimension
                          </button> */}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )
    })
  }

  const isAnyCardEditing = Object.values(editModeCards).some(isEditing => isEditing)

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-4">
        {/* Left side: Back button and title */}
        <div className="flex items-center">
          <button onClick={onBack} className="mr-4 text-gray-500 hover:text-gray-700">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
              <path
                fillRule="evenodd"
                d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z"
                clipRule="evenodd"
              />
            </svg>
          </button>
          <div>
            <h1 className="text-2xl font-bold">{projectTitle || "Project Dashboard"}</h1>
            <p className="text-gray-600">Selection Summary</p>
          </div>
        </div>

        {/* Right side: Save All and Download XDR buttons */}
        <div className="flex space-x-2">
          <button
            onClick={onSaveAll}
            disabled={isSaving || isAnyCardEditing}
            className={`px-4 py-2 rounded-md ${isSaving || isAnyCardEditing
              ? "bg-gray-400 text-gray-600 cursor-not-allowed"
              : "bg-green-600 text-white hover:bg-green-700"
              }`}
          >
            {isSaving ? "Saving..." : "Save All"}
          </button>

          <button
            onClick={onExport}
            disabled={isExporting || isAnyCardEditing}
            className={`px-4 py-2 rounded-md ${isExporting || isAnyCardEditing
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
    </div>
  )
}

const SearchableSelect = ({
  value,
  onChange,
  options = [],
  placeholder,
  className = "",
  selectedItems = [], // Items already selected to filter out
  customOptionValue = "custom",
  onCustomSelect = null
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const [searchTerm, setSearchTerm] = useState("")
  const dropdownRef = useRef(null)
  const searchInputRef = useRef(null)

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false)
        setSearchTerm("")
      }
    }

    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      setTimeout(() => {
        searchInputRef.current.focus()
      }, 100)
    }
  }, [isOpen])

  // Filter options based on search term and exclude already selected items
  const filteredOptions = options.filter((option) => {
    const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")

    // Check if already selected
    const alreadySelected = selectedItems.some(item => {
      if (typeof item === "string") return item === optionValue
      return item.name === optionValue || item.event_name === optionValue || item.evar_name === optionValue || item.property_name === optionValue
    })

    // Filter by search term and exclude already selected
    const matchesSearch = optionValue.toLowerCase().includes(searchTerm.toLowerCase())
    return matchesSearch && !alreadySelected
  })

  const handleSelect = (option) => {
    const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")

    if (optionValue === customOptionValue) {
      if (onCustomSelect) {
        onCustomSelect()
      }
    } else {
      onChange(optionValue)
    }

    setIsOpen(false)
    setSearchTerm("")
  }

  const handleSearchKeyDown = (e) => {
    if (e.key === "Escape") {
      setIsOpen(false)
      setSearchTerm("")
    } else if (e.key === "Enter" && filteredOptions.length > 0) {
      e.preventDefault()
      handleSelect(filteredOptions[0])
    }
  }

  const getDisplayValue = () => {
    if (value) return value
    return placeholder || "Select option"
  }

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className={`text-left px-2 py-1 text-sm border rounded focus:outline-none focus:ring-2 focus:ring-blue-500 ${className}`}
      >
        <div className="flex justify-between items-center">
          <span className={value ? "text-black" : "text-gray-400"}>
            {getDisplayValue()}
          </span>
          <svg
            className={`h-4 w-4 text-gray-400 transition-transform ${isOpen ? "rotate-180" : ""}`}
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </div>
      </button>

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
                className="w-full p-[5px] text-xs border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
              <svg
                className="absolute right-3 top-1.5 h-4 w-4 text-gray-400"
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
                  const optionValue = typeof option === "string" ? option : (option.name || option.event_name || option.evar_name || option.property_name || "")
                  return (
                    <div
                      key={`option-${index}`}
                      className="px-4 py-2 text-sm hover:bg-gray-100 cursor-pointer border-b border-gray-50 last:border-b-0"
                      onClick={() => handleSelect(option)}
                    >
                      <div className="font-medium">{optionValue}</div>
                      {/* Show additional info if available */}
                      {typeof option === "object" && option.description && (
                        <div className="text-xs text-gray-500 mt-1 truncate">{option.description}</div>
                      )}
                    </div>
                  )
                })}
                {/* Custom option */}
                {/* <div
                  className="px-4 py-2 text-sm hover:bg-gray-100 cursor-pointer border-t border-gray-200 text-blue-600 font-medium"
                  onClick={() => handleSelect(customOptionValue)}
                >
                  + Custom option
                </div> */}
              </>
            ) : (
              <div className="px-4 py-3 text-xs text-gray-500 text-center">
                {searchTerm ? `No options found matching "${searchTerm}"` : "No available options"}
              </div>
            )}
          </div>

          {/* Show count of filtered results */}
          {filteredOptions.length > 0 && (
            <div className="px-4 py-2 text-xs text-gray-500 bg-gray-50 border-t">
              {filteredOptions.length} options available
              {searchTerm && ` (filtered from ${options.length})`}
            </div>
          )}
        </div>
      )}
    </div>
  )
}


const useToast = () => {
  const [toasts, setToasts] = useState([])

  const addToast = useCallback((message, type = 'error', duration = 4000) => {
    const id = Date.now() + Math.random()
    const toast = { id, message, type, duration }

    setToasts(prev => [...prev, toast])

    // Auto remove toast after duration
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, duration)
  }, [])

  const removeToast = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  return { toasts, addToast, removeToast }
}

const ToastContainer = ({ toasts, removeToast }) => {
  return (
    <div className="fixed top-4 right-4 z-50 space-y-2">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`
            transform transition-all duration-300 ease-in-out
            animate-slideInFromTop
            max-w-md p-2 rounded-lg shadow-lg border-l-4
            ${toast.type === 'error'
              ? 'bg-red-50 border-red-400 text-red-800'
              : toast.type === 'warning'
                ? 'bg-yellow-50 border-yellow-400 text-yellow-800'
                : toast.type === 'success'
                  ? 'bg-green-50 border-green-400 text-green-800'
                  : 'bg-blue-50 border-blue-400 text-blue-800'
            }
          `}
        >
          <div className="flex items-center ">
            <div className="flex-shrink-0">
              {toast.type === 'error' && (
                <svg className="h-5 w-5 text-red-400" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
              )}
              {toast.type === 'warning' && (
                <svg className="h-5 w-5 text-yellow-400" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                </svg>
              )}
              {toast.type === 'success' && (
                <svg className="h-5 w-5 text-green-400" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                </svg>
              )}
            </div>
            <div className="ml-3 flex-1">
              <p className="text-sm font-medium">{toast.message}</p>
            </div>
            <div className="ml-4 flex-shrink-0">
              <button
                onClick={() => removeToast(toast.id)}
                className={`inline-flex rounded-md p-1.5 focus:outline-none focus:ring-2 focus:ring-offset-2
                  ${toast.type === 'error'
                    ? 'text-red-500 hover:bg-red-100 focus:ring-red-600'
                    : toast.type === 'warning'
                      ? 'text-yellow-500 hover:bg-yellow-100 focus:ring-yellow-600'
                      : toast.type === 'success'
                        ? 'text-green-500 hover:bg-green-100 focus:ring-green-600'
                        : 'text-blue-500 hover:bg-blue-100 focus:ring-blue-600'
                  }
                `}
              >
                <svg className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                </svg>
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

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
`
const validateSelections = (selectedGoals, selectedCategories, selectedKPIs, selectedMetrics, selectedDimensions) => {
  const errors = []

  if (selectedGoals.length === 0) {
    errors.push("Please select at least one Goal")
  }

  if (selectedGoals.length > 0 && selectedCategories.length === 0) {
    errors.push("Please select at least one KPI Category")
  }

  if (selectedCategories.length > 0 && selectedKPIs.length === 0) {
    errors.push("Please select at least one KPI")
  }

  if (selectedKPIs.length > 0 && selectedMetrics.length === 0) {
    errors.push("Please select at least one Metric")
  }

  if (selectedKPIs.length > 0 && selectedDimensions.length === 0) {
    errors.push("Please select at least one Dimension")
  }

  return errors
}

const ProjectDetailsScreen = () => {
  const { projectId } = useParams({ from: projectDetailsRoute.id })
  const navigate = useNavigate()

  // State for API data
  const [goals, setGoals] = useState([])
  const [kpiCategories, setKpiCategories] = useState([])
  const [kpis, setKpis] = useState([])
  const [metrics, setMetrics] = useState([])
  const [dimensions, setDimensions] = useState([])

  // State for selections (without localStorage persistence)
  const [selectedGoals, setSelectedGoals] = useState([])
  const [selectedCategories, setSelectedCategories] = useState([])
  const [selectedKPIs, setSelectedKPIs] = useState([])
  const [selectedMetrics, setSelectedMetrics] = useState([])
  const [selectedDimensions, setSelectedDimensions] = useState([])
  const [selectedEvents, setSelectedEvents] = useState([])
  const [selectedEVars, setSelectedEVars] = useState([])
  const [selectedProps, setSelectedProps] = useState([])

  // Track which goal each KPI category, KPI, etc. belongs to for consistent coloring
  const [goalColorMap, setGoalColorMap] = useState({})
  const [categoryGoalMap, setCategoryGoalMap] = useState({})
  const [kpiCategoryMap, setKpiCategoryMap] = useState({})
  const [metricKpiMap, setMetricKpiMap] = useState({})
  const [dimensionKpiMap, setDimensionKpiMap] = useState({})

  // Complete KPI data for summary view
  const [completeKpiData, setCompleteKpiData] = useState({})

  // Loading states
  const [isLoadingGoals, setIsLoadingGoals] = useState(false)
  const [isLoadingCategories, setIsLoadingCategories] = useState(false)
  const [isLoadingKpis, setIsLoadingKpis] = useState(false)
  const [isLoadingMetricsAndDimensions, setIsLoadingMetricsAndDimensions] = useState(false)
  const [isLoadingCompleteDetails, setIsLoadingCompleteDetails] = useState(false)

  // Export state
  const [isExporting, setIsExporting] = useState(false)
  // Show summary state
  const [showSummary, setShowSummary] = useState(false)

  const { toasts, addToast, removeToast } = useToast()

  const [relationshipDataCache, setRelationshipDataCache] = useState({})
  const [isSaving, setIsSaving] = useState(false)

  // Fetch project data
  const { data: projects = [], isLoading: isLoadingProjects } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  })

  const project = projects.find((p) => p.id?.toString() === projectId)

  const areAllKPIsSelected = () => {
    return kpis.length > 0 && selectedKPIs.length === kpis.length
  }

  // Fetch goals on component mount
  useEffect(() => {
    const loadGoals = async () => {
      setIsLoadingGoals(true)
      try {
        const fetchedGoals = await fetchGoals()
        setGoals(fetchedGoals)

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
        ]

        // Initialize color map for goals with rotating colors
        const colorMap = {}
        fetchedGoals.forEach((goal, index) => {
          // Use modulo to cycle through the colors for unlimited goals
          const colorIndex = index % colorClasses.length
          colorMap[goal.id] = colorClasses[colorIndex]
        })

        setGoalColorMap(colorMap)
      } catch (error) {
        console.error("Error fetching goals:", error)
      }
      setIsLoadingGoals(false)
    }
    loadGoals()
  }, [])

  // Fetch KPI categories when goals are selected
  // Inside the loadKpiCategories function
  useEffect(() => {
    const loadKpiCategories = async () => {
      // Ensure selectedGoals is an array before proceeding
      if (!selectedGoals || !Array.isArray(selectedGoals) || selectedGoals.length === 0) {
        setKpiCategories([])
        setCategoryGoalMap({})
        return
      }

      setIsLoadingCategories(true)

      try {
        // Extract goal IDs from selected goals with safe access
        const goalIds = selectedGoals
          .filter(goal => goal && goal.id) // Ensure goal exists and has an id
          .map(goal => goal.id)

        console.log('Loading categories for goals:', goalIds)

        if (goalIds.length > 0) {
          // Make single API call with all goal IDs
          const result = await fetchKpiCategoriesByGoal(goalIds)

          // Check if result has the expected structure
          if (result && result.categories && result.categoryGoalMap) {
            console.log('Received categories:', result.categories)
            console.log('Received mapping:', result.categoryGoalMap)

            setKpiCategories(result.categories)
            setCategoryGoalMap(result.categoryGoalMap)
          } else {
            // If the old format is returned (just an array), handle it
            if (Array.isArray(result)) {
              setKpiCategories(result)
              // Create a basic mapping if needed
              const mapping = {}
              result.forEach(category => {
                if (category.kpi_category_id) {
                  mapping[category.kpi_category_id] = goalIds[0] // Fallback to first goal
                }
              })
              setCategoryGoalMap(mapping)
            } else {
              console.error('Unexpected result format:', result)
              setKpiCategories([])
              setCategoryGoalMap({})
            }
          }
        }
      } catch (error) {
        console.error("Error fetching KPI categories:", error)
        setKpiCategories([])
        setCategoryGoalMap({})
      }

      setIsLoadingCategories(false)
    }

    loadKpiCategories()
  }, [selectedGoals])

  // Updated useEffect for fetching KPIs when categories are selected
  useEffect(() => {
    const loadKpis = async () => {
      if (!selectedCategories.length || !selectedGoals.length) {
        setKpis([])
        return
      }

      setIsLoadingKpis(true)
      const kpiToCategoryMap = {}

      try {
        // Extract category IDs from selected categories
        const categoryIds = selectedCategories.map(category => category.kpi_category_id).filter(id => id)

        // Extract goal IDs from selected goals
        const goalIds = selectedGoals.map(goal => goal.id).filter(id => id)

        if (categoryIds.length > 0 && goalIds.length > 0) {
          // Use the new endpoint structure
          const fetchedKpis = await fetchKpisByCategory(categoryIds, goalIds)

          console.log('Fetched KPIs:', fetchedKpis)

          // Transform the response to match our expected format
          const transformedKpis = fetchedKpis.map(kpi => ({
            kpi_id: kpi.kpi_id,
            kpi_name: kpi.kpi_name,
            is_active: kpi.is_kpi_active,
            kpi_category_id: kpi.kpi_category_id,
            kpi_goal_id: kpi.kpi_goal_id
          }))

          // Map each KPI to its parent category
          transformedKpis.forEach((kpi) => {
            if (kpi.kpi_category_id) {
              kpiToCategoryMap[kpi.kpi_id] = kpi.kpi_category_id
            }
          })

          setKpis(transformedKpis)
          setKpiCategoryMap(kpiToCategoryMap)
        }
      } catch (error) {
        console.error("Error fetching KPIs:", error)
        setKpis([])
      }

      setIsLoadingKpis(false)
    }

    loadKpis()
  }, [selectedCategories, selectedGoals])

  const clearStoredSelections = () => {
    try {
      const keysToRemove = [
        "selectedGoals",
        "selectedCategories",
        "selectedKPIs",
        "selectedMetrics",
        "selectedDimensions",
        "selectedEvents",
        "selectedEVars",
        "selectedProps",
        "completeKpiData"
      ]

      keysToRemove.forEach(key => {
        localStorage.removeItem(key)
      })

      console.log("All stored selections cleared from localStorage")

      // Reset all selections
      setSelectedGoals([])
      setSelectedCategories([])
      setSelectedKPIs([])
      setSelectedMetrics([])
      setSelectedDimensions([])
      setSelectedEvents([])
      setSelectedEVars([])
      setSelectedProps([])
      setCompleteKpiData({})
    } catch (error) {
      console.error("Error clearing localStorage:", error)
    }
  }

  // ADD this useEffect to clear localStorage on page reload
  useEffect(() => {
    const clearStoredSelectionsOnReload = () => {
      try {
        localStorage.removeItem("selectedGoals")
        localStorage.removeItem("selectedCategories")
        localStorage.removeItem("selectedKPIs")

        localStorage.removeItem("selectedMetrics")
        localStorage.removeItem("selectedDimensions")
        localStorage.removeItem("selectedEvents")
        localStorage.removeItem("selectedEVars")
        localStorage.removeItem("selectedProps")
        localStorage.removeItem("completeKpiData")

        console.log("All stored selections cleared from localStorage on page load")
      } catch (error) {
        console.error("Error clearing localStorage on reload:", error)
      }
    }
    clearStoredSelectionsOnReload()
  }, [])


  // ADD this new function
  const processRelationshipData = (relationshipsData, selectedKPIs) => {
    const processedData = {}

    selectedKPIs.forEach(kpi => {
      const kpiId = kpi.kpi_id

      // Build structure compatible with existing SelectionSummary component
      processedData[kpiId] = {
        kpi_name: kpi.kpi_name,
        kpi_id: kpiId,
        metrics: {
          data: relationshipsData.metrics
            .filter(m => m.kpi_id === kpiId)
            .map(metric => ({
              ...metric,
              name: metric.metric_name,
              events: {
                data: metric.events.map(event => ({
                  ...event,
                  event_name: event.name,
                  name: event.name
                }))
              }
            }))
        },
        dimensions: {
          data: relationshipsData.dimensions
            .filter(d => d.kpi_id === kpiId)
            .map(dimension => ({
              ...dimension,
              name: dimension.dimension_name,
              evars: {
                data: dimension.evars.map(evar => ({
                  ...evar,
                  evar_name: evar.name,
                  name: evar.name
                }))
              },
              properties: {
                data: dimension.properties.map(prop => ({
                  ...prop,
                  property_name: prop.name,
                  name: prop.name
                }))
              }
            }))
        }
      }
    })

    return processedData
  }

  // Updated useEffect for fetching metrics and dimensions when KPIs are selected
  // MODIFY the useEffect where you process relationshipsData
  useEffect(() => {
    const loadMetricsAndDimensions = async () => {
      if (!selectedKPIs.length) {
        setMetrics([])
        setDimensions([])
        return
      }

      setIsLoadingMetricsAndDimensions(true)
      const metricToKpiMap = {}
      const dimensionToKpiMap = {}

      try {
        const kpiIds = selectedKPIs.map(kpi => kpi.kpi_id).filter(id => id)

        if (kpiIds.length > 0) {
          const relationshipsData = await fetchKpiRelationships(kpiIds)

          // Store the raw relationship data
          setRelationshipDataCache(relationshipsData)

          // Process and cache the complete data structure FIRST
          const processedCompleteData = processRelationshipData(relationshipsData, selectedKPIs)
          setCompleteKpiData(processedCompleteData)

          // Extract ALL available events, eVars, and props from complete relationship data
          const { allEvents, allEVars, allProps } = extractAllItemsFromRelationships(relationshipsData)

          // Process metrics and dimensions (existing code)
          if (relationshipsData.metrics && relationshipsData.metrics.length > 0) {
            relationshipsData.metrics.forEach(metric => {
              if (metric.kpi_id) {
                metricToKpiMap[metric.metric_id] = metric.kpi_id
              }
            })
            setMetrics(relationshipsData.metrics)
            setSelectedMetrics(relationshipsData.metrics)
          } else {
            setMetrics([])
            setSelectedMetrics([])
          }

          if (relationshipsData.dimensions && relationshipsData.dimensions.length > 0) {
            relationshipsData.dimensions.forEach(dimension => {
              if (dimension.kpi_id) {
                dimensionToKpiMap[dimension.dimension_id] = dimension.kpi_id
              }
            })
            setDimensions(relationshipsData.dimensions)
            setSelectedDimensions(relationshipsData.dimensions)
          } else {
            setDimensions([])
            setSelectedDimensions([])
          }

          setMetricKpiMap(metricToKpiMap)
          setDimensionKpiMap(dimensionToKpiMap)

          // Update the event, evar, and prop states with ALL available items
          setSelectedEvents(allEvents)
          setSelectedEVars(allEVars)
          setSelectedProps(allProps)
        }
      } catch (error) {
        console.error("Error fetching metrics and dimensions:", error)
        setMetrics([])
        setDimensions([])
        setSelectedMetrics([])
        setSelectedDimensions([])
      }

      setIsLoadingMetricsAndDimensions(false)
    }

    loadMetricsAndDimensions()
  }, [selectedKPIs])

  // Extract events, eVars, and props from complete details


  // Fetch complete details for all selected KPIs


  // Get background color class based on the goal
  const getLeftBorderClass = (itemId, itemType) => {
    let goalId

    // Determine the parent goal based on the item type
    if (itemType === "goal") {
      goalId = itemId
      console.log(`Goal ${itemId} - Direct goal`)
    } else if (itemType === "category") {
      goalId = categoryGoalMap[itemId]
      console.log(`Category ${itemId} mapped to goal ${goalId}, colorMap:`, goalColorMap)
    } else if (itemType === "kpi") {
      const categoryId = kpiCategoryMap[itemId]
      goalId = categoryGoalMap[categoryId]
      console.log(`KPI ${itemId} -> Category ${categoryId} -> Goal ${goalId}`)
    } else if (itemType === "metric") {
      const kpiId = metricKpiMap[itemId]
      if (kpiId) {
        const categoryId = kpiCategoryMap[kpiId]
        goalId = categoryGoalMap[categoryId]
      }
    } else if (itemType === "dimension") {
      const kpiId = dimensionKpiMap[itemId]
      if (kpiId) {
        const categoryId = kpiCategoryMap[kpiId]
        goalId = categoryGoalMap[categoryId]
      }
    }

    // If we found a valid goalId and it has a color in the map
    if (goalId && goalColorMap[goalId]) {
      // Get the color class
      const colorName = goalColorMap[goalId]
      console.log(`Goal ${goalId} has color: ${colorName}`)

      // Use a switch statement to return hardcoded Tailwind classes
      switch (colorName) {
        case "blue":
          return "border-l-4 border-blue-500 bg-blue-50 pl-2"
        case "indigo":
          return "border-l-4 border-indigo-500 bg-indigo-50 pl-2"
        case "purple":
          return "border-l-4 border-purple-500 bg-purple-50 pl-2"
        case "pink":
          return "border-l-4 border-pink-500 bg-pink-50 pl-2"
        case "rose":
          return "border-l-4 border-rose-500 bg-rose-50 pl-2"
        case "orange":
          return "border-l-4 border-orange-500 bg-orange-50 pl-2"
        case "amber":
          return "border-l-4 border-amber-500 bg-amber-50 pl-2"
        case "yellow":
          return "border-l-4 border-yellow-500 bg-yellow-50 pl-2"
        case "lime":
          return "border-l-4 border-lime-500 bg-lime-50 pl-2"
        case "green":
          return "border-l-4 border-green-500 bg-green-50 pl-2"
        case "emerald":
          return "border-l-4 border-emerald-500 bg-emerald-50 pl-2"
        case "teal":
          return "border-l-4 border-teal-500 bg-teal-50 pl-2"
        case "cyan":
          return "border-l-4 border-cyan-500 bg-cyan-50 pl-2"
        case "sky":
          return "border-l-4 border-sky-500 bg-sky-50 pl-2"
        case "violet":
          return "border-l-4 border-violet-500 bg-violet-50 pl-2"
        default:
          return "border-l-4 border-gray-500 bg-gray-50 pl-2" // Fallback color
      }
    }

    console.log(`No color found for ${itemType} ${itemId} (goal: ${goalId})`)
    return "border-l-4 border-transparent pl-2" // Default border
  }

  // Toggle goal selection
  const handleGoalToggle = (goal) => {
    const goalColor = goalColorMap[goal.id]
    console.log(`Goal "${goal.name}" clicked - Color: ${goalColor}`)

    let newSelectedGoals

    // Check if we're unchecking
    const isUnchecking = selectedGoals.some((g) => g.id === goal.id)

    if (isUnchecking) {
      // Remove this goal
      newSelectedGoals = selectedGoals.filter((g) => g.id !== goal.id)

      // Find categories that belong to this goal and filter them out
      const categoriesToRemove = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id]
        return categoryGoalId === goal.id
      })

      const categoryIdsToRemove = categoriesToRemove.map(c => c.kpi_category_id)

      // Remove categories
      const newSelectedCategories = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id]
        return categoryGoalId !== goal.id
      })

      // Find KPIs that belong to the removed categories
      const kpisToRemove = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id]
        return categoryIdsToRemove.includes(categoryId)
      })

      const kpiIdsToRemove = kpisToRemove.map(k => k.kpi_id)

      // Remove KPIs
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id]
        return !categoryIdsToRemove.includes(categoryId)
      })

      // Remove metrics that belong to removed KPIs
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id]
        return !kpiIdsToRemove.includes(kpiId)
      })

      // Remove dimensions that belong to removed KPIs
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id]
        return !kpiIdsToRemove.includes(kpiId)
      })

      // Clear events, eVars, and props related to removed items
      const newSelectedEvents = []
      const newSelectedEVars = []
      const newSelectedProps = []

      // Update all states
      setSelectedCategories(newSelectedCategories)
      setSelectedKPIs(newSelectedKPIs)
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)
      setSelectedEvents(newSelectedEvents)
      setSelectedEVars(newSelectedEVars)
      setSelectedProps(newSelectedProps)

      // Clear from localStorage
      try {
        localStorage.setItem("selectedCategories", JSON.stringify(newSelectedCategories))
        localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs))
      } catch (error) {
        console.error("Error updating localStorage:", error)
      }
    } else {
      // Just add this goal to selection
      newSelectedGoals = [...selectedGoals, goal]
    }

    // Update goals selection
    setSelectedGoals(newSelectedGoals)

    // Store selected goals in localStorage
    try {
      localStorage.setItem("selectedGoals", JSON.stringify(newSelectedGoals))
      console.log("Goals saved to localStorage:", newSelectedGoals)
    } catch (error) {
      console.error("Error storing goals in localStorage:", error)
    }
  }

  // Store metrics in localStorage
  useEffect(() => {
    if (selectedMetrics.length > 0) {
      try {
        localStorage.setItem("selectedMetrics", JSON.stringify(selectedMetrics))
        console.log("Metrics saved to localStorage:", selectedMetrics)
      } catch (error) {
        console.error("Error storing metrics in localStorage:", error)
      }
    }
  }, [selectedMetrics])

  // Store dimensions in localStorage
  useEffect(() => {
    if (selectedDimensions.length > 0) {
      try {
        localStorage.setItem("selectedDimensions", JSON.stringify(selectedDimensions))
        console.log("Dimensions saved to localStorage:", selectedDimensions)
      } catch (error) {
        console.error("Error storing dimensions in localStorage:", error)
      }
    }
  }, [selectedDimensions])

  // Store events in localStorage
  useEffect(() => {
    if (selectedEvents.length > 0) {
      try {
        localStorage.setItem("selectedEvents", JSON.stringify(selectedEvents))
        console.log("Events saved to localStorage:", selectedEvents)
      } catch (error) {
        console.error("Error storing events in localStorage:", error)
      }
    }
  }, [selectedEvents])

  // Store eVars in localStorage
  useEffect(() => {
    if (selectedEVars.length > 0) {
      try {
        localStorage.setItem("selectedEVars", JSON.stringify(selectedEVars))
        console.log("EVars saved to localStorage:", selectedEVars)
      } catch (error) {
        console.error("Error storing eVars in localStorage:", error)
      }
    }
  }, [selectedEVars])

  // Store props in localStorage
  useEffect(() => {
    if (selectedProps.length > 0) {
      try {
        localStorage.setItem("selectedProps", JSON.stringify(selectedProps))
        console.log("Props saved to localStorage:", selectedProps)
      } catch (error) {
        console.error("Error storing props in localStorage:", error)
      }
    }
  }, [selectedProps])

  // Store complete KPI data in localStorage
  useEffect(() => {
    if (Object.keys(completeKpiData).length > 0) {
      try {
        localStorage.setItem("completeKpiData", JSON.stringify(completeKpiData))
        console.log("Complete KPI data saved to localStorage")
      } catch (error) {
        console.error("Error storing complete KPI data in localStorage:", error)
      }
    }
  }, [completeKpiData])

  // Load stored data on component mount
  useEffect(() => {
    const loadStoredData = () => {
      try {
        // Load stored metrics
        const storedMetrics = localStorage.getItem("selectedMetrics")
        if (storedMetrics) {
          const parsedMetrics = JSON.parse(storedMetrics)
          if (validateStoredData("metrics", parsedMetrics, ["metric_id", "metric_name"])) {
            setSelectedMetrics(parsedMetrics)
            setMetrics(parsedMetrics)
          }
        }

        // Load stored dimensions
        const storedDimensions = localStorage.getItem("selectedDimensions")
        if (storedDimensions) {
          const parsedDimensions = JSON.parse(storedDimensions)
          if (validateStoredData("dimensions", parsedDimensions, ["dimension_id", "dimension_name"])) {
            setSelectedDimensions(parsedDimensions)
            setDimensions(parsedDimensions)
          }
        }

        // Load stored events
        const storedEvents = localStorage.getItem("selectedEvents")
        if (storedEvents) {
          const parsedEvents = JSON.parse(storedEvents)
          setSelectedEvents(parsedEvents)
        }

        // Load stored eVars
        const storedEVars = localStorage.getItem("selectedEVars")
        if (storedEVars) {
          const parsedEVars = JSON.parse(storedEVars)
          setSelectedEVars(parsedEVars)
        }

        // Load stored props
        const storedProps = localStorage.getItem("selectedProps")
        if (storedProps) {
          const parsedProps = JSON.parse(storedProps)
          setSelectedProps(parsedProps)
        }

        // Load stored complete KPI data
        const storedCompleteData = localStorage.getItem("completeKpiData")
        if (storedCompleteData) {
          const parsedCompleteData = JSON.parse(storedCompleteData)
          setCompleteKpiData(parsedCompleteData)
        }

        // Load stored mapping data
        const storedCategoryGoalMap = localStorage.getItem("categoryGoalMap")
        if (storedCategoryGoalMap) {
          const parsedCategoryGoalMap = JSON.parse(storedCategoryGoalMap)
          setCategoryGoalMap(parsedCategoryGoalMap)
        }

        const storedKpiCategoryMap = localStorage.getItem("kpiCategoryMap")
        if (storedKpiCategoryMap) {
          const parsedKpiCategoryMap = JSON.parse(storedKpiCategoryMap)
          setKpiCategoryMap(parsedKpiCategoryMap)
        }

        const storedMetricKpiMap = localStorage.getItem("metricKpiMap")
        if (storedMetricKpiMap) {
          const parsedMetricKpiMap = JSON.parse(storedMetricKpiMap)
          setMetricKpiMap(parsedMetricKpiMap)
        }

        const storedDimensionKpiMap = localStorage.getItem("dimensionKpiMap")
        if (storedDimensionKpiMap) {
          const parsedDimensionKpiMap = JSON.parse(storedDimensionKpiMap)
          setDimensionKpiMap(parsedDimensionKpiMap)
        }

      } catch (error) {
        console.error("Error loading stored data:", error)
      }
    }

    loadStoredData()
  }, [])

  const handleSaveAll = async () => {
    setIsSaving(true)

    try {
      // Get data from localStorage instead of state
      const getStoredData = (key, fallback = []) => {
        try {
          const stored = localStorage.getItem(key)
          return stored ? JSON.parse(stored) : fallback
        } catch (error) {
          console.error(`Error getting ${key} from localStorage:`, error)
          return fallback
        }
      }

      // Retrieve all data from localStorage
      const storedGoals = getStoredData("selectedGoals", selectedGoals)
      const storedCategories = getStoredData("selectedCategories", selectedCategories)
      const storedKPIs = getStoredData("selectedKPIs", selectedKPIs)
      const storedMetrics = getStoredData("selectedMetrics", selectedMetrics)
      const storedDimensions = getStoredData("selectedDimensions", selectedDimensions)
      const storedEvents = getStoredData("selectedEvents", selectedEvents)
      const storedEVars = getStoredData("selectedEVars", selectedEVars)
      const storedProps = getStoredData("selectedProps", selectedProps)
      const storedCompleteData = getStoredData("completeKpiData", completeKpiData)

      console.log('Using stored data for save:', {
        goals: storedGoals,
        categories: storedCategories,
        kpis: storedKPIs,
        metrics: storedMetrics,
        dimensions: storedDimensions,
        events: storedEvents,
        evars: storedEVars,
        props: storedProps
      })

      // Build the complete details structure using localStorage data
      const completeDetailsData = {
        project_title: project?.title || "",
        goals: storedGoals.map(goal => ({
          goal_id: goal.id,
          goal_name: goal.name || goal.goal_name || "",
          kpi_categories: storedCategories
            .filter(category => {
              // Only include categories that belong to this goal
              const categoryGoalId = categoryGoalMap[category.kpi_category_id]
              return categoryGoalId === goal.id
            })
            .map(category => ({
              kpi_category_id: category.kpi_category_id,
              kpi_category_name: category.kpi_category_name,
              kpis: storedKPIs
                .filter(kpi => {
                  // Only include KPIs that belong to this category
                  const kpiCategoryId = kpiCategoryMap[kpi.kpi_id]
                  return kpiCategoryId === category.kpi_category_id
                })
                .map(kpi => ({
                  kpi_id: kpi.kpi_id,
                  kpi_name: kpi.kpi_name,
                  metrics: storedMetrics
                    .filter(metric => {
                      // Only include metrics that belong to this KPI
                      const metricKpiId = metricKpiMap[metric.metric_id]
                      return metricKpiId === kpi.kpi_id
                    })
                    .map(metric => {
                      // Get events from the metric's events array
                      let metricEvents = []

                      if (metric.events && Array.isArray(metric.events)) {
                        metricEvents = metric.events.map(event => ({
                          event_id: event.id || event.event_id || null,
                          event_name: event.name || event.event_name || ""
                        }))
                      }

                      return {
                        metric_id: metric.metric_id,
                        metric_name: metric.metric_name,
                        events: metricEvents
                      }
                    }),
                  dimensions: storedDimensions
                    .filter(dimension => {
                      // Only include dimensions that belong to this KPI
                      const dimensionKpiId = dimensionKpiMap[dimension.dimension_id]
                      return dimensionKpiId === kpi.kpi_id
                    })
                    .map(dimension => {
                      // Get eVars and props
                      let dimensionEvars = []
                      let dimensionProps = []

                      // Check if dimension has evars array
                      if (dimension.evars && Array.isArray(dimension.evars)) {
                        dimensionEvars = dimension.evars.map(evar => ({
                          evar_id: evar.id || evar.evar_id || null,
                          evar_name: evar.name || evar.evar_name || ""
                        }))
                      }

                      // Check if dimension has properties array
                      if (dimension.properties && Array.isArray(dimension.properties)) {
                        dimensionProps = dimension.properties.map(property => ({
                          property_id: property.id || property.property_id || null,
                          property_name: property.name || property.property_name || ""
                        }))
                      }

                      return {
                        dimension_id: dimension.dimension_id,
                        dimension_name: dimension.dimension_name,
                        evars: dimensionEvars,
                        properties: dimensionProps
                      }
                    })
                }))
            }))
        }))
      }

      console.log('Saving complete details from localStorage:', JSON.stringify(completeDetailsData, null, 2))

      // Make the API call
      const response = await saveProjectCompleteDetails(projectId, completeDetailsData)

      console.log('Save response:', response)

      // Show success message
      addToast(
        `Project details saved successfully!`,
        'success',
        3000
      )

    } catch (error) {
      console.error("Error saving project details:", error)
      addToast(
        `Failed to save project details: ${error.message}`,
        'error',
        5000
      )
    } finally {
      setIsSaving(false)
    }
  }

  // Load stored KPI categories from localStorage on component mount
  useEffect(() => {
    const loadStoredCategories = () => {
      try {
        const storedCategories = localStorage.getItem("selectedCategories")
        if (storedCategories) {
          const parsedCategories = JSON.parse(storedCategories)
          console.log("Loaded categories from localStorage:", parsedCategories)
          setSelectedCategories(parsedCategories)
        }
      } catch (error) {
        console.error("Error loading categories from localStorage:", error)
        // Clear corrupted data
        localStorage.removeItem("selectedCategories")
      }
    }

    loadStoredCategories()
  }, [])

  // Load stored KPIs from localStorage on component mount
  useEffect(() => {
    const loadStoredKPIs = () => {
      try {
        const storedKPIs = localStorage.getItem("selectedKPIs")
        if (storedKPIs) {
          const parsedKPIs = JSON.parse(storedKPIs)
          console.log("Loaded KPIs from localStorage:", parsedKPIs)
          setSelectedKPIs(parsedKPIs)
        }
      } catch (error) {
        console.error("Error loading KPIs from localStorage:", error)
        // Clear corrupted data
        localStorage.removeItem("selectedKPIs")
      }
    }

    loadStoredKPIs()
  }, [])

  // Updated handleCategoryToggle function with localStorage persistence
  const handleCategoryToggle = (category) => {
    let newSelectedCategories

    // Check if we're unchecking
    const isUnchecking = selectedCategories.some((c) => c.kpi_category_id === category.kpi_category_id)

    if (isUnchecking) {
      // Remove this category
      newSelectedCategories = selectedCategories.filter((c) => c.kpi_category_id !== category.kpi_category_id)

      // Find KPIs that belong to this category
      const kpisToRemove = selectedKPIs.filter((kpi) => {
        return kpiCategoryMap[kpi.kpi_id] === category.kpi_category_id
      })

      const kpiIdsToRemove = kpisToRemove.map(k => k.kpi_id)

      // Remove KPIs
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        return kpiCategoryMap[kpi.kpi_id] !== category.kpi_category_id
      })

      // Remove metrics that belong to removed KPIs
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id]
        return !kpiIdsToRemove.includes(kpiId)
      })

      // Remove dimensions that belong to removed KPIs
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id]
        return !kpiIdsToRemove.includes(kpiId)
      })

      // Clear events, eVars, and props if no KPIs remain
      const newSelectedEvents = newSelectedKPIs.length > 0 ? selectedEvents : []
      const newSelectedEVars = newSelectedKPIs.length > 0 ? selectedEVars : []
      const newSelectedProps = newSelectedKPIs.length > 0 ? selectedProps : []

      // Update all states
      setSelectedKPIs(newSelectedKPIs)
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)
      setSelectedEvents(newSelectedEvents)
      setSelectedEVars(newSelectedEVars)
      setSelectedProps(newSelectedProps)

      // Store updated KPIs in localStorage
      try {
        localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs))
        console.log("Updated KPIs saved to localStorage:", newSelectedKPIs)
      } catch (error) {
        console.error("Error storing KPIs in localStorage:", error)
      }
    } else {
      // Just add this category to selection
      newSelectedCategories = [...selectedCategories, category]
    }

    // Update categories selection
    setSelectedCategories(newSelectedCategories)

    // Store selected categories in localStorage
    try {
      localStorage.setItem("selectedCategories", JSON.stringify(newSelectedCategories))
      console.log("Categories saved to localStorage:", newSelectedCategories)
    } catch (error) {
      console.error("Error storing categories in localStorage:", error)
    }
  }

  // Updated handleKPIToggle function with localStorage persistence
  const handleKPIToggle = (kpi) => {
    let newSelectedKPIs

    // Check if we're unchecking
    const isUnchecking = selectedKPIs.some((k) => k.kpi_id === kpi.kpi_id)

    if (isUnchecking) {
      // Remove this KPI
      newSelectedKPIs = selectedKPIs.filter((k) => k.kpi_id !== kpi.kpi_id)

      // Remove metrics that belong to this KPI
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        return metricKpiMap[metric.metric_id] !== kpi.kpi_id
      })

      // Remove dimensions that belong to this KPI
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        return dimensionKpiMap[dimension.dimension_id] !== kpi.kpi_id
      })

      // Update metric and dimension states
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)

      // Clear events, eVars, and props if no KPIs remain
      if (newSelectedKPIs.length === 0) {
        setSelectedEvents([])
        setSelectedEVars([])
        setSelectedProps([])
      }
    } else {
      // Just add this KPI to selection
      newSelectedKPIs = [...selectedKPIs, kpi]
    }

    // Update KPIs selection
    setSelectedKPIs(newSelectedKPIs)

    // Store selected KPIs in localStorage
    try {
      localStorage.setItem("selectedKPIs", JSON.stringify(newSelectedKPIs))
      console.log("KPIs saved to localStorage:", newSelectedKPIs)
    } catch (error) {
      console.error("Error storing KPIs in localStorage:", error)
    }
  }


  const hasRequiredDataInStorage = () => {
    return checkCanShowSummary()
  }
  // Optional: Add localStorage data validation
  const validateStoredData = (key, data, requiredFields = []) => {
    try {
      if (!Array.isArray(data)) {
        console.warn(`Invalid ${key} data in localStorage: not an array`)
        return false
      }

      // Check if required fields exist in each item
      for (const item of data) {
        for (const field of requiredFields) {
          if (!item.hasOwnProperty(field)) {
            console.warn(`Invalid ${key} data in localStorage: missing ${field}`)
            return false
          }
        }
      }

      return true
    } catch (error) {
      console.error(`Error validating ${key} data:`, error)
      return false
    }
  }

  // Enhanced loading functions with validation (replace the basic ones above)
  useEffect(() => {
    const loadStoredCategoriesWithValidation = () => {
      try {
        const storedCategories = localStorage.getItem("selectedCategories")
        if (storedCategories) {
          const parsedCategories = JSON.parse(storedCategories)

          // Validate the data structure
          if (validateStoredData("categories", parsedCategories, ["kpi_category_id", "kpi_category_name"])) {
            console.log("Loaded valid categories from localStorage:", parsedCategories)
            setSelectedCategories(parsedCategories)
          } else {
            console.warn("Invalid categories data found, clearing localStorage")
            localStorage.removeItem("selectedCategories")
          }
        }
      } catch (error) {
        console.error("Error loading categories from localStorage:", error)
        localStorage.removeItem("selectedCategories")
      }
    }

    loadStoredCategoriesWithValidation()
  }, [])

  useEffect(() => {
    const loadStoredKPIsWithValidation = () => {
      try {
        const storedKPIs = localStorage.getItem("selectedKPIs")
        if (storedKPIs) {
          const parsedKPIs = JSON.parse(storedKPIs)

          // Validate the data structure
          if (validateStoredData("KPIs", parsedKPIs, ["kpi_id", "kpi_name"])) {
            console.log("Loaded valid KPIs from localStorage:", parsedKPIs)
            setSelectedKPIs(parsedKPIs)
          } else {
            console.warn("Invalid KPIs data found, clearing localStorage")
            localStorage.removeItem("selectedKPIs")
          }
        }
      } catch (error) {
        console.error("Error loading KPIs from localStorage:", error)
        localStorage.removeItem("selectedKPIs")
      }
    }

    loadStoredKPIsWithValidation()
  }, [])

  // Toggle metric selection
  const handleMetricToggle = (metric) => {
    let newSelectedMetrics
    if (selectedMetrics.some((m) => m.metric_id === metric.metric_id)) {
      newSelectedMetrics = selectedMetrics.filter((m) => m.metric_id !== metric.metric_id)
    } else {
      newSelectedMetrics = [...selectedMetrics, metric]
    }
    setSelectedMetrics(newSelectedMetrics)
  }

  // Toggle dimension selection
  const handleDimensionToggle = (dimension) => {
    let newSelectedDimensions
    if (selectedDimensions.some((d) => d.dimension_id === dimension.dimension_id)) {
      newSelectedDimensions = selectedDimensions.filter((d) => d.dimension_id !== dimension.dimension_id)
    } else {
      newSelectedDimensions = [...selectedDimensions, dimension]
    }
    setSelectedDimensions(newSelectedDimensions)
  }

  // Update selections from summary view
  const handleUpdateSelections = (updates) => {
    if (updates.metrics) {
      setSelectedMetrics(updates.metrics)
    }
    if (updates.dimensions) {
      setSelectedDimensions(updates.dimensions)
    }
    if (updates.events) {
      setSelectedEvents(updates.events)
    }
    if (updates.eVars) {
      setSelectedEVars(updates.eVars)
    }
    if (updates.props) {
      setSelectedProps(updates.props)
    }
  }

  function getFieldDisplayName(fieldName, context = '') {
    // Completely dynamic field name generation based on context and patterns

    // Clean and format the field name
    let displayName = fieldName
      // Handle camelCase
      .replace(/([a-z])([A-Z])/g, '$1 $2')
      // Handle numbers
      .replace(/([a-zA-Z])(\d)/g, '$1 $2')
      .replace(/(\d)([a-zA-Z])/g, '$1 $2')
      // Handle underscores and dashes
      .replace(/[_-]/g, ' ')
      // Clean up multiple spaces
      .replace(/\s+/g, ' ')
      .trim();

    // Convert to proper title case
    displayName = displayName
      .toLowerCase()
      .split(' ')
      .map(word => {
        // Handle common abbreviations that should stay uppercase
        const upperWords = ['id', 'url', 'api', 'ui', 'ux', 'css', 'html', 'js'];
        if (upperWords.includes(word.toLowerCase())) {
          return word.toUpperCase();
        }
        return word.charAt(0).toUpperCase() + word.slice(1);
      })
      .join(' ');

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

    paths.forEach(path => {
      if (typeof path !== 'string' || !path.trim()) return;

      const parts = path.split('.');
      let current = result;
      const pathContext = contextInfo?.context || '';

      // Build nested structure
      parts.forEach((part, index) => {
        const isLast = index === parts.length - 1;

        if (isLast) {
          // Use enhanced dynamic formatting with context
          const displayName = getFieldDisplayName(part, pathContext);
          current[part] = `<${displayName}>`;
        } else {
          // For intermediate parts, create nested objects if they don't exist
          if (!current[part] || typeof current[part] !== 'object') {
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
      // Insert space before uppercase letters
      .replace(/([a-z])([A-Z])/g, '$1 $2')
      // Handle numbers
      .replace(/([a-zA-Z])(\d)/g, '$1 $2')
      .replace(/(\d)([a-zA-Z])/g, '$1 $2')
      // Handle acronyms and abbreviations
      .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
      // Clean up multiple spaces
      .replace(/\s+/g, ' ')
      .trim();

    // Convert to Title Case
    formatted = formatted
      .split(' ')
      .map(word => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
      .join(' ');

    return formatted;
  }

  function formatObjectForDatalayer(obj, indent = 1) {
    const lines = [];
    const indentStr = '    '.repeat(indent);
    const entries = Object.entries(obj);

    entries.forEach(([key, value], index) => {
      const isLast = index === entries.length - 1;
      const comma = isLast ? '' : ',';

      if (typeof value === 'object' && value !== null && !Array.isArray(value)) {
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
      this.project = project
      this.selectedKPIs = selectedKPIs
      this.completeKpiData = completeKpiData
    }

    async generateDocument() {
      const children = []

      // Title
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "Adobe Analytics Tech Spec",
              bold: true,
              size: 48,
              color: "000000"
            })
          ],
          alignment: "center",
          spacing: { after: 400 }
        })
      )

      // Project Title
      if (this.project?.title) {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: this.project.title,
                bold: true,
                size: 36,
                color: "000000"
              })
            ],
            alignment: "center",
            spacing: { after: 200 }
          })
        )
      }

      // Underline
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "_".repeat(80),
              color: "000000"
            })
          ],
          alignment: "center",
          spacing: { after: 600 }
        })
      )

      // Implementation details sections
      const implementationSections = this.generateImplementationSections()
      children.push(...implementationSections)

      const doc = new Document({
        sections: [{
          properties: {},
          children: children
        }]
      })

      return await Packer.toBlob(doc)
    }

    // Generate implementation sections dynamically from API data
    generateImplementationSections() {
      const sections = []

      // Build a comprehensive data structure from the API response
      const eventImplementations = new Map()

      // First, collect all events and their details
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (!kpiId || !this.completeKpiData[kpiId]) continue

        const kpiCompleteData = this.completeKpiData[kpiId]

        // Process metrics and their events
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || ""
                const whereWhenToSet = event.tech_spec_trigger || ""
                const description = event.description || ""

                if (eventName && whereWhenToSet) {
                  if (!eventImplementations.has(whereWhenToSet)) {
                    eventImplementations.set(whereWhenToSet, {
                      eventName: eventName,
                      description: description,
                      metricName: metric.name || "",
                      techSpecDimension: event.tech_spec_dimension || "",
                      dimensions: new Map()
                    })
                  }
                }
              })
            }
          })
        }
      }

      // Create dynamic order based on API response
      const createDynamicOrderMap = () => {
        const orderMap = {}
        let orderIndex = 1

        // First, collect all unique event types from the API response in their natural order
        const uniqueEventTypes = new Map()

        for (const kpi of this.selectedKPIs) {
          const kpiId = kpi.kpi_id
          if (!kpiId || !this.completeKpiData[kpiId]) continue

          const kpiCompleteData = this.completeKpiData[kpiId]

          if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
            kpiCompleteData.metrics.data.forEach((metric, metricIndex) => {
              if (metric.events && metric.events.data) {
                metric.events.data.forEach((event, eventIndex) => {
                  const whereWhenToSet = event.tech_spec_trigger || ""
                  if (whereWhenToSet && !uniqueEventTypes.has(whereWhenToSet)) {
                    // Store with metric and event indices to maintain order
                    uniqueEventTypes.set(whereWhenToSet, {
                      metricOrder: metricIndex,
                      eventOrder: eventIndex,
                      eventId: event.id || 0
                    })
                  }
                })
              }
            })
          }
        }

        // Sort by metric order first, then by event order
        const sortedEventTypes = Array.from(uniqueEventTypes.entries())
          .sort((a, b) => {
            const aOrder = a[1]
            const bOrder = b[1]

            // First sort by metric order
            if (aOrder.metricOrder !== bOrder.metricOrder) {
              return aOrder.metricOrder - bOrder.metricOrder
            }

            // Then by event order within the same metric
            if (aOrder.eventOrder !== bOrder.eventOrder) {
              return aOrder.eventOrder - bOrder.eventOrder
            }

            // Finally by event ID as a fallback
            return aOrder.eventId - bOrder.eventId
          })

        // Assign order numbers
        sortedEventTypes.forEach(([eventType, _]) => {
          orderMap[eventType] = orderIndex++
        })

        console.log('Dynamic order map created:', orderMap)
        return orderMap
      }

      const dynamicOrderMap = createDynamicOrderMap()

      // Sort implementations using the dynamic order
      const sortedImplementations = Array.from(eventImplementations.entries()).sort((a, b) => {
        const orderA = dynamicOrderMap[a[0]] || 99
        const orderB = dynamicOrderMap[b[0]] || 99
        console.log(`Sorting: "${a[0]}" (${orderA}) vs "${b[0]}" (${orderB})`)
        return orderA - orderB
      })

      // Generate sections with dynamic numbering
      let sectionNumber = 1

      sortedImplementations.forEach(([whereWhenToSet, implementation]) => {
        // Section Title with number
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `${sectionNumber}. ${whereWhenToSet}`,
                bold: true,
                size: 24,
                color: "000000"
              })
            ],
            spacing: { before: 300, after: 200 }
          })
        )

        // Add s.pageName line with description
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `s.pageName = <"${implementation.description}">`,
                size: 22,
                font: "Courier New"
              })
            ],
            spacing: { after: 100 }
          })
        )

        // Event line
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `s.events = "${implementation.eventName}";`,
                size: 22,
                font: "Courier New"
              })
            ],
            spacing: { after: 100 }
          })
        )

        // ✅ FIXED: Get dimensions for this specific event
        const dimensionsToInclude = this.getDimensionsForEvent(
          implementation.eventName,
          implementation.metricName,
          implementation.techSpecDimension
        )

        // Add dimension lines
        dimensionsToInclude.forEach((dimensionName, evarName) => {
          sections.push(
            new Paragraph({
              children: [
                new TextRun({
                  text: `s.${evarName} = "<${dimensionName}>";`,
                  size: 22,
                  font: "Courier New"
                })
              ],
              spacing: { after: 100 }
            })
          )
        })

        // Add spacing between sections
        sections.push(
          new Paragraph({
            children: [new TextRun({ text: "", size: 12 })],
            spacing: { after: 200 }
          })
        )

        sectionNumber++
      })

      return sections
    }

    // Analyze patterns to determine event-dimension relationships
    analyzeEventDimensionPatterns() {
      const patterns = new Map()

      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (!kpiId || !this.completeKpiData[kpiId]) continue

        const kpiCompleteData = this.completeKpiData[kpiId]

        // Look for patterns in the tech_spec_dimension field
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || ""
                const techSpecDimension = event.tech_spec_dimension || ""

                if (eventName && techSpecDimension) {
                  if (!patterns.has(eventName)) {
                    patterns.set(eventName, new Set())
                  }
                  // Extract eVar references from tech_spec_dimension
                  const evarMatches = techSpecDimension.match(/eVar\d+/g)
                  if (evarMatches) {
                    evarMatches.forEach(evar => patterns.get(eventName).add(evar))
                  }
                }
              })
            }
          })
        }
      }

      return patterns
    }

    // Determine which dimensions to include for a specific event
    getDimensionsForEvent(eventName, metricName, techSpecDimension) {
      const dimensionsToInclude = new Map()

      console.log(`\n=== Processing Event: ${eventName} ===`)
      console.log(`Metric: ${metricName}`)
      console.log(`Tech Spec Dimension: ${techSpecDimension}`)

      // ✅ Extract all available dimensions from API response
      const allAvailableDimensions = this.getAllDimensionsFromAPI()

      console.log(`Found ${allAvailableDimensions.length} total dimensions:`)
      allAvailableDimensions.forEach(dim => {
        console.log(`  - ${dim.evarName} -> ${dim.dimensionName} (${dim.context})`)
      })

      // ✅ Get common dimensions (Form Name, Form Category, Application Status)
      const commonDimensions = this.getCommonDimensions(allAvailableDimensions)

      console.log(`\nCommon dimensions found: ${commonDimensions.length}`)
      commonDimensions.forEach(dim => {
        console.log(`  - Adding: ${dim.evarName} -> ${dim.dimensionName}`)
        dimensionsToInclude.set(dim.evarName, dim.dimensionName)
      })

      // ✅ Handle special cases based on metric names
      const metricLower = metricName.toLowerCase()

      // Handle abandonment cases - should add eVar44 first
      if (metricLower.includes('abandonment') || metricLower.includes('field abandonment')) {
        console.log(`\nProcessing abandonment event...`)
        const abandonmentEVar = this.findEVarByContext(allAvailableDimensions, [
          'abandonment', 'step progress', 'form progress', 'field abandonment'
        ])

        if (abandonmentEVar) {
          console.log(`Found abandonment eVar: ${abandonmentEVar.evarName} -> ${abandonmentEVar.dimensionName}`)
          // Create new map with abandonment eVar first
          const temp = new Map([[abandonmentEVar.evarName, abandonmentEVar.dimensionName]])
          // Add existing common dimensions after abandonment eVar
          dimensionsToInclude.forEach((value, key) => {
            if (key !== abandonmentEVar.evarName) { // Avoid duplicates
              temp.set(key, value)
            }
          })
          console.log(`Returning abandonment-first dimensions:`, Array.from(temp.entries()))
          return temp
        }
      }

      // Handle validation error cases - should add eVar47 first
      if (metricLower.includes('validation error') || metricLower.includes('error')) {
        console.log(`\nProcessing validation error event...`)
        const errorEVar = this.findEVarByContext(allAvailableDimensions, [
          'validation error', 'error', 'sign-up mode', 'signup mode'
        ])

        if (errorEVar) {
          console.log(`Found error eVar: ${errorEVar.evarName} -> ${errorEVar.dimensionName}`)
          // Create new map with error eVar first
          const temp = new Map([[errorEVar.evarName, errorEVar.dimensionName]])
          // Add existing common dimensions after error eVar
          dimensionsToInclude.forEach((value, key) => {
            if (key !== errorEVar.evarName) { // Avoid duplicates
              temp.set(key, value)
            }
          })
          console.log(`Returning error-first dimensions:`, Array.from(temp.entries()))
          return temp
        }
      }

      // ✅ Add any additional eVars found in tech_spec_dimension
      const evarMatches = (techSpecDimension || "").match(/eVar\d+/g) || []
      console.log(`\nFound eVar matches in tech_spec_dimension: ${evarMatches}`)

      evarMatches.forEach(evarName => {
        const matchingEVar = allAvailableDimensions.find(item => item.evarName === evarName)
        if (matchingEVar && !dimensionsToInclude.has(evarName)) {
          console.log(`Adding tech spec eVar: ${evarName} -> ${matchingEVar.dimensionName}`)
          dimensionsToInclude.set(evarName, matchingEVar.dimensionName)
        }
      })

      console.log(`\nFinal dimensions to include:`, Array.from(dimensionsToInclude.entries()))
      return dimensionsToInclude
    }

    // ✅ Helper function: Extract all dimensions from API response
    getAllDimensionsFromAPI() {
      const allDimensions = []

      console.log(`\n=== Extracting dimensions from API ===`)
      console.log(`Processing ${Object.keys(this.completeKpiData).length} KPIs...`)

      Object.values(this.completeKpiData).forEach((kpiData, kpiIndex) => {
        console.log(`\nKPI ${kpiIndex + 1}:`, kpiData.kpi_name || 'Unknown')

        if (kpiData.dimensions?.data) {
          console.log(`  Found ${kpiData.dimensions.data.length} dimensions`)

          kpiData.dimensions.data.forEach((dimension, dimIndex) => {
            const dimensionName = dimension.name || dimension.dimension_name || ''
            console.log(`    Dimension ${dimIndex + 1}: ${dimensionName}`)

            if (dimension.evars?.data) {
              console.log(`      Found ${dimension.evars.data.length} eVars`)

              dimension.evars.data.forEach((evar, evarIndex) => {
                const evarData = {
                  evarName: evar.name || '', // e.g., "eVar41"
                  dimensionName: dimensionName, // e.g., "Form Name"
                  context: (evar.context || '').toLowerCase(),
                  description: (evar.description || '').toLowerCase(),
                  adobeAnalyticsName: evar.adobe_analytics_name || '',
                  status: evar.status || '',
                  expiration: evar.expiration || '',
                  allocation: evar.allocation || '',
                  type: evar.type || '',
                  whereWhenToSet: evar.where_when_to_set || '',
                  keyNotes: evar.key_notes || ''
                }

                console.log(`        eVar ${evarIndex + 1}: ${evarData.evarName} -> ${evarData.dimensionName} (${evarData.context})`)
                allDimensions.push(evarData)
              })
            } else {
              console.log(`      No eVars found for this dimension`)
            }
          })
        } else {
          console.log(`  No dimensions data found`)
        }
      })

      console.log(`\nTotal dimensions extracted: ${allDimensions.length}`)
      return allDimensions
    }

    // ✅ Helper function: Get common dimensions that should appear in most events
    getCommonDimensions(allAvailableDimensions) {
      console.log(`\n=== Finding common dimensions ===`)

      // Define patterns for common dimensions based on your API response
      const commonPatterns = [
        { pattern: 'form identification', priority: 1 },
        { pattern: 'form name', priority: 1 },
        { pattern: 'product category', priority: 2 },
        { pattern: 'form category', priority: 2 },
        { pattern: 'flow tracking', priority: 3 },
        { pattern: 'application status', priority: 3 }
      ]

      const foundDimensions = []

      commonPatterns.forEach(({ pattern, priority }) => {
        const matchingDimension = allAvailableDimensions.find(item =>
          item.context.includes(pattern) ||
          item.description.includes(pattern) ||
          item.dimensionName.toLowerCase().includes(pattern) ||
          item.adobeAnalyticsName.toLowerCase().includes(pattern)
        )

        if (matchingDimension) {
          console.log(`Found common dimension for "${pattern}": ${matchingDimension.evarName} -> ${matchingDimension.dimensionName}`)
          foundDimensions.push({ ...matchingDimension, priority })
        }
      })

      // Sort by priority and return
      foundDimensions.sort((a, b) => a.priority - b.priority)

      // If no pattern matches found, return first 3 dimensions as fallback
      if (foundDimensions.length === 0) {
        console.log(`No common patterns found, using first 3 dimensions as fallback`)
        return allAvailableDimensions.slice(0, 3)
      }

      console.log(`Returning ${foundDimensions.length} common dimensions`)
      return foundDimensions
    }

    // ✅ Helper function: Find eVar by context keywords
    findEVarByContext(allAvailableDimensions, contextKeywords) {
      console.log(`\nSearching for eVar with contexts: ${contextKeywords.join(', ')}`)

      for (const keyword of contextKeywords) {
        const matchingEVar = allAvailableDimensions.find(item =>
          item.context.includes(keyword.toLowerCase()) ||
          item.description.includes(keyword.toLowerCase()) ||
          item.adobeAnalyticsName.toLowerCase().includes(keyword.toLowerCase()) ||
          item.dimensionName.toLowerCase().includes(keyword.toLowerCase())
        )

        if (matchingEVar) {
          console.log(`Found matching eVar for "${keyword}": ${matchingEVar.evarName} -> ${matchingEVar.dimensionName}`)
          return matchingEVar
        }
      }

      console.log(`No matching eVar found for contexts: ${contextKeywords.join(', ')}`)
      return null
    }

    // ✅ Helper function: Get event-specific dimensions based on event name
    getEventSpecificDimensions(eventName, allAvailableDimensions) {
      const eventSpecificDimensions = []
      const eventLower = eventName.toLowerCase()

      // Define event-specific dimension mappings
      const eventDimensionMap = {
        'form': ['form name', 'form category', 'form identification'],
        'error': ['validation error', 'error', 'sign-up mode'],
        'abandonment': ['step progress', 'form progress', 'field abandonment'],
        'completion': ['form name', 'application status', 'flow tracking'],
        'validation': ['validation error', 'error name', 'field name']
      }

      // Find matching patterns for the event
      Object.entries(eventDimensionMap).forEach(([eventPattern, dimensionPatterns]) => {
        if (eventLower.includes(eventPattern)) {
          dimensionPatterns.forEach(pattern => {
            const matchingDimension = allAvailableDimensions.find(item =>
              item.context.includes(pattern) ||
              item.description.includes(pattern) ||
              item.dimensionName.toLowerCase().includes(pattern)
            )

            if (matchingDimension && !eventSpecificDimensions.includes(matchingDimension)) {
              eventSpecificDimensions.push(matchingDimension)
            }
          })
        }
      })

      return eventSpecificDimensions
    }

    // ✅ Helper function: Get dimension name by eVar name (utility function)
    getDimensionNameByEVar(completeKpiData, evarName) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData)
      const matchingDimension = allDimensions.find(item => item.evarName === evarName)
      return matchingDimension ? matchingDimension.dimensionName : ''
    }

    // ✅ Helper function: Get all eVar names for dropdown population
    getAllEVarNames(completeKpiData) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData)
      return allDimensions.map(item => item.evarName).filter(name => name)
    }

    // ✅ Helper function: Get eVar info by name (for dropdown selection)
    getEVarInfo(completeKpiData, evarName) {
      const allDimensions = this.getAllDimensionsFromAPI(completeKpiData)
      return allDimensions.find(item => item.evarName === evarName) || null
    }

    // NEW METHOD: Generate Datalayer document
    async generateDatalayerDocument() {
      const children = []

      // Title
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "Datalayer Documentation",
              bold: true,
              size: 48,
              color: "2E5F99"
            })
          ],
          alignment: "center",
          spacing: { after: 400 }
        })
      )

      // Project Title
      if (this.project?.title) {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: this.project.title,
                bold: true,
                size: 32,
                color: "333333"
              })
            ],
            alignment: "center",
            spacing: { after: 200 }
          })
        )
      }

      // Underline
      children.push(
        new Paragraph({
          children: [
            new TextRun({
              text: "_".repeat(80),
              color: "2E5F99"
            })
          ],
          alignment: "center",
          spacing: { after: 600 }
        })
      )

      // Generate Datalayer sections
      const datalayerSections = this.generateDatalayerSections()
      children.push(...datalayerSections)

      const doc = new Document({
        sections: [{
          properties: {},
          children: children
        }]
      })

      return await Packer.toBlob(doc)
    }

    // Generate Datalayer sections
    // Generate Datalayer sections
    generateDatalayerSections() {
      const sections = []

      // Collect all events and build dynamic structures from datalayer_path
      const eventMap = new Map() // whereWhenToSet -> { eventName, structure }

      // Process each KPI's data to extract events and their datalayer paths
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (!kpiId || !this.completeKpiData[kpiId]) continue

        const kpiCompleteData = this.completeKpiData[kpiId]

        // Process metrics to find events and their datalayer_path
        if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
          kpiCompleteData.metrics.data.forEach((metric) => {
            if (metric.events && metric.events.data) {
              metric.events.data.forEach((event) => {
                const eventName = event.name || event.event_name || ""
                const whereWhenToSet = event.datalayer_trigger || ""
                const datalayerPath = event.datalayer_path || []

                if (eventName && whereWhenToSet) {
                  // Build dynamic structure from datalayer_path
                  const structure = buildObjectFromPaths(datalayerPath)

                  if (!eventMap.has(whereWhenToSet)) {
                    eventMap.set(whereWhenToSet, {
                      eventName: eventName,
                      structure: structure,
                      paths: new Set(datalayerPath)
                    })
                  } else {
                    // Merge paths if the same trigger exists
                    const existing = eventMap.get(whereWhenToSet)
                    datalayerPath.forEach(path => existing.paths.add(path))

                    // Rebuild structure with all paths
                    existing.structure = buildObjectFromPaths(Array.from(existing.paths), { context: whereWhenToSet })
                  }
                }
              })
            }
          })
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
              color: "000000"
            })
          ],
          spacing: { before: 300, after: 400 }
        })
      )

      // Create dynamic order based on API response
      const createDynamicOrderMap = () => {
        const orderMap = {}
        let orderIndex = 1

        // Collect all unique event types from the API response in their natural order
        const uniqueEventTypes = new Map()

        for (const kpi of this.selectedKPIs) {
          const kpiId = kpi.kpi_id
          if (!kpiId || !this.completeKpiData[kpiId]) continue

          const kpiCompleteData = this.completeKpiData[kpiId]

          if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
            kpiCompleteData.metrics.data.forEach((metric, metricIndex) => {
              if (metric.events && metric.events.data) {
                metric.events.data.forEach((event, eventIndex) => {
                  const whereWhenToSet = event.datalayer_trigger || ""
                  if (whereWhenToSet && !uniqueEventTypes.has(whereWhenToSet)) {
                    uniqueEventTypes.set(whereWhenToSet, {
                      metricOrder: metricIndex,
                      eventOrder: eventIndex,
                      eventId: event.id || 0
                    })
                  }
                })
              }
            })
          }
        }

        // Sort by metric order first, then by event order
        const sortedEventTypes = Array.from(uniqueEventTypes.entries())
          .sort((a, b) => {
            const aOrder = a[1]
            const bOrder = b[1]

            if (aOrder.metricOrder !== bOrder.metricOrder) {
              return aOrder.metricOrder - bOrder.metricOrder
            }

            if (aOrder.eventOrder !== bOrder.eventOrder) {
              return aOrder.eventOrder - bOrder.eventOrder
            }

            return aOrder.eventId - bOrder.eventId
          })

        // Assign order numbers
        sortedEventTypes.forEach(([eventType, _]) => {
          orderMap[eventType] = orderIndex++
        })

        return orderMap
      }

      const dynamicOrderMap = createDynamicOrderMap()

      // Convert event map to sorted array using dynamic order
      const sortedEvents = Array.from(eventMap.entries()).sort((a, b) => {
        const orderA = dynamicOrderMap[a[0]] || 99
        const orderB = dynamicOrderMap[b[0]] || 99
        return orderA - orderB
      })

      // Generate sections for each event
      sortedEvents.forEach(([whereWhenToSet, eventData], index) => {
        // Add section title (without "On" prefix if it exists)
        const sectionTitle = whereWhenToSet.replace(/^On\s+/, '')
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: sectionTitle,
                bold: true,
                size: 20,
                color: "000000"
              })
            ],
            spacing: { before: index === 0 ? 200 : 400, after: 200 }
          })
        )

        // Start window.dataLayer.push
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: 'window.dataLayer.push({',
                size: 18,
                font: "Courier New",
                color: "000080"
              })
            ],
            spacing: { after: 100 }
          })
        )

        // Add event line
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `    "event": "${eventData.eventName}",`,
                size: 18,
                font: "Courier New",
                color: "000080"
              })
            ],
            spacing: { after: 100 }
          })
        )

        // Add dynamic structure based on datalayer_path
        const structureLines = formatObjectForDatalayer(eventData.structure)

        // Add each line of the structure
        structureLines.forEach((line, lineIndex) => {
          // Remove trailing comma from the last line before closing brace
          let formattedLine = line
          if (lineIndex === structureLines.length - 1 && line.endsWith(',')) {
            formattedLine = line.slice(0, -1)
          }

          sections.push(
            new Paragraph({
              children: [
                new TextRun({
                  text: formattedLine,
                  size: 18,
                  font: "Courier New",
                  color: "000080"
                })
              ],
              spacing: { after: 100 }
            })
          )
        })

        // Close window.dataLayer.push
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: '});',
                size: 18,
                font: "Courier New",
                color: "000080"
              })
            ],
            spacing: { after: 200 }
          })
        )
      })

      // If no events found, add a note
      if (sortedEvents.length === 0) {
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: "No events with datalayer configuration found in the selected KPIs.",
                italic: true,
                size: 16,
                color: "666666"
              })
            ],
            spacing: { before: 200 }
          })
        )
      }

      return sections
    }

    // Helper method to generate JSON structure from datalayer_path
    generateDataLayerJson(datalayerPath) {
      if (!datalayerPath) return {}

      try {
        // Split the path by dots to create nested structure
        const pathParts = datalayerPath.split('.')
        const result = {}

        // Create nested object structure with empty values
        let current = result
        for (let i = 0; i < pathParts.length; i++) {
          const part = pathParts[i].trim()
          if (i === pathParts.length - 1) {
            // Last part gets empty string value
            current[part] = ""
          } else {
            // Intermediate parts get empty object
            current[part] = {}
            current = current[part]
          }
        }

        return result
      } catch (error) {
        console.error('Error generating JSON from datalayer_path:', error)
        return { [datalayerPath]: "" }
      }
    }

    // Helper method to format JSON with proper indentation for DOCX
    formatJsonForDocument(jsonObj) {
      return JSON.stringify(jsonObj, null, 2)
        .split('\n')
        .map(line => {
          // Ensure proper spacing and formatting
          return line
        })
        .join('\n')
    }
  }

  class ZipExporter {
    constructor() {
      if (typeof JSZip === 'undefined') {
        console.error('JSZip library is not loaded. Please include JSZip in your project.')
        throw new Error('JSZip library is required for ZIP export functionality')
      }
      this.zip = new JSZip()
    }

    addExcelFile(filename, excelBlob) {
      this.zip.file(filename, excelBlob)
    }

    addDocxFile(filename, docxBlob) {
      this.zip.file(filename, docxBlob)
    }

    async generateZip() {
      return await this.zip.generateAsync({ type: 'blob' })
    }

    static downloadBlob(blob, filename) {
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
    }
  }

  // Enhanced Excel export function with improved formatting and rowspan approach
  const handleExport = async () => {
    setIsExporting(true)

    try {
      // Check if required libraries are available
      if (typeof JSZip === 'undefined') {
        alert('JSZip library is not loaded. Please include JSZip to enable ZIP export functionality.')
        setIsExporting(false)
        return
      }

      console.log('Starting export with:', {
        project,
        selectedKPIs,
        completeKpiDataKeys: Object.keys(completeKpiData),
        selectedGoals
      })

      // Create ZIP exporter
      const zipExporter = new ZipExporter()

      // Generate Excel file
      console.log('Generating Excel file...')
      const excelBlob = await generateExcelFile()
      console.log('Excel file generated successfully')

      // Generate DOCX implementation document
      console.log('Generating DOCX file...')
      const documentGenerator = new ImplementationDocumentGenerator(
        project,
        selectedKPIs,
        completeKpiData,
        selectedGoals
      )
      const docxBlob = await documentGenerator.generateDocument()
      console.log('DOCX file generated successfully')

      // Generate Datalayer DOCX document
      console.log('Generating Datalayer DOCX file...')
      const datalayerBlob = await documentGenerator.generateDatalayerDocument()
      console.log('Datalayer DOCX file generated successfully')

      // Create filenames
      const now = new Date()
      const formattedDate = now.getFullYear() + "_" +
        String(now.getMonth() + 1).padStart(2, "0") + "_" +
        String(now.getDate()).padStart(2, "0") + "_" +
        String(now.getHours()).padStart(2, "0") + "_" +
        String(now.getMinutes()).padStart(2, "0")

      const baseFileName = `${project?.title?.replace(/\s+/g, "_") || "Project"}_${formattedDate}`
      const excelFileName = `${baseFileName}_XDR.xlsx`
      const docxFileName = `${baseFileName}_Adobe_Analytics_Tech_Spec.docx`
      const datalayerFileName = `${baseFileName}_Datalayer.docx`
      const zipFileName = `${baseFileName}_Export.zip`

      // Add files to ZIP
      console.log('Adding files to ZIP...')
      zipExporter.addExcelFile(excelFileName, excelBlob)
      zipExporter.addDocxFile(docxFileName, docxBlob)
      zipExporter.addDocxFile(datalayerFileName, datalayerBlob)

      // Generate and download ZIP
      console.log('Generating ZIP file...')
      const zipBlob = await zipExporter.generateZip()
      ZipExporter.downloadBlob(zipBlob, zipFileName)
      console.log('ZIP file downloaded successfully')

      setTimeout(() => {
        setIsExporting(false)
      }, 500)
    } catch (error) {
      console.error("Detailed error creating ZIP export:", error)
      console.error("Error stack:", error.stack)
      setIsExporting(false)
      alert(`Failed to create ZIP export: ${error.message}. Check console for details.`)
    }
  }

  const generateExcelFile = async () => {
    try {
      const wb = XLSX.utils.book_new()

      // Create the three sheets (using your existing functions)
      createEvarsSheet(wb)
      createPropsSheet(wb)
      createEventsSheet(wb)

      // Convert workbook to array buffer
      const excelBuffer = XLSX.write(wb, { bookType: 'xlsx', type: 'array' })

      // Create blob from buffer
      return new Blob([excelBuffer], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
      })
    } catch (error) {
      console.error("Error generating Excel file:", error)
      throw error
    }
  }

  // Create eVars sheet with complete details data and rowspan approach
  // Fixed createEvarsSheet function - prints all data on each row
  const createEvarsSheet = (wb) => {
    console.log("=== Starting createEvarsSheet ===");
    console.log("completeKpiData:", completeKpiData);
    console.log("selectedKPIs:", selectedKPIs);
    console.log("selectedGoals:", selectedGoals);

    // Headers for eVars sheet - only the required columns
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
      "Description"
    ]

    // Create a data structure to hold all rows
    const allRows = []

    // Track which eVars we've already processed to avoid duplicates
    const processedEVars = new Set()

    // Get selected goals from localStorage first, fall back to state if not available
    let storedGoals = []
    try {
      const storedGoalsString = localStorage.getItem("selectedGoals")
      if (storedGoalsString) {
        storedGoals = JSON.parse(storedGoalsString)
      }
    } catch (error) {
      console.error("Error retrieving goals from localStorage:", error)
    }

    // Use localStorage goals if available, otherwise use state
    const goalsToUse = storedGoals.length > 0 ? storedGoals : selectedGoals

    // Process each KPI with complete data and prepare rows
    for (const kpi of selectedKPIs) {
      const kpiId = kpi.kpi_id

      if (!kpiId || !completeKpiData[kpiId]) {
        continue
      }

      // Get complete data for this KPI
      const kpiCompleteData = completeKpiData[kpiId]

      // Use KPI name from complete data if available, otherwise from selection
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || ""

      // Get the KPI categories from complete data
      const kpiCategories = kpiCompleteData.kpi_categories?.data || []

      // Process dimensions for eVars
      if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {

        kpiCompleteData.dimensions.data.forEach((dimension, dimIndex) => {
          const dimensionName = dimension.dimension_name || dimension.name || ""

          // For each dimension, process its eVars
          if (dimension.evars && dimension.evars.data && dimension.evars.data.length > 0) {

            dimension.evars.data.forEach((evar, evarIndex) => {
              // Get eVar name - check multiple possible fields
              const evarName = evar.evar_name || evar.name || ""
              if (evarName && !processedEVars.has(evarName)) {
                processedEVars.add(evarName)

                // Create rows for each goal and category combination
                if (goalsToUse.length > 0 && kpiCategories.length > 0) {
                  goalsToUse.forEach((goal) => {
                    const goalName = goal.goal_name || goal.name || ""

                    kpiCategories.forEach((category) => {
                      const categoryName = category.kpi_category_name || category.name || ""

                      const row = {
                        goal: goalName,
                        category: categoryName,
                        kpi: kpiName,
                        dimension: dimensionName,
                        eVar: evarName,
                        adobe_analytics_name: evar.adobe_analytics_name || "",
                        status: evar.status || "",
                        expiration: evar.expiration || "",
                        allocation: evar.allocation,
                        type: evar.type,
                        description: evar.description
                      }

                      console.log(`Adding row:`, evar, row);
                      allRows.push(row)
                    })
                  })
                } else {
                  // If no goals or categories, still add the eVar with available info
                  const row = {
                    goal: goalsToUse[0]?.name || "",
                    category: kpiCategories[0]?.name || "",
                    kpi: kpiName,
                    dimension: dimensionName,
                    eVar: evarName,
                    adobe_analytics_name: evar.adobe_analytics_name || "",
                    status: evar.status || "",
                    expiration: evar.expiration || "",
                    allocation: evar.allocation,
                    type: evar.type,
                    description: evar.description
                  }
                  allRows.push(row)
                }
              }
            })
          } else {
            console.log(`No eVars found for dimension ${dimensionName}`);
          }
        })
      } else {
        console.log(`No dimensions data found for KPI ${kpiId}`);
      }
    }

    // Add manually added eVars (from selectedEVars)
    if (selectedEVars && selectedEVars.length > 0) {
      console.log(`\nAdding ${selectedEVars.length} manually selected eVars`);

      selectedEVars.forEach((evarName) => {
        // Handle both string and object formats
        const evarNameStr = typeof evarName === 'string' ? evarName : (evarName.name || evarName.evar_name || "")

        if (evarNameStr && !processedEVars.has(evarNameStr)) {
          processedEVars.add(evarNameStr)

          // For custom eVars, add one row with basic info
          allRows.push({
            goal: goalsToUse[0]?.name || "",
            category: selectedCategories[0]?.kpi_category_name || "",
            kpi: selectedKPIs[0]?.kpi_name || "",
            dimension: "",
            eVar: evarNameStr,
            adobe_analytics_name: "",
            status: "Custom",
            expiration: ""
          })
        }
      })
    }

    console.log(`\nTotal rows before sorting: ${allRows.length}`);
    console.log("All rows:", allRows);

    // Sort the rows for better grouping
    allRows.sort((a, b) => {
      // Sort by goal, category, kpi, dimension, eVar
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal)
      if (a.category !== b.category) return a.category.localeCompare(b.category)
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi)
      if (a.dimension !== b.dimension) return a.dimension.localeCompare(b.dimension)
      return a.eVar.localeCompare(b.eVar)
    })

    // Set up initial data with headers
    const data = [headers]

    // Convert structured data to array format
    allRows.forEach((row, index) => {
      const rowArray = [
        row.goal || "",
        row.category || "",
        row.kpi || "",
        row.dimension || "",
        row.eVar || "",
        row.adobe_analytics_name || "",
        row.status || "",
        row.expiration || "",
        row.allocation,
        row.type,
        row.description
      ]

      console.log(`Row ${index + 1}:`, rowArray);
      data.push(rowArray)
    })

    // If no data, add an empty row with a message
    if (data.length === 1) {
      console.log("No data found, adding empty row");
      data.push(["No eVars data found", "", "", "", "", "", "", ""])
    }

    console.log(`\nFinal data rows: ${data.length}`);

    // Create worksheet
    const ws = XLSX.utils.aoa_to_sheet(data)

    // Set column widths - updated for the new column structure
    ws["!cols"] = [
      { wch: 25 }, // Goal
      { wch: 20 }, // KPI Category
      { wch: 25 }, // KPI
      { wch: 20 }, // Dimension
      { wch: 15 }, // eVar
      { wch: 25 }, // Adobe Analytics Name
      { wch: 15 }, // Status
      { wch: 15 },  // Expiration
      { wch: 15 },  // Allocation
      { wch: 15 },  // Type
      { wch: 15 }  // Description
    ]

    // Apply simplified styles (no rowspan styling needed)
    applySimpleWorksheetStyles(ws, data.length)

    // Add the sheet to the workbook
    XLSX.utils.book_append_sheet(wb, ws, "eVars")

    console.log("=== Completed createEvarsSheet ===");
  }

  // Modified createPropsSheet function to use localStorage goals
  // Fixed createPropsSheet function - prints all data on each row
  const createPropsSheet = (wb) => {
    // Headers for props sheet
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
      "Description"
    ]

    // Create a data structure to hold all rows
    const allRows = []

    // Track which props we've already processed
    const processedProps = new Set()

    // Get selected goals from localStorage first, fall back to state if not available
    let storedGoals = []
    try {
      const storedGoalsString = localStorage.getItem("selectedGoals")
      if (storedGoalsString) {
        storedGoals = JSON.parse(storedGoalsString)
        console.log("Retrieved goals from localStorage for props sheet:", storedGoals)
      }
    } catch (error) {
      console.error("Error retrieving goals from localStorage:", error)
    }

    // Use localStorage goals if available, otherwise use state
    const goalsToUse = storedGoals.length > 0 ? storedGoals : selectedGoals

    // Process each KPI with complete data
    for (const kpi of selectedKPIs) {
      const kpiId = kpi.kpi_id
      if (!kpiId || !completeKpiData[kpiId]) continue

      // Get complete data for this KPI
      const kpiCompleteData = completeKpiData[kpiId]

      // Use KPI name from complete data if available, otherwise from selection
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || ""

      // Get the KPI categories from complete data
      const kpiCategories = kpiCompleteData.kpi_categories?.data || []

      // Process dimensions for props
      if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
        kpiCompleteData.dimensions.data.forEach((dimension) => {
          const dimensionName = dimension.name || ""

          // For each dimension, process its properties
          if (dimension.properties && dimension.properties.data) {
            dimension.properties.data.forEach((prop) => {
              const propName = prop.property_name || prop.name || ""

              if (propName && !processedProps.has(propName)) {
                processedProps.add(propName)

                // For each prop, create rows for goal+category combinations
                goalsToUse.forEach((goal) => {
                  const goalName = goal.name || ""

                  kpiCategories.forEach((category) => {
                    const categoryName = category.name || ""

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
                      platforms: kpiCompleteData.project?.project_platform || "",
                      description: prop.description || "",
                      where_when_to_set: prop.where_when_to_set || "",
                      setExample: prop.set_example || "",
                      reportsAnalytics: prop.reports_and_analytics || "",
                      keyNotes: prop.key_notes || ""
                    })
                  })
                })
              }
            })
          }
        })
      }
    }

    // Add manually added props
    selectedProps.forEach((propName) => {
      if (!processedProps.has(propName)) {
        processedProps.add(propName)

        // For custom props, add one row with project details
        if (project) {
          allRows.push({
            goal: "",
            category: "",
            kpi: "",
            dimension: "",
            prop: propName,
            context: "",
            adobe_analytics_name: "",
            status: "",
            path: "",
            platforms: project.project_platform || "",
            description: "",
            where_when_to_set: "",
            setExample: "",
            reportsAnalytics: "",
            keyNotes: "",
          })
        }
      }
    })

    // Sort the rows for better grouping
    allRows.sort((a, b) => {
      // Sort by goal, category, kpi, dimension, prop
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal)
      if (a.category !== b.category) return a.category.localeCompare(b.category)
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi)
      if (a.dimension !== b.dimension) return a.dimension.localeCompare(b.dimension)
      return a.prop.localeCompare(b.prop)
    })

    // Set up initial data with headers
    const data = [headers]

    // FIXED: Convert structured data to array format - ALWAYS print all values
    allRows.forEach((row) => {
      const rowArray = []

      // ALWAYS print all values on each row (no rowspan logic)
      rowArray.push(row.goal)         // Goal - always print
      rowArray.push(row.category)     // KPI Category - always print
      rowArray.push(row.kpi)          // KPI - always print
      rowArray.push(row.dimension)    // Dimension - always print
      rowArray.push(row.prop)         // prop - always print

      // Add the rest of the fields
      rowArray.push(
        row.context,
        row.adobe_analytics_name,
        row.status,
        row.path,
        row.platforms,
        row.description,
        row.where_when_to_set,
        row.setExample,
        row.reportsAnalytics,
        row.keyNotes,
        row.description
      )

      data.push(rowArray)
    })

    // If no data, add an empty row
    if (data.length === 1) {
      data.push(Array(headers.length).fill(""))
    }

    // Create worksheet
    const ws = XLSX.utils.aoa_to_sheet(data)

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
      { wch: 25 }, // Description
    ]

    // Apply simplified styles (no rowspan styling needed)
    applySimpleWorksheetStyles(ws, data.length)

    // Add the sheet to the workbook
    XLSX.utils.book_append_sheet(wb, ws, "props")
  }

  // Modified createEventsSheet function to use localStorage goals
  // Fixed createEventsSheet function - prints all data on each row
  const createEventsSheet = (wb) => {
    // Headers for events sheet - only the required columns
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
      "Description"
    ]

    // Create a data structure to hold all rows
    const allRows = []

    // Track which events we've already processed
    const processedEvents = new Set()

    // Get selected goals from localStorage first, fall back to state if not available
    let storedGoals = []
    try {
      const storedGoalsString = localStorage.getItem("selectedGoals")
      if (storedGoalsString) {
        storedGoals = JSON.parse(storedGoalsString)
      }
    } catch (error) {
      console.error("Error retrieving goals from localStorage:", error)
    }

    // Use localStorage goals if available, otherwise use state
    const goalsToUse = storedGoals.length > 0 ? storedGoals : selectedGoals

    // Process each KPI with complete data
    for (const kpi of selectedKPIs) {
      const kpiId = kpi.kpi_id
      if (!kpiId || !completeKpiData[kpiId]) continue

      // Get complete data for this KPI
      const kpiCompleteData = completeKpiData[kpiId]

      // Use KPI name from complete data if available, otherwise from selection
      const kpiName = kpiCompleteData.kpi_name || kpi.kpi_name || ""

      // Get the KPI categories from complete data
      const kpiCategories = kpiCompleteData.kpi_categories?.data || []

      // Process metrics for events
      if (kpiCompleteData.metrics && kpiCompleteData.metrics.data) {
        kpiCompleteData.metrics.data.forEach((metric) => {
          const metricName = metric.name || metric.metric_name || ""

          // For each metric, process its events
          if (metric.events && metric.events.data) {
            metric.events.data.forEach((event) => {
              const eventName = event.event_name || event.name || ""

              if (eventName && !processedEvents.has(eventName)) {
                processedEvents.add(eventName)

                // For each event, create rows for goal+category combinations
                goalsToUse.forEach((goal) => {
                  const goalName = goal.name || ""

                  kpiCategories.forEach((category) => {
                    const categoryName = category.name || ""
                    console.log('events2', event.visibility, event.unique_event_recording)
                    console.log('events', event)
                    allRows.push({
                      goal: goalName,
                      category: categoryName,
                      kpi: kpiName,
                      metric: metricName,
                      event: eventName,
                      name: event.adobe_analytics_name || event.name || eventName,
                      type: event.type || "",
                      visibility: event.visibility ? String(event.visibility) : "N/A",
                      unique_event_recording: event.unique_event_recording ? String(event.unique_event_recording) : "N/A",
                      description: event.description || "",
                    })
                  })
                })
              }
            })
          }
        })
      }
    }

    // Add manually added events
    selectedEvents.forEach((eventName) => {
      if (!processedEvents.has(eventName)) {
        processedEvents.add(eventName)

        // For custom events, add one row with project details
        if (project) {
          allRows.push({
            goal: "",
            category: "",
            kpi: "",
            metric: "",
            event: eventName,
            name: eventName,
            type: ""
          })
        }
      }
    })

    // Sort the rows for better grouping
    allRows.sort((a, b) => {
      // Sort by goal, category, kpi, metric, event
      if (a.goal !== b.goal) return a.goal.localeCompare(b.goal)
      if (a.category !== b.category) return a.category.localeCompare(b.category)
      if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi)
      if (a.metric !== b.metric) return a.metric.localeCompare(b.metric)
      return a.event.localeCompare(b.event)
    })

    // Set up initial data with headers
    const data = [headers]

    // FIXED: Convert structured data to array format - ALWAYS print all values
    allRows.forEach((row) => {
      const rowArray = []

      // ALWAYS print all values on each row (no rowspan logic)
      rowArray.push(row.goal)         // Goal - always print
      rowArray.push(row.category)     // KPI Category - always print
      rowArray.push(row.kpi)          // KPI - always print
      rowArray.push(row.metric)       // Metric - always print
      rowArray.push(row.event)        // Event - always print

      // Add the remaining required fields
      rowArray.push(
        row.name,
        row.type,
        row.visibility,
        row.unique_event_recording,
        row.description
      )

      data.push(rowArray)
    })

    // If no data, add an empty row
    if (data.length === 1) {
      data.push(Array(headers.length).fill(""))
    }

    // Create worksheet
    const ws = XLSX.utils.aoa_to_sheet(data)

    // Set column widths - updated for the new column structure
    ws["!cols"] = [
      { wch: 25 }, // Goal
      { wch: 20 }, // KPI Category
      { wch: 25 }, // KPI
      { wch: 15 }, // Metric
      { wch: 15 }, // Event
      { wch: 25 }, // Name
      { wch: 15 }, // Type
      { wch: 15 }, // Visibility
      { wch: 20 }, // Unique Event Recording
      { wch: 20 }  // Description
    ]

    // Apply simplified styles (no rowspan styling needed)
    applySimpleWorksheetStyles(ws, data.length)

    // Add the sheet to the workbook
    XLSX.utils.book_append_sheet(wb, ws, "events")
  }

  // Simplified styling function without rowspan effects
  const applySimpleWorksheetStyles = (ws, rowCount) => {
    if (!ws["!rows"]) ws["!rows"] = []

    // Set header row height
    ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)

    // Get the range of cells in the worksheet
    const range = XLSX.utils.decode_range(ws["!ref"])

    // Style all cells in the worksheet
    for (let R = 0; R <= range.e.r; ++R) {
      // Add row height for data rows
      if (R > 0) {
        ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
      }

      for (let C = 0; C <= range.e.c; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (!ws[cell_ref]) {
          ws[cell_ref] = { v: "", t: "s" }
        }

        // Create style object if it doesn't exist
        if (!ws[cell_ref].s) ws[cell_ref].s = {}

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
        }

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
          }
        }
        // Simple alternating row colors for better readability
        else if (R % 2 === 1) {
          ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
        } else {
          ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
        }
      }
    }
  }

  // Modified applyEnhancedWorksheetStyles function to handle different column counts
  const applyEnhancedWorksheetStyles = (ws, rowCount) => {
    if (!ws["!rows"]) ws["!rows"] = []

    // Set header row height
    ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)

    // Get the range of cells in the worksheet
    const range = XLSX.utils.decode_range(ws["!ref"])

    // We need to track the cell content to determine rowspan visually
    const cellContent = {}
    const isEmptyCell = {}

    // Determine the number of rowspan columns based on the sheet content
    // For eVars sheet: Goal, KPI Category, KPI, Dimension (columns 0-3)
    const rowspanColumns = 4

    // First pass: capture cell content for rowspan columns
    for (let R = 1; R <= range.e.r; ++R) {
      for (let C = 0; C < rowspanColumns; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (ws[cell_ref]) {
          // Store cell content
          cellContent[cell_ref] = ws[cell_ref].v || ""
          isEmptyCell[cell_ref] = !cellContent[cell_ref]
        } else {
          isEmptyCell[cell_ref] = true
        }
      }
    }

    // Style all cells in the worksheet
    for (let R = 0; R <= range.e.r; ++R) {
      // Add row height for data rows
      if (R > 0) {
        ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
      }

      for (let C = 0; C <= range.e.c; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (!ws[cell_ref]) {
          ws[cell_ref] = { v: "", t: "s" }
        }

        // Create style object if it doesn't exist
        if (!ws[cell_ref].s) ws[cell_ref].s = {}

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
        }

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
          }
        }
        // For rowspan columns (0 to rowspanColumns-1)
        else if (C < rowspanColumns && R > 0) {
          // For empty cells that are part of rowspan
          if (isEmptyCell[cell_ref]) {
            // Make them visually part of the previous cell with same value
            ws[cell_ref].s.fill = { fgColor: { rgb: "F5F5F5" } } // Light gray for rowspanned cells

            // Add subtle middle border to show continuity
            ws[cell_ref].s.border.top = { style: "none" }
            if (R < range.e.r) {
              const cell_ref_below = XLSX.utils.encode_cell({ c: C, r: R + 1 })
              if (isEmptyCell[cell_ref_below]) {
                ws[cell_ref].s.border.bottom = { style: "none" }
              }
            }
          }
          // For cells that contain values
          else {
            // Highlight the grouped headers
            ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for group headers
            ws[cell_ref].s.font = { name: "Calibri", sz: 11, bold: true }
          }
        }
        // Alternating row colors for better readability (for non-rowspan columns)
        else if (R % 2 === 1) {
          ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
        } else {
          ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
        }
      }
    }
  }

  const applyEnhancedWorksheetStylesForEvents = (ws, rowCount) => {
    if (!ws["!rows"]) ws["!rows"] = []

    // Set header row height
    ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)

    // Get the range of cells in the worksheet
    const range = XLSX.utils.decode_range(ws["!ref"])

    // We need to track the cell content to determine rowspan visually
    const cellContent = {}
    const isEmptyCell = {}

    // For events sheet: Goal, KPI Category, KPI, Metric (columns 0-3)
    const rowspanColumns = 4

    // First pass: capture cell content for rowspan columns
    for (let R = 1; R <= range.e.r; ++R) {
      for (let C = 0; C < rowspanColumns; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (ws[cell_ref]) {
          // Store cell content
          cellContent[cell_ref] = ws[cell_ref].v || ""
          isEmptyCell[cell_ref] = !cellContent[cell_ref]
        } else {
          isEmptyCell[cell_ref] = true
        }
      }
    }

    // Style all cells in the worksheet
    for (let R = 0; R <= range.e.r; ++R) {
      // Add row height for data rows
      if (R > 0) {
        ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
      }

      for (let C = 0; C <= range.e.c; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (!ws[cell_ref]) {
          ws[cell_ref] = { v: "", t: "s" }
        }

        // Create style object if it doesn't exist
        if (!ws[cell_ref].s) ws[cell_ref].s = {}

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
        }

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
          }
        }
        // For rowspan columns (0 to rowspanColumns-1)
        else if (C < rowspanColumns && R > 0) {
          // For empty cells that are part of rowspan
          if (isEmptyCell[cell_ref]) {
            // Make them visually part of the previous cell with same value
            ws[cell_ref].s.fill = { fgColor: { rgb: "F5F5F5" } } // Light gray for rowspanned cells

            // Add subtle middle border to show continuity
            ws[cell_ref].s.border.top = { style: "none" }
            if (R < range.e.r) {
              const cell_ref_below = XLSX.utils.encode_cell({ c: C, r: R + 1 })
              if (isEmptyCell[cell_ref_below]) {
                ws[cell_ref].s.border.bottom = { style: "none" }
              }
            }
          }
          // For cells that contain values
          else {
            // Highlight the grouped headers
            ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for group headers
            ws[cell_ref].s.font = { name: "Calibri", sz: 11, bold: true }
          }
        }
        // Alternating row colors for better readability (for non-rowspan columns)
        else if (R % 2 === 1) {
          ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
        } else {
          ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
        }
      }
    }
  }
  // Enhanced function to apply styles to worksheet cells
  const applyWorksheetStyles = (ws, rowCount) => {
    if (!ws["!rows"]) ws["!rows"] = []

    // Set header row height
    ws["!rows"][0] = { hpt: 24 } // Header row height (24pt)

    // Get the range of cells in the worksheet
    const range = XLSX.utils.decode_range(ws["!ref"])

    // Style all cells in the worksheet
    for (let R = 0; R <= range.e.r; ++R) {
      // Add row height for data rows
      if (R > 0) {
        ws["!rows"][R] = { hpt: 18 } // Data row height (18pt)
      }

      for (let C = 0; C <= range.e.c; ++C) {
        const cell_address = { c: C, r: R }
        const cell_ref = XLSX.utils.encode_cell(cell_address)

        if (!ws[cell_ref]) continue

        // Create style object if it doesn't exist
        if (!ws[cell_ref].s) ws[cell_ref].s = {}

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
        }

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
          }
        }
        // Alternating row colors for better readability
        else if (R % 2 === 1) {
          ws[cell_ref].s.fill = { fgColor: { rgb: "E9EFF7" } } // Light blue for odd rows
        } else {
          ws[cell_ref].s.fill = { fgColor: { rgb: "FFFFFF" } } // White for even rows
        }
      }
    }
  }

  // Helper function to check if a value is empty/null
  const isEmpty = (value) => {
    return value === undefined || value === null || value === ""
  }

  // Style header row
  const styleHeaderRow = (ws) => {
    if (!ws["!rows"]) ws["!rows"] = []
    ws["!rows"][0] = { hpt: 20 } // Set header row height

    const range = XLSX.utils.decode_range(ws["!ref"])
    for (let C = range.s.c; C <= range.e.c; ++C) {
      const cell_address = { c: C, r: 0 }
      const cell_ref = XLSX.utils.encode_cell(cell_address)
      if (!ws[cell_ref]) continue
      ws[cell_ref].s = {
        fill: { fgColor: { rgb: "EAEAEA" } },
        font: { bold: true },
        alignment: { horizontal: "center", vertical: "center" },
      }
    }
  }

  // ADD this new function
  const extractAllItemsFromRelationships = (relationshipsData) => {
    const allEvents = []
    const allEVars = []
    const allProps = []

    console.log('Extracting all items from relationships data:', relationshipsData)

    // Extract events from metrics
    if (relationshipsData.metrics && Array.isArray(relationshipsData.metrics)) {
      relationshipsData.metrics.forEach(metric => {
        if (metric.events && Array.isArray(metric.events)) {
          metric.events.forEach(event => {
            const eventName = event.name || ''
            if (eventName && !allEvents.includes(eventName)) {
              allEvents.push(eventName)
            }
          })
        }
      })
    }

    // Extract eVars and props from dimensions
    if (relationshipsData.dimensions && Array.isArray(relationshipsData.dimensions)) {
      relationshipsData.dimensions.forEach(dimension => {
        if (dimension.evars && Array.isArray(dimension.evars)) {
          dimension.evars.forEach(evar => {
            const evarName = evar.name || ''
            if (evarName && !allEVars.includes(evarName)) {
              allEVars.push(evarName)
            }
          })
        }

        if (dimension.properties && Array.isArray(dimension.properties)) {
          dimension.properties.forEach(prop => {
            const propName = prop.name || ''
            if (propName && !allProps.includes(propName)) {
              allProps.push(propName)
            }
          })
        }
      })
    }

    console.log('Extracted items:', {
      events: allEvents,
      eVars: allEVars,
      props: allProps
    })

    return { allEvents, allEVars, allProps }
  }

  const checkCanShowSummary = () => {
    try {
      // Check localStorage for required data
      const storedGoals = localStorage.getItem("selectedGoals")
      const storedCategories = localStorage.getItem("selectedCategories")
      const storedKPIs = localStorage.getItem("selectedKPIs")
      const storedMetrics = localStorage.getItem("selectedMetrics")
      const storedDimensions = localStorage.getItem("selectedDimensions")

      if (!storedGoals || !storedCategories || !storedKPIs || !storedMetrics || !storedDimensions) {
        return false
      }

      const goals = JSON.parse(storedGoals)
      const categories = JSON.parse(storedCategories)
      const kpis = JSON.parse(storedKPIs)
      const metrics = JSON.parse(storedMetrics)
      const dimensions = JSON.parse(storedDimensions)

      // Check if all required arrays have data
      return goals.length > 0 &&
        categories.length > 0 &&
        kpis.length > 0 &&
        metrics.length > 0 &&
        dimensions.length > 0

    } catch (error) {
      console.error("Error checking localStorage data:", error)
      return false
    }
  }

  // Toggle summary view
  const toggleSummary = async () => {
    // If going to summary view, validate selections first
    if (!showSummary) {
      // Check if there are any KPIs available first
      if (kpis.length === 0) {
        addToast(
          'No KPIs are available. Please ensure you have selected goals and KPI categories first.',
          'error',
          5000
        )
        return
      }

      // Check if all KPIs are selected
      if (!areAllKPIsSelected()) {
        const unselectedCount = kpis.length - selectedKPIs.length
        const message = selectedKPIs.length === 0
          ? `Select all ${kpis.length} KPI to continue`
          : `Select all KPI to continue - (${selectedKPIs.length}/${kpis.length} selected)`;


        addToast(message, 'error', 500)
        return // Don't proceed to summary
      }

      // Run the existing validation for other requirements
      const validationErrors = validateSelections(
        selectedGoals,
        selectedCategories,
        selectedKPIs,
        selectedMetrics,
        selectedDimensions
      )

      if (validationErrors.length > 0) {
        // Show each validation error as a toast
        validationErrors.forEach((error, index) => {
          setTimeout(() => {
            addToast(error, 'warning', 5000)
          }, index * 200) // Stagger the toasts
        })
        return // Don't proceed to summary
      }

      // If all validations pass, fetch complete KPI details
      // setIsLoadingCompleteDetails(true)
      // const detailsData = await loadCompleteDetails()
      // setCompleteKpiData(detailsData)
      // setIsLoadingCompleteDetails(false)
    }

    setShowSummary(!showSummary)
  }

  // Go back to projects list
  const handleBack = () => {
    navigate({ to: "/projects" })
  }

  if (isLoadingProjects) {
    return (
      <div className="p-6">
        <div className="flex items-center justify-center h-64">
          <p className="text-gray-500">Loading project details...</p>
        </div>
      </div>
    )
  }

  if (!project) {
    return (
      <div className="p-6">
        <div className="flex items-center justify-center h-64">
          <p className="text-red-500">Project not found</p>
        </div>
      </div>
    )
  }

  // Check if ALL metrics and dimensions are selected (not just some)
  const allMetricsSelected = metrics.length > 0 && selectedMetrics.length === metrics.length
  const allDimensionsSelected = dimensions.length > 0 && selectedDimensions.length === dimensions.length
  const allKPIsSelected = kpis.length > 0 && selectedKPIs.length === kpis.length

  // Check if preview should be enabled (all metrics and dimensions must be selected)
  const hasSelections =
    selectedGoals.length > 0 &&
    selectedCategories.length > 0 &&
    allKPIsSelected

  // Determine which sections to show based on current selections
  const showKpiCategories = selectedGoals.length > 0
  const showKpis = showKpiCategories && selectedCategories.length > 0
  const showMetricsAndDimensions = showKpis && selectedKPIs.length > 0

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
        projectTitle={project.title}
        onBack={toggleSummary}
        onUpdateSelections={handleUpdateSelections}
        completeData={completeKpiData}
      />
    )
  }

  return (
    <div className="p-6">
      {/* Header with back button and project info */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center">
          <button onClick={handleBack} className="mr-4 text-gray-500 hover:text-gray-700">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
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
              <span className="bg-blue-100 text-blue-800 text-xs px-2 py-1 rounded">{project?.project_platform}</span>
              <span className="bg-purple-100 text-purple-800 text-xs px-2 py-1 rounded">
                {project?.project_industry}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Selection Form - Using flex for proper height distribution */}
      <div className="bg-white p-6 rounded-md shadow-sm mb-6 flex flex-col h-[75vh]">
        <div className="flex items-center justify-between border-b pb-4 mb-6">
          <h2 className="text-sm font-bold">Select KPIs and metrics</h2>
          <button
            onClick={toggleSummary}
            className="bg-black text-sm text-white py-2 px-3 rounded-md hover:bg-gray-800 transition-colors"
          >
            {showSummary ? "Back" : "Preview"}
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
                    const isSelected = selectedGoals.some((g) => g.id === goal.id)

                    return (
                      <div
                        key={goal.id}
                        data-id={goal.id}
                        className={`flex items-start ${getLeftBorderClass(goal.id, "goal")} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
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
                    )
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
                <p className="text-gray-500 text-sm">Loading categories...</p>
              ) : (
                <div className="flex-1 overflow-y-auto cst-scroll-thin">
                  <div className="space-y-2 py-1">
                    {kpiCategories.map((category) => {
                      const isSelected = selectedCategories.some((c) => c.kpi_category_id === category.kpi_category_id)

                      return (
                        <div
                          key={category.kpi_category_id}
                          data-id={category.kpi_category_id}
                          className={`flex items-start ${getLeftBorderClass(category.kpi_category_id, "category")} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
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
                      )
                    })}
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
              {/* Add Select All/Deselect All button */}

              {/* Rest of your existing KPI section code... */}
              {isLoadingKpis ? (
                <p className="text-gray-500 text-sm">Loading KPIs...</p>
              ) : (
                <div className="flex-1 overflow-y-auto cst-scroll-thin">
                  <div className="space-y-2 py-1">
                    {kpis.map((kpi) => {
                      const isSelected = selectedKPIs.some((k) => k.kpi_id === kpi.kpi_id)

                      return (
                        <div
                          key={kpi.kpi_id}
                          data-id={kpi.kpi_id}
                          className={`flex items-start ${getLeftBorderClass(kpi.kpi_id, "kpi")} rounded-r-md my-1 hover:bg-gray-100 transition-colors duration-150 p-2`}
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
                      )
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
                <p className="text-gray-500 text-sm">No metrics available</p>
              ) : (
                <div className="flex-1 overflow-y-auto cst-scroll-thin">
                  <div className="space-y-2 py-1">
                    {metrics.map((metric) => {
                      // const isSelected = selectedMetrics.some((m) => m.metric_id === metric.metric_id)

                      return (
                        <div
                          key={metric.metric_id || `metric-${metric.metric_name}-${Math.random()}`}
                          data-id={metric.metric_id}
                          className={`flex items-start ${getLeftBorderClass(metric.metric_id, "metric")} rounded-r-md my-1 transition-colors duration-150 p-2`}
                        >
                          {/* <input
                            type="checkbox"
                            id={`metric-${metric.metric_id || metric.metric_name}`}
                            checked={isSelected}
                            onChange={() => handleMetricToggle(metric)}
                            className="mt-[2px] mr-2"
                          /> */}
                          <label
                            htmlFor={`metric-${metric.metric_id || metric.metric_name}`}
                            className="cursor-pointer text-xs"
                          >
                            {metric.metric_name}
                          </label>
                        </div>
                      )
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
                <p className="text-gray-500 text-sm">Loading dimensions...</p>
              ) : dimensions.length === 0 ? (
                <p className="text-gray-500 text-sm">No dimensions available</p>
              ) : (
                <div className="flex-1 overflow-y-auto cst-scroll-thin">
                  <div className="space-y-2 py-1">
                    {dimensions.map((dimension) => {
                      // const isSelected = selectedDimensions.some((d) => d.dimension_id === dimension.dimension_id)

                      return (
                        <div
                          key={dimension.dimension_id || `dimension-${dimension.dimension_name}-${Math.random()}`}
                          data-id={dimension.dimension_id}
                          className={`flex items-start ${getLeftBorderClass(dimension.dimension_id, "dimension")} rounded-r-md my-1 transition-colors duration-150 p-2`}
                        >
                          {/* <input
                            type="checkbox"
                            id={`dimension-${dimension.dimension_id || dimension.dimension_name}`}
                            checked={isSelected}
                            onChange={() => handleDimensionToggle(dimension)}
                            className="mt-[2px] mr-2"
                          /> */}
                          <label
                            htmlFor={`dimension-${dimension.dimension_id || dimension.dimension_name}`}
                            className="cursor-pointer text-xs"
                          >
                            {dimension.dimension_name}
                          </label>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <ToastContainer toasts={toasts} removeToast={removeToast} />
      <style dangerouslySetInnerHTML={{ __html: toastStyles }} />
    </div>
  )
}

export default ProjectDetailsScreen