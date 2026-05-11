"use client";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  ArrowLeft,
  Download,
  Target,
  Trash2,
  Edit,
  Loader2,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useState, useEffect, useMemo, useRef } from "react";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogFooter,
} from "@/components/ui/dialog";
import { AutoTagConfigureForm } from "@/components/auto-tag-configure-form";
import {
  IdentityNamespaceSelector,
  type IdentityNamespaceSelection,
} from "@/components/identity-namespace-selector";
import { useParams, useSearchParams, useNavigate } from "react-router-dom";
import {
  getProjectById,
  type Project,
  getGoals,
  getKpiCategoriesByGoal,
  getKpisByCategory,
  getKpiRelationships,
  saveProjectCompleteDetailsAction,
  getProjectCompleteDetailsAction,
  getEvents,
  getEVars,
  resetProjectAction,
  updateProjectStatus,
} from "@/app/actions";
import {
  type Dimension,
  type Goal,
  type Kpi,
  type KpiCategory,
  type Metric,
  type Event,
  type EVar,
  type Property,
} from "@/lib/api/kpi-api";
import { cn } from "@/lib/utils";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  type AnalyticsEvent,
  type AnalyticsEVar,
} from "@/lib/api/analytics-api";
import { saveAs } from "file-saver";
import JSZip from "jszip";
import * as XLSX from "xlsx";
import {
  Document,
  Packer,
  Paragraph,
  HeadingLevel,
  Table,
  TextRun,
  AlignmentType,
} from "docx";

import { useToast } from "@/components/ui/use-toast";

import { useProgress } from "@/context/progress-context";
import { ProjectsApi } from "@/lib/api/projects-api";
import { getGoalNamesFromAuditCategories } from "@/lib/constants/audit-to-goal-mapping";
import {
  getDefineGoalsTechnicalPathForDimension,
  getDefineGoalsTechnicalPathForMetric,
} from "@/lib/constants/aep-schema-fields";

// This interface is a page-specific view model
interface KpiRelationshipData {
  kpis: Kpi[];
  metrics: Metric[];
  dimensions: Dimension[];
}

interface PreviewKpiData {
  goalId: number;
  goalName: string;
  kpiCategoryName: string;
  kpiId: number;
  kpiName: string;
  metrics: Metric[];
  dimensions: Dimension[];
}

// Add new interfaces for the rich data display
interface MetricDisplayData {
  id: string;
  name: string;
  events: Event[];
  isCustom: boolean;
}

interface DimensionDisplayData {
  id: string;
  name: string;
  evars: EVar[];
  properties: Property[];
  isCustom: boolean;
}

// Payload Interfaces based on schemas.py
interface EventDetailsCreate {
  event_id: number;
  event_name: string;
  event_scope?: string;
  event_trigger_type?: string;
  datalayer_path?: string[];
  datalayer_event_name?: string;
  aep_xdm_path?: string | null;
}
interface EvarDetailsCreate {
  evar_id: number;
  evar_name: string;
  data_layer_path?: string[];
}
interface PropertyDetailsCreate {
  property_id: number;
  property_name: string;
}
interface MetricDetailsCreate {
  metric_id: number;
  metric_name: string;
  events: EventDetailsCreate[];
}
interface DimensionDetailsCreate {
  dimension_id: number;
  dimension_name: string;
  evars: EvarDetailsCreate[];
  properties: PropertyDetailsCreate[];
}
interface KpiDetailsCreate {
  kpi_id: number;
  kpi_name: string;
  metrics: MetricDetailsCreate[];
  dimensions: DimensionDetailsCreate[];
}
interface KpiCategoryDetailsCreate {
  kpi_category_id: number;
  kpi_category_name: string;
  kpis: KpiDetailsCreate[];
}
interface GoalDetailsCreate {
  goal_id: number;
  goal_name: string;
  kpi_categories: KpiCategoryDetailsCreate[];
}
interface ProjectCompleteDetailsCreate {
  project_title: string;
  goals: GoalDetailsCreate[];
}

// Helper functions to reduce nesting and cognitive complexity

const transformMetricData = (metric: any, kpiId: number) => ({
  metric_id: metric.metric_id,
  metric_name: metric.metric_name,
  is_custom: false,
  kpi_id: kpiId,
  is_active: true,
  events: metric.events.map((e: any) => ({
    id: e.event_id,
    name: e.event_name,
    is_active: true,
    context: "",
    adobe_analytics_name: "",
    status: "",
    platforms: "",
    description: "",
    where_when_to_set: "",
    set_example: "",
    key_notes: "",
    type: "",
    visibility: "",
    tech_spec_trigger: "",
    tech_spec_metric: "",
    tech_spec_dimension: "",
    datalayer_trigger: "",
    datalayer_event_name: e.datalayer_event_name ?? "",
    aep_xdm_path: e.aep_xdm_path ?? null,
    datalayer_path: e.datalayer_path || [],
    unique_event_recording: "",
    event_scope: e.event_scope || "Global",
    event_trigger_type: e.event_trigger_type || "Pageload",
  })),
});

const transformDimensionData = (dimension: any, kpiId: number) => ({
  dimension_id: dimension.dimension_id,
  dimension_name: dimension.dimension_name,
  is_custom: false,
  kpi_id: kpiId,
  is_active: true,
  evars: dimension.evars.map((ev: any) => ({
    id: ev.evar_id,
    name: ev.evar_name,
    is_active: true,
    context: "",
    adobe_analytics_name: "",
    status: "",
    expiration: "",
    description: "",
    where_when_to_set: "",
    set_example: "",
    key_notes: "",
    allocation: "",
    type: "",
    datalayer_path: ev.data_layer_path || [],
  })),
  properties: dimension.properties.map((p: any) => ({
    id: p.property_id,
    name: p.property_name,
    is_active: true,
    context: "",
    adobe_analytics_name: "",
    status: "",
    platforms: "",
    description: "",
    where_when_to_set: "",
    set_example: "",
    path: "",
  })) as Property[],
});

const findUsedEvarInRelationships = (
  newValue: number,
  itemToEditId: number,
  allKpiRelationships: Record<number, KpiRelationshipData>
): { usedByDimension: any; usedByKpiId: number | null } => {
  let usedByDimension: any = null;
  let usedByKpiId: number | null = null;

  Object.entries(allKpiRelationships).forEach(([kpiId, relationship]) => {
    if (relationship?.dimensions) {
      relationship.dimensions.forEach((dimension) => {
        if (dimension.dimension_id !== itemToEditId && dimension.evars) {
          const foundEVar = dimension.evars.find((e: any) => e.id === newValue);
          if (foundEVar) {
            usedByDimension = dimension;
            usedByKpiId = parseInt(kpiId);
          }
        }
      });
    }
  });

  return { usedByDimension, usedByKpiId };
};

const findUsedEventInRelationships = (
  newValue: number,
  itemToEditId: number,
  allKpiRelationships: Record<number, KpiRelationshipData>
): { usedByMetric: any; usedByKpiId: number | null } => {
  let usedByMetric: any = null;
  let usedByKpiId: number | null = null;

  Object.entries(allKpiRelationships).forEach(([kpiId, relationship]) => {
    if (relationship?.metrics) {
      relationship.metrics.forEach((metric) => {
        if (metric.metric_id !== itemToEditId && metric.events) {
          const foundEvent = metric.events.find((e: any) => e.id === newValue);
          if (foundEvent) {
            usedByMetric = metric;
            usedByKpiId = parseInt(kpiId);
          }
        }
      });
    }
  });

  return { usedByMetric, usedByKpiId };
};

const createEvarSwapUpdate = (
  dimension: any,
  targetEVarId: number,
  replacementEVarId: number,
  availableEVars: any[]
) => {
  const swappedEVars = dimension.evars.map((e: any) => {
    if (e.id === targetEVarId) {
      const prevItem = availableEVars.find((av) => av.id === replacementEVarId);
      return prevItem ? { ...prevItem } : { ...e, id: undefined, name: "" };
    }
    return e;
  });
  return { ...dimension, evars: swappedEVars };
};

const createEventSwapUpdate = (
  metric: any,
  targetEventId: number,
  replacementEventId: number,
  availableEvents: any[]
) => {
  const swappedEvents = metric.events.map((e: any) => {
    if (e.id === targetEventId) {
      const prevItem = availableEvents.find((ae) => ae.id === replacementEventId);
      return prevItem ? { ...prevItem } : { ...e, id: undefined, name: "" };
    }
    return e;
  });
  return { ...metric, events: swappedEvents };
};

const updateKpiDimensions = (
  kpiDimensions: any[],
  usedByDimension: any,
  newValue: number,
  previousValueInSlot: number,
  availableEVars: any[]
) => {
  return kpiDimensions.map((dimension) => {
    if (dimension.dimension_id === usedByDimension.dimension_id && dimension.evars) {
      return createEvarSwapUpdate(dimension, newValue, previousValueInSlot, availableEVars);
    }
    return dimension;
  });
};

const updateKpiMetrics = (
  kpiMetrics: any[],
  usedByMetric: any,
  newValue: number,
  previousValueInSlot: number,
  availableEvents: any[]
) => {
  return kpiMetrics.map((metric) => {
    if (metric.metric_id === usedByMetric.metric_id && metric.events) {
      return createEventSwapUpdate(metric, newValue, previousValueInSlot, availableEvents);
    }
    return metric;
  });
};

const processEvarSameKpiSwap = (
  listData: any[],
  itemToEdit: any,
  newEVars: any[],
  usedByDimension: any,
  newValue: number,
  previousValueInSlot: number,
  availableEVars: any[]
) => {
  return listData.map((listItem) => {
    if (listItem.dimension_id === itemToEdit.dimension_id) {
      return { ...listItem, evars: newEVars };
    }
    if (listItem.dimension_id === usedByDimension.dimension_id) {
      const previousItem = availableEVars.find((av) => av.id === previousValueInSlot);
      return {
        ...listItem,
        evars: listItem.evars.map((e: any) =>
          e.id === newValue
            ? { ...e, id: previousItem?.id, name: previousItem?.name ?? "" }
            : e
        ),
      };
    }
    return listItem;
  });
};

const processEventSameKpiSwap = (
  listData: any[],
  itemToEdit: any,
  newEvents: any[],
  usedByMetric: any,
  newValue: number,
  previousValueInSlot: number,
  availableEvents: any[]
) => {
  return listData.map((listItem) => {
    if (listItem.metric_id === itemToEdit.metric_id) {
      return { ...listItem, events: newEvents };
    }
    if (listItem.metric_id === usedByMetric.metric_id) {
      const previousItem = availableEvents.find((ae) => ae.id === previousValueInSlot);
      return {
        ...listItem,
        events: listItem.events.map((e: any) =>
          e.id === newValue
            ? { ...e, id: previousItem?.id, name: previousItem?.name ?? "" }
            : e
        ),
      };
    }
    return listItem;
  });
};

// Helper function to extract context from datalayer path
const extractContextFromDatalayerPath = (metric: any): string => {
  const datalayerPaths =
    metric.events?.flatMap((event: any) => event.datalayer_path ?? []) ?? [];

  const contextCounts: Record<string, number> = {};
  datalayerPaths.forEach((path: string) => {
    if (typeof path === "string" && path.includes(".")) {
      const contextPart = path.split(".")[0];
      if (contextPart?.trim()) {
        const normalized =
          contextPart.trim().toLowerCase() === "searches" ? "search" : contextPart.trim();
        contextCounts[normalized] = (contextCounts[normalized] ?? 0) + 1;
      }
    }
  });

  if (Object.keys(contextCounts).length > 0) {
    const mostCommonContext = Object.entries(contextCounts).sort(([, a], [, b]) => b - a)[0][0];
    return mostCommonContext;
  }
  return "data";
};

// Helper function to build dynamic properties from dimensions
// Uses datalayer_path when available; GTM can fall back to dimension-name mappings.
const buildDynamicPropertiesFromDimensions = (
  dimensions: any[],
  metric: any,
  options?: { isGtm?: boolean }
): Record<string, string> => {
  const properties: Record<string, string> = {};
  if (!dimensions?.length) return properties;

  const metricDatalayerPaths =
    metric.events?.flatMap((event: any) => event.datalayer_path ?? []) ?? [];

  const availablePropertyKeys: string[] = [];
  metricDatalayerPaths.forEach((path: string) => {
    if (typeof path === "string" && path.includes(".")) {
      const propertyKey = path.split(".")[1];
      if (propertyKey) {
        availablePropertyKeys.push(propertyKey);
      }
    }
  });

  // Primary: use explicit datalayer_path keys (Adobe-style)
  if (availablePropertyKeys.length > 0) {
    const normalizePropertyKey = (rawKey: string): string => {
      const k = String(rawKey || "").trim();
      const lower = k.toLowerCase();
      // Normalize legacy search keys to `keyword`
      if (
        lower === "withresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withresult" ||
        lower === "withresult" ||
        lower === "resultclick" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult" ||
        lower === "withoutresult"
      ) {
        return "keyword";
      }
      if (lower === "withoutresult" || lower === "withoutresult") return "keyword";
      if (lower === "withoutresult" || lower === "withOutResult".toLowerCase()) return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      if (lower === "withoutresult") return "keyword";
      return k;
    };
    availablePropertyKeys.forEach((propertyKey, index) => {
      const dimension = dimensions[index] ?? dimensions[0];
      if (dimension) {
        const key = normalizePropertyKey(propertyKey);
        // Prefer explicit "Search Keyword" placeholder when normalizing search keys
        if (key === "keyword") {
          properties[key] = "<Search Keyword>";
        } else {
          properties[key] = `<${dimension.dimension_name}>`;
        }
      }
    });
    return properties;
  }

  // GTM fallback: derive keys from dimension names (so doc isn't just `{ event: ... }`)
  if (options?.isGtm) {
    const metricName = String(metric?.metric_name || "").trim().toLowerCase();
    const isInternalCampaign = metricName.includes("internal campaign");

    const gtmKeyForDimension = (dimensionName: string): string => {
      const n = (dimensionName || "").trim().toLowerCase();
      // Internal campaign: match the documented nested object keys
      if (isInternalCampaign) {
        if (n.includes("category")) return "category";
        if (n.includes("title")) return "title";
        if (n.includes("cta") && n.includes("text")) return "ctatext";
        if (n.includes("slot")) return "slot";
      }
      if (n === "form name") return "name";
      if (n === "form category") return "category";
      if (n === "application status") return "applicationStatus";
      if (n === "field abandonment") return "fieldAbandonment";
      if (n.includes("validation error")) return "validationError";
      if (n === "search keyword") return "keyword";
      return toCamelCase(dimensionName);
    };

    dimensions.forEach((d: any) => {
      const dimName = d?.dimension_name;
      if (!dimName) return;
      const key = gtmKeyForDimension(dimName);
      if (!properties[key]) properties[key] = `<${dimName}>`;
    });
  }

  return properties;
};

// Helper function to check if context should be flattened
const shouldFlattenContext = (contextWrapper: string, properties: Record<string, string>): boolean => {
  const propertyKeys = Object.keys(properties);
  if (propertyKeys.length === 1) {
    const singleKey = propertyKeys[0];
    // Keep keyword wrapped (e.g. `search: { keyword: ... }`) for consistency across Adobe/AEP/GTM.
    if (singleKey.toLowerCase() === "keyword") return false;
    const flattenableKeys = ["query", "term", "value", "result"];
    return flattenableKeys.includes(singleKey.toLowerCase());
  }
  return false;
};

// Helper function to get description with multiple fallback options
const getDescription = (
  item: any,
  type: "event" | "evar",
  itemName: string
) => {
  // Try multiple possible description field names
  const possibleDescriptions = [
    "description",
    "desc",
    "event_description",
    "evar_description",
    "adobe_description",
    "notes",
    "comment",
  ];

  for (const field of possibleDescriptions) {
    if (
      item[field] &&
      typeof item[field] === "string" &&
      item[field].trim()
    ) {
      return item[field].trim();
    }
  }

  // Generate default description based on type and name
  if (type === "event") {
    return `Tracks when ${itemName.toLowerCase()} occurs`;
  } else {
    return `Captures ${itemName.toLowerCase()} information`;
  }
};

// Helper function to convert metric name to camelCase
const toCamelCase = (str: string): string => {
  if (!str || typeof str !== "string") return "customEvent";
  if (str.length > 200) return "customEvent"; 
  
  return str
    .toLowerCase()
    .replace(/[^a-zA-Z0-9\s]/g, "")
    .replace(/\s+/g, " ")  
    .trim()               
    .split(/\s+/)          
    .map((word, index) => 
      index === 0 
        ? word.toLowerCase() 
        : word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
    )
    .join("");
};

// True when project analytics tool targets AEP / Web SDK XDM (not Adobe Analytics-only or GTM).
const isAepAnalyticsTool = (tool: string | undefined): boolean => {
  const t = (tool || "").trim().toLowerCase();
  if (!t) return false;
  if (t.includes("google tag manager") || t === "gtm") return false;
  if (t.includes("adobe analytics") && !t.includes("experience platform")) return false;
  if (t === "aep") return true;
  if (t.includes("aep web sdk")) return true;
  if (t.includes("adobe experience platform")) return true;
  if (t.includes("experience platform web sdk")) return true;
  if (/^aep\b/.test(t)) return true;
  if (/\(aep\)/.test(t)) return true;
  return false;
};

// Helper function to process individual events for Excel data
const processEventForExcel = (
  event: any,
  eventName: string,
  goalName: string,
  categoryName: string,
  kpiName: string,
  metricName: string,
  processedEvents: Set<string>
) => {
  const eventKey = `${goalName}-${categoryName}-${kpiName}-${metricName}-${eventName}`;

  // Avoid duplicates
  if (processedEvents.has(eventKey)) {
    return null;
  }
  processedEvents.add(eventKey);

  return [
    goalName,
    categoryName,
    kpiName,
    metricName,
    eventName,
    event.adobe_analytics_name || eventName,
    event.type || "Custom Event",
    event.visibility || "Visible",
    event.unique_event_recording || "Once Per Visit",
    getDescription(event, "event", eventName),
  ];
};

const getAepUniqueRecordingForMetric = (metricName: string): string => {
  const normalized = (metricName || "").trim().toLowerCase();
  if (normalized.includes("search")) return "Once Per Visit";
  if (normalized.includes("form")) return "Once Per Event";
  if (normalized.includes("internal campaign")) return "Once Per Event";
  return "Once Per Event";
};

const getAepEventPath = (event: any, metricName: string): string => {
  return (
    event?.aep_xdm_path ||
    getDefineGoalsTechnicalPathForMetric(metricName) ||
    ""
  );
};

const getAepDimensionPath = (dimensionName: string): string => {
  return getDefineGoalsTechnicalPathForDimension(dimensionName) || "";
};

const getAepEventDescription = (eventPath: string, metricName: string): string => {
  const normalizedMetric = (metricName || "").trim();
  if (eventPath) {
    return `Tracks when ${eventPath} occurs`;
  }
  return `Tracks when ${normalizedMetric || "event"} occurs`;
};

const getAepDimensionDescription = (
  dimensionPath: string,
  dimensionName: string
): string => {
  if (dimensionPath) {
    return `Captures ${dimensionPath} for reporting`;
  }
  return `Captures ${dimensionName.toLowerCase()} information`;
};

// Helper function to process individual eVars for Excel data
const processEVarForExcel = (
  evar: any,
  evarName: string,
  goalName: string,
  categoryName: string,
  kpiName: string,
  dimensionName: string,
  processedEVars: Set<string>
) => {
  const evarKey = `${goalName}-${categoryName}-${kpiName}-${dimensionName}-${evarName}`;

  // Avoid duplicates
  if (processedEVars.has(evarKey)) {
    return null;
  }
  processedEVars.add(evarKey);

  return [
    goalName,
    categoryName,
    kpiName,
    dimensionName,
    evarName,
    evar.adobe_analytics_name || `eVar${evar.id || ""}`,
    evar.allocation || "Most Recent (Last)",
    evar.expiration || "Visit",
    evar.type || "Text String",
    evar.status || "Enabled",
    getDescription(evar, "evar", evarName),
  ];
};

