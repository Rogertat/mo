import JSZip from "jszip";
import { utils as XLSXUtils, write as XLSXWrite } from "xlsx";
import { Document, Packer, Paragraph, TextRun } from "docx";

// ZIP Export utilities
export class ZipExporter {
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

// Excel generation utilities
export const generateExcelFile = async (selectedGoals, selectedCategories, selectedKPIs, completeKpiData, categoryGoalMap, kpiCategoryMap, selectedEvents, selectedEVars) => {
  try {
    console.log("🚀 Starting Excel file generation...");
    console.log("📊 Input Data Summary:");
    console.log("  • selectedGoals:", selectedGoals);
    console.log("  • selectedCategories:", selectedCategories);
    console.log("  • selectedKPIs:", selectedKPIs);
    console.log("  • completeKpiData keys:", Object.keys(completeKpiData));
    console.log("  • selectedEvents:", selectedEvents);
    console.log("  • selectedEVars:", selectedEVars);
    
    const wb = XLSXUtils.book_new();
    
    // Create the sheets
    createEvarsSheet(wb, selectedGoals, selectedCategories, selectedKPIs, completeKpiData, categoryGoalMap, kpiCategoryMap, selectedEVars);
    createEventsSheet(wb, selectedGoals, selectedCategories, selectedKPIs, completeKpiData, categoryGoalMap, kpiCategoryMap, selectedEvents);
    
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

// Create eVars sheet
const createEvarsSheet = (wb, storedGoals, storedCategories, storedKPIs, storedCompleteData, categoryGoalMap, kpiCategoryMap, selectedEVars) => {
  console.log("📋 Creating eVars Sheet...");
  console.log("  • storedGoals:", storedGoals);
  console.log("  • storedCategories:", storedCategories);
  console.log("  • storedKPIs:", storedKPIs);
  console.log("  • storedCompleteData keys:", Object.keys(storedCompleteData));
  console.log("  • selectedEVars:", selectedEVars);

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

  // Create mappings for easier lookup
  const goalMap = new Map();
  storedGoals.forEach((goal) => {
    goalMap.set(goal.id, goal.name || goal.goal_name || "");
  });
  console.log("  • goalMap created:", Object.fromEntries(goalMap));

  const categoryMap = new Map();
  storedCategories.forEach((category) => {
    categoryMap.set(
      category.kpi_category_id,
      category.kpi_category_name || category.name || ""
    );
  });
  console.log("  • categoryMap created:", Object.fromEntries(categoryMap));

  // Process each KPI
  console.log("  🔄 Processing KPIs for eVars...");
  storedKPIs.forEach(kpi => {
    const goal = storedGoals.find(g => g.id === kpi.kpi_goal_id);
    const category = storedCategories.find(
      c => c.kpi_category_id === kpi.kpi_category_id && c.associated_goal_id === kpi.kpi_goal_id
    );
    if (!goal || !category) return;

    const kpiData = storedCompleteData[kpi.kpi_id];
    if (!kpiData || !kpiData.dimensions || !Array.isArray(kpiData.dimensions.data)) return;

    kpiData.dimensions.data.forEach((dimension, dimensionIndex) => {
      let evarsArray = [];
      if (Array.isArray(dimension.evars)) {
        evarsArray = dimension.evars;
      } else if (dimension.evars && Array.isArray(dimension.evars.data)) {
        evarsArray = dimension.evars.data;
      }
      evarsArray.forEach((evar, evarIndex) => {
        const evarName = evar.evar_name || evar.name || "";
        console.log(`          �� eVar ${evarIndex + 1}: ${evarName}`);
        
        if (evarName && !processedEVars.has(evarName)) {
          processedEVars.add(evarName);
          const row = {
            goal: goal.name || goal.goal_name || "",
            category: category.kpi_category_name || category.name || "",
            kpi: kpi.kpi_name || "",
            dimension: dimension.dimension_name || dimension.name || "",
            eVar: evarName,
            adobe_analytics_name: evar.adobe_analytics_name || "",
            status: evar.status || "",
            expiration: evar.expiration || "",
            allocation: evar.allocation || "",
            type: evar.type || "",
            description: evar.description || "",
          };
          allRows.push(row);
          console.log(`            ✅ Added eVar row:`, row);
        } else {
          console.log(`            ⚠️  Skipping duplicate eVar: ${evarName}`);
        }
      });
    });
  });

  // Add manually added eVars
  console.log("  🔧 Processing manually added eVars...");
  if (selectedEVars && selectedEVars.length > 0) {
    console.log(`    📝 Found ${selectedEVars.length} manually added eVars`);
    
    selectedEVars.forEach((evarName, index) => {
      const evarNameStr = typeof evarName === "string" ? evarName : evarName.name || evarName.evar_name || "";
      console.log(`      📌 Manual eVar ${index + 1}: ${evarNameStr}`);
      
      if (evarNameStr && !processedEVars.has(evarNameStr)) {
        processedEVars.add(evarNameStr);
        const manualRow = {
          goal: storedGoals[0]?.name || storedGoals[0]?.goal_name || "",
          category: storedCategories[0]?.kpi_category_name || storedCategories[0]?.name || "",
          kpi: storedKPIs[0]?.kpi_name || "",
          dimension: "",
          eVar: evarNameStr,
          adobe_analytics_name: "",
          status: "Custom",
          expiration: "",
          allocation: "",
          type: "",
          description: "",
        };
        allRows.push(manualRow);
        console.log(`        ✅ Added manual eVar row:`, manualRow);
      } else {
        console.log(`        ⚠️  Skipping duplicate manual eVar: ${evarNameStr}`);
      }
    });
  } else {
    console.log("    ⚠️  No manually added eVars found");
  }

  console.log(`  📊 Final eVars data: ${allRows.length} rows`);
  console.log("  📋 eVars rows:", allRows);

  // Sort rows
  allRows.sort((a, b) => {
    if (a.goal !== b.goal) return a.goal.localeCompare(b.goal);
    if (a.category !== b.category) return a.category.localeCompare(b.category);
    if (a.kpi !== b.kpi) return a.kpi.localeCompare(b.kpi);
    if (a.dimension !== b.dimension) return a.dimension.localeCompare(b.dimension);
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

// Create events sheet
const createEventsSheet = (wb, storedGoals, storedCategories, storedKPIs, storedCompleteData, categoryGoalMap, kpiCategoryMap, selectedEvents) => {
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
    if (a.category !== b.category) return a.category.localeCompare(b.category);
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

// Simplified styling function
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