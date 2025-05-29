"use client"

import React, { useState, useEffect, useRef } from "react"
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

const fetchCompleteDetails = async (kpiId, projectId) => {
  try {
    const response = await fetch(`${API_BASE_URL}/kpis/${kpiId}/${projectId}/complete-details`)
    const data = await response.json()
    return data
  } catch (error) {
    console.error(`Error fetching complete details for KPI ${kpiId}:`, error)
    return { metrics: { data: [] }, dimensions: { data: [] } }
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

// Selection Summary component with fixed reference issues
// Selection Summary component with improved UI
// Selection Summary component with improved UI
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
  completeData = {},
}) => {
  // State to track which cards are in edit mode
  const [editModeCards, setEditModeCards] = useState({})

  // Card-specific state for storing changes during edit mode
  const [cardData, setCardData] = useState({})

  // State for popups
  const [metricsPopupOpen, setMetricsPopupOpen] = useState(false)
  const [dimensionsPopupOpen, setDimensionsPopupOpen] = useState(false)
  const [currentCardId, setCurrentCardId] = useState(null)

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

  // State for custom input in dropdowns
  const [customEventIndex, setCustomEventIndex] = useState(null)
  const [customEventValue, setCustomEventValue] = useState("")
  const [customEVarIndex, setCustomEVarIndex] = useState(null)
  const [customEVarValue, setCustomEVarValue] = useState("")
  const [customPropIndex, setCustomPropIndex] = useState(null)
  const [customPropValue, setCustomPropValue] = useState("")

  // State for custom input when adding new items
  const [newCustomEvent, setNewCustomEvent] = useState(false)
  const [newCustomEventValue, setNewCustomEventValue] = useState("")
  const [newCustomEVar, setNewCustomEVar] = useState(false)
  const [newCustomEVarValue, setNewCustomEVarValue] = useState("")
  const [newCustomProp, setNewCustomProp] = useState(false)
  const [newCustomPropValue, setNewCustomPropValue] = useState("")

  // Functions for metric editing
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

  // Functions for dimension editing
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

  // Functions for adding new items
  const addNewMetric = () => {
    const eventToAdd = newCustomEvent ? newCustomEventValue : newEventValue

    if (!currentCardId || !newMetricValue.trim() || !eventToAdd.trim()) {
      // Don't add if either field is empty
      return
    }

    const newMetric = {
      name: newMetricValue,
      is_custom: true,
      events: [{ name: eventToAdd, is_custom: newCustomEvent }]
    }
    const updatedMetrics = [...cardData[currentCardId].metrics, newMetric]

    updateCardData(currentCardId, "metrics", updatedMetrics)
    setAddingMetric(false)
    setNewMetricValue("")
    setNewEventValue("")
    setNewCustomEvent(false)
    setNewCustomEventValue("")
  }

  const addNewDimension = () => {
    const eVarToAdd = newCustomEVar ? newCustomEVarValue : newEVarValue
    const propToAdd = newCustomProp ? newCustomPropValue : newPropValue

    if (!currentCardId || !newDimensionValue.trim() || !eVarToAdd.trim() || !propToAdd.trim()) {
      // Don't add if any field is empty
      return
    }

    const newDimension = {
      name: newDimensionValue,
      is_custom: true,
      evars: [{ name: eVarToAdd, is_custom: newCustomEVar }],
      properties: [{ name: propToAdd, is_custom: newCustomProp }]
    }
    const updatedDimensions = [...cardData[currentCardId].dimensions, newDimension]

    updateCardData(currentCardId, "dimensions", updatedDimensions)
    setAddingDimension(false)
    setNewDimensionValue("")
    setNewEVarValue("")
    setNewPropValue("")
    setNewCustomEVar(false)
    setNewCustomEVarValue("")
    setNewCustomProp(false)
    setNewCustomPropValue("")
  }

  // Update metric's event with custom support
  const updateMetricEvent = (metricIndex, eventValue) => {
    if (!currentCardId) return

    const updatedMetrics = [...cardData[currentCardId].metrics]
    const metric = updatedMetrics[metricIndex]

    if (!metric.events) {
      metric.events = []
    }

    if (eventValue === "custom") {
      setCustomEventIndex(metricIndex)
      setCustomEventValue("")
    } else {
      // Clear existing events and set the new one
      metric.events = eventValue ? [{ name: eventValue, is_custom: false }] : []
      updateCardData(currentCardId, "metrics", updatedMetrics)
    }
  }

  // Save custom event
  const saveCustomEvent = (metricIndex) => {
    if (!currentCardId || !customEventValue.trim()) {
      setCustomEventIndex(null)
      setCustomEventValue("")
      return
    }

    const updatedMetrics = [...cardData[currentCardId].metrics]
    const metric = updatedMetrics[metricIndex]
    metric.events = [{ name: customEventValue, is_custom: true }]

    updateCardData(currentCardId, "metrics", updatedMetrics)
    setCustomEventIndex(null)
    setCustomEventValue("")
  }

  // Update dimension's eVar with custom support
  const updateDimensionEVar = (dimensionIndex, eVarValue) => {
    if (!currentCardId) return

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]

    if (!dimension.evars) {
      dimension.evars = []
    }

    if (eVarValue === "custom") {
      setCustomEVarIndex(dimensionIndex)
      setCustomEVarValue("")
    } else {
      // Clear existing evars and set the new one
      dimension.evars = eVarValue ? [{ name: eVarValue, is_custom: false }] : []
      updateCardData(currentCardId, "dimensions", updatedDimensions)
    }
  }

  // Save custom eVar
  const saveCustomEVar = (dimensionIndex) => {
    if (!currentCardId || !customEVarValue.trim()) {
      setCustomEVarIndex(null)
      setCustomEVarValue("")
      return
    }

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]
    dimension.evars = [{ name: customEVarValue, is_custom: true }]

    updateCardData(currentCardId, "dimensions", updatedDimensions)
    setCustomEVarIndex(null)
    setCustomEVarValue("")
  }

  // Update dimension's prop with custom support
  const updateDimensionProp = (dimensionIndex, propValue) => {
    if (!currentCardId) return

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]

    if (!dimension.properties) {
      dimension.properties = []
    }

    if (propValue === "custom") {
      setCustomPropIndex(dimensionIndex)
      setCustomPropValue("")
    } else {
      // Clear existing props and set the new one
      dimension.properties = propValue ? [{ name: propValue, is_custom: false }] : []
      updateCardData(currentCardId, "dimensions", updatedDimensions)
    }
  }

  // Save custom prop
  const saveCustomProp = (dimensionIndex) => {
    if (!currentCardId || !customPropValue.trim()) {
      setCustomPropIndex(null)
      setCustomPropValue("")
      return
    }

    const updatedDimensions = [...cardData[currentCardId].dimensions]
    const dimension = updatedDimensions[dimensionIndex]
    dimension.properties = [{ name: customPropValue, is_custom: true }]

    updateCardData(currentCardId, "dimensions", updatedDimensions)
    setCustomPropIndex(null)
    setCustomPropValue("")
  }

  // Create local copies of available items for dropdowns
  const [availableMetrics, setAvailableMetrics] = useState([])
  const [availableDimensions, setAvailableDimensions] = useState([])
  const [availableEvents, setAvailableEvents] = useState([])
  const [availableEVars, setAvailableEVars] = useState([])
  const [availableProps, setAvailableProps] = useState([])

  // Initialize available items for dropdowns
  useEffect(() => {
    setAvailableMetrics(metrics || [])
    setAvailableDimensions(dimensions || [])
    setAvailableEvents(events || [])
    setAvailableEVars(eVars || [])
    setAvailableProps(props || [])
  }, [metrics, dimensions, events, eVars, props])

  // Initialize card data when component mounts or when completeData changes
  useEffect(() => {
    const initialCardData = {}

    // First extract all events, eVars, and props from complete data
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

    goals.forEach((goal, goalIndex) => {
      categories.forEach((category, catIndex) => {
        kpis.forEach((kpi, kpiIndex) => {
          const cardId = `${goalIndex}-${catIndex}-${kpiIndex}`
          const kpiId = kpi.kpi_id

          // Check if we have complete data for this KPI
          const kpiCompleteData = kpiId && completeData[kpiId]

          if (kpiCompleteData) {
            // For each KPI, preserve metrics with their associated events
            const metricsWithEvents =
              kpiCompleteData.metrics?.data?.map((metric) => {
                // Copy the metric and include its events
                return {
                  ...metric,
                  events: metric.events?.data || [],
                }
              }) || []

            // For each KPI, preserve dimensions with their associated eVars and props
            const dimensionsWithDetails =
              kpiCompleteData.dimensions?.data?.map((dimension) => {
                // Copy the dimension and include its eVars and props
                return {
                  ...dimension,
                  evars: dimension.evars?.data || [],
                  properties: dimension.properties?.data || [],
                }
              }) || []

            // Extract events from all metrics for this KPI
            const extractedEvents = []
            metricsWithEvents.forEach((metric) => {
              if (metric.events && Array.isArray(metric.events)) {
                metric.events.forEach((event) => {
                  const eventName = event.name || event.event_name || ""
                  if (eventName && !extractedEvents.includes(eventName)) {
                    extractedEvents.push(eventName)
                  }
                })
              }
            })

            // Extract eVars and props from all dimensions for this KPI
            const extractedEVars = []
            const extractedProps = []
            dimensionsWithDetails.forEach((dimension) => {
              // Extract eVars
              if (dimension.evars && Array.isArray(dimension.evars)) {
                dimension.evars.forEach((evar) => {
                  const evarName = evar.name || evar.evar_name || ""
                  if (evarName && !extractedEVars.includes(evarName)) {
                    extractedEVars.push(evarName)
                  }
                })
              }

              // Extract props
              if (dimension.properties && Array.isArray(dimension.properties)) {
                dimension.properties.forEach((prop) => {
                  const propName = prop.name || prop.property_name || ""
                  if (propName && !extractedProps.includes(propName)) {
                    extractedProps.push(propName)
                  }
                })
              }
            })

            // Use the complete data with preserved relationships
            initialCardData[cardId] = {
              metrics: metricsWithEvents,
              dimensions: dimensionsWithDetails,
              events: extractedEvents.length > 0 ? extractedEvents : defaultEvents,
              eVars: extractedEVars.length > 0 ? extractedEVars : defaultEVars,
              props: extractedProps.length > 0 ? extractedProps : defaultProps,
            }
          } else {
            // Fall back to the passed in data if no complete data available
            initialCardData[cardId] = {
              metrics: metrics.length > 0 ? [...metrics] : [],
              dimensions: dimensions.length > 0 ? [...dimensions] : [],
              events: defaultEvents,
              eVars: defaultEVars,
              props: defaultProps,
            }
          }
          // Ensure all arrays exist even if empty
          if (!initialCardData[cardId].events) initialCardData[cardId].events = []
          if (!initialCardData[cardId].eVars) initialCardData[cardId].eVars = []
          if (!initialCardData[cardId].props) initialCardData[cardId].props = []
        })
      })
    })

    setCardData(initialCardData)
  }, [goals, categories, kpis, metrics, dimensions, events, eVars, props, completeData])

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
    setCustomEventIndex(null)
    setCustomEVarIndex(null)
    setCustomPropIndex(null)
    setNewCustomEvent(false)
    setNewCustomEventValue("")
    setNewCustomEVar(false)
    setNewCustomEVarValue("")
    setNewCustomProp(false)
    setNewCustomPropValue("")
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

  const isAnyCardEditing = Object.values(editModeCards).some(isEditing => isEditing)

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-4">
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

      {goals.map((goal, goalIndex) =>
        categories.map((category, catIndex) =>
          kpis.map((kpi, kpiIndex) => {
            // Create a unique ID for each card
            const cardId = `${goalIndex}-${catIndex}-${kpiIndex}`
            const isEditing = editModeCards[cardId] || false
            const cardMetrics = cardData[cardId]?.metrics || []
            const cardDimensions = cardData[cardId]?.dimensions || []
            const cardEvents = cardData[cardId]?.events || []
            const cardEVars = cardData[cardId]?.eVars || []
            const cardProps = cardData[cardId]?.props || []

            return (
              <div key={cardId} className="bg-white border border-gray-200 rounded-md p-6 mb-4">
                <div className="grid grid-cols-[40%,20%,20%,20%] gap-4 mb-4 border-b pb-4">
                  <div className="flex">
                    <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
                    <p className="text-black text-sm ml-1">{getDisplayName(goal)}</p>
                  </div>
                  <div className="flex">
                    <h3 className="font-semibold text-gray-700 text-sm">KPI Category:</h3>
                    <p className="text-black text-sm ml-1">{category.kpi_category_name || getDisplayName(category)}</p>
                  </div>
                  <div className="flex">
                    <h3 className="font-semibold text-gray-700 text-sm">KPI:</h3>
                    <p className="text-black text-sm ml-1">{kpi.kpi_name || getDisplayName(kpi)}</p>
                  </div>
                  <div className="flex flex-col items-end self-start mr-12 space-y-2">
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
                    <div className="mb-4 pl-[20px]">
                      <div className="grid grid-cols-[50%,50%] items-start gap-2">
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
                              <div className="text-sm list-item list-disc flex justify-between items-center">
                                {isEditing && editingMetricIndex === index ? (
                                  <div className="flex items-center w-full">
                                    <input
                                      type="text"
                                      value={editingMetricValue}
                                      onChange={(e) => setEditingMetricValue(e.target.value)}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') saveMetricEdit(index);
                                        if (e.key === 'Escape') cancelMetricEdit();
                                      }}
                                      className="border rounded px-2 py-1 text-sm flex-1"
                                      autoFocus
                                    />
                                  </div>
                                ) : (
                                  <span>{getDisplayName(metric)}</span>
                                )}
                              </div>

                              {/* Events column */}
                              <div className="flex justify-between items-center">
                                {isEditing && editingMetricIndex === index ? (
                                  <>
                                    {customEventIndex === index ? (
                                      <div className="flex items-center">
                                        <input
                                          type="text"
                                          value={customEventValue}
                                          onChange={(e) => setCustomEventValue(e.target.value)}
                                          onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                              e.preventDefault();
                                              saveCustomEvent(index);
                                            }
                                            if (e.key === 'Escape') {
                                              setCustomEventIndex(null);
                                              setCustomEventValue("");
                                            }
                                          }}
                                          placeholder="Enter custom event"
                                          className="border rounded px-2 py-1 text-sm w-[130px] mr-1"
                                          autoFocus
                                        />
                                        <button
                                          onClick={() => {
                                            setCustomEventIndex(null);
                                            setCustomEventValue("");
                                          }}
                                          className="text-gray-400 hover:text-gray-600"
                                          title="Back to dropdown"
                                        >
                                          <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                                          </svg>
                                        </button>
                                      </div>
                                    ) : (
                                      <SearchableSelect
                                        value={getCurrentEvent(metric)}
                                        onChange={(value) => updateMetricEvent(index, value)}
                                        options={availableEvents}
                                        placeholder="Select event"
                                        className="w-[250px]"
                                        selectedItems={cardMetrics.flatMap(m => m.events || [])}
                                        onCustomSelect={() => setCustomEventIndex(index)}
                                      />
                                    )}
                                    <div className="flex items-center ml-2">
                                      <button
                                        onClick={() => {
                                          if (customEventIndex === index) {
                                            saveCustomEvent(index);
                                          }
                                          saveMetricEdit(index);
                                        }}
                                        className="text-green-500 hover:text-green-700 mr-1"
                                        title="Save"
                                      >
                                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                        </svg>
                                      </button>
                                      <button
                                        onClick={() => {
                                          cancelMetricEdit();
                                          setCustomEventIndex(null);
                                          setCustomEventValue("");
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
                                  <>
                                    <div className="flex flex-wrap gap-1">
                                      {metric.events && metric.events.length > 0 ? (
                                        metric.events.map((event, eventIndex) => (
                                          <div
                                            key={`event-${eventIndex}`}
                                            className="bg-gray-100 rounded px-2 py-1 text-xs"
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
                                        className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0"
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
                                            d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                                          />
                                        </svg>
                                      </button>
                                    )}
                                  </>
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
                                  {newCustomEvent ? (
                                    <>
                                      <input
                                        type="text"
                                        value={newCustomEventValue}
                                        onChange={(e) => setNewCustomEventValue(e.target.value)}
                                        onKeyDown={(e) => {
                                          if (e.key === 'Enter' && newMetricValue.trim() && newCustomEventValue.trim()) {
                                            e.preventDefault();
                                            addNewMetric();
                                          }
                                          if (e.key === 'Escape') {
                                            setNewCustomEvent(false);
                                            setNewCustomEventValue("");
                                          }
                                        }}
                                        placeholder="Enter custom event"
                                        className="border rounded px-2 py-1 text-sm w-[130px] mr-1"
                                        autoFocus
                                      />
                                      <button
                                        onClick={() => {
                                          setNewCustomEvent(false);
                                          setNewCustomEventValue("");
                                        }}
                                        className="text-gray-400 hover:text-gray-600 mr-2"
                                        title="Back to dropdown"
                                      >
                                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                                        </svg>
                                      </button>
                                    </>
                                  ) : (
                                    <SearchableSelect
                                      value={newEventValue}
                                      onChange={(value) => setNewEventValue(value)}
                                      options={availableEvents}
                                      placeholder="Select event"
                                      className="w-[250px] mr-2"
                                      selectedItems={cardMetrics.flatMap(m => m.events || [])}
                                      onCustomSelect={() => {
                                        setNewCustomEvent(true);
                                        setNewEventValue("");
                                      }}
                                    />
                                  )}
                                  <button
                                    onClick={addNewMetric}
                                    disabled={!newMetricValue.trim() || (!newEventValue.trim() && !newCustomEventValue.trim())}
                                    className={`${newMetricValue.trim() && (newEventValue.trim() || newCustomEventValue.trim())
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
                                      setNewCustomEvent(false);
                                      setNewCustomEventValue("");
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

                  <div className="flex flex-col w-1/2">
                    <div className="mb-4 pl-[20px]">
                      <div className="grid grid-cols-[40%,30%,30%] items-start gap-2">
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
                              <div className="text-sm list-item list-disc flex justify-between items-center">
                                {isEditing && editingDimensionIndex === index ? (
                                  <div className="flex items-center w-full">
                                    <input
                                      type="text"
                                      value={editingDimensionValue}
                                      onChange={(e) => setEditingDimensionValue(e.target.value)}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter') saveDimensionEdit(index);
                                        if (e.key === 'Escape') cancelDimensionEdit();
                                      }}
                                      className="border rounded px-2 py-1 text-sm flex-1"
                                      autoFocus
                                    />
                                  </div>
                                ) : (
                                  <span>{getDisplayName(dimension)}</span>
                                )}
                              </div>

                              {/* eVars column */}
                              <div className="flex justify-between items-center">
                                {isEditing && editingDimensionIndex === index ? (
                                  <>
                                    {customEVarIndex === index ? (
                                      <div className="flex items-center">
                                        <input
                                          type="text"
                                          value={customEVarValue}
                                          onChange={(e) => setCustomEVarValue(e.target.value)}
                                          onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                              e.preventDefault();
                                              saveCustomEVar(index);
                                            }
                                            if (e.key === 'Escape') {
                                              setCustomEVarIndex(null);
                                              setCustomEVarValue("");
                                            }
                                          }}
                                          placeholder="Enter custom eVar"
                                          className="border rounded px-2 py-1 text-sm w-[100px] mr-1"
                                          autoFocus
                                        />
                                        <button
                                          onClick={() => {
                                            setCustomEVarIndex(null);
                                            setCustomEVarValue("");
                                          }}
                                          className="text-gray-400 hover:text-gray-600"
                                          title="Back to dropdown"
                                        >
                                          <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                                          </svg>
                                        </button>
                                      </div>
                                    ) : (
                                      <SearchableSelect
                                        value={getCurrentEVar(dimension)}
                                        onChange={(value) => updateDimensionEVar(index, value)}
                                        options={availableEVars}
                                        placeholder="Select eVar"
                                        className="w-[250px]"
                                        selectedItems={cardDimensions.flatMap(d => d.evars || [])}
                                        onCustomSelect={() => setCustomEVarIndex(index)}
                                      />
                                    )}
                                  </>
                                ) : (
                                  <div className="flex flex-wrap gap-1">
                                    {dimension.evars && dimension.evars.length > 0 ? (
                                      dimension.evars.map((eVar, eVarIndex) => (
                                        <div
                                          key={`evar-${eVarIndex}`}
                                          className="bg-gray-100 rounded px-2 py-1 text-xs"
                                        >
                                          {eVar.name || eVar.evar_name || eVar}
                                        </div>
                                      ))
                                    ) : (
                                      <span className="text-gray-400 text-xs italic">No eVar</span>
                                    )}
                                  </div>
                                )}
                              </div>

                              {/* Props column */}
                              <div className="flex justify-between items-center">
                                {isEditing && editingDimensionIndex === index ? (
                                  <>
                                    {customPropIndex === index ? (
                                      <div className="flex items-center">
                                        <input
                                          type="text"
                                          value={customPropValue}
                                          onChange={(e) => setCustomPropValue(e.target.value)}
                                          onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                              e.preventDefault();
                                              saveCustomProp(index);
                                            }
                                            if (e.key === 'Escape') {
                                              setCustomPropIndex(null);
                                              setCustomPropValue("");
                                            }
                                          }}
                                          placeholder="Enter custom prop"
                                          className="border rounded px-2 py-1 text-sm w-[100px] mr-1"
                                          autoFocus
                                        />
                                        <button
                                          onClick={() => {
                                            setCustomPropIndex(null);
                                            setCustomPropValue("");
                                          }}
                                          className="text-gray-400 hover:text-gray-600"
                                          title="Back to dropdown"
                                        >
                                          <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                                          </svg>
                                        </button>
                                      </div>
                                    ) : (
                                      <SearchableSelect
                                        value={getCurrentProp(dimension)}
                                        onChange={(value) => updateDimensionProp(index, value)}
                                        options={availableProps}
                                        placeholder="Select prop"
                                        className="w-[200px]"
                                        selectedItems={cardDimensions.flatMap(d => d.properties || [])}
                                        onCustomSelect={() => setCustomPropIndex(index)}
                                      />
                                    )}
                                    <div className="flex items-center ml-2">
                                      <button
                                        onClick={() => {
                                          if (customEVarIndex === index) {
                                            saveCustomEVar(index);
                                          }
                                          if (customPropIndex === index) {
                                            saveCustomProp(index);
                                          }
                                          saveDimensionEdit(index);
                                        }}
                                        className="text-green-500 hover:text-green-700 mr-1"
                                        title="Save"
                                      >
                                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                        </svg>
                                      </button>
                                      <button
                                        onClick={() => {
                                          cancelDimensionEdit();
                                          setCustomEVarIndex(null);
                                          setCustomEVarValue("");
                                          setCustomPropIndex(null);
                                          setCustomPropValue("");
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
                                  <>
                                    <div className="flex flex-wrap gap-1">
                                      {dimension.properties && dimension.properties.length > 0 ? (
                                        dimension.properties.map((prop, propIndex) => (
                                          <div
                                            key={`prop-${propIndex}`}
                                            className="bg-gray-100 rounded px-2 py-1 text-xs"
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
                                        className="text-blue-500 hover:text-blue-700 ml-2 flex-shrink-0"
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
                                            d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                                          />
                                        </svg>
                                      </button>
                                    )}
                                  </>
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
                                  {newCustomEVar ? (
                                    <input
                                      type="text"
                                      value={newCustomEVarValue}
                                      onChange={(e) => setNewCustomEVarValue(e.target.value)}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter' && newDimensionValue.trim() && newCustomEVarValue.trim() && (newPropValue.trim() || newCustomPropValue.trim())) {
                                          e.preventDefault();
                                          addNewDimension();
                                        }
                                        if (e.key === 'Escape') {
                                          setNewCustomEVar(false);
                                          setNewCustomEVarValue("");
                                        }
                                      }}
                                      placeholder="Enter custom eVar"
                                      className="border rounded px-2 py-1 text-sm w-full"
                                      autoFocus
                                    />
                                  ) : (
                                    <SearchableSelect
                                      value={newEVarValue}
                                      onChange={(value) => setNewEVarValue(value)}
                                      options={availableEVars}
                                      placeholder="Select eVar"
                                      className="w-full"
                                      selectedItems={cardDimensions.flatMap(d => d.evars || [])}
                                      onCustomSelect={() => {
                                        setNewCustomEVar(true);
                                        setNewEVarValue("");
                                      }}
                                    />
                                  )}
                                </div>
                                <div className="text-sm flex items-center">
                                  {newCustomProp ? (
                                    <input
                                      type="text"
                                      value={newCustomPropValue}
                                      onChange={(e) => setNewCustomPropValue(e.target.value)}
                                      onKeyDown={(e) => {
                                        if (e.key === 'Enter' && newDimensionValue.trim() && (newEVarValue.trim() || newCustomEVarValue.trim()) && newCustomPropValue.trim()) {
                                          e.preventDefault();
                                          addNewDimension();
                                        }
                                        if (e.key === 'Escape') {
                                          setNewCustomProp(false);
                                          setNewCustomPropValue("");
                                        }
                                      }}
                                      placeholder="Enter custom prop"
                                      className="border rounded px-2 py-1 text-sm w-[100px] mr-2"
                                      autoFocus
                                    />
                                  ) : (
                                    <SearchableSelect
                                      value={newPropValue}
                                      onChange={(value) => setNewPropValue(value)}
                                      options={availableProps}
                                      placeholder="Select prop"
                                      className="w-[250px] mr-2"
                                      selectedItems={cardDimensions.flatMap(d => d.properties || [])}
                                      onCustomSelect={() => {
                                        setNewCustomProp(true);
                                        setNewPropValue("");
                                      }}
                                    />
                                  )}
                                  <button
                                    onClick={addNewDimension}
                                    disabled={!newDimensionValue.trim() || (!newEVarValue.trim() && !newCustomEVarValue.trim()) || (!newPropValue.trim() && !newCustomPropValue.trim())}
                                    className={`${newDimensionValue.trim() && (newEVarValue.trim() || newCustomEVarValue.trim()) && (newPropValue.trim() || newCustomPropValue.trim())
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
                                      setNewCustomEVar(false);
                                      setNewCustomEVarValue("");
                                      setNewCustomProp(false);
                                      setNewCustomPropValue("");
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
          }),
        ),
      )}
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
        className={`w-full text-left px-2 py-1 text-sm border rounded focus:outline-none focus:ring-2 focus:ring-blue-500 ${className}`}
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
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
              <svg
                className="absolute right-3 top-2.5 h-4 w-4 text-gray-400"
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
              <div className="px-4 py-3 text-sm text-gray-500 text-center">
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

  // Fetch project data
  const { data: projects = [], isLoading: isLoadingProjects } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  })

  const project = projects.find((p) => p.id?.toString() === projectId)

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
          // Make API call with both category IDs and goal IDs
          const fetchedKpis = await fetchKpisByCategory(categoryIds, goalIds)

          // Map each KPI to its parent category
          fetchedKpis.forEach((kpi) => {
            // Map to the category ID from the response
            kpiToCategoryMap[kpi.kpi_id] = kpi.kpi_category_id
          })

          setKpis(fetchedKpis)
          setKpiCategoryMap(kpiToCategoryMap)
        }
      } catch (error) {
        console.error("Error fetching KPIs:", error)
        setKpis([])
      }

      setIsLoadingKpis(false)
    }

    loadKpis()
  }, [selectedCategories, selectedGoals]) // Added selectedGoals to the dependency array

  // Updated useEffect for fetching metrics and dimensions when KPIs are selected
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
        // Process each KPI individually to maintain proper parent-child relationships
        const allMetrics = []
        const allDimensions = []

        for (const kpi of selectedKPIs) {
          const kpiId = kpi.kpi_id
          if (!kpiId) continue

          // Make API call for this specific KPI
          const responseData = await fetchMetricsAndDimensions([kpiId])
          console.log(`Response for KPI ${kpiId}:`, responseData)

          // Check if response has the expected format
          if (responseData.metrics && Array.isArray(responseData.metrics)) {
            // Handle flat response format
            responseData.metrics.forEach(metric => {
              if (!allMetrics.some(existing => existing.metric_id === metric.metric_id)) {
                allMetrics.push(metric)
                // Map this metric to its parent KPI
                metricToKpiMap[metric.metric_id] = kpiId
              }
            })
          } else if (responseData[kpiId.toString()]) {
            // Handle nested response format (original paste.txt format)
            const kpiData = responseData[kpiId.toString()]

            if (kpiData.metrics && kpiData.metrics.data && Array.isArray(kpiData.metrics.data)) {
              kpiData.metrics.data.forEach(metric => {
                if (!allMetrics.some(existing => existing.metric_id === metric.metric_id)) {
                  allMetrics.push(metric)
                  metricToKpiMap[metric.metric_id] = kpiId
                }
              })
            }
          }

          // Handle dimensions
          if (responseData.dimensions && Array.isArray(responseData.dimensions)) {
            // Handle flat response format
            responseData.dimensions.forEach(dimension => {
              if (!allDimensions.some(existing => existing.dimension_id === dimension.dimension_id)) {
                allDimensions.push(dimension)
                // Map this dimension to its parent KPI
                dimensionToKpiMap[dimension.dimension_id] = kpiId
              }
            })
          } else if (responseData[kpiId.toString()]) {
            // Handle nested response format (original paste.txt format)
            const kpiData = responseData[kpiId.toString()]

            if (kpiData.dimensions && kpiData.dimensions.data && Array.isArray(kpiData.dimensions.data)) {
              kpiData.dimensions.data.forEach(dimension => {
                if (!allDimensions.some(existing => existing.dimension_id === dimension.dimension_id)) {
                  allDimensions.push(dimension)
                  dimensionToKpiMap[dimension.dimension_id] = kpiId
                }
              })
            }
          }
        }

        console.log('Final metrics:', allMetrics)
        console.log('Final dimensions:', allDimensions)
        console.log('Metric to KPI map:', metricToKpiMap)
        console.log('Dimension to KPI map:', dimensionToKpiMap)

        // Update state with properly mapped collections
        setMetrics(allMetrics)
        setDimensions(allDimensions)
        setMetricKpiMap(metricToKpiMap)
        setDimensionKpiMap(dimensionToKpiMap)

        // Automatically select all metrics and dimensions when fetched
        setSelectedMetrics(allMetrics)
        setSelectedDimensions(allDimensions)
      } catch (error) {
        console.error("Error fetching metrics and dimensions:", error)
        setMetrics([])
        setDimensions([])
      }

      setIsLoadingMetricsAndDimensions(false)
    }

    loadMetricsAndDimensions()
  }, [selectedKPIs])

  // Extract events, eVars, and props from complete details
  const extractDetailsData = (completeData) => {
    const allEvents = []
    const allEVars = []
    const allProps = []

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

    return { allEvents, allEVars, allProps }
  }

  // Fetch complete details for all selected KPIs
  const loadCompleteDetails = async () => {
    if (!selectedKPIs.length) return {}

    setIsLoadingCompleteDetails(true)
    const detailsData = {}

    try {
      for (const kpi of selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (kpiId) {
          try {
            const details = await fetchCompleteDetails(kpiId, projectId)
            if (details) {
              detailsData[kpiId] = details
            }
          } catch (error) {
            console.error(`Error fetching complete details for KPI ${kpiId}:`, error)
          }
        }
      }
      // Extract events, eVars, and props from complete details
      const { allEvents, allEVars, allProps } = extractDetailsData(detailsData)
      // Update state with extracted data
      setSelectedEvents(allEvents)
      setSelectedEVars(allEVars)
      setSelectedProps(allProps)
    } catch (error) {
      console.error("Error in loadCompleteDetails:", error)
    }

    setIsLoadingCompleteDetails(false)
    return detailsData
  }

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
      const newSelectedCategories = selectedCategories.filter((category) => {
        const categoryGoalId = categoryGoalMap[category.kpi_category_id]
        return categoryGoalId !== goal.id
      })

      // Find KPIs that belong to the removed categories and filter them out
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        const categoryId = kpiCategoryMap[kpi.kpi_id]
        const categoryGoalId = categoryGoalMap[categoryId]
        return categoryGoalId !== goal.id
      })

      // Find metrics that belong to the removed KPIs and filter them out
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id]
        if (!kpiId) return true // Keep metrics that don't have a mapped KPI

        const categoryId = kpiCategoryMap[kpiId]
        if (!categoryId) return true // Keep metrics whose KPI doesn't have a mapped category

        const categoryGoalId = categoryGoalMap[categoryId]
        return categoryGoalId !== goal.id
      })

      // Find dimensions that belong to the removed KPIs and filter them out
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id]
        if (!kpiId) return true // Keep dimensions that don't have a mapped KPI

        const categoryId = kpiCategoryMap[kpiId]
        if (!categoryId) return true // Keep dimensions whose KPI doesn't have a mapped category

        const categoryGoalId = categoryGoalMap[categoryId]
        return categoryGoalId !== goal.id
      })

      // Update all states
      setSelectedCategories(newSelectedCategories)
      setSelectedKPIs(newSelectedKPIs)
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)
    } else {
      // Just add this goal to selection (DO NOT add the color)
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

  // Toggle category selection
  const handleCategoryToggle = (category) => {
    let newSelectedCategories

    // Check if we're unchecking
    const isUnchecking = selectedCategories.some((c) => c.kpi_category_id === category.kpi_category_id)

    if (isUnchecking) {
      // Remove this category
      newSelectedCategories = selectedCategories.filter((c) => c.kpi_category_id !== category.kpi_category_id)

      // Find KPIs that belong to this category and filter them out
      const newSelectedKPIs = selectedKPIs.filter((kpi) => {
        return kpiCategoryMap[kpi.kpi_id] !== category.kpi_category_id
      })

      // Find metrics that belong to the removed KPIs and filter them out
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        const kpiId = metricKpiMap[metric.metric_id]
        if (!kpiId) return true // Keep metrics that don't have a mapped KPI

        return kpiCategoryMap[kpiId] !== category.kpi_category_id
      })

      // Find dimensions that belong to the removed KPIs and filter them out
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        const kpiId = dimensionKpiMap[dimension.dimension_id]
        if (!kpiId) return true // Keep dimensions that don't have a mapped KPI

        return kpiCategoryMap[kpiId] !== category.kpi_category_id
      })

      // Update all states
      setSelectedKPIs(newSelectedKPIs)
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)
    } else {
      // Just add this category to selection
      newSelectedCategories = [...selectedCategories, category]
    }

    // Update categories selection
    setSelectedCategories(newSelectedCategories)
  }

  // Toggle KPI selection
  const handleKPIToggle = (kpi) => {
    let newSelectedKPIs

    // Check if we're unchecking
    const isUnchecking = selectedKPIs.some((k) => k.kpi_id === kpi.kpi_id)

    if (isUnchecking) {
      // Remove this KPI
      newSelectedKPIs = selectedKPIs.filter((k) => k.kpi_id !== kpi.kpi_id)

      // Find metrics that belong to this KPI and filter them out
      const newSelectedMetrics = selectedMetrics.filter((metric) => {
        return metricKpiMap[metric.metric_id] !== kpi.kpi_id
      })

      // Find dimensions that belong to this KPI and filter them out
      const newSelectedDimensions = selectedDimensions.filter((dimension) => {
        return dimensionKpiMap[dimension.dimension_id] !== kpi.kpi_id
      })

      // Update metric and dimension states
      setSelectedMetrics(newSelectedMetrics)
      setSelectedDimensions(newSelectedDimensions)
    } else {
      // Just add this KPI to selection
      newSelectedKPIs = [...selectedKPIs, kpi]
    }

    // Update KPIs selection
    setSelectedKPIs(newSelectedKPIs)
  }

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
                const whereWhenToSet = event.where_when_to_set || ""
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

      // Now collect all dimensions and their eVars
      const allDimensions = new Map()

      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (!kpiId || !this.completeKpiData[kpiId]) continue

        const kpiCompleteData = this.completeKpiData[kpiId]

        if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
          kpiCompleteData.dimensions.data.forEach((dimension) => {
            if (dimension.evars && dimension.evars.data) {
              dimension.evars.data.forEach((evar) => {
                const evarName = evar.name || ""
                if (evarName) {
                  allDimensions.set(evarName, dimension.name || "")
                }
              })
            }
          })
        }
      }

      // Build event-specific dimension mappings based on the data patterns
      const eventDimensionPatterns = this.analyzeEventDimensionPatterns()

      // Sort implementations by a logical order
      const sortedImplementations = Array.from(eventImplementations.entries()).sort((a, b) => {
        // Define order based on common form flow
        const orderMap = {
          'On page load': 1,
          'On Form Load': 1,
          'On first input focus': 2,
          'On Form Start': 2,
          'On form submission success': 3,
          'On Form Completion': 3,
          'On API failure / reject': 4,
          'On Form Steps Completed': 4,
          'On step completion': 5,
          'On Abandonment': 5,
          'On final submit': 6,
          'On Form Completion Time': 6,
          'On error': 7,
          'On Validation Error': 7
        }

        const orderA = orderMap[a[0]] || 99
        const orderB = orderMap[b[0]] || 99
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

        // Determine which dimensions to include based on the metric/event context
        const dimensionsToInclude = this.getDimensionsForEvent(
          implementation.eventName,
          implementation.metricName,
          allDimensions,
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
    getDimensionsForEvent(eventName, metricName, allDimensions, techSpecDimension) {
      const dimensionsToInclude = new Map()

      // Extract eVar references from tech_spec_dimension
      const evarMatches = (techSpecDimension || "").match(/eVar\d+/g) || []

      // Based on the metric name, determine additional dimensions
      const metricLower = metricName.toLowerCase()

      // Common dimensions that appear in most events
      const commonDimensions = ['eVar41', 'eVar42', 'eVar43']

      // Add common dimensions first
      commonDimensions.forEach(evar => {
        if (allDimensions.has(evar)) {
          dimensionsToInclude.set(evar, allDimensions.get(evar))
        }
      })

      // Special cases based on metric names
      if (metricLower.includes('abandonment') || metricLower.includes('field abandonment')) {
        // For abandonment, add eVar44 first if it exists
        if (allDimensions.has('eVar44')) {
          const temp = new Map([['eVar44', allDimensions.get('eVar44')]])
          dimensionsToInclude.forEach((value, key) => temp.set(key, value))
          return temp
        }
      }

      if (metricLower.includes('validation error') || metricLower.includes('error')) {
        // For validation errors, add eVar47 first if it exists
        if (allDimensions.has('eVar47')) {
          const temp = new Map([['eVar47', allDimensions.get('eVar47')]])
          dimensionsToInclude.forEach((value, key) => temp.set(key, value))
          return temp
        }
      }

      // Add any additional eVars found in tech_spec_dimension
      evarMatches.forEach(evar => {
        if (allDimensions.has(evar) && !dimensionsToInclude.has(evar)) {
          dimensionsToInclude.set(evar, allDimensions.get(evar))
        }
      })

      return dimensionsToInclude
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

      // Collect all dimension names for the form object
      const formDimensions = new Map()
      
      // Process each KPI's data to extract dimension information
      for (const kpi of this.selectedKPIs) {
        const kpiId = kpi.kpi_id
        if (!kpiId || !this.completeKpiData[kpiId]) continue

        const kpiCompleteData = this.completeKpiData[kpiId]

        // Process dimensions to build the form object properties
        if (kpiCompleteData.dimensions && kpiCompleteData.dimensions.data) {
          kpiCompleteData.dimensions.data.forEach((dimension) => {
            const dimensionName = dimension.name || dimension.dimension_name || ""
            
            // Map dimension names to form properties based on their semantic meaning
            if (dimensionName.toLowerCase().includes('form name')) {
              formDimensions.set('name', dimensionName)
            } else if (dimensionName.toLowerCase().includes('form category')) {
              formDimensions.set('category', dimensionName)
            } else if (dimensionName.toLowerCase().includes('application status')) {
              formDimensions.set('applicationStatus', dimensionName)
            } else if (dimensionName.toLowerCase().includes('field abandonment')) {
              formDimensions.set('abandonedField', dimensionName)
            } else if (dimensionName.toLowerCase().includes('validation error')) {
              formDimensions.set('validationError', dimensionName)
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
              size: 24,
              color: "2E5F99"
            })
          ],
          spacing: { before: 300, after: 300 }
        })
      )

      // Create the datalayer array with all events
      const datalayerArray = []

      // Define the events and their special fields
      const eventConfigs = [
        {
          event: 'formLoad',
          includeFields: ['name', 'category', 'applicationStatus']
        },
        {
          event: 'formStart',
          includeFields: ['name', 'category', 'applicationStatus']
        },
        {
          event: 'formComplete',
          includeFields: ['name', 'category', 'applicationStatus']
        },
        {
          event: 'formStepsComplete',
          includeFields: ['name', 'category', 'applicationStatus']
        },
        {
          event: 'formAbandonment',
          includeFields: ['name', 'category', 'applicationStatus', 'abandonedField']
        },
        {
          event: 'formCompletionTime',
          includeFields: ['name', 'category', 'applicationStatus']
        },
        {
          event: 'formValidationError',
          includeFields: ['name', 'category', 'applicationStatus', 'validationError']
        }
      ]

      // Build each event object
      eventConfigs.forEach(config => {
        const eventObject = {
          event: config.event
        }

        // Build the form object with specified fields
        const formObject = {}
        
        config.includeFields.forEach(field => {
          if (formDimensions.has(field)) {
            // Use the actual dimension name from the API
            formObject[field] = `<${formDimensions.get(field)}>`
          }
        })

        // Add form object to event only if it has properties
        if (Object.keys(formObject).length > 0) {
          eventObject.form = formObject
        }

        datalayerArray.push(eventObject)
      })

      // Format the complete datalayer structure
      const datalayerStructure = {
        datalayer: datalayerArray
      }

      const formattedJson = JSON.stringify(datalayerStructure, null, 2)
      const jsonLines = formattedJson.split('\n')

      // Create paragraphs for each line to maintain formatting
      jsonLines.forEach((line, index) => {
        sections.push(
          new Paragraph({
            children: [
              new TextRun({
                text: line,
                size: 16,
                font: "Courier New",
                color: "333333"
              })
            ],
            spacing: {
              after: index === jsonLines.length - 1 ? 300 : 0,
              line: 240
            }
          })
        )
      })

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
  // Toggle summary view
  const toggleSummary = async () => {
    // If going to summary view, fetch complete KPI details
    if (!showSummary) {
      setIsLoadingCompleteDetails(true)
      const detailsData = await loadCompleteDetails()
      setCompleteKpiData(detailsData)
      setIsLoadingCompleteDetails(false)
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
    if (isLoadingCompleteDetails) {
      return (
        <div className="p-6">
          <div className="flex items-center justify-center h-64">
            <p className="text-gray-500">Loading complete details...</p>
          </div>
        </div>
      )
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
            disabled={!hasSelections}
            className={`bg-black text-sm text-white py-2 px-3 rounded-md ${!hasSelections ? "opacity-50 cursor-not-allowed" : ""}`}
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
              <h3 className="font-medium mb-2 flex-none">KPI</h3>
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
    </div>
  )
}

export default ProjectDetailsScreen