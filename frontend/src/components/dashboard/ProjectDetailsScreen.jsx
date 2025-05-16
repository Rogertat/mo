import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from '@tanstack/react-router';
import { useQuery } from '@tanstack/react-query';
import { fetchProjects } from '../../api/projectsApi';
import { projectDetailsRoute } from '../../routes/routes';
import * as XLSX from 'xlsx';

// Data from data.json
const DATA = {
  goals: [
    "Boost customer signups",
    "Increase form submissions",
    "Enhance lead conversions",
    "Improve application rates",
    "Drive user engagement",
    "Maximize lead quality",
    "Reduce form abandonment",
    "Accelerate onboarding",
    "Increase checkout completions",
    "Capture high-intent traffic"
  ],
  kpi_categories: [
    "Conversion",
    "Acquisition",
    "Engagement",
    "Retention",
    "Performance",
    "Quality",
    "Funnel Progression",
    "Lead Management",
    "User Behavior",
    "Form Efficiency"
  ],
  kpis: [
    "Form Completion Rate",
    "Lead Conversion Rate",
    "Click-through Rate",
    "Signup Rate",
    "Abandonment Rate",
    "Return Visitor Rate",
    "Time to Complete",
    "Field Drop-off Rate",
    "Page Interaction Rate",
    "Checkout Completion Rate"
  ],
  type: {
    metrics: {
      events: [
        "Form Started",
        "Form Submitted",
        "Page View",
        "Click",
        "Field Focus",
        "Field Blur",
        "Validation Error",
        "Form Success",
        "Form Error",
        "Session Start"
      ]
    },
    dimension: {
      dimension_type: {
        eVar: [
          "eVar1",
          "eVar2",
          "eVar3",
          "eVar4",
          "eVar5",
          "eVar6",
          "eVar7",
          "eVar8",
          "eVar9",
          "eVar10"
        ],
        property: [
          "Props 1",
          "Props 2",
          "Props 3",
          "Props 4",
          "Props 5",
          "Props 6",
          "Props 7",
          "Props 8",
          "Props 9",
          "Props 10"
        ]
      }
    }
  }
};