// Helper function to process KPI categories for initialization
const processKpiCategory = (
  category: any,
  savedKpiIds: number[],
  initialRelationships: Record<number, KpiRelationshipData>
) => {
  if (category.kpis?.length > 0) {
    category.kpis.forEach((kpi: any) => {
      savedKpiIds.push(kpi.kpi_id);

      // Transform saved data into the state's format using helper functions
      const metrics: Metric[] = kpi.metrics.map((m: any) => transformMetricData(m, kpi.kpi_id));
      const dimensions: Dimension[] = kpi.dimensions.map((d: any) => transformDimensionData(d, kpi.kpi_id));

      initialRelationships[kpi.kpi_id] = {
        kpis: [], // This part seems unused by the rest of the component
        metrics,
        dimensions,
      };
    });
  }
};

// Helper function to filter categories for mapping selection
const getCategoriesForMapping = (
  categories: any[],
  savedCategoryGoalPairs: { categoryId: number; goalId: number }[]
) => {
  return categories
    .filter((cat) =>
      savedCategoryGoalPairs.some(
        (saved) =>
          saved.categoryId === cat.kpi_category_id &&
          saved.goalId === cat.associated_goal_id
      )
    )
    .map((cat) => cat.mapping_id);
};

// Helper function to check if KPI belongs to selected mappings
const kpiBelongsToMapping = (
  kpi: any,
  mappingId: number,
  kpiCategories: any[]
) => {
  const category = kpiCategories.find(
    (cat) =>
      cat.mapping_id === mappingId &&
      cat.kpi_category_id === kpi.kpi_category_id &&
      cat.associated_goal_id === kpi.kpi_goal_id
  );
  return category !== undefined;
};

// Helper function to create KPI details for saving
const createKpiDetails = (
  kpiId: number,
  kpis: any[],
  kpiRelationships: Record<number, KpiRelationshipData>
): KpiDetailsCreate => {
  const kpi = kpis.find((k) => k.kpi_id === kpiId);
  const relationships = kpiRelationships[kpiId];

  const metrics: MetricDetailsCreate[] =
    relationships?.metrics
      .filter((m) => m.kpi_id === kpiId)
      .map((m) => ({
        metric_id: m.metric_id,
        metric_name: m.metric_name,
        events: m.events.map((e) => ({
          event_id: e.id,
          event_name: e.name,
          event_scope: e.event_scope || "Global",
          event_trigger_type: e.event_trigger_type || "Pageload",
          datalayer_path: e.datalayer_path || [],
          datalayer_event_name: e.datalayer_event_name,
          aep_xdm_path: e.aep_xdm_path ?? undefined,
        })),
      })) || [];

  const dimensions: DimensionDetailsCreate[] =
    relationships?.dimensions
      .filter((d) => d.kpi_id === kpiId)
      .map((d) => ({
        dimension_id: d.dimension_id,
        dimension_name: d.dimension_name,
        evars: d.evars.map((ev) => ({
          evar_id: ev.id,
          evar_name: ev.name,
          data_layer_path: ev.datalayer_path || [],
        })),
        properties: d.properties.map((p) => ({
          property_id: p.id,
          property_name: p.name,
        })),
      })) || [];

  return {
    kpi_id: kpi!.kpi_id,
    kpi_name: kpi!.kpi_name,
    metrics,
    dimensions,
  };
};

// Helper function to process dimensions for tech spec
const processDimensionsForTechSpec = (
  dimensions: any[],
  children: (Paragraph | Table)[]
) => {
  dimensions.forEach((dimension) => {
    if (dimension.evars?.length > 0) {
      dimension.evars.forEach((evar: any) => {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `s.${evar.name} = "<${dimension.dimension_name}>"`,
                font: "Courier New",
                size: 20,
              }),
            ],
            spacing: { after: 50 },
          })
        );
      });
    }
  });
};

// Helper function to collect events from a single metric
const collectEventsFromMetric = (
  metric: any,
  currentMetricId: number,
  usedEvents: number[]
) => {
  // Skip the current metric being edited
  if (metric.metric_id === currentMetricId) return;

  if (metric.events) {
    metric.events.forEach((event: any) => {
      if (event.id) usedEvents.push(event.id);
    });
  }
};

// Helper function to collect eVars from a single dimension
const collectEVarsFromDimension = (
  dimension: any,
  currentDimensionId: number,
  usedEVars: number[]
) => {
  // Skip the current dimension being edited
  if (dimension.dimension_id === currentDimensionId) return;

  if (dimension.evars) {
    dimension.evars.forEach((evar: any) => {
      if (evar.id) usedEVars.push(evar.id);
    });
  }
};

// Helper function to handle event conflict detection
const detectEventConflict = (
  newValue: number | undefined,
  previousValueInSlot: number,
  itemToEdit: any,
  listData: any[],
  allKpiRelationships: Record<number, KpiRelationshipData>,
  showMessage: (message: string) => void
) => {
  let usedByMetric: any = null;
  let usedByKpiId: number | null = null;
  let isSameKpiSwap = false;

  // First check if it's used within the same KPI
  const sameKpiMetric = listData.find(
    (metric) =>
      metric.metric_id !== itemToEdit.metric_id &&
      metric.events?.some((e: any) => e.id === newValue)
  );

  if (sameKpiMetric) {
    usedByMetric = sameKpiMetric;
    isSameKpiSwap = true;
    showMessage(
      `This event is currently used by "${usedByMetric?.metric_name}" in the same goal. Selecting it will swap the assignments.`
    );
  } else {
    // Different KPI swap - use helper function
    const result = findUsedEventInRelationships(newValue!, itemToEdit.metric_id, allKpiRelationships);
    usedByMetric = result.usedByMetric;
    usedByKpiId = result.usedByKpiId;

    if (usedByMetric) {
      showMessage(
        `This event is currently used by "${usedByMetric?.metric_name}" in another goal. Selecting it will swap the assignments.`
      );
    }
  }

  return { usedByMetric, usedByKpiId, isSameKpiSwap };
};

// Helper function to update event data
const updateEventData = (
  itemToEdit: any,
  eventIndex: number,
  selectedItem: any,
  newEvents: any[]
) => {
  newEvents[eventIndex] = {
    ...newEvents[eventIndex],
    id: selectedItem?.id,
    name: selectedItem?.name ?? "",
  };
  return newEvents;
};

// ============================================================================
// NEW EVENT SWAP LOGIC - Immediate Swap Implementation
// ============================================================================

/**
 * Finds where an event is currently used (for conflict detection)
 * Returns: { usedByMetric, usedByKpiId, isSameKPI, eventIndex }
 */
const findEventConflict = (
  eventId: number,
  currentMetricId: number,
  listData: any[],
  allKpiRelationships: Record<number, KpiRelationshipData>
): {
  usedByMetric: any | null;
  usedByKpiId: number | null;
  isSameKPI: boolean;
  eventIndex: number | null;
} => {
  // First check within the same KPI (listData)
  const sameKpiMetric = listData.find(
    (metric) =>
      metric.metric_id !== currentMetricId &&
      metric.events?.some((e: any) => e.id === eventId)
  );

  if (sameKpiMetric) {
    const eventIndex = sameKpiMetric.events.findIndex((e: any) => e.id === eventId);
    return {
      usedByMetric: sameKpiMetric,
      usedByKpiId: null,
      isSameKPI: true,
      eventIndex: eventIndex >= 0 ? eventIndex : null,
    };
  }

  // Check across other KPIs
  let usedByMetric: any = null;
  let usedByKpiId: number | null = null;
  let eventIndex: number | null = null;

  Object.entries(allKpiRelationships).forEach(([kpiId, relationship]) => {
    if (relationship?.metrics) {
      relationship.metrics.forEach((metric) => {
        if (metric.metric_id !== currentMetricId && metric.events) {
          const foundIndex = metric.events.findIndex((e: any) => e.id === eventId);
          if (foundIndex >= 0) {
            usedByMetric = metric;
            usedByKpiId = parseInt(kpiId);
            eventIndex = foundIndex;
          }
        }
      });
    }
  });

  return {
    usedByMetric,
    usedByKpiId,
    isSameKPI: false,
    eventIndex,
  };
};

/**
 * Swaps events within the same KPI (both metrics are in listData)
 * Returns updated listData with both metrics swapped
 */
const swapEventsSameKPI = (
  listData: any[],
  currentMetric: any,
  currentEventIndex: number,
  newEventId: number,
  previousEventId: number,
  otherMetric: any,
  otherEventIndex: number,
  availableEvents: any[]
): any[] => {
  const newEvent = availableEvents.find((e) => e.id === newEventId);
  const previousEvent = availableEvents.find((e) => e.id === previousEventId);

  return listData.map((metric) => {
    if (metric.metric_id === currentMetric.metric_id) {
      // Update current metric: set new event in the slot
      const updatedEvents = [...metric.events];
      updatedEvents[currentEventIndex] = {
        ...updatedEvents[currentEventIndex],
        id: newEvent?.id,
        name: newEvent?.name ?? "",
      };
      return { ...metric, events: updatedEvents };
    }

    if (metric.metric_id === otherMetric.metric_id) {
      // Update other metric: set previous event in the slot where new event was
      const updatedEvents = [...metric.events];
      updatedEvents[otherEventIndex] = {
        ...updatedEvents[otherEventIndex],
        id: previousEvent?.id,
        name: previousEvent?.name ?? "",
      };
      return { ...metric, events: updatedEvents };
    }

    return metric;
  });
};

/**
 * Swaps events across different KPIs
 * Returns: { updatedListData, updatedKpiRelationship }
 */
const swapEventsCrossKPI = (
  listData: any[],
  currentMetric: any,
  currentEventIndex: number,
  newEventId: number,
  previousEventId: number,
  otherKpiId: number,
  otherMetric: any,
  otherEventIndex: number,
  availableEvents: any[],
  allKpiRelationships: Record<number, KpiRelationshipData>
): {
  updatedListData: any[];
  updatedKpiRelationship: KpiRelationshipData | null;
} => {
  const newEvent = availableEvents.find((e) => e.id === newEventId);
  const previousEvent = availableEvents.find((e) => e.id === previousEventId);

  // Update current metric in listData
  const updatedListData = listData.map((metric) => {
    if (metric.metric_id === currentMetric.metric_id) {
      const updatedEvents = [...metric.events];
      updatedEvents[currentEventIndex] = {
        ...updatedEvents[currentEventIndex],
        id: newEvent?.id,
        name: newEvent?.name ?? "",
      };
      return { ...metric, events: updatedEvents };
    }
    return metric;
  });

  // Update other KPI's metric
  const otherKpiRelationship = allKpiRelationships[otherKpiId];
  if (!otherKpiRelationship) {
    return { updatedListData, updatedKpiRelationship: null };
  }

  const updatedMetrics = otherKpiRelationship.metrics.map((metric) => {
    if (metric.metric_id === otherMetric.metric_id) {
      const updatedEvents = [...metric.events];
      updatedEvents[otherEventIndex] = {
        ...updatedEvents[otherEventIndex],
        id: previousEvent?.id,
        name: previousEvent?.name ?? "",
      };
      return { ...metric, events: updatedEvents };
    }
    return metric;
  });

  const updatedKpiRelationship: KpiRelationshipData = {
    ...otherKpiRelationship,
    metrics: updatedMetrics,
  };

  return { updatedListData, updatedKpiRelationship };
};

/**
 * Updates current metric event without any conflict (simple update)
 * Returns updated listData
 */
const updateCurrentMetricEvent = (
  listData: any[],
  currentMetric: any,
  eventIndex: number,
  newEvent: any | null
): any[] => {
  return listData.map((metric) => {
    if (metric.metric_id === currentMetric.metric_id) {
      const updatedEvents = [...metric.events];
      updatedEvents[eventIndex] = {
        ...updatedEvents[eventIndex],
        id: newEvent?.id,
        name: newEvent?.name ?? "",
      };
      return { ...metric, events: updatedEvents };
    }
    return metric;
  });
};

// Helper function to process KPI categories for goal details
const processKpiCategoriesForGoal = (
  categories: Record<number, number[]>,
  goalId: number,
  kpiCategories: any[],
  kpis: any[],
  kpiRelationships: Record<number, KpiRelationshipData>
) => {
  return Object.entries(categories).map(([categoryIdStr, kpiIds]) => {
    const categoryId = parseInt(categoryIdStr, 10);
    const category = kpiCategories.find(
      (c) =>
        c.kpi_category_id === categoryId &&
        c.associated_goal_id === goalId
    );

    const kpiDetails: KpiDetailsCreate[] = kpiIds.map((kpiId) => 
      createKpiDetails(kpiId, kpis, kpiRelationships)
    );

    return {
      kpi_category_id: category!.kpi_category_id,
      kpi_category_name: category!.kpi_category_name,
      kpis: kpiDetails,
    };
  });
};

// Helper function to process metrics with dimensions for Excel
const processMetricWithDimensions = (
  kpiData: any,
  metric: any,
  processedItems: Set<string>,
  excelData: any[]
) => {
  if (kpiData.dimensions?.length > 0) {
    kpiData.dimensions.forEach((dimension: any) => {
      if (!dimension.dimension_name) return;

      const itemKey = `${kpiData.kpiId}-${metric.metric_id}-${dimension.dimension_id}`;
      if (processedItems.has(itemKey)) return;
      processedItems.add(itemKey);

      // Get event info - use the actual name from database, not just ID
      const firstEvent = metric.events?.length > 0 ? metric.events[0] : null;
      const eventCode = firstEvent ? firstEvent.name : "";

      // Get datalayer event name from database, fallback to generated camelCase
      const eventName = firstEvent?.datalayer_event_name
        ? firstEvent.datalayer_event_name
        : toCamelCase(metric.metric_name);

      // Get eVar info - use the actual name from database, not just ID
      const firstEVar = dimension.evars?.length > 0 ? dimension.evars[0] : null;
      const evarName = firstEVar ? firstEVar.name : "";

      const excelRow = {
        Goal: kpiData.goalName || "",
        "KPI Category": kpiData.kpiCategoryName || "",
        KPI: kpiData.kpiName || "",
        Metrics: metric.metric_name || "",
        Dimensions: dimension.dimension_name || "",
        Evar: evarName,
        "Adobe Analytics Name": dimension.dimension_name || "",
        Allocation: "Most Recent (Last)",
        Expiration: "Visit",
        Type: "Text String",
        Status: "Enabled",
        Event: eventCode,
        Name: metric.metric_name || "",
        "Type.1": "Counter",
        Visibility: "Visible Everywhere",
        "Unique Event Recording": "Always Record Event",
        "Tech Spec Trigger": `On ${metric.metric_name}`,
        "Tech Spec Metric": `s.events="${eventCode}"`,
        "Tech Spec Dimension": `s.${evarName}`,
        "Datalayer Trigger": metric.metric_name || "",
        "Datalayer event name": eventName,
        "Datalayer path": `${dimension.dimension_name
          ?.toLowerCase()
          .replace(/\s+/g, ".")}.${dimension.dimension_name
          ?.toLowerCase()
          .replace(/\s+/g, "")}`,
        "Event Scope": "Multiple",
        "Event Trigger Type": "Page Load",
      };

      excelData.push(excelRow);
    });
  }
};

// Helper function to process metrics without dimensions for Excel
const processMetricWithoutDimensions = (
  kpiData: any,
  metric: any,
  processedItems: Set<string>,
  excelData: any[]
) => {
  const itemKey = `${kpiData.kpiId}-${metric.metric_id}-no-dimension`;
  if (!processedItems.has(itemKey)) {
    processedItems.add(itemKey);

    const firstEvent = metric.events?.length > 0 ? metric.events[0] : null;
    const eventCode = firstEvent ? firstEvent.name : "";

    const eventName = firstEvent?.datalayer_event_name
      ? firstEvent.datalayer_event_name
      : toCamelCase(metric.metric_name);

    const excelRow = {
      Goal: kpiData.goalName || "",
      "KPI Category": kpiData.kpiCategoryName || "",
      KPI: kpiData.kpiName || "",
      Metrics: metric.metric_name || "",
      Dimensions: null,
      Evar: null,
      "Adobe Analytics Name": null,
      Allocation: null,
      Expiration: null,
      Type: null,
      Status: null,
      Event: eventCode,
      Name: metric.metric_name || "",
      "Type.1": "Counter",
      Visibility: "Visible Everywhere",
      "Unique Event Recording": "Always Record Event",
      "Tech Spec Trigger": `On ${metric.metric_name}`,
      "Tech Spec Metric": `s.events="${eventCode}"`,
      "Tech Spec Dimension": null,
      "Datalayer Trigger": metric.metric_name || "",
      "Datalayer event name": eventName,
      "Datalayer path": null,
      "Event Scope": "Multiple",
      "Event Trigger Type": "Page Load",
    };

    excelData.push(excelRow);
  }
};

// Helper function to get event name with multiple fallback options
const getEventName = (metric: any, events: any[] = []): string => {
  // Method 1: Check if metric has datalayer_event_name field directly
  if (metric.datalayer_event_name?.trim()) {
    return metric.datalayer_event_name.trim();
  }

  // Method 2: Check if metric has events with datalayer_event_name
  if (metric.events?.length > 0) {
    const firstEvent = metric.events[0];
    if (firstEvent.datalayer_event_name?.trim()) {
      return firstEvent.datalayer_event_name.trim();
    }
  }

  // Method 3: Look for the metric in the database events data by metric_name
  if (events?.length > 0 && metric.metric_name) {
    const dbEvent = events.find(
      (e) =>
        e.tech_spec_trigger?.toLowerCase().includes(metric.metric_name.toLowerCase())
    );

    if (dbEvent?.datalayer_event_name) {
      return dbEvent.datalayer_event_name.trim();
    }
  }

  // Fallback: Transform metric name to lowercase with no spaces
  if (metric.metric_name?.trim()) {
    const fallbackName = metric.metric_name
      .toLowerCase()
      .replace(/[^a-zA-Z0-9\s]/g, "")
      .replace(/\s+/g, "");
    return fallbackName;
  }

  return "customEvent";
};

