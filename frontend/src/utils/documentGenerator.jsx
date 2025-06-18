import { Document, Packer, Paragraph, TextRun } from "docx";

// Helper functions for document generation
export function getFieldDisplayName(fieldName, context = "") {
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

export function buildObjectFromPaths(paths, contextInfo = null) {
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

export function formatFieldName(fieldName) {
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

export function formatObjectForDatalayer(obj, indent = 1) {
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

export class ImplementationDocumentGenerator {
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

  generateImplementationSections() {
    const sections = [];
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
                evarName: evar.name || "",
                dimensionName: dimensionName,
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
          }
        });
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

  // Datalayer document generation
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
}