const SelectionSummary = ({
  goals,
  categories,
  kpis,
  metrics,
  eVars,
  properties,
  onExport,
  isExporting,
  projectTitle,
  onBack,
  onUpdateSelections
}) => {
  // State to track which cards are in edit mode
  const [editModeCards, setEditModeCards] = useState({});
  // Temporary state for storing changes during edit mode
  const [tempMetrics, setTempMetrics] = useState([...metrics]);
  const [tempEVars, setTempEVars] = useState([...eVars]);
  const [tempProperties, setTempProperties] = useState([...properties]);

  // Toggle edit mode for a specific card
  const toggleEditMode = (cardId) => {
    setEditModeCards(prev => ({
      ...prev,
      [cardId]: !prev[cardId]
    }));
  };

  // Handle checkbox changes for metrics
  const handleMetricToggle = (event, cardId) => {
    if (editModeCards[cardId]) {
      if (tempMetrics.includes(event)) {
        setTempMetrics(tempMetrics.filter(m => m !== event));
      } else {
        setTempMetrics([...tempMetrics, event]);
      }
    }
  };

  // Handle checkbox changes for eVars
  const handleEVarToggle = (eVar, cardId) => {
    if (editModeCards[cardId]) {
      if (tempEVars.includes(eVar)) {
        setTempEVars(tempEVars.filter(e => e !== eVar));
      } else {
        setTempEVars([...tempEVars, eVar]);
      }
    }
  };

  // Handle checkbox changes for properties
  const handlePropertyToggle = (property, cardId) => {
    if (editModeCards[cardId]) {
      if (tempProperties.includes(property)) {
        setTempProperties(tempProperties.filter(p => p !== property));
      } else {
        setTempProperties([...tempProperties, property]);
      }
    }
  };

  // Save changes when edit mode is turned off
  const saveChanges = (cardId) => {
    // Call the parent function to update the selections
    if (onUpdateSelections) {
      onUpdateSelections({
        metrics: tempMetrics,
        eVars: tempEVars,
        properties: tempProperties
      });
    }
    
    // Turn off edit mode
    toggleEditMode(cardId);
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
            <h1 className="text-2xl font-bold">{projectTitle || 'Travel Deals Dashboard'}</h1>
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
            
            return (
              <div key={cardId} className="bg-white border border-gray-200 rounded-md p-6 mb-4">
                <div className="grid grid-cols-3 gap-4 mb-4 border-b pb-4">
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">Goal:</h3>
                    <p className="text-black text-sm ml-1">{goal}</p>
                  </div>
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">KPI Category:</h3>
                    <p className="text-black text-sm ml-1">{category}</p>
                  </div>
                  <div className='flex'>
                    <h3 className="font-semibold text-gray-700 text-sm">KPI:</h3>
                    <p className="text-black text-sm ml-1">{kpi}</p>
                  </div>
                </div>

                <div className="flex justify-between mb-4">
                  <h3 className="font-semibold text-gray-700 text-sm">Selection Details</h3>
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

                <div className="flex justify-between gap-8">
                  {/* Left side: Metrics + Dimension */}
                  <div className="flex flex-wrap gap-4 w-1/2">
                    {/* Metrics */}
                    <div>
                      <h3 className="font-semibold text-gray-700 text-sm mb-1">Metrics:</h3>
                      <div className="space-y-1">
                        <p className="text-sm">Form Started</p>
                        <p className="text-sm">Form Started</p>
                        <p className="text-sm">Form Started</p>
                      </div>
                    </div>

                    {/* Dimension */}
                    <div>
                      <h3 className="font-semibold text-gray-700 text-sm mb-1">Dimension:</h3>
                      <div className="space-y-1">
                        <p className="text-sm">Form Started</p>
                        <p className="text-sm">Form Started</p>
                        <p className="text-sm">Form Started</p>
                      </div>
                    </div>
                  </div>

                  {/* Right side: eVar + Events + Props */}
                  <div className="flex flex-wrap gap-6 w-1/2">
                    {/* eVar */}
                    <div>
                      <h3 className="font-semibold text-gray-700 text-sm mb-1">eVar</h3>
                      <div className="space-y-1">
                        {['eVar1', 'eVar2', 'eVar3', 'eVar4', 'eVar5', 'eVar6', 'eVar7', 'eVar8', 'eVar9', 'eVar10'].map(eVar => (
                          <div key={eVar} className="flex items-center">
                            <input 
                              type="checkbox" 
                              checked={isEditing ? tempEVars.includes(eVar) : eVars.includes(eVar)} 
                              disabled={!isEditing}
                              onChange={() => handleEVarToggle(eVar, cardId)}
                              className="mr-2 accent-black text-sm" 
                            />
                            <span>{eVar.replace('eVar', 'eVar ')}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Events */}
                    <div>
                      <h3 className="font-semibold text-gray-700 text-sm mb-1">Events</h3>
                      <div className="space-y-1">
                        {['Events 1', 'Events 2', 'Events 3', 'Events 4', 'Events 5', 'Events 6', 'Events 7', 'Events 8', 'Events 9', 'Events 10'].map(event => (
                          <div key={event} className="flex items-center">
                            <input 
                              type="checkbox" 
                              checked={isEditing ? tempMetrics.includes(event) : metrics.includes(event)} 
                              disabled={!isEditing}
                              onChange={() => handleMetricToggle(event, cardId)}
                              className="mr-2 accent-black text-sm" 
                            />
                            <span>{event}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Props */}
                    <div>
                      <h3 className="font-semibold text-gray-700 text-sm mb-1">Props</h3>
                      <div className="space-y-1">
                        {['Props 1', 'Props 2', 'Props 3', 'Props 4', 'Props 5', 'Props 6', 'Props 7', 'Props 8', 'Props 9', 'Props 10'].map(prop => (
                          <div key={prop} className="flex items-center">
                            <input 
                              type="checkbox" 
                              checked={isEditing ? tempProperties.includes(prop) : properties.includes(prop)} 
                              disabled={!isEditing}
                              onChange={() => handlePropertyToggle(prop, cardId)}
                              className="mr-2 accent-black text-sm" 
                            />
                            <span>{prop}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>

              </div>
            );
          })
        ))
      ))}
    </div>
  );
};