export default function GoalDefinition() {
  const params = useParams();
  const projectId = Number.parseInt(params.id as string);
  const [project, setProject] = useState<Project | null>(null);
  const [loadingProject, setLoadingProject] = useState(true);
  const [projectError, setProjectError] = useState<string | null>(null);
  const [effectiveAnalyticsTool, setEffectiveAnalyticsTool] = useState<string>("");
  const [isUpdatingAnalyticsTool, setIsUpdatingAnalyticsTool] = useState(false);

  const [currentStep, setCurrentStep] = useState(1);

  // State for fetched data
  const [goals, setGoals] = useState<Goal[]>([]);
  const [kpiCategories, setKpiCategories] = useState<KpiCategory[]>([]);
  const [kpis, setKpis] = useState<Kpi[]>([]);
  const [kpiRelationships, setKpiRelationships] = useState<
    Record<number, KpiRelationshipData>
  >({});

  // State for user selections
  const [selectedGoals, setSelectedGoals] = useState<number[]>([]);
  const [selectedMappings, setSelectedMappings] = useState<number[]>([]);
  const [selectedKpis, setSelectedKpis] = useState<number[]>([]);
  const [identityNamespaceSelections, setIdentityNamespaceSelections] =
    useState<IdentityNamespaceSelection[]>([]);

  // New state for handling initialization from saved data
  const [completeDetails, setCompleteDetails] =
    useState<ProjectCompleteDetailsCreate | null>(null);
  const [isInitialized, setIsInitialized] = useState(false);

  // Add state to store saved category-goal pairs
  const [savedCategoryGoalPairs, setSavedCategoryGoalPairs] = useState<
    { categoryId: number; goalId: number }[]
  >([]);

  const [isConfigureModalOpen, setIsConfigureModalOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [availableEvents, setAvailableEvents] = useState<AnalyticsEvent[]>([]);
  const [availableEVars, setAvailableEVars] = useState<AnalyticsEVar[]>([]);
  const [isDownloading, setIsDownloading] = useState(false);

  // Add state for edit modal
  const [editingItem, setEditingItem] = useState<{
    type: "metric" | "dimension";
    currentItem: any;
    allItems: any[];
    kpiId: number;
  } | null>(null);
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);

  const [isResetting, setIsResetting] = useState(false);

  const { toast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();


  const [isGoalSaved, setIsGoalSaved] = useState(false); // NEW STATE
  const [showStepTip, setShowStepTip] = useState(true); // Step 1 tip card state

  const { setCurrentMainStep, setCurrentSubStep } = useProgress();

  /** Audit "Heal Now" pipeline: preview → save; user opens deploy (configure modal) via Step 2 – Deploy. */
  const healPreviewCompletedRef = useRef(false);
  const healSaveCompletedRef = useRef(false);
  /** Full-screen overlay so goal auto-select / preview / save never flashes on screen. */
  const [healBlockingLoader, setHealBlockingLoader] = useState(() => {
    if (typeof window === "undefined") return false;
    const q = new URLSearchParams(window.location.search);
    return q.get("healNow") === "true" && q.get("autoSelect") === "true";
  });
  const lastAutoSelectKeyRef = useRef<string>("");

  useEffect(() => {
    if (showStepTip) {
      const timer = setTimeout(() => {
        setShowStepTip(false);
      }, 5000); // 5 seconds

      return () => clearTimeout(timer); // Cleanup
    }
  }, [showStepTip]);

  // Reset initialization when project changes
  useEffect(() => {
    console.log("Project changed, resetting initialization state");
    setIsInitialized(false);
    setCompleteDetails(null);
    setSelectedGoals([]);
    setSelectedMappings([]);
    setSelectedKpis([]);
    healPreviewCompletedRef.current = false;
    healSaveCompletedRef.current = false;
    if (typeof window !== "undefined") {
      const q = new URLSearchParams(window.location.search);
      setHealBlockingLoader(
        q.get("healNow") === "true" && q.get("autoSelect") === "true"
      );
    } else {
      setHealBlockingLoader(false);
    }
  }, [projectId]);

  // Keep local "effective" analytics tool in sync with project.
  // If the project has "No analytics", user can pick a tool for goal definition.
  useEffect(() => {
    const raw = typeof project?.analyticsTool === "string" ? project.analyticsTool : "";
    setEffectiveAnalyticsTool(raw);
  }, [project?.analyticsTool]);

  const isNoAnalyticsProject = useMemo(() => {
    const tool = String(effectiveAnalyticsTool || "").trim().toLowerCase();
    return tool === "" || tool === "no analytics" || tool === "no analytics implementation";
  }, [effectiveAnalyticsTool]);

  const handleAnalyticsToolForGoalsChange = async (toolValue: string) => {
    if (!project) return;
    setEffectiveAnalyticsTool(toolValue);

    try {
      setIsUpdatingAnalyticsTool(true);
      const updated = await ProjectsApi.updateProject(project.id, { analyticsTool: toolValue });
      setProject((prev) => (prev ? { ...prev, analyticsTool: updated.project_analytics_tool ?? toolValue } : prev));
      toast({
        title: "Analytics Tool Updated",
        description: `Goal definition will use ${toolValue}.`,
      });
    } catch (error: any) {
      toast({
        title: "Error",
        description: error?.message || "Failed to update analytics tool. Please try again.",
        variant: "destructive",
      });
    } finally {
      setIsUpdatingAnalyticsTool(false);
    }
  };

  // Toast for new project creation
  useEffect(() => {
    if (searchParams.get("created") === "true") {
      const channel = new BroadcastChannel("project-updates");
      channel.postMessage({ type: "PROJECT_CREATED" });
      channel.close();
      toast({
        title: "🎉 Project Created Successfully!",
        description:
          "Your new project is ready. You can now define your project's goals and KPIs to get started.",
        variant: "default",
        duration: 6000, // Show for 6 seconds
        className: "border-green-200 bg-green-50 text-green-800",
      });
      // Remove the query param to prevent the message from showing again
      navigate(`/define-goal/goals/${projectId}`, { replace: true });
    }
  }, [searchParams, navigate, projectId, toast]);

  // Fetch available events and eVars for dropdowns
  useEffect(() => {
    const fetchDropdownData = async () => {
      try {
        const [events, evars] = await Promise.all([getEvents(), getEVars()]);
        setAvailableEvents(events);
        setAvailableEVars(evars);
      } catch (error) {
        console.error("Failed to fetch dropdown data:", error);
      }
    };
    fetchDropdownData();
  }, []);

  // Fetch project details
  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoadingProject(true);
        const fetchedProject = await getProjectById(projectId);
        if (fetchedProject) {
          setProject(fetchedProject);
        } else {
          setProjectError("Project not found.");
        }
      } catch (err) {
        setProjectError("Failed to load project details.");
        console.error(err);
      } finally {
        setLoadingProject(false);
      }
    };
    if (projectId) {
      fetchProject();
    }
  }, [projectId]);

  useEffect(() => {
    const fetchCompleteDetails = async () => {
      if (projectId) {
        console.log("Checking if project has details:", projectId);

        try {
          // REMOVE the has_details check - directly try to fetch complete details
          console.log("Attempting to fetch complete details directly...");
          const result = await getProjectCompleteDetailsAction(projectId);
          console.log("Complete details result:", result);

          if (
            result.success &&
            result.data?.goals?.length > 0
          ) {
            console.log("Found saved details:", result.data);
            setCompleteDetails(result.data);
            // Don't set isInitialized here - let the other useEffects handle it
          } else {
            console.log("No saved details found or empty goals array");
            setCompleteDetails(null);
            setIsInitialized(true);
          }
        } catch (error) {
          console.error("Error fetching complete details:", error);
          setCompleteDetails(null);
          setIsInitialized(true);
        }
      }
    };
    fetchCompleteDetails();
  }, [projectId]);

  // Fetch goals when project is loaded
  useEffect(() => {
    const fetchGoals = async () => {
      if (project?.industryId) {
        try {
          const fetchedGoals = await getGoals(project.industryId);
          setGoals(fetchedGoals);
        } catch (error) {
          console.error("Failed to fetch goals:", error);
        }
      }
    };
    fetchGoals();
  }, [project]);

  // Auto-select goals from audit categories (triggered by Fix Now button).
  // This intentionally overrides saved selections for the current visit.
  useEffect(() => {
    const autoSelect = searchParams.get('autoSelect');
    const auditCategoriesParam = searchParams.get('auditCategories');
    const healAll = searchParams.get("healAll") === "true";
    
    // Only run if:
    // 1. autoSelect is true (set by Fix Now button)
    // 2. We have audit categories in query params
    // 3. Goals are loaded
    if (
      autoSelect === 'true' && 
      auditCategoriesParam && 
      goals.length > 0
    ) {
      const autoSelectKey = `${projectId}::${auditCategoriesParam}::${healAll ? "all" : "mapped"}`;
      if (lastAutoSelectKeyRef.current !== autoSelectKey) {
        lastAutoSelectKeyRef.current = autoSelectKey;
        // Hard reset so each Auto Heal attempt starts clean (prevents previous goal sticking).
        setCurrentMainStep("xdr");
        setCurrentSubStep("preview"); // we jump to preview later when ready
        setCurrentStep(1);
        setCompleteDetails(null);
        setSavedCategoryGoalPairs([]);
        setSelectedGoals([]);
        setSelectedMappings([]);
        setSelectedKpis([]);
        setKpiRelationships({});
        setIsInitialized(true);
        setIsGoalSaved(false);
      }

      const auditCategories = auditCategoriesParam.split(',').map(cat => cat.trim());
      const goalNames = getGoalNamesFromAuditCategories(auditCategories);
      
      // Find goal IDs that match the goal names
      const matchingGoalIds = healAll
        ? goals.map((g) => g.id)
        : goals.filter(goal => goalNames.includes(goal.name)).map(goal => goal.id);
      
      if (matchingGoalIds.length > 0) {
        console.log('Auto-selecting goals from audit:', matchingGoalIds);
        console.log('Audit categories:', auditCategories);
        console.log('Mapped goal names:', goalNames);
        setSelectedGoals(matchingGoalIds);
        // Existing useEffect at line 1236 will automatically fetch KPI categories
      } else {
        console.warn('No matching goals found for audit categories:', auditCategories);
        console.warn('Available goals:', goals.map(g => g.name));
      }
    }
  }, [searchParams, goals]);

  // New useEffect to populate initial selections when details are loaded
  useEffect(() => {
    if (completeDetails && searchParams.get('autoSelect') !== 'true') {
      console.log("Starting initialization process...");
      console.log("Complete details:", completeDetails);

      // Add null checks for the data structure
              if (completeDetails.goals?.length > 0) {
        // Reset initialization state to allow processing
        setIsInitialized(false);

        // 1. Select goals
        const savedGoalIds = completeDetails.goals.map((g) => g.goal_id);
        console.log("Setting selected goals:", savedGoalIds);
        setSelectedGoals(savedGoalIds);

        // 2. Select KPIs, collect category-goal pairs, and build initial relationships
        const savedKpiIds: number[] = [];
        const savedCategoryGoalPairs: { categoryId: number; goalId: number }[] =
          [];
        const initialRelationships: Record<number, KpiRelationshipData> = {};

        completeDetails.goals.forEach((goal) => {
                      if (goal.kpi_categories?.length > 0) {
            goal.kpi_categories.forEach((category) => {
              // Store the category-goal mapping
              savedCategoryGoalPairs.push({
                categoryId: category.kpi_category_id,
                goalId: goal.goal_id,
              });

              processKpiCategory(category, savedKpiIds, initialRelationships);
            });
          }
        });

        console.log("Setting initial KPI relationships:", initialRelationships);
        setKpiRelationships(initialRelationships);

        console.log("Setting selected KPIs:", savedKpiIds);
        console.log("Saved category-goal pairs:", savedCategoryGoalPairs);
        setSelectedKpis(savedKpiIds);
        setSavedCategoryGoalPairs(savedCategoryGoalPairs);

        console.log("Initialization step 1 complete");
      } else {
        console.log("No goals found in saved data or invalid structure");
        setIsInitialized(true); // Mark as initialized even if no data
      }
    } else if (!completeDetails && goals.length > 0) {
      // Only mark as initialized if we're NOT in auto-select mode
      // This allows auto-selection to run when coming from audit
      const autoSelect = searchParams.get('autoSelect');
      if (autoSelect !== 'true') {
        console.log("No complete details available, marking as initialized");
        setIsInitialized(true);
      }
    }
    console.log("=== END INITIALIZATION DEBUG ===");
  }, [completeDetails, goals.length, searchParams]);

  // Fetch KPI Categories when goals are selected
  useEffect(() => {
    const fetchKpiCategories = async () => {
      console.log("=== KPI CATEGORIES DEBUG ===");
      console.log("Selected Goals:", selectedGoals);
      console.log("Is Initialized:", isInitialized);
      console.log("Saved Category-Goal Pairs:", savedCategoryGoalPairs);

      if (selectedGoals.length > 0) {
        try {
          const { categories } = await getKpiCategoriesByGoal(selectedGoals);
          console.log("Fetched KPI categories:", categories);
          setKpiCategories(categories);

          // If we have saved data and haven't finished initializing, set the selected mappings
          if (savedCategoryGoalPairs.length > 0 && !isInitialized) {
            console.log("Setting up mappings from saved data...");
            console.log("Available categories:", categories);

            const mappingsToSelect = getCategoriesForMapping(categories, savedCategoryGoalPairs);

            console.log("Setting selected mappings:", mappingsToSelect);
            setSelectedMappings(mappingsToSelect);
            setIsInitialized(true); // Mark initialization as complete
            console.log("Initialization complete!");
          } else if (searchParams.get('autoSelect') === 'true') {
            // Auto-select all mappings for selected goals when coming from audit
            // This should run regardless of isInitialized state when in auto-select mode
            const allMappingsForSelectedGoals = categories
              .filter(cat => selectedGoals.includes(cat.associated_goal_id))
              .map(cat => cat.mapping_id);
            
            if (allMappingsForSelectedGoals.length > 0) {
              console.log('Auto-selecting all KPI category mappings:', allMappingsForSelectedGoals);
              setSelectedMappings(allMappingsForSelectedGoals);
            }
          }
        } catch (error) {
          console.error("Failed to fetch KPI categories:", error);
          setIsInitialized(true); // Mark as initialized even if there's an error
        }
      } else {
        setKpiCategories([]);
        setSelectedMappings([]);
        // If no goals are selected and we have no saved data, mark as initialized
        if (!completeDetails?.goals) {
          setIsInitialized(true);
        }
      }
      console.log("=== END KPI CATEGORIES DEBUG ===");
    };
    fetchKpiCategories();
  }, [selectedGoals, savedCategoryGoalPairs, isInitialized, searchParams, completeDetails]);

  // Fetch KPIs when categories are selected
  useEffect(() => {
    const fetchKpis = async () => {
      if (selectedMappings.length > 0) {
        try {
          // Get the category IDs and goal IDs from selected mappings
          const selectedCategories = kpiCategories.filter((cat) =>
            selectedMappings.includes(cat.mapping_id)
          );

          const categoryIds = selectedCategories.map(
            (cat) => cat.kpi_category_id
          );
          const goalIds = selectedCategories.map(
            (cat) => cat.associated_goal_id
          );

          console.log(
            "Fetching KPIs for categories:",
            categoryIds,
            "and goals:",
            goalIds
          );

          const fetchedKpis = await getKpisByCategory(categoryIds, goalIds);
          console.log("Fetched KPIs:", fetchedKpis);
          setKpis(fetchedKpis);

          // Auto-select all KPIs when coming from audit
          if (searchParams.get('autoSelect') === 'true') {
            const allKpiIds = fetchedKpis.map(kpi => kpi.kpi_id);
            if (allKpiIds.length > 0) {
              console.log('Auto-selecting all KPIs:', allKpiIds);
              setSelectedKpis(allKpiIds);
            }
          }
        } catch (error) {
          console.error("Failed to fetch KPIs:", error);
        }
      } else {
        setKpis([]);
        // Only clear selectedKpis if we're not in the middle of initialization
        // and we don't have saved data to restore
        if (isInitialized && !completeDetails?.goals) {
          setSelectedKpis([]);
        }
      }
    };
    fetchKpis();
  }, [selectedMappings, kpiCategories, isInitialized, completeDetails, searchParams]);

  // Fetch KPI relationships when KPIs are selected
  useEffect(() => {
    const fetchRelationships = async () => {
      const newKpiIds = selectedKpis.filter((id) => !kpiRelationships[id]);
      if (newKpiIds.length > 0) {
        try {
          console.log("=== FETCHING KPI RELATIONSHIPS ===");
          console.log("Selected KPIs:", selectedKpis);
          console.log("New KPI IDs to fetch:", newKpiIds);
          console.log("Current relationships:", kpiRelationships);

          const relationships = await getKpiRelationships(newKpiIds);
          console.log("Received relationships from API:", relationships);

          // Store the relationships by KPI ID for easy access
          const relationshipsByKpi: Record<number, KpiRelationshipData> = {};
          newKpiIds.forEach((kpiId) => {
            relationshipsByKpi[kpiId] = relationships;
          });

          console.log("Storing relationships by KPI:", relationshipsByKpi);
          setKpiRelationships((prev) => ({ ...prev, ...relationshipsByKpi }));
        } catch (error) {
          console.error("Failed to fetch KPI relationships:", error);
        }
      }
    };
    fetchRelationships();
  }, [selectedKpis, kpiRelationships]);

  const addKpiCategory = (mappingId: number) => {
    setSelectedMappings((prev) => [...prev, mappingId]);
  };

  const removeKpiCategory = (mappingId: number) => {
    // Find the category info for this mapping
    const categoryInfo = kpiCategories.find(
      (cat) => cat.mapping_id === mappingId
    );
    if (categoryInfo) {
      // Find all KPI IDs that belong to this category AND goal combination
      const kpiIdsToRemove = kpis
        .filter(
          (kpi) =>
            kpi.kpi_category_id === categoryInfo.kpi_category_id &&
            kpi.kpi_goal_id === categoryInfo.associated_goal_id
        )
        .map((kpi) => kpi.kpi_id);
      // Remove from selectedKpis
      setSelectedKpis((prev) =>
        prev.filter((kpiId) => !kpiIdsToRemove.includes(kpiId))
      );
      // Remove KPI relationships
      setKpiRelationships((prev) => {
        const updated = { ...prev };
        kpiIdsToRemove.forEach((kpiId) => {
          delete updated[kpiId];
        });
        return updated;
      });
    }
    // Remove from selectedMappings
    setSelectedMappings((prev) => prev.filter((id) => id !== mappingId));
  };

  const handleKpiChange = (kpiId: number, checked: boolean) => {
    setSelectedKpis((prev) =>
      checked ? [...prev, kpiId] : prev.filter((id) => id !== kpiId)
    );
  };

  const handleSave = async (): Promise<boolean> => {
    if (!project) return false;

    setIsSaving(true);

    // 1. Group selected KPIs by their parent Goal and Category
    const groupedByGoal: Record<number, Record<number, number[]>> = {};

    selectedKpis.forEach((kpiId) => {
      const kpi = kpis.find((k) => k.kpi_id === kpiId);
      if (!kpi) return;

      const category = kpiCategories.find(
        (cat) =>
          cat.kpi_category_id === kpi.kpi_category_id &&
          cat.associated_goal_id === kpi.kpi_goal_id
      );
      if (!category) return;

      const goalId = category.associated_goal_id;
      const categoryId = category.kpi_category_id;

      if (!groupedByGoal[goalId]) {
        groupedByGoal[goalId] = {};
      }
      if (!groupedByGoal[goalId][categoryId]) {
        groupedByGoal[goalId][categoryId] = [];
      }
      groupedByGoal[goalId][categoryId].push(kpiId);
    });

    // 2. Build the final payload from the grouped data
    const goalDetails: GoalDetailsCreate[] = Object.entries(groupedByGoal).map(
      ([goalIdStr, categories]) => {
        const goalId = parseInt(goalIdStr, 10);
        const goal = goals.find((g) => g.id === goalId);

        const kpiCategoryDetails: KpiCategoryDetailsCreate[] = processKpiCategoriesForGoal(
          categories,
          goalId,
          kpiCategories,
          kpis,
          kpiRelationships
        );

        return {
          goal_id: goal!.id,
          goal_name: goal!.name,
          kpi_categories: kpiCategoryDetails,
        };
      }
    );

    const payload: ProjectCompleteDetailsCreate = {
      project_title: project.name,
      goals: goalDetails,
    };

    console.log("Saving payload:", JSON.stringify(payload, null, 2));

    try {
      const result = await saveProjectCompleteDetailsAction(projectId, payload);
      if (result.success) {
        console.log(
          " Project complete details saved, updating XDR status..."
        );

        // Update project status to indicate XDR goals are saved
        const statusResult = await updateProjectStatus(projectId, {
          xdr_status: 100,
        });
        if (statusResult.success) {
          console.log(" XDR status updated successfully");
        } else {
          console.error(
            "❌ Failed to update XDR status:",
            'message' in statusResult ? statusResult.message : 'Unknown error'
          );
        }

        setIsGoalSaved(true); // ENABLE AUTO-TAG BUTTON ON SUCCESS
        toast({
          title: " Goals Saved Successfully!",
          description:
            "Your goal definitions have been saved and are ready for use. You can now proceed to generate your XDR documents.",
          variant: "default",
          duration: 5000,
          className: "border-blue-200 bg-blue-50 text-blue-800",
        });
        return true;
      } else {
        toast({
          variant: "destructive",
          title: "❌ Error Saving Goals",
          description:
            result.message ||
            "There was an issue saving your goals. Please try again.",
          duration: 6000,
          className: "border-red-200 bg-red-50 text-red-800",
        });
        return false;
      }
    } catch (error) {
      console.error("Failed to save project details:", error);
      toast({
        variant: "destructive",
        title: "⚠️ Unexpected Error",
        description:
          "Something went wrong while saving. Please check your connection and try again.",
        duration: 6000,
        className: "border-orange-200 bg-orange-50 text-orange-800",
      });
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  const handleReset = async () => {
    if (!project) return;

    setIsResetting(true);

    try {
      const result = await resetProjectAction(projectId);

      if (result.success) {
        // Reset all local state
        setSelectedGoals([]);
        setSelectedMappings([]);
        setSelectedKpis([]);
        setKpiRelationships({});
        setCompleteDetails(null);
        setIsInitialized(false);
        setCurrentStep(1);

        // Show success message
        toast({
          title: "🔄 Project Reset Complete",
          description:
            "All goal definitions have been cleared. You can now start fresh with your project setup.",
          variant: "default",
          duration: 5000,
          className: "border-purple-200 bg-purple-50 text-purple-800",
        });
      } else {
        toast({
          variant: "destructive",
          title: "❌ Reset Failed",
          description:
            result.message || "Unable to reset the project. Please try again.",
          duration: 6000,
          className: "border-red-200 bg-red-50 text-red-800",
        });
      }
    } catch (error) {
      console.error("Failed to reset project:", error);
      toast({
        variant: "destructive",
        title: "⚠️ Reset Error",
        description:
          "An unexpected error occurred during reset. Please try again.",
        duration: 6000,
        className: "border-orange-200 bg-orange-50 text-orange-800",
      });
    } finally {
      setIsResetting(false);
    }
  };

  const derivedMetrics = useMemo(() => {
    console.log("Calculating derived metrics...");
    console.log("Selected KPIs:", selectedKpis);
    console.log("KPI Relationships:", kpiRelationships);

    // Get all metrics from all relationships
    const allMetrics: Metric[] = [];
    Object.values(kpiRelationships).forEach((relationship) => {
      if (relationship?.metrics) {
        allMetrics.push(...relationship.metrics);
      }
    });

    // Filter metrics that belong to selected KPIs
    const selectedKpiMetrics = allMetrics.filter((metric) =>
      selectedKpis.includes(metric.kpi_id)
    );

    const uniqueMetrics = Array.from(
      new Map(selectedKpiMetrics.map((item) => [item.metric_id, item])).values()
    );
    console.log("All metrics from relationships:", allMetrics);
    console.log("Selected KPI metrics:", selectedKpiMetrics);
    console.log(
      "Unique derived metrics:",
      uniqueMetrics.map((m) => ({ id: m.metric_id, name: m.metric_name }))
    );
    return uniqueMetrics;
  }, [selectedKpis, kpiRelationships]);

  const derivedDimensions = useMemo(() => {
    console.log("Calculating derived dimensions...");
    console.log("Selected KPIs:", selectedKpis);
    console.log("KPI Relationships:", kpiRelationships);

    // Get all dimensions from all relationships
    const allDimensions: Dimension[] = [];
    Object.values(kpiRelationships).forEach((relationship) => {
      if (relationship?.dimensions) {
        allDimensions.push(...relationship.dimensions);
      }
    });

    // Filter dimensions that belong to selected KPIs
    const selectedKpiDimensions = allDimensions.filter((dimension) =>
      selectedKpis.includes(dimension.kpi_id)
    );

    const uniqueDimensions = Array.from(
      new Map(
        selectedKpiDimensions.map((item) => [item.dimension_id, item])
      ).values()
    );
    console.log("All dimensions from relationships:", allDimensions);
    console.log("Selected KPI dimensions:", selectedKpiDimensions);
    console.log(
      "Unique derived dimensions:",
      uniqueDimensions.map((d) => ({
        id: d.dimension_id,
        name: d.dimension_name,
      }))
    );
    return uniqueDimensions;
  }, [selectedKpis, kpiRelationships]);

  const previewKpisData = useMemo(() => {
    if (currentStep !== 2) return [];

    const newPreviewData: PreviewKpiData[] = [];
    selectedKpis.forEach((kpiId) => {
      const kpi = kpis.find((k) => k.kpi_id === kpiId);
      if (!kpi) return;

      const category = kpiCategories.find(
        (c) =>
          c.kpi_category_id === kpi.kpi_category_id &&
          c.associated_goal_id === kpi.kpi_goal_id
      );
      if (!category) return;

      const goal = goals.find((g) => g.id === kpi.kpi_goal_id);
      if (!goal) return;

      const relationships = kpiRelationships[kpiId];
      if (!relationships) return;

      const kpiMetrics = relationships.metrics.filter(
        (m) => m.kpi_id === kpiId
      );
      const kpiDimensions = relationships.dimensions.filter(
        (d) => d.kpi_id === kpiId
      );

      newPreviewData.push({
        goalId: goal.id,
        goalName: goal.name,
        kpiCategoryName: category.kpi_category_name,
        kpiId: kpi.kpi_id,
        kpiName: kpi.kpi_name,
        metrics: kpiMetrics,
        dimensions: kpiDimensions,
      });
    });
    return newPreviewData;
  }, [currentStep, selectedKpis, kpis, kpiCategories, goals, kpiRelationships]);

  const handlePreview = () => {
    // Get visible KPI Categories (those that belong to selected goals)
    const visibleCategories = kpiCategories.filter((cat) =>
      selectedGoals.includes(cat.associated_goal_id)
    );

    // Get visible KPIs (those that belong to selected mappings)
    const visibleKpis = kpis.filter((kpi) => {
      return selectedMappings.some((mappingId) => 
        kpiBelongsToMapping(kpi, mappingId, kpiCategories)
      );
    });

    // Check if any visible KPI Category is not selected
    const unselectedCategories = visibleCategories.filter(
      (cat) => !selectedMappings.includes(cat.mapping_id)
    );

    // Check if any visible KPI is not selected
    const unselectedKpis = visibleKpis.filter(
      (kpi) => !selectedKpis.includes(kpi.kpi_id)
    );

    if (unselectedCategories.length > 0) {
      toast({
        variant: "destructive",
        title: "⚠️ KPI Categories Not Selected",
        description: `Please select all visible KPI Categories: ${unselectedCategories
          .map((cat) => cat.display_name)
          .join(", ")}`,
        duration: 6000,
        className: "border-red-200 bg-red-50 text-red-800",
      });
      return;
    }

    if (unselectedKpis.length > 0) {
      toast({
        variant: "destructive",
        title: "⚠️ KPIs Not Selected",
        description: `Please select all visible KPIs: ${unselectedKpis
          .map((kpi) => kpi.kpi_name)
          .join(", ")}`,
        duration: 6000,
        className: "border-red-200 bg-red-50 text-red-800",
      });
      return;
    }

    setCurrentMainStep("xdr");
    setCurrentSubStep("preview");
    // If validation passes, proceed to preview
    setCurrentStep(2);
  };

  const handleDownload = async () => {
    if (!project) return;
    setIsDownloading(true);

    try {
      const data = previewKpisData;

      const zip = new JSZip();

      const exportProjectName = project.name;

      // 1. Generate SDR Excel file
      const sdrExcelBlob = generateSdrExcel(data, exportProjectName, effectiveAnalyticsTool);
      const baseFileName = getExportFileName(exportProjectName);
      zip.file(`${baseFileName}_XDR.xlsx`, sdrExcelBlob);

      // 2. Generate Datalayer Documentation
      const datalayerDocBlob = await generateDatalayerDoc(
        data,
        exportProjectName,
        effectiveAnalyticsTool
      );
      zip.file(`${baseFileName}_Datalayer.docx`, datalayerDocBlob);

      // 3. Generate Tech Spec (Adobe vs GTM)
      const techSpecBlob = await generateTechSpec(
        data,
        exportProjectName,
        effectiveAnalyticsTool
      );
      const isGtmExport =
        typeof effectiveAnalyticsTool === "string" &&
        effectiveAnalyticsTool.toLowerCase().includes("google tag manager");
      const isAepExport = isAepAnalyticsTool(effectiveAnalyticsTool || project.analyticsTool);
      zip.file(
        `${baseFileName}_${
          isGtmExport
            ? "Google_Analytics"
            : isAepExport
            ? "Adobe_Experience_Platform"
            : "Adobe_Analytics"
        }_Tech_Spec.docx`,
        techSpecBlob
      );

      // 4. Generate Datalayer JSON file
      const datalayerJsonData = generateDatalayerJson(data);

      // 5. Generate Excel JSON file
      const excelJsonData = generateExcelJson(data);
      
      // 6. Update project with xrapper data
      try {
        // Wrap arrays in proper objects for backend API
        const xdrExcelJsonPayload = {
          project_title: exportProjectName,
          goals: excelJsonData, // The array becomes the 'goals' property
        };

        const datalayerJsonPayload = {
          project_title: exportProjectName,
          events: datalayerJsonData, // The array becomes the 'events' property
        };

        await ProjectsApi.updateXrapperData(
          projectId,
          xdrExcelJsonPayload,
          datalayerJsonPayload
        );
        console.log("✓ Project updated with xrapper data successfully");

        // Call the new Xrapper GET API to get project ID, website URL and stored data
        try {
          const xrapperData = await ProjectsApi.getXrapperData();
          console.log("✓ Xrapper data retrieved successfully:", xrapperData);
          console.log(
            `Project ID: ${xrapperData.project_id}, Website URL: ${xrapperData.website_url}`
          );

          // Log the Excel and datalayer data if available
          if (xrapperData.xdr_excel_json) {
            console.log("✓ XDR Excel JSON data available:", {
              goals_count: xrapperData.xdr_excel_json.goals?.length || 0,
              project_title: xrapperData.xdr_excel_json.project_title,
            });
          }

          if (xrapperData.datalayer_json) {
            console.log("✓ Datalayer JSON data available:", {
              events_count: xrapperData.datalayer_json.events?.length || 0,
            });
          }
        } catch (xrapperError) {
          console.error("Error retrieving xrapper data:", xrapperError);
          // Don't fail the entire download process if xrapper GET fails
        }
      } catch (error) {
        console.error("Error updating xrapper data:", error);
        // Don't fail the entire download process if xrapper update fails
      }

      const zipBlob = await zip.generateAsync({ type: "blob" });
      saveAs(zipBlob, `${baseFileName}_Export.zip`);
    } catch (error) {
      console.error("Failed to generate download package:", error);
      alert("There was an error creating the download package.");
    } finally {
      setIsDownloading(false);
    }
  };

  function getMappingColor(mappingId: number) {
    return colorPalette[mappingId % colorPalette.length];
  }

  const colorPalette: [string, string][] = [
    ["bg-blue-100", "border-blue-300"],
    ["bg-pink-100", "border-pink-300"],
    ["bg-purple-100", "border-purple-300"],
    ["bg-yellow-100", "border-yellow-300"],
    ["bg-green-100", "border-green-300"],
    ["bg-orange-100", "border-orange-300"],
  ];

  // Map goalId to color index (order of selection)
  const goalColorMap = useMemo(() => {
    const map: Record<number, [string, string]> = {};
    selectedGoals.forEach((goalId, idx) => {
      map[goalId] = colorPalette[idx % colorPalette.length];
    });
    return map;
  }, [selectedGoals]);

  const isDownloadDisabled = useMemo(() => {
    // Check if there are no preview KPIs
    if (previewKpisData.length === 0) {
      return true;
    }

    // Check if any KPI has insufficient metrics AND dimensions
    for (const kpiData of previewKpisData) {
      const relationships = kpiRelationships[kpiData.kpiId];

      if (!relationships) {
        continue; // Skip if no relationships found
      }

      // Get metrics and dimensions for this specific KPI
      const kpiMetrics = relationships.metrics.filter(
        (m) => m.kpi_id === kpiData.kpiId
      );
      const kpiDimensions = relationships.dimensions.filter(
        (d) => d.kpi_id === kpiData.kpiId
      );

      // Only disable download if a KPI has BOTH only 1 metric AND only 1 dimension
      // This means no delete buttons would be functional for that KPI
      if (kpiMetrics.length <= 1 && kpiDimensions.length <= 1) {
        return true; // Disable download only if KPI has both insufficient metrics AND dimensions
      }
    }

    return false; // Enable download if all KPIs have sufficient items for deletion
  }, [previewKpisData, kpiRelationships]);

  function getGoalColorByGoalId(goalId: number) {
    return goalColorMap[goalId] || ["bg-gray-100", "border-gray-300"];
  }

  // For KPI Category, KPI, Metric, Dimension: find the parent goal and use its color
  function getGoalColorForCategory(category: KpiCategory) {
    return getGoalColorByGoalId(category.associated_goal_id);
  }
  function getGoalColorForKpi(kpi: Kpi) {
    const category = kpiCategories.find(
      (cat) =>
        cat.kpi_category_id === kpi.kpi_category_id &&
        cat.associated_goal_id === kpi.kpi_goal_id
    );
    return category
      ? getGoalColorForCategory(category)
      : ["bg-gray-100", "border-gray-300"];
  }
  function getGoalColorForMetric(metric: Metric) {
    const parentKpi = kpis.find((k) => k.kpi_id === metric.kpi_id);
    return parentKpi
      ? getGoalColorForKpi(parentKpi)
      : ["bg-gray-100", "border-gray-300"];
  }
  function getGoalColorForDimension(dimension: Dimension) {
    const parentKpi = kpis.find((k) => k.kpi_id === dimension.kpi_id);
    return parentKpi
      ? getGoalColorForKpi(parentKpi)
      : ["bg-gray-100", "border-gray-300"];
  }

  // Add this useEffect for debugging
  useEffect(() => {
    console.log("=== STATE DEBUG ===");
    console.log("Selected Goals:", selectedGoals);
    console.log("Selected Mappings:", selectedMappings);
    console.log("Selected KPIs:", selectedKpis);
    console.log("Is Initialized:", isInitialized);
    console.log("Complete Details:", completeDetails ? "Loaded" : "Not loaded");
    console.log("Goals loaded:", goals.length);
    console.log("KPI Categories loaded:", kpiCategories.length);
    console.log("KPIs loaded:", kpis.length);
    console.log("=== END STATE DEBUG ===");
  }, [
    selectedGoals,
    selectedMappings,
    selectedKpis,
    isInitialized,
    completeDetails,
    goals.length,
    kpiCategories.length,
    kpis.length,
  ]);

  // Add handlers for edit and delete
  const handleEditMetric = (metric: any, allMetrics: any[], kpiId: number) => {
    setEditingItem({
      type: "metric",
      currentItem: metric,
      allItems: allMetrics,
      kpiId,
    });
    setIsEditModalOpen(true);
  };

  const handleEditDimension = (
    dimension: any,
    allDimensions: any[],
    kpiId: number
  ) => {
    setEditingItem({
      type: "dimension",
      currentItem: dimension,
      allItems: allDimensions,
      kpiId,
    });
    setIsEditModalOpen(true);
  };

  const handleDeleteMetric = (metricId: number, kpiId: number) => {
    // Check if this is the last metric - if so, don't allow deletion
    const currentMetrics =
      kpiRelationships[kpiId]?.metrics.filter((m) => m.kpi_id === kpiId) || [];
    if (currentMetrics.length <= 1) {
      return; // Prevent deletion of last metric
    }

    setKpiRelationships((prev) => {
      const updated = { ...prev };
      if (updated[kpiId]) {
        updated[kpiId] = {
          ...updated[kpiId],
          metrics: updated[kpiId].metrics.filter(
            (m) => m.metric_id !== metricId
          ),
        };
      }
      return updated;
    });
  };

  const handleDeleteDimension = (dimensionId: number, kpiId: number) => {
    // Check if this is the last dimension - if so, don't allow deletion
    const currentDimensions =
      kpiRelationships[kpiId]?.dimensions.filter((d) => d.kpi_id === kpiId) ||
      [];
    if (currentDimensions.length <= 1) {
      return; // Prevent deletion of last dimension
    }

    setKpiRelationships((prev) => {
      const updated = { ...prev };
      if (updated[kpiId]) {
        updated[kpiId] = {
          ...updated[kpiId],
          dimensions: updated[kpiId].dimensions.filter(
            (d) => d.dimension_id !== dimensionId
          ),
        };
      }
      return updated;
    });
  };

  const handleSaveEdit = (updatedList: any[]) => {
    if (!editingItem) return;

    setKpiRelationships((prev) => {
      const updated = { ...prev };
      if (updated[editingItem.kpiId]) {
        if (editingItem.type === "metric") {
          updated[editingItem.kpiId] = {
            ...updated[editingItem.kpiId],
            metrics: updatedList,
          };
        } else {
          updated[editingItem.kpiId] = {
            ...updated[editingItem.kpiId],
            dimensions: updatedList,
          };
        }
      }
      return updated;
    });

    setIsEditModalOpen(false);
  };

  // Add this function to handle global updates
  const handleGlobalUpdate = (
    updatedRelationships: Record<number, KpiRelationshipData>
  ) => {
    setKpiRelationships((prev) => ({
      ...prev,
      ...updatedRelationships,
    }));
  };

  const handleOpenAutoTagModal = async () => {
    if (!project) return;
    try {
      console.log("🚀 Opening Auto-Tag modal, updating TagXpert status...");

      // Update project status to indicate Auto-Tag stage has started
      const statusResult = await updateProjectStatus(projectId, {
        tagxpert_status: 25,
      });
      if (statusResult.success) {
        console.log(" TagXpert status updated successfully");
      } else {
        console.error(
          "❌ Failed to update TagXpert status:",
          'message' in statusResult ? statusResult.message : 'Unknown error'
        );
      }

      // Fetch project complete details and store in sessionStorage
      const result = await getProjectCompleteDetailsAction(project.id);
      if (result.success && result.data) {
        // Format date as 'Month DD, YYYY'
        const formatDate = (dateStr: string) => {
          const date = new Date(dateStr);
          return date.toLocaleDateString("en-US", {
            year: "numeric",
            month: "long",
            day: "2-digit",
          });
        };
        const details = {
          goals: result.data.goals || [],
          project_title: project.name,
          project_domain: project.domain,
          project_platform: project.platform,
          project_details: null,
        };
        const fullDetails = {
          project_id: project.id,
          project_title: project.name,
          project_platform: project.platform,
          project_domain: project.domain,
          details,
          created_date: formatDate(project.createdDate),
          updated_date: formatDate(project.createdDate),
        };
        sessionStorage.setItem(
          "project_complete_details",
          JSON.stringify(fullDetails)
        );
        console.log(
          " Project complete details stored in session:",
          fullDetails
        );
      } else {
        sessionStorage.removeItem("project_complete_details");
        console.warn("⚠️ No project complete details found, session cleared.");
      }
    } catch (error) {
      sessionStorage.removeItem("project_complete_details");
      console.error("❌ Error fetching project complete details:", error);
    } finally {
      // Only update progress when actually proceeding, not just opening modal
      setCurrentMainStep("auto-tag");
      setCurrentSubStep("configure");
      setIsConfigureModalOpen(true);
    }
  };

  const handleCloseAutoTagModal = () => {
    setIsConfigureModalOpen(false);
    // Reset progress back to XDR preview since we're canceling auto-tag
    setCurrentMainStep("xdr");
    setCurrentSubStep("preview");
  };

  useEffect(() => {
    const healActive =
      searchParams.get("healNow") === "true" &&
      searchParams.get("autoSelect") === "true";
    setHealBlockingLoader(healActive);
    if (!healActive) {
      healPreviewCompletedRef.current = false;
      healSaveCompletedRef.current = false;
    }
  }, [searchParams]);

  useEffect(() => {
    if (searchParams.get("healNow") !== "true") return;
    if (searchParams.get("autoSelect") !== "true") return;
    if (!project || goals.length === 0) return;

    const auditCategoriesParam = searchParams.get("auditCategories");
    if (!auditCategoriesParam?.trim()) return;

    const auditCategories = auditCategoriesParam
      .split(",")
      .map((c) => c.trim())
      .filter(Boolean);
    const goalNames = getGoalNamesFromAuditCategories(auditCategories);
    const matchingGoalIds = goals
      .filter((g) => goalNames.includes(g.name))
      .map((g) => g.id);

    if (goalNames.length === 0 || matchingGoalIds.length === 0) {
      if (!healPreviewCompletedRef.current) {
        healPreviewCompletedRef.current = true;
        healSaveCompletedRef.current = true;
        toast({
          variant: "destructive",
          title: "Heal Now unavailable",
          description:
            "No goals match this audit category for your industry. Open Define Goals and pick goals manually.",
          duration: 6000,
        });
        navigate(`/define-goal/goals/${projectId}`, { replace: true });
      }
    }
  }, [searchParams, goals, project, projectId, navigate, toast]);

  useEffect(() => {
    if (searchParams.get("healNow") !== "true") return;
    if (searchParams.get("autoSelect") !== "true") return;
    if (healPreviewCompletedRef.current) return;
    if (currentStep !== 1) return;
    if (!project || goals.length === 0) return;
    if (selectedGoals.length === 0 || selectedMappings.length === 0 || selectedKpis.length === 0)
      return;

    if (selectedGoals.length > 0 && kpiCategories.length === 0) return;
    if (selectedMappings.length > 0 && kpis.length === 0) return;

    const allHaveRel = selectedKpis.every((id) => kpiRelationships[id]);
    if (!allHaveRel) return;

    const visibleCategories = kpiCategories.filter((cat) =>
      selectedGoals.includes(cat.associated_goal_id)
    );
    const visibleKpis = kpis.filter((kpi) =>
      selectedMappings.some((mappingId) =>
        kpiBelongsToMapping(kpi, mappingId, kpiCategories)
      )
    );
    const unselectedCategories = visibleCategories.filter(
      (cat) => !selectedMappings.includes(cat.mapping_id)
    );
    const unselectedKpis = visibleKpis.filter(
      (kpi) => !selectedKpis.includes(kpi.kpi_id)
    );

    if (unselectedCategories.length > 0 || unselectedKpis.length > 0) {
      healPreviewCompletedRef.current = true;
      healSaveCompletedRef.current = true;
      toast({
        variant: "destructive",
        title: "Cannot complete Heal Now",
        description:
          "Some KPI categories or KPIs are still unselected. Complete selections on Step 1 or try again.",
        duration: 6000,
      });
      navigate(`/define-goal/goals/${projectId}`, { replace: true });
      return;
    }

    healPreviewCompletedRef.current = true;
    setCurrentMainStep("xdr");
    setCurrentSubStep("preview");
    setCurrentStep(2);
  }, [
    searchParams,
    currentStep,
    project,
    goals.length,
    selectedGoals,
    selectedMappings,
    selectedKpis,
    kpiRelationships,
    kpiCategories,
    kpis,
    projectId,
    navigate,
    toast,
  ]);

  useEffect(() => {
    if (searchParams.get("healNow") !== "true") return;
    if (searchParams.get("autoSelect") !== "true") return;
    if (currentStep !== 2) return;
    if (healSaveCompletedRef.current) return;
    if (previewKpisData.length === 0) return;
    if (!project) return;

    healSaveCompletedRef.current = true;

    void (async () => {
      await handleSave();
      navigate(`/define-goal/goals/${projectId}`, { replace: true });
    })();
  }, [
    searchParams,
    currentStep,
    previewKpisData.length,
    project,
    projectId,
    navigate,
  ]);

  const handleGoalChecked = (goalId: number) => {
    setSelectedGoals((prev) => [...prev, goalId]);
  };

  const handleGoalUnchecked = (goalId: number) => {
    // When unchecking a goal, remove all associated items

    // 1. Find all mapping IDs for this goal
    const mappingIdsForGoal = kpiCategories
      .filter((cat) => cat.associated_goal_id === goalId)
      .map((cat) => cat.mapping_id);

    // 2. Find all KPI category IDs for this goal
    const categoryIdsForGoal = kpiCategories
      .filter((cat) => cat.associated_goal_id === goalId)
      .map((cat) => cat.kpi_category_id);

    // 3. Find all KPI IDs for this goal
    const kpiIdsForGoal = kpis
      .filter((kpi) => kpi.kpi_goal_id === goalId)
      .map((kpi) => kpi.kpi_id);

    console.log("Removing for goal:", goalId);
    console.log("Mapping IDs to remove:", mappingIdsForGoal);
    console.log("Category IDs to remove:", categoryIdsForGoal);
    console.log("KPI IDs to remove:", kpiIdsForGoal);

    // 4. Remove from selectedMappings
    setSelectedMappings((prev) =>
      prev.filter((mappingId) => !mappingIdsForGoal.includes(mappingId))
    );

    // 5. Remove from selectedKpis
    setSelectedKpis((prev) =>
      prev.filter((kpiId) => !kpiIdsForGoal.includes(kpiId))
    );

    // 6. Remove KPI relationships
    setKpiRelationships((prev) => {
      const updated = { ...prev };
      kpiIdsForGoal.forEach((kpiId) => {
        delete updated[kpiId];
      });
      return updated;
    });

    // 7. Remove from selectedGoals
    setSelectedGoals((prev) => prev.filter((gid) => gid !== goalId));
  };

  if (loadingProject) {
    const healPrep =
      searchParams.get("healNow") === "true" &&
      searchParams.get("autoSelect") === "true";
    return (
      <div className="flex-1 flex items-center justify-center p-8 overflow-x-hidden max-w-full">
        <div className="text-center max-w-md">
          <Loader2 className="mx-auto h-10 w-10 animate-spin text-green-600" />
          <p className="mt-4 text-sm font-medium text-gray-800">
            {healPrep ? "Applying heal recommendations…" : "Loading project…"}
          </p>
          {healPrep ? (
            <p className="mt-2 text-xs text-gray-500">
              Selecting goals, building preview, and saving in the background. You will
              see Step 2 when this finishes.
            </p>
          ) : null}
        </div>
      </div>
    );
  }
  if (projectError)
    return <div className="flex-1 p-8 text-red-500 overflow-x-hidden max-w-full">{projectError}</div>;
  if (!project)
    return <div className="flex-1 p-8 overflow-x-hidden max-w-full">Project data is unavailable.</div>;

  const goalDefinitionStatus = project.xdrStatus === 100 ? "Completed" : "In Progress";
  const goalStatusBadgeVariant = goalDefinitionStatus === "Completed" ? "default" : "secondary";
  const isGtmProject =
    typeof effectiveAnalyticsTool === "string" &&
    effectiveAnalyticsTool.toLowerCase().includes("google tag manager");
  const showAepFieldsColumn = isAepAnalyticsTool(effectiveAnalyticsTool || project.analyticsTool);

  return (
    <>
      <div className="flex-1 space-y-4 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="flex items-center space-x-2">
        <Link to="/define-goal">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Design
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">
          Goal Definition Flow
        </h2>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center space-x-3">
          <Target className="h-6 w-6" />
          <CardTitle>Project Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <p className="text-sm text-muted-foreground">Project Name</p>
              <p className="font-medium">{project.name}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Analytics Tool</p>
              <div className="flex items-center gap-2">
                <Select
                  value={effectiveAnalyticsTool || "No analytics"}
                  onValueChange={handleAnalyticsToolForGoalsChange}
                  disabled={isUpdatingAnalyticsTool}
                >
                  <SelectTrigger className="w-[240px]">
                    <SelectValue placeholder="Select analytics tool for goals" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="No analytics">No analytics</SelectItem>
                    <SelectItem value="Google Tag Manager">Google Tag Manager (GTM)</SelectItem>
                    <SelectItem value="Adobe Launch">Adobe Launch</SelectItem>
                    <SelectItem value="Adobe Experience Platform Web SDK">AEP</SelectItem>
                  </SelectContent>
                </Select>
                {isUpdatingAnalyticsTool && (
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                )}
              </div>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Platform</p>
              <p className="font-medium">{project.platform}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Industry</p>
              <p className="font-medium">{project.industry || "N/A"}</p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
            <Badge variant="outline" className="font-medium">
              Stage: {project.stage}
            </Badge>
            <Badge variant={goalStatusBadgeVariant} className="font-medium">
              Goal Status: {goalDefinitionStatus}
            </Badge>
            <span>Created: {project.createdDate || "N/A"}</span>
          </div>
        </CardContent>
      </Card>

      {currentStep === 1 && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="text-2xl font-bold">
              Select KPIs and metrics
            </CardTitle>
            <Button
              disabled={selectedKpis.length === 0}
              onClick={handlePreview}
            >
              Preview
            </Button>
          </CardHeader>

          <CardContent>
            <div
              className={cn(
                "grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6",
                "xl:grid-cols-5"
              )}
            >
              {/* Column 1: Goals */}
              <div className="space-y-4 border-r pr-4">
                <h3 className="text-lg font-semibold">Goal</h3>
                <div className="space-y-2">
                  {goals.map((goal) => {
                    const [bg, border] = getGoalColorByGoalId(goal.id);
                    return (
                      <div
                        key={goal.id}
                        className={`flex items-start space-x-2 p-3 rounded-md ${bg} ${border} border-l-4`}
                      >
                        <Checkbox
                          id={`goal-${goal.id}`}
                          checked={selectedGoals.includes(goal.id)}
                          onCheckedChange={(checked) =>
                            checked ? handleGoalChecked(goal.id) : handleGoalUnchecked(goal.id)
                          }
                        />
                        <label
                          htmlFor={`goal-${goal.id}`}
                          className="text-sm font-medium cursor-pointer"
                        >
                          {goal.name}
                        </label>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Column 2: KPI Categories */}
              <div className="space-y-4 border-r pr-4">
                <h3 className="text-lg font-semibold">KPI Category</h3>
                {selectedGoals.length > 0 ? (
                  <div className="space-y-2">
                    {kpiCategories
                      .filter((cat) =>
                        selectedGoals.includes(cat.associated_goal_id)
                      )
                      .map((category) => {
                        const [bg, border] = getGoalColorForCategory(category);
                        return (
                          <div
                            key={category.mapping_id}
                            className={`flex items-start space-x-2 p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <Checkbox
                              id={`cat-${category.mapping_id}`}
                              checked={selectedMappings.includes(
                                category.mapping_id
                              )}
                              onCheckedChange={(checked) =>
                                checked ? addKpiCategory(category.mapping_id) : removeKpiCategory(category.mapping_id)
                              }
                            />
                            <label
                              htmlFor={`cat-${category.mapping_id}`}
                              className="text-sm font-medium cursor-pointer"
                            >
                              {category.display_name}
                            </label>
                          </div>
                        );
                      })}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Select a goal.
                  </p>
                )}
              </div>

              {/* Column 3: KPIs */}
              <div className="space-y-4 border-r pr-4">
                <h3 className="text-lg font-semibold">KPI</h3>
                {selectedMappings.length > 0 ? (
                  <div className="space-y-2">
                    {kpis
                      .filter((kpi) => {
                        // Check if this KPI matches any of the selected mappings
                        return selectedMappings.some((mappingId) => {
                          const category = kpiCategories.find(
                            (cat) =>
                              cat.mapping_id === mappingId &&
                              cat.kpi_category_id === kpi.kpi_category_id &&
                              cat.associated_goal_id === kpi.kpi_goal_id
                          );
                          return category !== undefined;
                        });
                      })
                      .map((kpi) => {
                        const [bg, border] = getGoalColorForKpi(kpi);
                        return (
                          <div
                            key={`${kpi.kpi_id}-${kpi.kpi_goal_id}`}
                            className={`flex items-start space-x-2 p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <Checkbox
                              id={`kpi-${kpi.kpi_id}-${kpi.kpi_goal_id}`}
                              checked={selectedKpis.includes(kpi.kpi_id)}
                              onCheckedChange={(checked) =>
                                handleKpiChange(kpi.kpi_id, checked as boolean)
                              }
                            />
                            <label
                              htmlFor={`kpi-${kpi.kpi_id}-${kpi.kpi_goal_id}`}
                              className="text-sm cursor-pointer font-medium"
                            >
                              {kpi.kpi_name}
                            </label>
                          </div>
                        );
                      })}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Select a category.
                  </p>
                )}
              </div>

              {/* Column 4: Metrics */}
              <div className="space-y-4 border-r pr-4">
                <h3 className="text-lg font-semibold">Metrics</h3>
                {selectedKpis.length > 0 ? (
                  <div className="space-y-2">
                    {derivedMetrics.length > 0 ? (
                      derivedMetrics.map((metric) => {
                        const [bg, border] = getGoalColorForMetric(metric);
                        const metricTech =
                          showAepFieldsColumn
                            ? getDefineGoalsTechnicalPathForMetric(
                                metric.metric_name || ""
                              )
                            : undefined;
                        return (
                          <div
                            key={metric.metric_id}
                            className={`p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <p className="text-sm font-medium">
                              {metric.metric_name}
                            </p>
                            {metricTech ? (
                              <p
                                className="text-xs font-mono break-all text-muted-foreground mt-1"
                                title="Technical field path"
                              >
                                {metricTech}
                              </p>
                            ) : null}
                          </div>
                        );
                      })
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        No metrics found for selected KPIs.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">Select KPIs.</p>
                )}
              </div>

              {/* Column 5: Dimensions */}
              <div className="space-y-4 border-r pr-4">
                <h3 className="text-lg font-semibold">Dimensions</h3>
                {selectedKpis.length > 0 ? (
                  <div className="space-y-2">
                    {derivedDimensions.length > 0 ? (
                      derivedDimensions.map((dimension) => {
                        const [bg, border] =
                          getGoalColorForDimension(dimension);
                        const dimTech =
                          showAepFieldsColumn
                            ? getDefineGoalsTechnicalPathForDimension(
                                dimension.dimension_name || ""
                              )
                            : undefined;
                        return (
                          <div
                            key={dimension.dimension_id}
                            className={`p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <p className="text-sm font-medium">
                              {dimension.dimension_name}
                            </p>
                            {dimTech ? (
                              <p
                                className="text-xs font-mono break-all text-muted-foreground mt-1"
                                title="Technical field path"
                              >
                                {dimTech}
                              </p>
                            ) : null}
                          </div>
                        );
                      })
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        No dimensions found for selected KPIs.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">Select KPIs.</p>
                )}
              </div>

            </div>
          </CardContent>
        </Card>
      )}

      {currentStep === 2 && showAepFieldsColumn && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-lg">Identity namespace</CardTitle>
            <CardDescription>
              Choose standard or custom namespace, then set Primary / Secondary if needed.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <IdentityNamespaceSelector
              value={identityNamespaceSelections}
              onChange={setIdentityNamespaceSelections}
            />
            {identityNamespaceSelections.length > 0 ? (
              <div className="rounded-md border bg-muted/20 p-3">
                <p className="text-sm font-medium text-muted-foreground mb-2">
                  Selected namespaces
                </p>
                <ul className="space-y-2">
                  {identityNamespaceSelections.map((ns) => (
                    <li
                      key={`${ns.group}-${ns.code}`}
                      className="flex flex-wrap items-center gap-2 text-sm border-b border-border/60 pb-2 last:border-0 last:pb-0"
                    >
                      <span className="font-medium">{ns.name}</span>
                      <code className="text-xs bg-muted px-1.5 py-0.5 rounded">
                        {ns.code}
                      </code>
                      <span className="text-xs text-muted-foreground">
                        ({ns.group === "standardNamespaces" ? "standard" : "custom"})
                      </span>
                      {ns.primary ? (
                        <Badge variant="default" className="text-xs">
                          Primary
                        </Badge>
                      ) : null}
                      {ns.secondary ? (
                        <Badge variant="secondary" className="text-xs">
                          Secondary
                        </Badge>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                Applied namespaces will appear here after you click Apply.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {/* Step 2: Preview */}
      {currentStep === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Step 2: Preview</CardTitle>
            <CardDescription>
              Review goals, KPIs, metrics, and dimensions
              {showAepFieldsColumn
                ? " Technical field paths appear under each metric and dimension when mapped."
                : "."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {previewKpisData.map((data) => {
              const [bg, border] = getGoalColorByGoalId(data.goalId);
              return (
                <Card key={data.kpiId} className={`p-4 border-l-8 ${border}`}>
                  <CardHeader className="p-2">
                    <div className="grid grid-cols-3 gap-4 text-sm">
                      <div>
                        <span className="font-semibold text-muted-foreground">
                          Goal:
                        </span>
                        <p className="font-medium">{data.goalName}</p>
                      </div>
                      <div>
                        <span className="font-semibold text-muted-foreground">
                          KPI Category:
                        </span>
                        <p className="font-medium">{data.kpiCategoryName}</p>
                      </div>
                      <div>
                        <span className="font-semibold text-muted-foreground">
                          KPI:
                        </span>
                        <p className="font-medium">{data.kpiName}</p>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="p-2 mt-4">
                    <div
                      className={cn(
                        "grid grid-cols-1 gap-6 md:grid-cols-2"
                      )}
                    >
                      {/* Metrics Column */}
                      <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Metrics:</h4>
                        {data.metrics.length > 0 ? (
                          data.metrics.map((metric) => {
                            const metricTech =
                              showAepFieldsColumn
                                ? getDefineGoalsTechnicalPathForMetric(
                                    metric.metric_name || ""
                                  )
                                : undefined;
                            return (
                            <div
                              key={metric.metric_id}
                              className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}
                            >
                              <div>
                                <p className="text-sm font-medium">
                                  {metric.metric_name}
                                </p>
                                {metricTech ? (
                                  <p className="text-xs font-mono break-all text-muted-foreground mt-0.5">
                                    {metricTech}
                                  </p>
                                ) : null}
                                {!isGtmProject && !showAepFieldsColumn && (
                                  <p className="text-xs text-muted-foreground">
                                    Events:{" "}
                                    {metric.events
                                      .map((e) => e.name)
                                      .join(", ") || "N/A"}
                                  </p>
                                )}
                              </div>
                              {!showAepFieldsColumn ? (
                                <div className="flex space-x-1">
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() =>
                                      handleEditMetric(
                                        metric,
                                        data.metrics,
                                        data.kpiId
                                      )
                                    }
                                  >
                                    <Edit className="h-3 w-3" />
                                  </Button>
                                  <AlertDialog>
                                    <AlertDialogTrigger asChild>
                                      <Button
                                        variant="ghost"
                                        size="sm"
                                        disabled={
                                          data.metrics.filter(
                                            (m) => m.kpi_id === data.kpiId
                                          ).length <= 1
                                        }
                                      >
                                        <Trash2 className="h-3 w-3 text-red-500" />
                                      </Button>
                                    </AlertDialogTrigger>
                                    <AlertDialogContent>
                                      <AlertDialogHeader>
                                        <AlertDialogTitle>
                                          Delete Metric
                                        </AlertDialogTitle>
                                        <AlertDialogDescription>
                                          Are you sure you want to delete "
                                          {metric.metric_name}"? This action
                                          cannot be undone.
                                        </AlertDialogDescription>
                                      </AlertDialogHeader>
                                      <AlertDialogFooter>
                                        <AlertDialogCancel>
                                          Cancel
                                        </AlertDialogCancel>
                                        <AlertDialogAction
                                          onClick={() =>
                                            handleDeleteMetric(
                                              metric.metric_id,
                                              data.kpiId
                                            )
                                          }
                                          className="bg-red-500 hover:bg-red-600"
                                        >
                                          Delete
                                        </AlertDialogAction>
                                      </AlertDialogFooter>
                                    </AlertDialogContent>
                                  </AlertDialog>
                                </div>
                              ) : null}
                            </div>
                            );
                          })
                        ) : (
                          <p className="text-sm text-muted-foreground italic">
                            No metrics available for this KPI.
                          </p>
                        )}
                      </div>

                      {/* Dimensions Column */}
                      <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Dimensions:</h4>
                        {data.dimensions.length > 0 ? (
                          data.dimensions.map((dimension) => {
                            const dimTech =
                              showAepFieldsColumn
                                ? getDefineGoalsTechnicalPathForDimension(
                                    dimension.dimension_name || ""
                                  )
                                : undefined;
                            return (
                            <div
                              key={dimension.dimension_id}
                              className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}
                            >
                              <div>
                                <p className="text-sm font-medium">
                                  {dimension.dimension_name}
                                </p>
                                {dimTech ? (
                                  <p className="text-xs font-mono break-all text-muted-foreground mt-0.5">
                                    {dimTech}
                                  </p>
                                ) : null}
                                {!isGtmProject && !showAepFieldsColumn && (
                                  <p className="text-xs text-muted-foreground">
                                    eVars:{" "}
                                    {dimension.evars
                                      .map((e) => e.name)
                                      .join(", ") || "N/A"}
                                  </p>
                                )}
                              </div>
                              {!showAepFieldsColumn ? (
                                <div className="flex space-x-1">
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() =>
                                      handleEditDimension(
                                        dimension,
                                        data.dimensions,
                                        data.kpiId
                                      )
                                    }
                                  >
                                    <Edit className="h-3 w-3" />
                                  </Button>
                                  <AlertDialog>
                                    <AlertDialogTrigger asChild>
                                      <Button
                                        variant="ghost"
                                        size="sm"
                                        disabled={
                                          data.dimensions.filter(
                                            (d) => d.kpi_id === data.kpiId
                                          ).length <= 1
                                        }
                                      >
                                        <Trash2 className="h-3 w-3 text-red-500" />
                                      </Button>
                                    </AlertDialogTrigger>
                                    <AlertDialogContent>
                                      <AlertDialogHeader>
                                        <AlertDialogTitle>
                                          Delete Dimension
                                        </AlertDialogTitle>
                                        <AlertDialogDescription>
                                          Are you sure you want to delete "
                                          {dimension.dimension_name}"? This
                                          action cannot be undone.
                                        </AlertDialogDescription>
                                      </AlertDialogHeader>
                                      <AlertDialogFooter>
                                        <AlertDialogCancel>
                                          Cancel
                                        </AlertDialogCancel>
                                        <AlertDialogAction
                                          onClick={() =>
                                            handleDeleteDimension(
                                              dimension.dimension_id,
                                              data.kpiId
                                            )
                                          }
                                          className="bg-red-500 hover:bg-red-600"
                                        >
                                          Delete
                                        </AlertDialogAction>
                                      </AlertDialogFooter>
                                    </AlertDialogContent>
                                  </AlertDialog>
                                </div>
                              ) : null}
                            </div>
                            );
                          })
                        ) : (
                          <p className="text-sm text-muted-foreground italic">
                            No dimensions available for this KPI.
                          </p>
                        )}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </CardContent>
        </Card>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" disabled={isResetting}>
                {isResetting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Resetting...
                  </>
                ) : (
                  "Reset"
                )}
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Reset Project Goals</AlertDialogTitle>
                <AlertDialogDescription asChild>
                  <div className="text-sm text-muted-foreground">
                    Are you sure you want to reset all goal definitions for "
                    {project?.name}"? This action will:
                    <ul className="list-disc list-inside mt-2 space-y-1">
                      <li>
                        Clear all selected goals, KPIs, metrics, and dimensions
                      </li>
                      <li>Remove all saved goal definitions</li>
                      <li>Reset the project to its initial state</li>
                    </ul>
                    <p className="mt-2 font-medium text-red-600">
                      This action cannot be undone.
                    </p>
                  </div>
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={handleReset}
                  className="bg-red-500 hover:bg-red-600 text-white"
                  disabled={isResetting}
                >
                  {isResetting ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      Resetting...
                    </>
                  ) : (
                    "Reset Project"
                  )}
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>

          {/* Save My Goal button only shows in Step 2 (Preview) */}
          {currentStep === 2 && (
            <Button variant="outline" onClick={handleSave} disabled={isSaving}>
              {isSaving ? "Saving..." : "Save My Goal"}
            </Button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {currentStep === 2 && (
            <>
              <Button variant="outline" onClick={() => setCurrentStep(1)}>
                Back to Define Goals
              </Button>
              <Button
                variant="outline"
                onClick={handleDownload}
                disabled={isDownloading || isDownloadDisabled}
              >
                {isDownloading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Generating...
                  </>
                ) : (
                  <>
                    <Download className="h-4 w-4" />
                    Download Design
                  </>
                )}
              </Button>
              <Dialog
                open={isConfigureModalOpen}
                onOpenChange={(open) => {
                  if (!open) {
                    handleCloseAutoTagModal(); // Use the new handler
                  } else {
                    setIsConfigureModalOpen(true);
                  }
                }}
              >
                <DialogTrigger asChild>
                  <Button
                    onClick={handleOpenAutoTagModal}
                    disabled={!isGoalSaved}
                  >
                    Step2 - Deploy
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-[900px]">
                  <DialogHeader>
                    <DialogTitle>
                      Configure Deploy: {project?.name}
                    </DialogTitle>
                    <DialogDescription>
                      Configure the settings for automatically tagging your
                      project.
                    </DialogDescription>
                  </DialogHeader>
                  <div className="max-h-[60vh] overflow-y-auto">
                    {project && (
                      <AutoTagConfigureForm
                        projectId={project.id}
                        // onClose={() => setIsConfigureModalOpen(false)}
                        onClose={handleCloseAutoTagModal}
                      />
                    )}
                  </div>
                </DialogContent>
              </Dialog>
            </>
          )}
        </div>
      </div>

      <EditItemModal
        isOpen={isEditModalOpen}
        onClose={() => {
          setIsEditModalOpen(false);
          setEditingItem(null);
        }}
        item={editingItem}
        onSave={handleSaveEdit}
        availableEvents={availableEvents}
        availableEVars={availableEVars}
        allKpiRelationships={kpiRelationships}
        onGlobalUpdate={handleGlobalUpdate} // Add this prop
      />

      {/* Floating Step 1 Tip Card */}
      {showStepTip && (
        <div className="fixed bottom-8 right-8 z-50 bg-[#fff] text-black rounded shadow-lg p-6 max-w-sm w-full">
          <button
            onClick={() => setShowStepTip(false)}
            className="absolute top-2 right-2 text-black hover:text-gray-400 focus:outline-none"
            aria-label="Close tip"
            style={{ lineHeight: 0 }}
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-5 w-5"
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
          <div className="font-bold text-base mb-1">
            Step 1: Define your goals
          </div>
          <div className="text-sm">
            Define what success looks like! Choose your primary goals, pick
            relevant KPIs, and select the metrics and dimensions you want to
            track. This forms the base of your analytics journey.
          </div>
        </div>
      )}
    </div>

      {healBlockingLoader ? (
        <div
          className="fixed inset-0 z-[200] flex items-center justify-center bg-background/95 backdrop-blur-sm"
          role="status"
          aria-live="polite"
          aria-busy="true"
        >
          <div className="flex max-w-md flex-col items-center gap-3 rounded-lg border bg-card px-8 py-10 text-center shadow-lg">
            <Loader2 className="h-10 w-10 shrink-0 animate-spin text-green-600" />
            <p className="text-sm font-semibold text-foreground">
              Applying heal recommendations…
            </p>
            <p className="text-xs text-muted-foreground">
              Selecting goals, preparing preview, and saving in the background.
              Step 2 appears when this finishes.
            </p>
          </div>
        </div>
      ) : null}
    </>
  );
}

function DropdownSelect({
  options,
  value,
  onChange,
  placeholder,
  searchPlaceholder,
  usedItems = [], // Add this prop to track used items
  itemType = "item", // Add this to customize messaging
}: {
  readonly options: { value: number; label: string }[];
  readonly value: number | undefined;
  readonly onChange: (value: number | undefined) => void;
  readonly placeholder: string;
  readonly searchPlaceholder: string;
  readonly usedItems?: number[]; // IDs of items already in use
  readonly itemType?: string; // "event" or "eVar"
}) {
  const selectedValue = value !== undefined ? value.toString() : undefined;
  
  return (
    <Select
      value={selectedValue}
      onValueChange={(newValue) => {
        const numValue = newValue ? parseInt(newValue, 10) : undefined;
        onChange(numValue);
      }}
    >
      <SelectTrigger className="w-full">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem
            key={option.value}
            value={option.value.toString()}
          >
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function EditItemModal({
  isOpen,
  onClose,
  item,
  onSave,
  availableEvents,
  availableEVars,
  allKpiRelationships,
  onGlobalUpdate,
}: {
  readonly isOpen: boolean;
  readonly onClose: () => void;
  readonly item: {
    type: "metric" | "dimension";
    currentItem: any;
    allItems: any[];
    kpiId: number;
  } | null;
  readonly onSave: (updatedList: any[]) => void;
  readonly availableEvents: AnalyticsEvent[];
  readonly availableEVars: AnalyticsEVar[];
  readonly allKpiRelationships: Record<number, KpiRelationshipData>;
  readonly onGlobalUpdate: (
    updatedRelationships: Record<number, KpiRelationshipData>
  ) => void;
}) {
  const [listData, setListData] = useState<any[] | null>(null);
  const [originalData, setOriginalData] = useState<any[] | null>(null);
  const [pendingGlobalUpdates, setPendingGlobalUpdates] = useState<Record<
    number,
    KpiRelationshipData
  > | null>(null);
  const [showSwapMessage, setShowSwapMessage] = useState(false);
  const [swapMessage, setSwapMessage] = useState("");
  const [isAnimating, setIsAnimating] = useState(false);
  const [nameError, setNameError] = useState<string | null>(null);
  useEffect(() => {
    if (item) {
      const clonedData = JSON.parse(JSON.stringify(item.allItems));
      setListData(clonedData);
      setOriginalData(JSON.parse(JSON.stringify(item.allItems))); // Store original
      setPendingGlobalUpdates(null);
      setShowSwapMessage(false);
      setSwapMessage("");
      setIsAnimating(false);
    } else {
      setListData(null);
      setOriginalData(null);
      setPendingGlobalUpdates(null);
    }
  }, [item]);

  

  const showMessage = (message: string) => {
    setSwapMessage(message);
    setIsAnimating(true);
    setShowSwapMessage(true);

    // Auto-hide message after 5 seconds with smooth fade out
    setTimeout(() => {
      setIsAnimating(false);
      setTimeout(() => setShowSwapMessage(false), 300); // Wait for fade out animation
    }, 5000);
  };

  const handleCancel = () => {
    // Restore original data if user cancels
    if (originalData) {
      onSave(originalData);
    }
    setPendingGlobalUpdates(null);
    onClose();
  };

  const handleSave = () => {
    if (listData) {
      // Apply local changes first
      onSave(listData);

      // Then apply cross-KPI swaps (only other KPIs)
      if (pendingGlobalUpdates) {
        onGlobalUpdate(pendingGlobalUpdates);
      }

      onClose();
    }
  };

  useEffect(() => {
    setNameError(null);
  }, [item]);

  if (!item || !listData) return null;

  const itemToEdit = listData.find((i) =>
    item.type === "metric"
      ? i.metric_id === item?.currentItem?.metric_id
      : i.dimension_id === item?.currentItem?.dimension_id
  );

  if (!itemToEdit) return null;

  // Get currently used events and eVars from ALL KPIs (across all goal cards)
  const getUsedEvents = () => {
    const usedEvents: number[] = [];

    // Check all KPI relationships
    Object.values(allKpiRelationships).forEach((relationship) => {
      if (relationship?.metrics) {
        relationship.metrics.forEach((metric) => {
          collectEventsFromMetric(metric, itemToEdit.metric_id, usedEvents);
        });
      }
    });

    return usedEvents;
  };

  const getUsedEVars = () => {
    const usedEVars: number[] = [];

    // Check all KPI relationships
    Object.values(allKpiRelationships).forEach((relationship) => {
      if (relationship?.dimensions) {
        relationship.dimensions.forEach((dimension) => {
          collectEVarsFromDimension(dimension, itemToEdit.dimension_id, usedEVars);
        });
      }
    });

    return usedEVars;
  };

  const handleNameChange = (newName: string) => {
    if (!newName.trim()) {
      setNameError("Name is required");
    } else {
      setNameError(null);
    }
    const updatedListData = listData.map((i) => {
      if (item.type === "metric" && i.metric_id === itemToEdit.metric_id) {
        return { ...i, metric_name: newName };
      }
      if (
        item.type === "dimension" &&
        i.dimension_id === itemToEdit.dimension_id
      ) {
        return { ...i, dimension_name: newName };
      }
      return i;
    });
    setListData(updatedListData);
  };

  const handleEventChange = (
    eventIndex: number,
    newValue: number | undefined
  ) => {
    if (!newValue) {
      // If clearing the event, just update the current metric
      const updatedListData = updateCurrentMetricEvent(
        listData!,
        itemToEdit,
        eventIndex,
        null
      );
      setListData(updatedListData);
      setShowSwapMessage(false);
      setPendingGlobalUpdates(null);
      return;
    }

    const previousEventId = itemToEdit.events[eventIndex]?.id;
    const newEvent = availableEvents.find((ae) => ae.id === newValue);

    // If selecting the same event, no change needed
    if (newValue === previousEventId) {
      return;
    }

    // Find if the new event is already in use (conflict detection)
    const conflict = findEventConflict(
      newValue,
      itemToEdit.metric_id,
      listData!,
      allKpiRelationships
    );

    if (conflict.usedByMetric && conflict.eventIndex !== null) {
      // CONFLICT DETECTED - Perform immediate swap
      
      // Show swap message using detectEventConflict for user messaging
      detectEventConflict(
        newValue,
        previousEventId,
        itemToEdit,
        listData!,
        allKpiRelationships,
        showMessage
      );

      if (conflict.isSameKPI) {
        // Same KPI swap - both metrics are in listData
        const updatedListData = swapEventsSameKPI(
          listData!,
          itemToEdit,
          eventIndex,
          newValue,
          previousEventId,
          conflict.usedByMetric,
          conflict.eventIndex,
          availableEvents
        );
        setListData(updatedListData);
        setPendingGlobalUpdates(null); // No cross-KPI updates needed
      } else if (conflict.usedByKpiId) {
        // Cross-KPI swap - update listData and prepare global update
        const swapResult = swapEventsCrossKPI(
          listData!,
          itemToEdit,
          eventIndex,
          newValue,
          previousEventId,
          conflict.usedByKpiId,
          conflict.usedByMetric,
          conflict.eventIndex,
          availableEvents,
          allKpiRelationships
        );
        setListData(swapResult.updatedListData);
        
        // Set pending global update for cross-KPI swap
        if (swapResult.updatedKpiRelationship) {
          setPendingGlobalUpdates({
            [conflict.usedByKpiId]: swapResult.updatedKpiRelationship,
          });
        } else {
          setPendingGlobalUpdates(null);
        }
      }
    } else {
      // NO CONFLICT - Simple update
      const updatedListData = updateCurrentMetricEvent(
        listData!,
        itemToEdit,
        eventIndex,
        newEvent
      );
      setListData(updatedListData);
      setShowSwapMessage(false);
      setPendingGlobalUpdates(null);
    }
  };

  const handleEVarChange = (
    evarIndex: number,
    newValue: number | undefined
  ) => {
    const newEVars = [...itemToEdit.evars];
    const previousValueInSlot = newEVars[evarIndex].id;
    const selectedItem = availableEVars.find((av) => av.id === newValue);

    // Check if the new value is already used by another dimension across ALL KPIs
    const usedEVars = getUsedEVars();
    const isAlreadyUsed = usedEVars.includes(newValue!);

    let usedByDimension: any = null;
    let usedByKpiId: number | null = null;
    let isSameKpiSwap = false;

    if (isAlreadyUsed && newValue !== previousValueInSlot) {
      // First check if it's used within the same KPI
      const sameKpiDimension = listData.find(
        (dimension) =>
          dimension.dimension_id !== itemToEdit.dimension_id &&
          dimension.evars?.some((e: any) => e.id === newValue)
      );

      if (sameKpiDimension) {
        usedByDimension = sameKpiDimension;
        isSameKpiSwap = true;
        showMessage(
          `This eVar is currently used by "${usedByDimension?.dimension_name}" in the same goal. Selecting it will swap the assignments.`
        );
      } else {
        // Different KPI swap - use helper function
        const result = findUsedEvarInRelationships(newValue!, itemToEdit.dimension_id, allKpiRelationships);
        usedByDimension = result.usedByDimension;
        usedByKpiId = result.usedByKpiId;

        showMessage(
          `This eVar is currently used by "${usedByDimension?.dimension_name}" in another goal. Selecting it will swap the assignments.`
        );
      }
    } else {
      setShowSwapMessage(false);
      setPendingGlobalUpdates(null);
    }

    newEVars[evarIndex] = {
      ...newEVars[evarIndex],
      id: selectedItem?.id,
      name: selectedItem?.name ?? "",
    };

    // Handle same KPI swap using helper function
    if (isSameKpiSwap && usedByDimension) {
      const updatedListData = processEvarSameKpiSwap(
        listData,
        itemToEdit,
        newEVars,
        usedByDimension,
        newValue!,
        previousValueInSlot,
        availableEVars
      );
      setListData(updatedListData);
    } else {
      // Update local list data for current item only
      const updatedListData = listData.map((listItem) => {
        if (listItem.dimension_id === itemToEdit.dimension_id) {
          return { ...listItem, evars: newEVars };
        }
        return listItem;
      });
      setListData(updatedListData);
    }

    // Handle cross-KPI conflict resolution using helper function
    if (
      isAlreadyUsed &&
      newValue !== previousValueInSlot &&
      usedByKpiId &&
      !isSameKpiSwap &&
      usedByDimension
    ) {
      const swapUpdates: Record<number, KpiRelationshipData> = {};
      if (allKpiRelationships[usedByKpiId]) {
        swapUpdates[usedByKpiId] = {
          ...allKpiRelationships[usedByKpiId],
          dimensions: updateKpiDimensions(
            allKpiRelationships[usedByKpiId].dimensions,
            usedByDimension,
            newValue!,
            previousValueInSlot,
            availableEVars
          ),
        };
      }
      setPendingGlobalUpdates(swapUpdates);
    }
  };


  return (
    <Dialog
      open={isOpen}
      modal={true}
      onOpenChange={(open) => {
        if (!open) handleCancel();
      }}
    >
      <DialogContent
        className="max-w-2xl"
        onInteractOutside={(e) => e.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>
            Edit {item.type === "metric" ? "Metric" : "Dimension"}:{" "}
            {itemToEdit.metric_name ?? itemToEdit.dimension_name}
          </DialogTitle>
          <DialogDescription>
            Make changes to your item here. Click save when you're done.
          </DialogDescription>
        </DialogHeader>

        {/* Animated Swap Message Alert */}
        {showSwapMessage && (
          <div
            className={cn(
              "bg-blue-50 border border-blue-200 rounded-md p-3 mb-4 transition-all duration-300 ease-in-out",
              isAnimating
                ? "opacity-100 transform translate-y-0 scale-100"
                : "opacity-0 transform -translate-y-2 scale-95"
            )}
          >
            <div className="flex">
              <div className="flex-shrink-0">
                <svg
                  className={cn(
                    "h-5 w-5 text-blue-400 transition-transform duration-300",
                    isAnimating ? "rotate-0" : "rotate-12"
                  )}
                  viewBox="0 0 20 20"
                  fill="currentColor"
                >
                  <path
                    fillRule="evenodd"
                    d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z"
                    clipRule="evenodd"
                  />
                </svg>
              </div>
              <div className="ml-3">
                <p
                  className={cn(
                    "text-sm text-blue-700 transition-all duration-300",
                    isAnimating ? "opacity-100" : "opacity-0"
                  )}
                >
                  {swapMessage}
                </p>
              </div>
            </div>
          </div>
        )}

        <div className="space-y-4 py-4">
          {/* Name Field */}
          <div>
            <Label htmlFor="name">Name</Label>
            <Input
              id="name"
              value={itemToEdit.metric_name ?? itemToEdit.dimension_name ?? ""}
              onChange={(e) => handleNameChange(e.target.value)}
            />
            {nameError && (
              <div className="text-red-500 text-xs mt-1">{nameError}</div>
            )}
          </div>

          {/* Events (for metrics) */}
          {item.type === "metric" && itemToEdit.events && (
            <div>
              <Label>Events</Label>
              <div className="space-y-2">
                {itemToEdit.events.map((event: any, index: number) => (
                  <div key={event.id ?? `event-${index}-${event.name || ''}` } className="flex items-center space-x-2">
                    <div className="flex-grow">
                      <DropdownSelect
                        options={availableEvents.map((ae) => ({
                          value: ae.id,
                          label: ae.name,
                        }))}
                        value={event.id}
                        onChange={(newValue) =>
                          handleEventChange(index, newValue)
                        }
                        placeholder="Select an event"
                        searchPlaceholder="Search events..."
                        usedItems={getUsedEvents()}
                        itemType="event"
                      />
                    </div>
                    {/* <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => removeEvent(index)}
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button> */}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* eVars (for dimensions only) */}
          {item.type === "dimension" && (
            <div>
              <Label>eVars</Label>
              <div className="space-y-2">
                {itemToEdit.evars?.map((evar: any, index: number) => (
                  <div key={evar.id ?? `evar-${index}-${evar.name || ''}` } className="flex items-center space-x-2">
                    <div className="flex-grow">
                      <DropdownSelect
                        options={availableEVars.map((av) => ({
                          value: av.id,
                          label: av.name,
                        }))}
                        value={evar.id}
                        onChange={(newValue) =>
                          handleEVarChange(index, newValue)
                        }
                        placeholder="Select an eVar"
                        searchPlaceholder="Search eVars..."
                        usedItems={getUsedEVars()}
                        itemType="eVar"
                      />
                    </div>
                    {/* <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => removeEVar(index)}
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button> */}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleCancel}>
            Cancel
          </Button>
          <Button
            onClick={handleSave}
            disabled={
              !!nameError ||
              (!itemToEdit.metric_name?.trim() &&
                !itemToEdit.dimension_name?.trim())
            }
          >
            Save Changes
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Helper functions for file generation

const generateSdrExcel = (
  data: PreviewKpiData[],
  projectName: string,
  analyticsTool?: string
): Blob => {
  const wb = XLSX.utils.book_new();
  const isGtm =
    typeof analyticsTool === "string" &&
    analyticsTool.toLowerCase().includes("google tag manager");
  const isAep = isAepAnalyticsTool(analyticsTool);



  // Helper function to apply basic worksheet styles
  const applyBasicStyles = (ws: any, dataLength: number) => {
    // Apply header styling (row 1)
    if (ws["A1"]) {
      const headerRange = XLSX.utils.decode_range(ws["!ref"] || "A1");
      for (let col = headerRange.s.c; col <= headerRange.e.c; col++) {
        const cellAddress = XLSX.utils.encode_cell({ r: 0, c: col });
        if (ws[cellAddress]) {
          ws[cellAddress].s = {
            font: { bold: true },
            fill: { fgColor: { rgb: "366092" } },
            alignment: { horizontal: "center" },
          };
        }
      }
    }
  };

  // Enhanced createEventsSheet function
  const createEventsSheet = () => {
    const headers = isGtm
      ? ["Goal", "KPI Category", "KPI", "Event Name"]
      : isAep
      ? [
          "Goal",
          "KPI Category",
          "KPI",
          "Metric",
          "AEP Event Path",
          "Type",
          "Visibility",
          "Unique Event Recording",
          "Description",
        ]
      : [
          "Goal",
          "KPI Category",
          "KPI",
          "Metric",
          "Event",
          "Adobe Analytics Name",
          "Type",
          "Visibility",
          "Unique Event Recording",
          "Description",
        ];

    const eventWorksheetData: any[][] = [headers];
    const processedEvents = new Set<string>();
    // GTM sheet needs one row per metric. Don't rely on per-event dedupe/output
    // because some metrics (e.g., Form Start) can have events that get filtered to null.
    const processedMetrics = new Set<string>();

    // Process data with enhanced error handling
    data.forEach((kpiData) => {
      const goalName = kpiData.goalName || "Unknown Goal";
      const categoryName = kpiData.kpiCategoryName || "Unknown Category";
      const kpiName = kpiData.kpiName || "Unknown KPI";

      // Handle case where no metrics exist
      if (!kpiData.metrics || kpiData.metrics.length === 0) {
        eventWorksheetData.push(
          isGtm
            ? [goalName, categoryName, kpiName, "No metrics available"]
            : isAep
            ? [
                goalName,
                categoryName,
                kpiName,
                "No metrics available",
                "",
                "",
                "",
                "",
                "",
              ]
            : [
                goalName,
                categoryName,
                kpiName,
                "No metrics available",
                "",
                "",
                "",
                "",
                "",
                "",
              ]
        );
        return;
      }

      // Process each metric
      kpiData.metrics.forEach((metric) => {
        const metricName = metric.metric_name || "Unknown Metric";

        // GTM: one row per metric (column 4 = metricName)
        if (isGtm) {
          const metricKey = `${metric.metric_id ?? metricName}`;
          if (!processedMetrics.has(metricKey)) {
            eventWorksheetData.push([goalName, categoryName, kpiName, metricName]);
            processedMetrics.add(metricKey);
          }
          return;
        }

        // Handle case where no events exist
        if (!metric.events || metric.events.length === 0) {
          eventWorksheetData.push(
            isAep
              ? [
                  goalName,
                  categoryName,
                  kpiName,
                  metricName,
                  getDefineGoalsTechnicalPathForMetric(metricName) || "",
                  "Custom Event",
                  "Visible",
                  getAepUniqueRecordingForMetric(metricName),
                  getAepEventDescription(
                    getDefineGoalsTechnicalPathForMetric(metricName) || "",
                    metricName
                  ),
                ]
              : [
                  goalName,
                  categoryName,
                  kpiName,
                  metricName,
                  "No events available",
                  "",
                  "",
                  "",
                  "",
                  "",
                ]
          );
          return;
        }

        // Process each event
        metric.events.forEach((event) => {
          const eventName = event.name || "Unknown Event";
          const row = processEventForExcel(
            event,
            eventName,
            goalName,
            categoryName,
            kpiName,
            metricName,
            processedEvents
          );
          
          if (row) {
            if (isGtm) {
              eventWorksheetData.push([goalName, categoryName, kpiName, metricName]);
            } else if (isAep) {
              const eventPath = getAepEventPath(event, metricName);
              eventWorksheetData.push([
                goalName,
                categoryName,
                kpiName,
                metricName,
                eventPath,
                event.type || "Custom Event",
                event.visibility || "Visible",
                getAepUniqueRecordingForMetric(metricName),
                getAepEventDescription(eventPath, metricName),
              ]);
            } else {
              eventWorksheetData.push(row);
            }
          }
        });
      });
    });

    // Sort data by Goal -> Category -> KPI -> Metric -> Event
    const dataRows = eventWorksheetData.slice(1);
    dataRows.sort((a, b) => {
      for (let i = 0; i < (isGtm ? 4 : 5); i++) {
        const comparison = (a[i] || "")
          .toString()
          .localeCompare((b[i] || "").toString());
        if (comparison !== 0) return comparison;
      }
      return 0;
    });

    // Rebuild worksheet data with sorted rows
    const sortedWorksheetData = [headers, ...dataRows];

    // Create worksheet
    const ws = XLSX.utils.aoa_to_sheet(sortedWorksheetData);

    // Set column widths for better readability
    ws["!cols"] = isGtm
      ? [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 25 }, // Event Name
        ]
      : isAep
      ? [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 20 }, // Metric
          { wch: 40 }, // AEP Event Path
          { wch: 15 }, // Type
          { wch: 15 }, // Visibility
          { wch: 20 }, // Unique Event Recording
          { wch: 45 }, // Description
        ]
      : [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 20 }, // Metric
          { wch: 20 }, // Event
          { wch: 25 }, // Adobe Analytics Name
          { wch: 15 }, // Type
          { wch: 15 }, // Visibility
          { wch: 20 }, // Unique Event Recording
          { wch: 35 }, // Description
        ];

    // Apply basic styling
    applyBasicStyles(ws, sortedWorksheetData.length);

    return ws;
  };

  // Enhanced createEvarsSheet function
  const createEvarsSheet = () => {
    const headers = isGtm
      ? ["Goal", "KPI Category", "KPI", "Dimension"]
      : isAep
      ? [
          "Goal",
          "KPI Category",
          "KPI",
          "Dimension",
          "AEP Dimension Path",
          "Type",
          "Status",
          "Description",
        ]
      : [
          "Goal",
          "KPI Category",
          "KPI",
          "Dimension",
          "eVar",
          "Adobe Analytics Name",
          "Allocation",
          "Expiration",
          "Type",
          "Status",
          "Description",
        ];

    const evarWorksheetData: any[][] = [headers];
    const processedEVars = new Set<string>();

    // Process data with enhanced error handling
    data.forEach((kpiData) => {
      const goalName = kpiData.goalName || "Unknown Goal";
      const categoryName = kpiData.kpiCategoryName || "Unknown Category";
      const kpiName = kpiData.kpiName || "Unknown KPI";

      // Handle case where no dimensions exist
      if (!kpiData.dimensions || kpiData.dimensions.length === 0) {
        evarWorksheetData.push(
          isGtm
            ? [goalName, categoryName, kpiName, "No dimensions available"]
            : isAep
            ? [
                goalName,
                categoryName,
                kpiName,
                "No dimensions available",
                "",
                "",
                "",
                "",
              ]
            : [
                goalName,
                categoryName,
                kpiName,
                "No dimensions available",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
              ]
        );
        return;
      }

      // Process each dimension
      kpiData.dimensions.forEach((dimension) => {
        const dimensionName = dimension.dimension_name || "Unknown Dimension";

        // Handle case where no eVars exist
        if (!dimension.evars || dimension.evars.length === 0) {
          evarWorksheetData.push(
            isGtm
              ? [goalName, categoryName, kpiName, dimensionName]
              : isAep
              ? [
                  goalName,
                  categoryName,
                  kpiName,
                  dimensionName,
                  getAepDimensionPath(dimensionName),
                  "Text String",
                  "Enabled",
                  getAepDimensionDescription(
                    getAepDimensionPath(dimensionName),
                    dimensionName
                  ),
                ]
              : [
                  goalName,
                  categoryName,
                  kpiName,
                  dimensionName,
                  "No eVars available",
                  "",
                  "",
                  "",
                  "",
                  "",
                  "",
                ]
          );
          return;
        }

        if (isGtm) {
          // GTM: only keep up to Dimension; one row per dimension
          evarWorksheetData.push([goalName, categoryName, kpiName, dimensionName]);
        } else if (isAep) {
          const dimensionPath = getAepDimensionPath(dimensionName);
          evarWorksheetData.push([
            goalName,
            categoryName,
            kpiName,
            dimensionName,
            dimensionPath,
            "Text String",
            "Enabled",
            getAepDimensionDescription(dimensionPath, dimensionName),
          ]);
        } else {
          // Process each eVar
          dimension.evars.forEach((evar) => {
            const evarName = evar.name || "Unknown eVar";
            const row = processEVarForExcel(
              evar,
              evarName,
              goalName,
              categoryName,
              kpiName,
              dimensionName,
              processedEVars
            );
            
            if (row) {
              evarWorksheetData.push(row);
            }
          });
        }
      });
    });

    // Sort data by Goal -> Category -> KPI -> Dimension -> eVar
    const dataRows = evarWorksheetData.slice(1);
    dataRows.sort((a, b) => {
      for (let i = 0; i < (isGtm ? 4 : 5); i++) {
        const comparison = (a[i] || "")
          .toString()
          .localeCompare((b[i] || "").toString());
        if (comparison !== 0) return comparison;
      }
      return 0;
    });

    // Rebuild worksheet data with sorted rows
    const sortedWorksheetData = [headers, ...dataRows];

    // Create worksheet
    const ws = XLSX.utils.aoa_to_sheet(sortedWorksheetData);

    // Set column widths for better readability
    ws["!cols"] = isGtm
      ? [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 25 }, // Dimension
        ]
      : isAep
      ? [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 20 }, // Dimension
          { wch: 45 }, // AEP Dimension Path
          { wch: 15 }, // Type
          { wch: 15 }, // Status
          { wch: 45 }, // Description
        ]
      : [
          { wch: 25 }, // Goal
          { wch: 20 }, // KPI Category
          { wch: 25 }, // KPI
          { wch: 20 }, // Dimension
          { wch: 15 }, // eVar
          { wch: 25 }, // Adobe Analytics Name
          { wch: 15 }, // Allocation
          { wch: 15 }, // Expiration
          { wch: 15 }, // Type
          { wch: 15 }, // Status
          { wch: 35 }, // Description
        ];

    // Apply basic styling
    applyBasicStyles(ws, sortedWorksheetData.length);

    return ws;
  };

  // Create both sheets
  try {
    const eventsSheet = createEventsSheet();
    const evarsSheet = createEvarsSheet();

    // Add sheets to workbook
    const eventsSheetName = isAep
      ? "XDR-AEP-Event"
      : isGtm
      ? "XDR-GTM-Event"
      : "XDR-Event";
    const dimensionsSheetName = isAep
      ? "XDR-AEP-Dimension"
      : isGtm
      ? "XDR-GTM-Dimension"
      : "XDR-Evar";
    XLSX.utils.book_append_sheet(wb, eventsSheet, eventsSheetName);
    XLSX.utils.book_append_sheet(wb, evarsSheet, dimensionsSheetName);

    // Add workbook properties
    wb.Props = {
      Title: `${projectName} - XDR Documentation`,
      Subject: "XDR Analysis Report",
      Author: "XDR Generator",
      CreatedDate: new Date(),
    };
  } catch (error) {
    console.error("Error creating Excel sheets:", error);

    // Fallback to basic sheet creation if enhanced version fails
    const basicEventSheet = XLSX.utils.aoa_to_sheet([
      ["Error", "Details"],
      [
        "Failed to generate XDR sheets",
        error instanceof Error ? error.message : "Unknown error",
      ],
    ]);
    XLSX.utils.book_append_sheet(wb, basicEventSheet, "Error");
  }

  // Generate and return blob
  const wbout = XLSX.write(wb, { bookType: "xlsx", type: "array" });
  return new Blob([wbout], { type: "application/octet-stream" });
};

// Additional helper function for data validation (can be used elsewhere)
const validateKpiData = (
  data: PreviewKpiData[]
): { isValid: boolean; errors: string[] } => {
  const errors: string[] = [];

  if (!data || data.length === 0) {
    errors.push("No KPI data provided");
    return { isValid: false, errors };
  }

  data.forEach((kpiData, index) => {
    if (!kpiData.goalName) {
      errors.push(`KPI ${index + 1}: Missing goal name`);
    }
    if (!kpiData.kpiCategoryName) {
      errors.push(`KPI ${index + 1}: Missing category name`);
    }
    if (!kpiData.kpiName) {
      errors.push(`KPI ${index + 1}: Missing KPI name`);
    }
  });

  return { isValid: errors.length === 0, errors };
};

const generateDatalayerDoc = async (
  data: PreviewKpiData[],
  projectName: string,
  analyticsTool?: string
): Promise<Blob> => {
  // Debug: Log the actual data structure
  console.log("=== DATALAYER DEBUG ===");
  console.log("Project Name:", projectName);
  console.log("Data received:", JSON.stringify(data, null, 2));
  console.log("Data length:", data.length);

  const isGtm =
    typeof analyticsTool === "string" &&
    analyticsTool.toLowerCase().includes("google tag manager");

  const children: (Paragraph | Table)[] = [
    new Paragraph({
      text: `Datalayer Documentation`,
      heading: HeadingLevel.TITLE,
      alignment: AlignmentType.CENTER,
    }),
    new Paragraph({
      text: projectName,
      heading: HeadingLevel.HEADING_1,
      spacing: { after: 200 },
      alignment: AlignmentType.CENTER,
    }),
    new Paragraph({
      text: "_".repeat(80),
      spacing: { after: 400 },
    }),
    new Paragraph({
      text: "Datalayer Structure",
      heading: HeadingLevel.HEADING_1,
      spacing: { after: 200 },
    }),
  ];



  // Helper function to generate proper heading from metric name
  const generateHeading = (metricName: string, kpiName: string): string => {
    console.log("Generating heading for metric:", metricName, "KPI:", kpiName);

    if (!metricName || typeof metricName !== "string") {
      return `On ${kpiName || "Event Trigger"}`;
    }

    // Clean the metric name for display
    const cleanName = metricName
      .trim()
      // Normalize Search naming (avoid mixing "Searches" vs "Search")
      .replace(/^searches\b/i, "Search")
      .replace(/\bsearches\b/gi, "Search");
    const heading = `On ${cleanName}`;
    console.log("Generated heading:", heading);
    return heading;
  };



  // Helper function to detect context wrapper name from dimensions and metric
  const detectContextWrapper = (
    dimensions: any[],
    metricName: string = "",
    kpiCategoryName: string = "",
    metric: any = null
  ): string => {
    // Always use dynamic context from datalayer_path, no hardcoded logic
    if (metric) {
      const dynamicContext = extractContextFromDatalayerPath(metric);
      console.log("Using dynamic context from datalayer_path:", dynamicContext);
      return dynamicContext;
    }
    return "data"; // fallback only
  };





  // Process each KPI data dynamically
  const processedEvents = new Set<string>();
  let eventCounter = 0;

  console.log("Starting to process KPI data...");

  data.forEach((kpiData, kpiIndex) => {
    console.log(`\n=== Processing KPI ${kpiIndex} ===`);
    console.log("KPI Data:", {
      goalName: kpiData.goalName,
      kpiCategoryName: kpiData.kpiCategoryName,
      kpiName: kpiData.kpiName,
      metricsCount: kpiData.metrics?.length || 0,
      dimensionsCount: kpiData.dimensions?.length || 0,
    });

    if (!kpiData.metrics || kpiData.metrics.length === 0) {
      console.log("No metrics found for this KPI, skipping");
      return;
    }

    kpiData.metrics.forEach((metric, metricIndex) => {
      console.log(`\n--- Processing Metric ${metricIndex} ---`);
      console.log("Metric:", {
        metric_id: metric.metric_id,
        metric_name: metric.metric_name,
        kpi_id: metric.kpi_id,
        datalayer_event_name: (metric as any).datalayer_event_name,
      });

      if (!metric.metric_name) {
        console.log("Metric has no name, skipping");
        return;
      }

      // FIXED: Use the new getEventName function
      const metricName = String(metric.metric_name || "");
      const eventNameFromDb = getEventName(metric);
      const getAdobeFallbackEventName = (name: string): string => {
        const n = name.trim().toLowerCase();
        if (n === "form load" || n === "form loaded" || n.includes("form load")) return "formLoad";
        if (n === "form start" || n.includes("form start")) return "formStart";
        if (n === "form complete" || n.includes("form complete")) return "formComplete";
        if (n.includes("form steps")) return "formStepsComplete";
        if (n.includes("abandonment")) return "formAbandonment";
        if (n.includes("completion time")) return "formCompletionTime";
        if (n.includes("validation")) return "formValidationError";
        if (n.includes("internal campaign")) return "internalcampaignClick";
        // Normalize Search event naming: always "search..." (not "searches...")
        if (n.includes("searches with result") || n.includes("search with result")) return "searchWithResult";
        if (n.includes("searches without result") || n.includes("search without result")) return "searchWithoutResult";
        if (n.includes("search result click")) return "searchResultClick";
        return toCamelCase(name);
      };

      const eventName =
        !isGtm && (!eventNameFromDb || eventNameFromDb === toCamelCase(metricName))
          ? getAdobeFallbackEventName(metricName)
          : eventNameFromDb;
      // Normalize legacy search event names (often stored in DB as searcheswithResult, etc.)
      const normalizedEventName = (() => {
        const e = String(eventName || "").trim();
        if (!e) return e;
        const lower = e.toLowerCase();
        if (lower === "searcheswithresult") return "searchWithResult";
        if (lower === "searcheswithoutresult") return "searchWithoutResult";
        if (lower === "searchresultclick") return "searchResultClick";
        return e;
      })();
      const heading = generateHeading(metric.metric_name, kpiData.kpiName);
      const eventKey = `${kpiData.kpiId}-${metric.metric_id}-${normalizedEventName}`;

      console.log("Event details:", { eventName: normalizedEventName, heading, eventKey });

      // Avoid duplicate events
      if (processedEvents.has(eventKey)) {
        console.log("Duplicate event detected, skipping");
        return;
      }
      processedEvents.add(eventKey);
      eventCounter++;

      console.log("Adding heading to document:", heading);
      // Add section heading
      children.push(
        new Paragraph({
          text: heading,
          heading: HeadingLevel.HEADING_2,
          spacing: { before: 300, after: 150 },
        })
      );

      // Build dynamic properties from actual dimensions
      let dynamicProperties = buildDynamicPropertiesFromDimensions(
        kpiData.dimensions || [],
        metric,
        { isGtm }
      );

      // Detect context wrapper dynamically
      const contextWrapper = detectContextWrapper(
        kpiData.dimensions || [],
        metric.metric_name,
        kpiData.kpiCategoryName,
        metric
      );

      // Adobe fallback: if datalayer_path isn't available, reconstruct expected nested objects
      // (form/internalCampaign/search*) from dimension names, so the doc isn't just `{ event: ... }`.
      let adobeFallbackWrapper: string | null = null;
      if (!isGtm && Object.keys(dynamicProperties).length === 0) {
        const dims = (kpiData.dimensions || []).map((d: any) =>
          String(d?.dimension_name || "").trim()
        );
        const lower = metricName.toLowerCase();

        const formKeyForDimension = (dimensionName: string): string => {
          const n = dimensionName.trim().toLowerCase();
          if (n === "form name") return "name";
          if (n === "form category") return "category";
          if (n === "application status") return "applicationStatus";
          if (n === "field abandonment") return "fieldAbandonment";
          if (n.includes("validation error")) return "validationError";
          return toCamelCase(dimensionName);
        };

        if (lower.includes("internal campaign")) {
          adobeFallbackWrapper = "internalCampaign";
          const mapInternal = (dimensionName: string): string => {
            const n = dimensionName.trim().toLowerCase();
            if (n.includes("category")) return "category";
            if (n.includes("title")) return "title";
            if (n.includes("cta") && n.includes("text")) return "ctatext";
            if (n.includes("slot")) return "slot";
            return toCamelCase(dimensionName);
          };
          dims.forEach((dn) => {
            if (!dn) return;
            dynamicProperties[mapInternal(dn)] = `<${dn}>`;
          });
        } else if (lower.includes("searches with result") || lower.includes("search with result")) {
          adobeFallbackWrapper = "search";
          dynamicProperties["keyword"] = "<Search Keyword>";
        } else if (lower.includes("searches without result") || lower.includes("search without result")) {
          adobeFallbackWrapper = "search";
          dynamicProperties["keyword"] = "<Search Keyword>";
        } else if (lower.includes("search result click")) {
          adobeFallbackWrapper = "search";
          dynamicProperties["keyword"] = "<Search Keyword>";
        } else {
          const looksLikeForm =
            lower.includes("form") || dims.some((d) => d.toLowerCase().includes("form"));
          if (looksLikeForm) {
            adobeFallbackWrapper = "form";
            dims.forEach((dn) => {
              if (!dn) return;
              dynamicProperties[formKeyForDimension(dn)] = `<${dn}>`;
            });
          }
        }
      }

      const resolvedContextWrapper =
        isGtm && (!contextWrapper || contextWrapper === "data")
          ? (() => {
              const metricName = String(metric.metric_name || "").toLowerCase();
              const dimNames = (kpiData.dimensions || [])
                .map((d: any) => String(d?.dimension_name || "").toLowerCase())
                .join(" ");
              if (metricName.includes("form") || dimNames.includes("form")) return "form";
              if (metricName.includes("internal campaign") || dimNames.includes("internal campaign")) return "internalCampaign";
              if (metricName.includes("search") || dimNames.includes("search")) return "search";
              return "data";
            })()
          : contextWrapper;

      // Build the datalayer object dynamically
      const dataLayerObj: any = {
        event: normalizedEventName, // FIXED: Now uses the actual (normalized) datalayer_event_name
      };

      console.log("Context wrapper:", contextWrapper);
      console.log("Dynamic properties:", dynamicProperties);



      // Add properties with dynamic wrapper or directly
      if (Object.keys(dynamicProperties).length > 0) {
        // Search: always keep `search: { keyword: ... }` (never top-level keyword),
        // even if we couldn't infer the wrapper from datalayer_path.
        const isSearchKeywordOnly =
          Object.keys(dynamicProperties).length === 1 &&
          typeof (dynamicProperties as any).keyword === "string" &&
          String(normalizedEventName || "").toLowerCase().startsWith("search");
        if (isSearchKeywordOnly) {
          dataLayerObj["search"] = { keyword: (dynamicProperties as any).keyword };
          console.log("Forced search wrapper for keyword-only search event");
        } else {
        // Check if we should flatten the context for single properties
        if (shouldFlattenContext(resolvedContextWrapper, dynamicProperties)) {
          // Add properties directly to the main object
          Object.assign(dataLayerObj, dynamicProperties);
          console.log("Flattened properties directly to main object");
        } else if (
          (!isGtm && adobeFallbackWrapper) ||
          (resolvedContextWrapper && resolvedContextWrapper !== "data")
        ) {
          // Use the actual context wrapper from datalayer_path
          const wrapperToUse =
            !isGtm && adobeFallbackWrapper ? adobeFallbackWrapper : resolvedContextWrapper;
          dataLayerObj[wrapperToUse] = dynamicProperties;
          console.log(
            `Added properties under context wrapper: ${wrapperToUse}`
          );
        } else {
          // Add properties directly to the main object
          Object.assign(dataLayerObj, dynamicProperties);
          console.log("Added properties directly to main object");
        }
        }
      }

      console.log("Final datalayer object:", dataLayerObj);

      // Generate properly formatted JSON code
      const jsonString = JSON.stringify(dataLayerObj, null, 2);
      const codeText = isGtm
        ? `dataLayer.push(${jsonString});`
        : `adobeDataLayer.push(${jsonString});`;

      console.log("Adding code block to document");

      // Split the code into lines and add each line as a separate paragraph for proper formatting
      const codeLines = codeText.split("\n");

      codeLines.forEach((line, lineIndex) => {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: line,
                font: "Courier New",
                size: 16,
                color: "000080",
              }),
            ],
            spacing: {
              after: lineIndex === codeLines.length - 1 ? 200 : 0,
              line: 240,
              lineRule: "auto",
            },
          })
        );
      });

      // Add extra spacing between sections
      children.push(
        new Paragraph({
          text: "",
          spacing: { after: 300 },
        })
      );
    });
  });

  console.log(`\n=== SUMMARY ===`);
  console.log(`Total events processed: ${eventCounter}`);
  console.log(`Unique events: ${processedEvents.size}`);
  console.log("=== END DATALAYER DEBUG ===");

  // If no events were processed, add a note
  if (processedEvents.size === 0) {
    console.log("No events processed, adding empty note");
    children.push(
      new Paragraph({
        children: [
          new TextRun({
            text: "No metrics found in the selected KPIs for datalayer configuration.",
            italics: true,
            size: 16,
            color: "666666",
          }),
        ],
        spacing: { before: 200 },
      })
    );
  }

  const doc = new Document({
    styles: {
      paragraphStyles: [
        {
          id: "code",
          name: "Code",
          basedOn: "Normal",
          next: "Normal",
          paragraph: {
            spacing: { after: 0, line: 240, lineRule: "auto" },
          },
          run: {
            font: "Courier New",
            size: 18,
            color: "000080",
          },
        },
      ],
    },
    sections: [{ children }],
  });

  return await Packer.toBlob(doc);
};

const generateTechSpec = async (
  data: PreviewKpiData[],
  projectName: string,
  analyticsTool?: string
): Promise<Blob> => {
  const isGtm =
    typeof analyticsTool === "string" &&
    analyticsTool.toLowerCase().includes("google tag manager");
  const isAep = isAepAnalyticsTool(analyticsTool);

  const techSpecTitle = isGtm
    ? "Google Analytics Tech Spec"
    : isAep
    ? "Adobe Experience Platform Tech Spec"
    : "Adobe Analytics Tech Spec";
  const children: Paragraph[] = [
    new Paragraph({
      text: techSpecTitle,
      heading: HeadingLevel.TITLE,
      alignment: AlignmentType.CENTER,
    }),
    new Paragraph({
      text: projectName,
      heading: HeadingLevel.HEADING_1,
      spacing: { after: 200 },
      alignment: AlignmentType.CENTER,
    }),
    new Paragraph({
      text: "_".repeat(80),
      spacing: { after: 400 },
    }),
  ];

  // --- DYNAMIC: Generate sections for each KPI/Metric/Dimension ---
  data.forEach((kpiData, idx) => {

    // Metrics section
    if (kpiData.metrics && kpiData.metrics.length > 0) {
      kpiData.metrics.forEach((metric, metricIdx) => {
        children.push(
          new Paragraph({
            text: `${idx + 1}.${metricIdx + 1} ${metric.metric_name}`,
            heading: HeadingLevel.HEADING_3,
            spacing: { before: 200, after: 100 },
          })
        );

        if (isGtm) {
          // GTM format: key/value lines (no s.events / s.eVar)
          const toLabel = (dimensionName: string): string => {
            const n = (dimensionName || "").trim().toLowerCase();
            if (n === "form name") return "Form Name";
            if (n === "form category") return "Form Category";
            if (n === "application status") return "Application Status";
            if (n === "field abandonment") return "Field Abandonment";
            if (n.includes("validation error")) return "Validation Error";
            if (n === "search keyword") return "Search Keyword";
            return dimensionName;
          };

          const emitLine = (text: string) => {
            children.push(
              new Paragraph({
                children: [
                  new TextRun({
                    text,
                    font: "Courier New",
                    size: 20,
                  }),
                ],
                spacing: { after: 50 },
              })
            );
          };

          emitLine(`EventName = ${metric.metric_name || ""}`);

          if (kpiData.dimensions?.length > 0) {
            kpiData.dimensions.forEach((dimension: any) => {
              const dimName = dimension?.dimension_name;
              if (!dimName) return;
              emitLine(`${toLabel(dimName)} = "<${dimName}>"`);
            });
          }
        } else if (isAep) {
          // AEP format: eventType/XDM path lines based on Define Goals payload
          const emitLine = (text: string) => {
            children.push(
              new Paragraph({
                children: [
                  new TextRun({
                    text,
                    font: "Courier New",
                    size: 20,
                  }),
                ],
                spacing: { after: 50 },
              })
            );
          };

          const toEventTypePath = (xdmPath: string): string => {
            const p = (xdmPath || "").trim();
            if (!p) return p;
            if (p.endsWith(".value")) return p.slice(0, -6);
            if (p.endsWith(".time")) return p.slice(0, -5);
            return p;
          };

          if (metric.events?.length > 0) {
            metric.events.forEach((event) => {
              const eventPath =
                event.aep_xdm_path ||
                getDefineGoalsTechnicalPathForMetric(metric.metric_name || "");
              const eventTypePath = eventPath ? toEventTypePath(eventPath) : "";
              if (eventTypePath) {
                emitLine(`eventType = "${eventTypePath}"`);
              } else {
                emitLine(`eventType = "${event.name || metric.metric_name || ""}"`);
              }
              if (eventPath) {
                emitLine(`${eventPath}: 1`);
              }
            });
          } else {
            const metricPath = getDefineGoalsTechnicalPathForMetric(
              metric.metric_name || ""
            );
            const eventTypePath = metricPath ? toEventTypePath(metricPath) : "";
            if (eventTypePath) {
              emitLine(`eventType = "${eventTypePath}"`);
            } else {
              emitLine(`eventType = "${metric.metric_name || ""}"`);
            }
            if (metricPath) {
              emitLine(`${metricPath}: 1`);
            }
          }

          if (kpiData.dimensions?.length > 0) {
            kpiData.dimensions.forEach((dimension: any) => {
              const dimName = dimension?.dimension_name || "";
              if (!dimName) return;
              const dimPath = getDefineGoalsTechnicalPathForDimension(dimName);
              if (dimPath) {
                emitLine(`${dimPath}: "<${dimName}>"`);
              }
            });
          }
        } else {
          // Adobe format: s.events and eVars
          if (metric.events?.length > 0) {
            metric.events.forEach((event) => {
              children.push(
                new Paragraph({
                  children: [
                    new TextRun({
                      text: `s.events = ${event.name || ""}`,
                      font: "Courier New",
                      size: 20,
                    }),
                  ],
                  spacing: { after: 50 },
                })
              );
            });
          } else {
            children.push(
              new Paragraph({
                children: [
                  new TextRun({
                    text: `s.events = "event${metric.metric_id}";`,
                    font: "Courier New",
                    size: 20,
                  }),
                ],
                spacing: { after: 50 },
              })
            );
          }

          if (kpiData.dimensions?.length > 0) {
            console.log("DIMENSIONS DATA---->", kpiData.dimensions);
            processDimensionsForTechSpec(kpiData.dimensions, children);
          }
        }

        // Add blank line after each metric section
        children.push(
          new Paragraph({
            text: "",
            spacing: { after: 200 },
          })
        );
      });
    }


  });

  const doc = new Document({
    sections: [{ children }],
    styles: {
      paragraphStyles: [
        {
          id: "code",
          name: "Code",
          basedOn: "Normal",
          next: "Normal",
          paragraph: {
            spacing: { after: 0, line: 240, lineRule: "auto" },
          },
          run: {
            font: "Courier New",
            size: 20,
          },
        },
      ],
    },
  });

  return await Packer.toBlob(doc);
};

// Helper functions for JSON generation
const generateDatalayerJson = (data: PreviewKpiData[]) => {
  const datalayerEvents: any[] = [];
  const processedEvents = new Set<string>();



  // Helper function to detect context wrapper from dimensions
  const detectContextWrapper = (
    dimensions: any[],
    metricName: string = "",
    kpiCategoryName: string = "",
    metric: any = null
  ): string => {
    // Use dynamic context from datalayer_path if available
    if (metric) {
      const datalayerPaths =
        metric.events?.flatMap((event: any) => event.datalayer_path || []) ||
        [];
      const contextCounts: Record<string, number> = {};

      datalayerPaths.forEach((path: string) => {
        if (typeof path === "string" && path.includes(".")) {
          const contextPart = path.split(".")[0];
          if (contextPart?.trim()) {
            contextCounts[contextPart.trim()] =
              (contextCounts[contextPart.trim()] || 0) + 1;
          }
        }
      });

      if (Object.keys(contextCounts).length > 0) {
        const mostCommonContext = Object.entries(contextCounts).sort(
          ([, a], [, b]) => b - a
        )[0][0];
        console.log(
          "Extracted context from datalayer_path:",
          mostCommonContext
        );
        return mostCommonContext;
      }
    }
    return "data"; // fallback
  };

  // Helper function to build properties from dimensions
  const buildProperties = (dimensions: any[]): Record<string, string> => {
    const properties: Record<string, string> = {};
    if (!dimensions || dimensions.length === 0) return properties;

    dimensions.forEach((dimension) => {
      if (dimension.dimension_name) {
        // Use simple property key based on dimension name
        const propertyKey = dimension.dimension_name
          .toLowerCase()
          .replace(/[^a-zA-Z0-9\s]/g, "")
          .replace(/\s+/g, "");

        properties[propertyKey] = `<${dimension.dimension_name}>`;
      }
    });
    return properties;
  };

  // Process each KPI data
  data.forEach((kpiData) => {
    if (!kpiData.metrics || kpiData.metrics.length === 0) return;

    kpiData.metrics.forEach((metric) => {
      if (!metric.metric_name) return;

      // Get datalayer event name from database, fallback to generated camelCase
      const firstEventForDatalayer =
        metric.events?.length > 0 ? metric.events[0] : null;
      const eventName =
        firstEventForDatalayer?.datalayer_event_name
          ? firstEventForDatalayer.datalayer_event_name
          : toCamelCase(metric.metric_name);
      const eventKey = `${kpiData.kpiId}-${metric.metric_id}-${eventName}`;

      if (processedEvents.has(eventKey)) return;
      processedEvents.add(eventKey);

      const contextWrapper = detectContextWrapper(
        kpiData.dimensions || [],
        metric.metric_name,
        kpiData.kpiCategoryName,
        metric // Pass the metric object
      );
      const properties = buildProperties(kpiData.dimensions || []);

      const datalayerEvent: any = {
        label: metric.metric_name,
        event: eventName,
      };

      // Add properties with appropriate context wrapper
      if (Object.keys(properties).length > 0) {
        if (contextWrapper && contextWrapper !== "data") {
          // Use the actual context wrapper from datalayer_path
          datalayerEvent[contextWrapper] = properties;
        } else {
          // Add properties directly to the main object
          Object.assign(datalayerEvent, properties);
        }
      }

      datalayerEvents.push(datalayerEvent);
    });
  });

  return datalayerEvents;
};

const generateExcelJson = (data: PreviewKpiData[]) => {
  const excelData: any[] = [];
  const processedItems = new Set<string>();

  data.forEach((kpiData) => {
    if (!kpiData.metrics || kpiData.metrics.length === 0) return;

    kpiData.metrics.forEach((metric) => {
      if (!metric.metric_name) return;

      // Process metrics with or without dimensions
      if (kpiData.dimensions?.length > 0) {
        processMetricWithDimensions(kpiData, metric, processedItems, excelData);
      } else {
        processMetricWithoutDimensions(kpiData, metric, processedItems, excelData);
      }
    });
  });

  return excelData;
};

function getExportFileName(projectName: string) {
  const now = new Date();
  const pad = (n: number) => n.toString().padStart(2, "0");
  const dateStr = `${now.getFullYear()}_${pad(now.getMonth() + 1)}_${pad(
    now.getDate()
  )}_${pad(now.getHours())}_${pad(now.getMinutes())}`;
  const safeProjectName = projectName.replace(/[^a-zA-Z0-9]/g, "_");
  return `${safeProjectName}_${dateStr}`;
}