const ProjectDetailsScreen = () => {
  const { projectId } = useParams({ from: projectDetailsRoute.id });
  const navigate = useNavigate();

  // State for selections
  const [selectedGoals, setSelectedGoals] = useState([]);
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [selectedKPIs, setSelectedKPIs] = useState([]);
  const [selectedTypes, setSelectedTypes] = useState([]);
  const [selectedDimensionTypes, setSelectedDimensionTypes] = useState([]);
  const [selectedMetrics, setSelectedMetrics] = useState([]);
  const [selectedEVars, setSelectedEVars] = useState([]);
  const [selectedProperties, setSelectedProperties] = useState([]);

  // Export state
  const [isExporting, setIsExporting] = useState(false);
  // Show summary state
  const [showSummary, setShowSummary] = useState(false);

  // Fetch project data
  const { data: projects = [], isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: fetchProjects,
  });

  const project = projects.find(p => p.id?.toString() === projectId);

  // Toggle goal selection
  const handleGoalToggle = (goal) => {
    if (selectedGoals.includes(goal)) {
      setSelectedGoals(selectedGoals.filter(g => g !== goal));
    } else {
      setSelectedGoals([...selectedGoals, goal]);
    }
  };

  // Toggle category selection
  const handleCategoryToggle = (category) => {
    if (selectedCategories.includes(category)) {
      setSelectedCategories(selectedCategories.filter(c => c !== category));
    } else {
      setSelectedCategories([...selectedCategories, category]);
    }
  };

  // Toggle KPI selection
  const handleKPIToggle = (kpi) => {
    if (selectedKPIs.includes(kpi)) {
      setSelectedKPIs(selectedKPIs.filter(k => k !== kpi));
    } else {
      setSelectedKPIs([...selectedKPIs, kpi]);
    }
  };

  // Toggle type selection (Metrics/Dimension)
  const handleTypeToggle = (type) => {
    if (selectedTypes.includes(type)) {
      setSelectedTypes(selectedTypes.filter(t => t !== type));
    } else {
      setSelectedTypes([...selectedTypes, type]);
    }
  };

  // Toggle metric selection
  const handleMetricToggle = (metric) => {
    if (selectedMetrics.includes(metric)) {
      setSelectedMetrics(selectedMetrics.filter(m => m !== metric));
    } else {
      setSelectedMetrics([...selectedMetrics, metric]);
    }
  };

  // Toggle dimension type selection
  const handleDimensionTypeToggle = (dimType) => {
    if (selectedDimensionTypes.includes(dimType)) {
      setSelectedDimensionTypes(selectedDimensionTypes.filter(d => d !== dimType));
    } else {
      setSelectedDimensionTypes([...selectedDimensionTypes, dimType]);
    }
  };

  // Toggle eVar selection
  const handleEVarToggle = (eVar) => {
    if (selectedEVars.includes(eVar)) {
      setSelectedEVars(selectedEVars.filter(e => e !== eVar));
    } else {
      setSelectedEVars([...selectedEVars, eVar]);
    }
  };

  // Toggle property selection
  const handlePropertyToggle = (property) => {
    if (selectedProperties.includes(property)) {
      setSelectedProperties(selectedProperties.filter(p => p !== property));
    } else {
      setSelectedProperties([...selectedProperties, property]);
    }
  };

  // Update selections from summary view
  const handleUpdateSelections = (updates) => {
    if (updates.metrics) setSelectedMetrics(updates.metrics);
    if (updates.eVars) setSelectedEVars(updates.eVars);
    if (updates.properties) setSelectedProperties(updates.properties);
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
        "Dimension Type",
        "eVar",
        "Property",
        "Context",
        "Adobe Analytics Name"
      ];

      // Set up initial data with headers
      const mappingData = [headers];

      // Process all possible combinations of selections
      for (const goal of selectedGoals) {
        for (const category of selectedCategories) {
          for (const kpi of selectedKPIs) {
            // Process each type selection
            if (selectedTypes.includes('Metrics')) {
              for (const metric of selectedMetrics) {
                // Add a row for each metric
                mappingData.push([
                  goal,
                  category,
                  kpi,
                  "Metrics",
                  metric,
                  "", // No dimension type for metrics
                  "", // No eVar for metrics
                  "", // No property for metrics
                  "", // Context (empty)
                  ""  // Adobe Analytics Name (empty)
                ]);
              }
            }

            if (selectedTypes.includes('Dimension')) {
              if (selectedDimensionTypes.includes('eVar')) {
                for (const eVar of selectedEVars) {
                  // Add a row for each eVar
                  mappingData.push([
                    goal,
                    category,
                    kpi,
                    "Dimension",
                    "", // No metric for dimensions
                    "eVar",
                    eVar,
                    "", // No property
                    "", // Context (empty)
                    ""  // Adobe Analytics Name (empty)
                  ]);
                }
              }

              if (selectedDimensionTypes.includes('property')) {
                for (const property of selectedProperties) {
                  // Add a row for each property
                  mappingData.push([
                    goal,
                    category,
                    kpi,
                    "Dimension",
                    "", // No metric for dimensions
                    "Property",
                    "", // No eVar
                    property,
                    "", // Context (empty)
                    ""  // Adobe Analytics Name (empty)
                  ]);
                }
              }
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
        { wch: 15 }, // Dimension Type
        { wch: 10 }, // eVar
        { wch: 15 }, // Property
        { wch: 15 }, // Context
        { wch: 20 }, // Adobe Analytics Name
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
  const toggleSummary = () => {
    setShowSummary(!showSummary);
  };

  // Go back to projects list
  const handleBack = () => {
    navigate({ to: '/projects' });
  };

  if (isLoading) {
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
    ((selectedTypes.includes('Metrics') && selectedMetrics.length > 0) ||
      (selectedTypes.includes('Dimension') &&
        ((selectedDimensionTypes.includes('eVar') && selectedEVars.length > 0) ||
          (selectedDimensionTypes.includes('property') && selectedProperties.length > 0))));

  // Determine which sections to show based on current selections
  const showKpiCategories = selectedGoals.length > 0;
  const showKpis = showKpiCategories && selectedCategories.length > 0;
  const showTypes = showKpis && selectedKPIs.length > 0;
  const showMetrics = showTypes && selectedTypes.includes('Metrics');
  const showDimensionTypes = showTypes && selectedTypes.includes('Dimension');
  const showEVars = showDimensionTypes && selectedDimensionTypes.includes('eVar');
  const showProperties = showDimensionTypes && selectedDimensionTypes.includes('property');

  if (showSummary) {
    return (
      <SelectionSummary
        goals={selectedGoals}
        categories={selectedCategories}
        kpis={selectedKPIs}
        metrics={selectedMetrics}
        eVars={selectedEVars}
        properties={selectedProperties}
        onExport={handleExport}
        isExporting={isExporting}
        projectTitle={project.title}
        onBack={toggleSummary}
        onUpdateSelections={handleUpdateSelections}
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
            className="bg-black text-sm text-white py-2 px-3 rounded-md"
          >
            {showSummary ? 'Back' : 'View'}
          </button>
        </div>

        {/* Grid layout for selection columns */}
        <div className="grid grid-cols-1 md:grid-cols-6 gap-4">
          {/* Goal Selection */}
          <div className="md:col-span-1 border-r pr-4">
            <h3 className="font-medium mb-2">Goal</h3>
            <div className="space-y-2">
              {DATA.goals.map(goal => (
                <div key={goal} className="flex items-start">
                  <input
                    type="checkbox"
                    id={`goal-${goal}`}
                    checked={selectedGoals.includes(goal)}
                    onChange={() => handleGoalToggle(goal)}
                    className="mt-[2px] mr-2"
                  />
                  <label htmlFor={`goal-${goal}`} className="cursor-pointer text-xs">
                    {goal}
                  </label>
                </div>
              ))}
            </div>
          </div>

          {/* KPI Category Selection - only show if goals selected */}
          {showKpiCategories && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">KPI Category</h3>
              <div className="space-y-2">
                {DATA.kpi_categories.map(category => (
                  <div key={category} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`category-${category}`}
                      checked={selectedCategories.includes(category)}
                      onChange={() => handleCategoryToggle(category)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`category-${category}`} className="cursor-pointer text-xs">
                      {category}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* KPI Selection - only show if categories selected */}
          {showKpis && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">KPI</h3>
              <div className="space-y-2">
                {DATA.kpis.map(kpi => (
                  <div key={kpi} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`kpi-${kpi}`}
                      checked={selectedKPIs.includes(kpi)}
                      onChange={() => handleKPIToggle(kpi)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`kpi-${kpi}`} className="cursor-pointer text-xs">
                      {kpi}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Type Selection - only show if KPIs selected */}
          {showTypes && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">Type</h3>
              <div className="space-y-2">
                {['Metrics', 'Dimension'].map(type => (
                  <div key={type} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`type-${type}`}
                      checked={selectedTypes.includes(type)}
                      onChange={() => handleTypeToggle(type)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`type-${type}`} className="cursor-pointer text-xs">
                      {type}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Show Metrics if Metrics type is selected */}
          {showMetrics && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">Metrics</h3>
              <div className="space-y-2">
                {DATA.type.metrics.events.map(metric => (
                  <div key={metric} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`metric-${metric}`}
                      checked={selectedMetrics.includes(metric)}
                      onChange={() => handleMetricToggle(metric)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`metric-${metric}`} className="cursor-pointer text-xs">
                      {metric}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Show Dimension Types if Dimension is selected */}
          {showDimensionTypes && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">Dimension Type</h3>
              <div className="space-y-2">
                {Object.keys(DATA.type.dimension.dimension_type).map(dimType => {
                  // Capitalize first letter for display
                  const displayName = dimType.charAt(0).toUpperCase() + dimType.slice(1);
                  return (
                    <div key={dimType} className="flex items-start">
                      <input
                        type="checkbox"
                        id={`dimType-${dimType}`}
                        checked={selectedDimensionTypes.includes(dimType)}
                        onChange={() => handleDimensionTypeToggle(dimType)}
                        className="mt-[2px] mr-2"
                      />
                      <label htmlFor={`dimType-${dimType}`} className="cursor-pointer text-xs">
                        {displayName}
                      </label>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Show eVars if eVar dimension type is selected */}
          {showEVars && (
            <div className="md:col-span-1 border-r pr-4">
              <h3 className="font-medium mb-2">eVar</h3>
              <div className="space-y-2">
                {DATA.type.dimension.dimension_type.eVar.map(eVar => (
                  <div key={eVar} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`eVar-${eVar}`}
                      checked={selectedEVars.includes(eVar)}
                      onChange={() => handleEVarToggle(eVar)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`eVar-${eVar}`} className="cursor-pointer text-xs">
                      {eVar}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Show Properties if property dimension type is selected */}
          {showProperties && (
            <div className="md:col-span-1">
              <h3 className="font-medium mb-2">Property</h3>
              <div className="space-y-2">
                {DATA.type.dimension.dimension_type.property.map(property => (
                  <div key={property} className="flex items-start">
                    <input
                      type="checkbox"
                      id={`property-${property}`}
                      checked={selectedProperties.includes(property)}
                      onChange={() => handlePropertyToggle(property)}
                      className="mt-[2px] mr-2"
                    />
                    <label htmlFor={`property-${property}`} className="cursor-pointer text-xs">
                      {property}
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default ProjectDetailsScreen;