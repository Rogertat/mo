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
  Plus,
  Trash2,
  Edit,
  Loader2,
  Check,
  ChevronsUpDown,
} from "lucide-react";
import Link from "next/link";
import { useState, useEffect, useMemo } from "react";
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
import { useParams, useSearchParams, useRouter } from "next/navigation";
import {
  getProjectById,
  type Project,
  getGoals,
  getKpiCategoriesByGoal,
  getKpisByCategory,
  getKpiRelationships,
  saveProjectCompleteDetailsAction,
  getProjectCompleteDetailsAction,
  checkProjectHasDetails,
  getEvents,
  getEVars,
  resetProjectAction,
} from "@/app/actions";
import {
  KpiApi,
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
  TableCell,
  TableRow,
  WidthType,
  TextRun,
} from "docx";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
} from "@/components/ui/command";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useToast } from "@/components/ui/use-toast";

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
  event_details?: any;
  event_scope?: string;
  event_trigger_type?: string;
  datalayer_path?: string[];
}
interface EvarDetailsCreate {
  evar_id: number;
  evar_name: string;
  evar_details?: any;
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
  project_platform?: string;
  project_domain?: string;
  goals: GoalDetailsCreate[];
}

export default function GoalDefinition() {
  const params = useParams();
  const projectId = Number.parseInt(params.id as string);
  const [project, setProject] = useState<Project | null>(null);
  const [loadingProject, setLoadingProject] = useState(true);
  const [projectError, setProjectError] = useState<string | null>(null);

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
  const router = useRouter();
  const searchParams = useSearchParams();

  const [nameError, setNameError] = useState<string | null>(null);
  const [selectionError, setSelectionError] = useState<string | null>(null);

  // Reset initialization when project changes
  useEffect(() => {
    console.log("Project changed, resetting initialization state");
    setIsInitialized(false);
    setCompleteDetails(null);
    setSelectedGoals([]);
    setSelectedMappings([]);
    setSelectedKpis([]);
  }, [projectId]);

  // Toast for new project creation
  useEffect(() => {
    if (searchParams.get("created") === "true") {
      toast({
        title: "🎉 Project Created Successfully!",
        description:
          "Your new project is ready. You can now define your project's goals and KPIs to get started.",
        variant: "default",
        duration: 6000, // Show for 6 seconds
        className: "border-green-200 bg-green-50 text-green-800",
      });
      // Remove the query param to prevent the message from showing again
      router.replace(`/xdr/goals/${projectId}`, { scroll: false });
    }
  }, [searchParams, router, projectId, toast]);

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

  // New useEffect to fetch saved details on mount
  // useEffect(() => {
  //   const fetchCompleteDetails = async () => {
  //     if (projectId) {
  //       console.log("Checking if project has details:", projectId);

  //       // First check if the project has details
  //       const hasDetails = await checkProjectHasDetails(projectId);

  //       if (hasDetails) {
  //         console.log("Project has details, fetching complete details...");
  //         const result = await getProjectCompleteDetailsAction(projectId)
  //         console.log("Complete details result:", result);

  //         if (result.success && result.data) {
  //           console.log("Fetched saved details:", result.data)
  //           setCompleteDetails(result.data)
  //           // Don't set isInitialized here - let the other useEffects handle it
  //         } else {
  //           console.log("Failed to fetch saved details.")
  //           setIsInitialized(true)
  //         }
  //       } else {
  //         console.log("Project does not have details, skipping fetch.")
  //         setIsInitialized(true)
  //       }
  //     }
  //   }
  //   fetchCompleteDetails()
  // }, [projectId])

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
            result.data &&
            result.data.goals &&
            result.data.goals.length > 0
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

  // New useEffect to populate initial selections when details are loaded
  useEffect(() => {
    if (completeDetails) {
      console.log("Starting initialization process...");
      console.log("Complete details:", completeDetails);

      // Add null checks for the data structure
      if (completeDetails.goals && Array.isArray(completeDetails.goals)) {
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
          if (goal.kpi_categories && Array.isArray(goal.kpi_categories)) {
            goal.kpi_categories.forEach((category) => {
              // Store the category-goal mapping
              savedCategoryGoalPairs.push({
                categoryId: category.kpi_category_id,
                goalId: goal.goal_id,
              });

              if (category.kpis && Array.isArray(category.kpis)) {
                category.kpis.forEach((kpi) => {
                  savedKpiIds.push(kpi.kpi_id);

                  // Transform saved data into the state's format
                  const metrics: Metric[] = kpi.metrics.map((m) => ({
                    metric_id: m.metric_id,
                    metric_name: m.metric_name,
                    is_custom: false, // Assuming false for now
                    kpi_id: kpi.kpi_id,
                    is_active: true,
                    events: m.events.map((e) => ({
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
                      datalayer_event_name: "",
                      datalayer_path: [],
                      unique_event_recording: "",
                      event_scope: e.event_scope || "",
                      event_trigger_type: e.event_trigger_type || "",
                    })) as Event[],
                  }));

                  const dimensions: Dimension[] = kpi.dimensions.map((d) => ({
                    dimension_id: d.dimension_id,
                    dimension_name: d.dimension_name,
                    is_custom: false, // Assuming false for now
                    kpi_id: kpi.kpi_id,
                    is_active: true,
                    evars: d.evars.map((ev) => ({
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
                      platforms: "",
                      datalayer_path: ev.data_layer_path || [],
                    })) as EVar[],
                    properties: d.properties.map((p) => ({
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
                    })),
                  }));

                  initialRelationships[kpi.kpi_id] = {
                    kpis: [], // This part seems unused by the rest of the component
                    metrics,
                    dimensions,
                  };
                });
              }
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
      // If we don't have complete details but goals are loaded, mark as initialized
      console.log("No complete details available, marking as initialized");
      setIsInitialized(true);
    }
    console.log("=== END INITIALIZATION DEBUG ===");
  }, [completeDetails, goals.length]); // Remove isInitialized from dependencies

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

            const mappingsToSelect = categories
              .filter((cat) =>
                savedCategoryGoalPairs.some(
                  (saved) =>
                    saved.categoryId === cat.kpi_category_id &&
                    saved.goalId === cat.associated_goal_id
                )
              )
              .map((cat) => cat.mapping_id);

            console.log("Setting selected mappings:", mappingsToSelect);
            setSelectedMappings(mappingsToSelect);
            setIsInitialized(true); // Mark initialization as complete
            console.log("Initialization complete!");
          }
        } catch (error) {
          console.error("Failed to fetch KPI categories:", error);
          setIsInitialized(true); // Mark as initialized even if there's an error
        }
      } else {
        setKpiCategories([]);
        setSelectedMappings([]);
        // If no goals are selected and we have no saved data, mark as initialized
        if (!completeDetails || !completeDetails.goals) {
          setIsInitialized(true);
        }
      }
      console.log("=== END KPI CATEGORIES DEBUG ===");
    };
    fetchKpiCategories();
  }, [selectedGoals, savedCategoryGoalPairs, isInitialized]);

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
        } catch (error) {
          console.error("Failed to fetch KPIs:", error);
        }
      } else {
        setKpis([]);
        // Only clear selectedKpis if we're not in the middle of initialization
        // and we don't have saved data to restore
        if (isInitialized && (!completeDetails || !completeDetails.goals)) {
          setSelectedKpis([]);
        }
      }
    };
    fetchKpis();
  }, [selectedMappings, kpiCategories, isInitialized, completeDetails]);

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
            // Filter metrics and dimensions for this specific KPI
            const kpiMetrics = relationships.metrics.filter(m => m.kpi_id === kpiId);
            const kpiDimensions = relationships.dimensions.filter(d => d.kpi_id === kpiId);
            
            relationshipsByKpi[kpiId] = {
              kpis: relationships.kpis,
              metrics: kpiMetrics,
              dimensions: kpiDimensions,
            };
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

  const handleGoalChange = (goalId: number, checked: boolean) => {
    setSelectedGoals((prev) =>
      checked ? [...prev, goalId] : prev.filter((id) => id !== goalId)
    );
  };

  const handleKpiCategoryChange = (mappingId: number, checked: boolean) => {
    setSelectedMappings((prev) =>
      checked ? [...prev, mappingId] : prev.filter((id) => id !== mappingId)
    );
  };

  const handleKpiChange = (kpiId: number, checked: boolean) => {
    setSelectedKpis((prev) =>
      checked ? [...prev, kpiId] : prev.filter((id) => id !== kpiId)
    );
  };

  const handleSave = async () => {
    if (!project) return;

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

        const kpiCategoryDetails: KpiCategoryDetailsCreate[] = Object.entries(
          categories
        ).map(([categoryIdStr, kpiIds]) => {
          const categoryId = parseInt(categoryIdStr, 10);
          const category = kpiCategories.find(
            (c) =>
              c.kpi_category_id === categoryId &&
              c.associated_goal_id === goalId
          );

          const kpiDetails: KpiDetailsCreate[] = kpiIds.map((kpiId) => {
            const kpi = kpis.find((k) => k.kpi_id === kpiId);
            const relationships = kpiRelationships[kpiId];

            // Get metrics for this KPI from relationships
            const metrics: MetricDetailsCreate[] =
              relationships?.metrics
                .filter((m) => m.kpi_id === kpiId)
                .map((m) => ({
                  metric_id: m.metric_id,
                  metric_name: m.metric_name,
                  events: (m.events || []).map((e) => ({
                    event_id: e.id || 0,
                    event_name: e.name || "",
                    event_details: null,
                    event_scope: e.event_scope || null,
                    event_trigger_type: e.event_trigger_type || null,
                  })) as EventDetailsCreate[],
                })) || [];

            // Get dimensions for this KPI from relationships
            const dimensions: DimensionDetailsCreate[] =
              relationships?.dimensions
                .filter((d) => d.kpi_id === kpiId)
                .map((d) => ({
                  dimension_id: d.dimension_id,
                  dimension_name: d.dimension_name,
                  evars: (d.evars || []).map((ev) => ({
                    evar_id: ev.id || 0,
                    evar_name: ev.name || "",
                    evar_details: null,
                    data_layer_path: ev.datalayer_path || [],
                  })) as EvarDetailsCreate[],
                  properties: (d.properties || []).map((p) => ({
                    property_id: p.id || 0,
                    property_name: p.name || "",
                  })),
                })) || [];

            return {
              kpi_id: kpi!.kpi_id,
              kpi_name: kpi!.kpi_name,
              metrics,
              dimensions,
            };
          });

          return {
            kpi_category_id: category!.kpi_category_id,
            kpi_category_name: category!.kpi_category_name,
            kpis: kpiDetails,
          };
        });

        return {
          goal_id: goal!.id,
          goal_name: goal!.name,
          kpi_categories: kpiCategoryDetails,
        };
      }
    );

    const payload: ProjectCompleteDetailsCreate = {
      project_title: project.name,
      project_platform: project.platform,
      project_domain: project.domain,
      goals: goalDetails,
    };

    console.log("Saving payload:", JSON.stringify(payload, null, 2));
    console.log("KPI Relationships for debugging:", JSON.stringify(kpiRelationships, null, 2));
    
    // Add debugging for events data
    console.log("=== EVENTS DEBUG ===");
    Object.entries(kpiRelationships).forEach(([kpiId, relationship]) => {
      console.log(`KPI ${kpiId} metrics:`, relationship.metrics);
      relationship.metrics.forEach(metric => {
        console.log(`Metric ${metric.metric_id} events:`, metric.events);
      });
    });
    console.log("=== END EVENTS DEBUG ===");

    try {
      const result = await saveProjectCompleteDetailsAction(projectId, payload);
      if (result.success) {
        // Store project complete details in session storage for autotag process
        try {
          console.log('Storing project complete details in session storage:', payload);
          
          // Store in multiple locations to ensure it's available
          // 1. Primary location
          sessionStorage.setItem('project_complete_details', JSON.stringify(payload));
          
          // 2. Alternative location with timestamp
          sessionStorage.setItem('xdr_goals_data', JSON.stringify({ 
            goals: payload.goals,
            project_title: payload.project_title,
            project_domain: payload.project_domain,
            project_platform: payload.project_platform,
            timestamp: new Date().toISOString()
          }));
          
          // 3. Another backup with project ID in key name
          sessionStorage.setItem(`project_${projectId}_goals`, JSON.stringify(payload));
          
          // 4. Store in localStorage as well for persistence
          try {
            localStorage.setItem('xdr_project_complete_details', JSON.stringify(payload));
          } catch (localStorageError) {
            console.error('Error storing in localStorage:', localStorageError);
          }
          
          // Log the stored data to verify
          const storedData = sessionStorage.getItem('project_complete_details');
          console.log('Verification - stored project complete details:', storedData ? JSON.parse(storedData) : 'Not found');
          
          // Verify the data is properly stored
          const verifyData = sessionStorage.getItem('project_complete_details');
          if (verifyData) {
            const parsedData = JSON.parse(verifyData);
            console.log('Verification successful - goals count:', parsedData.goals?.length || 0);
            if (parsedData.goals?.length !== payload.goals.length) {
              console.warn('Warning: Stored goals count does not match original payload');
            }
          } else {
            console.error('Verification failed - could not retrieve stored data');
          }
          
          console.log('Project complete details stored successfully in multiple locations');
        } catch (storageError) {
          console.error('Error storing project complete details in session storage:', storageError);
        }
        
        toast({
          title: "✅ Goals Saved Successfully!",
          description:
            "Your goal definitions have been saved and are ready for use. You can now proceed to generate your XDR documents.",
          variant: "default",
          duration: 5000,
          className: "border-blue-200 bg-blue-50 text-blue-800",
        });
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
      if (relationship && relationship.metrics) {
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
      if (relationship && relationship.dimensions) {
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

    console.log("=== PREVIEW KPIS DATA DEBUG ===");
    console.log("Selected KPIs:", selectedKpis);
    console.log("KPI Relationships:", kpiRelationships);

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
      if (!relationships) {
        console.log(`No relationships found for KPI ${kpiId}`);
        return;
      }

      // Filter metrics and dimensions specifically for this KPI
      const kpiMetrics = relationships.metrics.filter(
        (m) => m.kpi_id === kpiId
      );
      const kpiDimensions = relationships.dimensions.filter(
        (d) => d.kpi_id === kpiId
      );

      console.log(`KPI ${kpiId} metrics:`, kpiMetrics);
      console.log(`KPI ${kpiId} dimensions:`, kpiDimensions);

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

    console.log("Final preview data:", newPreviewData);
    console.log("=== END PREVIEW KPIS DATA DEBUG ===");
    return newPreviewData;
  }, [currentStep, selectedKpis, kpis, kpiCategories, goals, kpiRelationships]);

  const handlePreview = () => {
    // Get visible KPI Categories (those that belong to selected goals)
    const visibleCategories = kpiCategories.filter((cat) =>
      selectedGoals.includes(cat.associated_goal_id)
    );

    // Get visible KPIs (those that belong to selected mappings)
    const visibleKpis = kpis.filter((kpi) => {
      return selectedMappings.some((mappingId) => {
        const category = kpiCategories.find(
          (cat) =>
            cat.mapping_id === mappingId &&
            cat.kpi_category_id === kpi.kpi_category_id &&
            cat.associated_goal_id === kpi.kpi_goal_id
        );
        return category !== undefined;
      });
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

    // If validation passes, proceed to preview
    setCurrentStep(2);
  };

  const handleDownload = async () => {
    if (!project) return;
    setIsDownloading(true);

    try {
      const data = previewKpisData;

      const zip = new JSZip();

      // 1. Generate SDR Excel file
      const sdrExcelBlob = generateSdrExcel(data, project.name);
      const baseFileName = getExportFileName(project.name);
      zip.file(`${baseFileName}_XDR.xlsx`, sdrExcelBlob);

      // 2. Generate Datalayer Documentation
      const datalayerDocBlob = await generateDatalayerDoc(data, project.name);
      zip.file(`${baseFileName}_Datalayer.docx`, datalayerDocBlob);

      // 3. Generate Adobe Analytics Tech Spec
      const techSpecBlob = await generateTechSpec(data, project.name);
      zip.file(`${baseFileName}_Adobe_Analytics_Tech_Spec.docx`, techSpecBlob);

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
    // ...add more as needed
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
      const kpiMetrics = relationships.metrics.filter(m => m.kpi_id === kpiData.kpiId);
      const kpiDimensions = relationships.dimensions.filter(d => d.kpi_id === kpiData.kpiId);
  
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

  // const handleDeleteMetric = (metricId: number, kpiId: number) => {
  //   setKpiRelationships(prev => {
  //     const updated = { ...prev };
  //     if (updated[kpiId]) {
  //       updated[kpiId] = {
  //         ...updated[kpiId],
  //         metrics: updated[kpiId].metrics.filter(m => m.metric_id !== metricId)
  //       };
  //     }
  //     return updated;
  //   });
  // };

  // const handleDeleteMetric = (metricId: number, kpiId: number) => {
  //   // Check if this is the last metric - if so, don't allow deletion
  //   const currentMetrics = kpiRelationships[kpiId]?.metrics || [];
  //   if (currentMetrics.length <= 1) {
  //     return; // Prevent deletion of last metric
  //   }

  //   setKpiRelationships(prev => {
  //     const updated = { ...prev };
  //     if (updated[kpiId]) {
  //       updated[kpiId] = {
  //         ...updated[kpiId],
  //         metrics: updated[kpiId].metrics.filter(m => m.metric_id !== metricId)
  //       };
  //     }
  //     return updated;
  //   });
  // };

  const handleDeleteMetric = (metricId: number, kpiId: number) => {
    // Check if this is the last metric - if so, don't allow deletion
    const currentMetrics = kpiRelationships[kpiId]?.metrics.filter(m => m.kpi_id === kpiId) || [];
    if (currentMetrics.length <= 1) {
      return; // Prevent deletion of last metric
    }
    
    setKpiRelationships(prev => {
      const updated = { ...prev };
      if (updated[kpiId]) {
        updated[kpiId] = {
          ...updated[kpiId],
          metrics: updated[kpiId].metrics.filter(m => m.metric_id !== metricId)
        };
      }
      return updated;
    });
  };

  // const handleDeleteDimension = (dimensionId: number, kpiId: number) => {
  //   setKpiRelationships(prev => {
  //     const updated = { ...prev };
  //     if (updated[kpiId]) {
  //       updated[kpiId] = {
  //         ...updated[kpiId],
  //         dimensions: updated[kpiId].dimensions.filter(d => d.dimension_id !== dimensionId)
  //       };
  //     }
  //     return updated;
  //   });
  // };

  // const handleDeleteDimension = (dimensionId: number, kpiId: number) => {
  //   // Check if this is the last dimension - if so, don't allow deletion
  //   const currentDimensions = kpiRelationships[kpiId]?.dimensions || [];
  //   if (currentDimensions.length <= 1) {
  //     return; // Prevent deletion of last dimension
  //   }

  //   setKpiRelationships(prev => {
  //     const updated = { ...prev };
  //     if (updated[kpiId]) {
  //       updated[kpiId] = {
  //         ...updated[kpiId],
  //         dimensions: updated[kpiId].dimensions.filter(d => d.dimension_id !== dimensionId)
  //       };
  //     }
  //     return updated;
  //   });
  // };

  const handleDeleteDimension = (dimensionId: number, kpiId: number) => {
    // Check if this is the last dimension - if so, don't allow deletion
    const currentDimensions = kpiRelationships[kpiId]?.dimensions.filter(d => d.kpi_id === kpiId) || [];
    if (currentDimensions.length <= 1) {
      return; // Prevent deletion of last dimension
    }
    
    setKpiRelationships(prev => {
      const updated = { ...prev };
      if (updated[kpiId]) {
        updated[kpiId] = {
          ...updated[kpiId],
          dimensions: updated[kpiId].dimensions.filter(d => d.dimension_id !== dimensionId)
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
    setKpiRelationships(updatedRelationships);
  };

  if (loadingProject)
    return <div className="flex-1 p-8">Loading project...</div>;
  if (projectError)
    return <div className="flex-1 p-8 text-red-500">{projectError}</div>;
  if (!project)
    return <div className="flex-1 p-8">Project data is unavailable.</div>;

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <Link href="/xdr">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to XDR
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
              <p className="font-medium">{project.analyticsTool}</p>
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
          <div className="mt-4 flex items-center space-x-4 text-sm text-muted-foreground">
            <Badge variant="outline" className="font-medium">
              Stage: {project.stage}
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
            <Button onClick={handlePreview}>Preview</Button>
          </CardHeader>

          {/* Add error message display */}
          {selectionError && (
            <div className="px-6 pb-4">
              <div className="bg-red-50 border border-red-200 rounded-md p-3">
                <p className="text-sm text-red-700">{selectionError}</p>
              </div>
            </div>
          )}

          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-6">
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
                            handleGoalChange(goal.id, checked as boolean)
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
                                handleKpiCategoryChange(
                                  category.mapping_id,
                                  checked as boolean
                                )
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
                        return (
                          <div
                            key={metric.metric_id}
                            className={`p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <p className="text-sm font-medium">
                              {metric.metric_name}
                            </p>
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
              <div className="space-y-4">
                <h3 className="text-lg font-semibold">Dimensions</h3>
                {selectedKpis.length > 0 ? (
                  <div className="space-y-2">
                    {derivedDimensions.length > 0 ? (
                      derivedDimensions.map((dimension) => {
                        const [bg, border] =
                          getGoalColorForDimension(dimension);
                        return (
                          <div
                            key={dimension.dimension_id}
                            className={`p-3 rounded-md ${bg} ${border} border-l-4`}
                          >
                            <p className="text-sm font-medium">
                              {dimension.dimension_name}
                            </p>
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

      {/* Step 2: Preview */}
      {currentStep === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Step 2: Preview</CardTitle>
            <CardDescription>
              Review your selected goals, KPIs, metrics, and dimensions.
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
                    <div className="grid grid-cols-2 gap-10">
                      {/* Metrics Column */}
                      {/* <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Metrics:</h4>
                        {data.metrics.map(metric => (
                          <div key={metric.metric_id} className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}>
                            <div>
                              <p className="text-sm font-medium">{metric.metric_name}</p>
                              <p className="text-xs text-muted-foreground">
                                Events: {metric.events.map(e => e.name).join(', ') || 'N/A'}
                              </p>
                            </div>
                            <div className="flex space-x-1">
                                <Button
                                  variant="ghost"
                                size="sm"
                                onClick={() => handleEditMetric(metric, data.metrics, data.kpiId)}
                                >
                                <Edit className="h-3 w-3" />
                                </Button>
                              <AlertDialog>
                                <AlertDialogTrigger asChild>
                                  <Button variant="ghost" size="sm">
                                    <Trash2 className="h-3 w-3 text-red-500" />
                                  </Button>
                                </AlertDialogTrigger>
                                <AlertDialogContent>
                                  <AlertDialogHeader>
                                    <AlertDialogTitle>Delete Metric</AlertDialogTitle>
                                    <AlertDialogDescription>
                                      Are you sure you want to delete "{metric.metric_name}"? This action cannot be undone.
                                    </AlertDialogDescription>
                                  </AlertDialogHeader>
                                  <AlertDialogFooter>
                                    <AlertDialogCancel>Cancel</AlertDialogCancel>
                                    <AlertDialogAction
                                      onClick={() => handleDeleteMetric(metric.metric_id, data.kpiId)}
                                      className="bg-red-500 hover:bg-red-600"
                                    >
                                      Delete
                                    </AlertDialogAction>
                                  </AlertDialogFooter>
                                </AlertDialogContent>
                              </AlertDialog>
                            </div>
                        </div>
                      ))}
                    </div> */}

                      <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Metrics:</h4>
                        {data.metrics.length > 0 ? (
                          data.metrics.map((metric, index) => (
                            <div
                              key={`${data.kpiId}-metric-${metric.metric_id}-${index}`}
                              className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}
                            >
                              <div>
                                <p className="text-sm font-medium">
                                  {metric.metric_name}
                                </p>
                                <p className="text-xs text-muted-foreground">
                                  Events:{" "}
                                  {metric.events
                                    .map((e) => e.name)
                                    .join(", ") || "N/A"}
                                </p>
                              </div>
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
                                      disabled={data.metrics.filter(m => m.kpi_id === data.kpiId).length <= 1}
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
                            </div>
                          ))
                        ) : (
                          <p className="text-sm text-muted-foreground italic">
                            No metrics available for this KPI.
                          </p>
                        )}
                      </div>

                      {/* Dimensions Column */}
                      {/* <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Dimensions:</h4>
                        {data.dimensions.map(dimension => (
                          <div key={dimension.dimension_id} className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}>
                            <div>
                              <p className="text-sm font-medium">{dimension.dimension_name}</p>
                              <p className="text-xs text-muted-foreground">
                                eVars: {dimension.evars.map(e => e.name).join(', ') || 'N/A'}
                              </p>
                            </div>
                            <div className="flex space-x-1">
                                <Button
                                  variant="ghost"
                                size="sm"
                                onClick={() => handleEditDimension(dimension, data.dimensions, data.kpiId)}
                                >
                                <Edit className="h-3 w-3" />
                                </Button>
                              <AlertDialog>
                                <AlertDialogTrigger asChild>
                                  <Button variant="ghost" size="sm">
                                    <Trash2 className="h-3 w-3 text-red-500" />
                                  </Button>
                                </AlertDialogTrigger>
                                <AlertDialogContent>
                                  <AlertDialogHeader>
                                    <AlertDialogTitle>Delete Dimension</AlertDialogTitle>
                                    <AlertDialogDescription>
                                      Are you sure you want to delete "{dimension.dimension_name}"? This action cannot be undone.
                                    </AlertDialogDescription>
                                  </AlertDialogHeader>
                                  <AlertDialogFooter>
                                    <AlertDialogCancel>Cancel</AlertDialogCancel>
                                    <AlertDialogAction
                                      onClick={() => handleDeleteDimension(dimension.dimension_id, data.kpiId)}
                                      className="bg-red-500 hover:bg-red-600"
                                    >
                                      Delete
                                    </AlertDialogAction>
                                  </AlertDialogFooter>
                                </AlertDialogContent>
                              </AlertDialog>
                            </div>
                        </div>
                      ))}
                      </div> */}
                      <div className="space-y-2">
                        <h4 className="font-semibold mb-2">Dimensions:</h4>
                        {data.dimensions.length > 0 ? (
                          data.dimensions.map((dimension, index) => (
                            <div
                              key={`${data.kpiId}-dimension-${dimension.dimension_id}-${index}`}
                              className={`flex items-center justify-between p-2 rounded border-2 ${bg} ${border}`}
                            >
                              <div>
                                <p className="text-sm font-medium">
                                  {dimension.dimension_name}
                                </p>
                                <p className="text-xs text-muted-foreground">
                                  eVars:{" "}
                                  {dimension.evars
                                    .map((e) => e.name)
                                    .join(", ") || "N/A"}
                                </p>
                              </div>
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
                                            disabled={data.dimensions.filter(d => d.kpi_id === data.kpiId).length <= 1}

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
                                        {dimension.dimension_name}"? This action
                                        cannot be undone.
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
                            </div>
                          ))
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

      <div className="flex justify-between">
        <div className="space-x-2">
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" disabled={isResetting}>
                {isResetting ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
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

          <Button variant="outline" onClick={handleSave} disabled={isSaving}>
            {isSaving ? "Saving..." : "Save My Goal"}
          </Button>
        </div>

        <div className="space-x-2">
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
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Generating...
                  </>
                ) : (
                  <>
                    <Download className="mr-2 h-4 w-4" />
                    Download XDR
                  </>
                )}
              </Button>
              <Dialog
                open={isConfigureModalOpen}
                onOpenChange={setIsConfigureModalOpen}
              >
                <DialogTrigger asChild>
                  <Button onClick={() => setIsConfigureModalOpen(true)}>
                    Step2 - Auto-Tag
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-[900px]">
                  <DialogHeader>
                    <DialogTitle>
                      Configure Auto-Tag: {project?.name}
                    </DialogTitle>
                    <DialogDescription>
                      Configure the settings for automatically tagging your
                      project.
                    </DialogDescription>
                  </DialogHeader>
                  {project && (
                    <AutoTagConfigureForm
                      projectId={project.id}
                      onClose={() => setIsConfigureModalOpen(false)}
                    />
                  )}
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
    </div>
  );
}

function Combobox({
  options,
  value,
  onChange,
  placeholder,
  searchPlaceholder,
  usedItems = [], // Add this prop to track used items
  itemType = "item", // Add this to customize messaging
}: {
  options: { value: number; label: string }[];
  value: number | undefined;
  onChange: (value: number | undefined) => void;
  placeholder: string;
  searchPlaceholder: string;
  usedItems?: number[]; // IDs of items already in use
  itemType?: string; // "event" or "eVar"
}) {
  const [open, setOpen] = useState(false);

  const selectedLabel = options.find((option) => option.value === value)?.label;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className="w-full justify-between"
        >
          {value ? selectedLabel : placeholder}
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[--radix-popover-trigger-width] p-0">
        <Command
          filter={(value, search) => {
            if (value.toLowerCase().includes(search.toLowerCase())) return 1;
            return 0;
          }}
        >
          <CommandInput placeholder={searchPlaceholder} />
          <CommandEmpty>No item found.</CommandEmpty>
          <CommandGroup
            onWheelCapture={(e) => e.stopPropagation()}
            className="max-h-48 overflow-y-auto"
          >
            {options.map((option) => {
              const isUsed = usedItems.includes(option.value);
              const isCurrentlySelected = value === option.value;

              return (
                <CommandItem
                  key={option.value}
                  value={option.label}
                  onSelect={() => {
                    onChange(option.value === value ? undefined : option.value);
                    setOpen(false);
                  }}
                  className={cn(
                    "flex items-center justify-between",
                    isUsed && !isCurrentlySelected && "opacity-60"
                  )}
                >
                  <div className="flex items-center">
                    <Check
                      className={cn(
                        "mr-2 h-4 w-4",
                        value === option.value ? "opacity-100" : "opacity-0"
                      )}
                    />
                    {option.label}
                  </div>
                  {isUsed && !isCurrentlySelected && (
                    <Badge variant="secondary" className="ml-2 text-xs">
                      In Use
                    </Badge>
                  )}
                </CommandItem>
              );
            })}
          </CommandGroup>
        </Command>
      </PopoverContent>
    </Popover>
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
  isOpen: boolean;
  onClose: () => void;
  item: {
    type: "metric" | "dimension";
    currentItem: any;
    allItems: any[];
    kpiId: number;
  } | null;
  onSave: (updatedList: any[]) => void;
  availableEvents: AnalyticsEvent[];
  availableEVars: AnalyticsEVar[];
  allKpiRelationships: Record<number, KpiRelationshipData>;
  onGlobalUpdate: (
    updatedRelationships: Record<number, KpiRelationshipData>
  ) => void;
}) {
  const [listData, setListData] = useState<any[] | null>(null);
  const [showSwapMessage, setShowSwapMessage] = useState(false);
  const [swapMessage, setSwapMessage] = useState("");
  const [isAnimating, setIsAnimating] = useState(false);
  const [nameError, setNameError] = useState<string | null>(null);
  useEffect(() => {
    if (item) {
      setListData(JSON.parse(JSON.stringify(item.allItems)));
      setShowSwapMessage(false);
      setSwapMessage("");
      setIsAnimating(false);
    } else {
      setListData(null);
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

  const handleSave = () => {
    if (listData) {
      onSave(listData);
      onClose();
    }
  };

  useEffect(() => {
    setNameError(null);
  }, [item]);

  if (!item || !listData) return null;

  const itemToEdit = listData.find((i) =>
    item.type === "metric"
      ? i.metric_id === item.currentItem.metric_id
      : i.dimension_id === item.currentItem.dimension_id
  );

  if (!itemToEdit) return null;

  // Get currently used events and eVars from ALL KPIs (across all goal cards)
  const getUsedEvents = () => {
    const usedEvents: number[] = [];

    // Check all KPI relationships
    Object.values(allKpiRelationships).forEach((relationship) => {
      if (relationship && relationship.metrics) {
        relationship.metrics.forEach((metric) => {
          // Skip the current metric being edited
          if (metric.metric_id === itemToEdit.metric_id) return;

          if (metric.events) {
            metric.events.forEach((event: any) => {
              if (event.id) usedEvents.push(event.id);
            });
          }
        });
      }
    });

    return usedEvents;
  };

  const getUsedEVars = () => {
    const usedEVars: number[] = [];

    // Check all KPI relationships
    Object.values(allKpiRelationships).forEach((relationship) => {
      if (relationship && relationship.dimensions) {
        relationship.dimensions.forEach((dimension) => {
          // Skip the current dimension being edited
          if (dimension.dimension_id === itemToEdit.dimension_id) return;

          if (dimension.evars) {
            dimension.evars.forEach((evar: any) => {
              if (evar.id) usedEVars.push(evar.id);
            });
          }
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
    const newEvents = [...itemToEdit.events];
    const previousValueInSlot = newEvents[eventIndex].id;
    const selectedItem = availableEvents.find((ae) => ae.id === newValue);

    // Check if the new value is already used by another metric across ALL KPIs
    const usedEvents = getUsedEvents();
    const isAlreadyUsed = usedEvents.includes(newValue!);

    // Declare these variables outside the if block
    let usedByMetric: any = null;
    let usedByKpiId: number | null = null;
    let isSameKpiSwap = false;

    if (isAlreadyUsed && newValue !== previousValueInSlot) {
      // First check if it's used within the same KPI
      const sameKpiMetric = listData.find(
        (metric) =>
          metric.metric_id !== itemToEdit.metric_id &&
          metric.events?.some((e: any) => e.id === newValue)
      );

      if (sameKpiMetric) {
        // Same KPI swap
        usedByMetric = sameKpiMetric;
        isSameKpiSwap = true;
        showMessage(
          `This event is currently used by "${usedByMetric?.metric_name}" in the same goal. Selecting it will swap the assignments.`
        );
      } else {
        // Different KPI swap
        Object.entries(allKpiRelationships).forEach(([kpiId, relationship]) => {
          if (relationship && relationship.metrics) {
            relationship.metrics.forEach((metric) => {
              if (metric.metric_id !== itemToEdit.metric_id && metric.events) {
                const foundEvent = metric.events.find(
                  (e: any) => e.id === newValue
                );
                if (foundEvent) {
                  usedByMetric = metric;
                  usedByKpiId = parseInt(kpiId);
                }
              }
            });
          }
        });

        showMessage(
          `This event is currently used by "${usedByMetric?.metric_name}" in another goal. Selecting it will swap the assignments.`
        );
      }
    } else {
      setShowSwapMessage(false);
    }

    // Update current event
    newEvents[eventIndex] = {
      ...newEvents[eventIndex],
      id: selectedItem?.id,
      name: selectedItem?.name || "",
    };

    // Handle same KPI swap
    if (isSameKpiSwap && usedByMetric) {
      const updatedListData = listData.map((listItem) => {
        if (listItem.metric_id === itemToEdit.metric_id) {
          return { ...listItem, events: newEvents };
        }
        if (listItem.metric_id === usedByMetric.metric_id) {
          const previousItem = availableEvents.find(
            (ae) => ae.id === previousValueInSlot
          );
          return {
            ...listItem,
            events: listItem.events.map((e: any) =>
              e.id === newValue
                ? { ...e, id: previousItem?.id, name: previousItem?.name || "" }
                : e
            ),
          };
        }
        return listItem;
      });
      setListData(updatedListData);
    } else {
      // Update local list data for current item only
      const updatedListData = listData.map((listItem) => {
        if (listItem.metric_id === itemToEdit.metric_id) {
          return { ...listItem, events: newEvents };
        }
        return listItem;
      });
      setListData(updatedListData);
    }

    // Update global state for cross-KPI smart swap
    if (
      isAlreadyUsed &&
      newValue !== previousValueInSlot &&
      usedByKpiId &&
      !isSameKpiSwap
    ) {
      const updatedRelationships = { ...allKpiRelationships };

      // Update the current KPI's metrics
      if (
        updatedRelationships[item.kpiId] &&
        updatedRelationships[item.kpiId].metrics
      ) {
        updatedRelationships[item.kpiId].metrics = updatedRelationships[
          item.kpiId
        ].metrics.map((metric) => {
          if (metric.metric_id === itemToEdit.metric_id) {
            return { ...metric, events: newEvents };
          }
          return metric;
        });
      }

      // Update the other KPI's metrics (swap)
      if (
        updatedRelationships[usedByKpiId] &&
        updatedRelationships[usedByKpiId].metrics
      ) {
        const previousItem = availableEvents.find(
          (ae) => ae.id === previousValueInSlot
        );
        updatedRelationships[usedByKpiId].metrics = updatedRelationships[
          usedByKpiId
        ].metrics.map((metric) => {
          if (metric.events) {
            return {
              ...metric,
              events: metric.events.map((e: any) =>
                e.id === newValue
                  ? {
                      ...e,
                      id: previousItem?.id,
                      name: previousItem?.name || "",
                    }
                  : e
              ),
            };
          }
          return metric;
        });
      }

      // Call the global update function
      onGlobalUpdate(updatedRelationships);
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

    // Declare these variables outside the if block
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
        // Same KPI swap
        usedByDimension = sameKpiDimension;
        isSameKpiSwap = true;
        showMessage(
          `This eVar is currently used by "${usedByDimension?.dimension_name}" in the same goal. Selecting it will swap the assignments.`
        );
      } else {
        // Different KPI swap
        Object.entries(allKpiRelationships).forEach(([kpiId, relationship]) => {
          if (relationship && relationship.dimensions) {
            relationship.dimensions.forEach((dimension) => {
              if (
                dimension.dimension_id !== itemToEdit.dimension_id &&
                dimension.evars
              ) {
                const foundEVar = dimension.evars.find(
                  (e: any) => e.id === newValue
                );
                if (foundEVar) {
                  usedByDimension = dimension;
                  usedByKpiId = parseInt(kpiId);
                }
              }
            });
          }
        });

        showMessage(
          `This eVar is currently used by "${usedByDimension?.dimension_name}" in another goal. Selecting it will swap the assignments.`
        );
      }
    } else {
      setShowSwapMessage(false);
    }

    newEVars[evarIndex] = {
      ...newEVars[evarIndex],
      id: selectedItem?.id,
      name: selectedItem?.name || "",
    };

    // Handle same KPI swap
    if (isSameKpiSwap && usedByDimension) {
      const updatedListData = listData.map((listItem) => {
        if (listItem.dimension_id === itemToEdit.dimension_id) {
          return { ...listItem, evars: newEVars };
        }
        if (listItem.dimension_id === usedByDimension.dimension_id) {
          const previousItem = availableEVars.find(
            (av) => av.id === previousValueInSlot
          );
          return {
            ...listItem,
            evars: listItem.evars.map((e: any) =>
              e.id === newValue
                ? { ...e, id: previousItem?.id, name: previousItem?.name || "" }
                : e
            ),
          };
        }
        return listItem;
      });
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

    // Update global state for cross-KPI smart swap
    if (
      isAlreadyUsed &&
      newValue !== previousValueInSlot &&
      usedByKpiId &&
      !isSameKpiSwap
    ) {
      const updatedRelationships = { ...allKpiRelationships };

      // Update the current KPI's dimensions
      if (
        updatedRelationships[item.kpiId] &&
        updatedRelationships[item.kpiId].dimensions
      ) {
        updatedRelationships[item.kpiId].dimensions = updatedRelationships[
          item.kpiId
        ].dimensions.map((dimension) => {
          if (dimension.dimension_id === itemToEdit.dimension_id) {
            return { ...dimension, evars: newEVars };
          }
          return dimension;
        });
      }

      // Update the other KPI's dimensions (swap)
      if (
        updatedRelationships[usedByKpiId] &&
        updatedRelationships[usedByKpiId].dimensions
      ) {
        const previousItem = availableEVars.find(
          (av) => av.id === previousValueInSlot
        );
        updatedRelationships[usedByKpiId].dimensions = updatedRelationships[
          usedByKpiId
        ].dimensions.map((dimension) => {
          if (dimension.evars) {
            return {
              ...dimension,
              evars: dimension.evars.map((e: any) =>
                e.id === newValue
                  ? {
                      ...e,
                      id: previousItem?.id,
                      name: previousItem?.name || "",
                    }
                  : e
              ),
            };
          }
          return dimension;
        });
      }

      // Call the global update function
      onGlobalUpdate(updatedRelationships);
    }
  };

  const addEvent = () => {
    const updatedListData = listData.map((i) => {
      if (i.metric_id === itemToEdit.metric_id) {
        return { ...i, events: [...i.events, { id: undefined, name: "" }] };
      }
      return i;
    });
    setListData(updatedListData);
  };

  const removeEvent = (eventIndex: number) => {
    const updatedListData = listData.map((i) => {
      if (i.metric_id === itemToEdit.metric_id) {
        return {
          ...i,
          events: i.events.filter((_: any, idx: number) => idx !== eventIndex),
        };
      }
      return i;
    });
    setListData(updatedListData);
  };

  const addEVar = () => {
    const updatedListData = listData.map((i) => {
      if (i.dimension_id === itemToEdit.dimension_id) {
        return {
          ...i,
          evars: [...(i.evars || []), { id: undefined, name: "" }],
        };
      }
      return i;
    });
    setListData(updatedListData);
  };

  const removeEVar = (evarIndex: number) => {
    const updatedListData = listData.map((i) => {
      if (i.dimension_id === itemToEdit.dimension_id) {
        return {
          ...i,
          evars: i.evars.filter((_: any, idx: number) => idx !== evarIndex),
        };
      }
      return i;
    });
    setListData(updatedListData);
  };

  return (
    <Dialog
      open={isOpen}
      modal={true}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent
        className="max-w-2xl"
        onInteractOutside={(e) => e.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>
            Edit {item.type === "metric" ? "Metric" : "Dimension"}:{" "}
            {itemToEdit.metric_name || itemToEdit.dimension_name}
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
              value={itemToEdit.metric_name || itemToEdit.dimension_name || ""}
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
                  <div key={index} className="flex items-center space-x-2">
                    <div className="flex-grow">
                      <Combobox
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
                  <div key={index} className="flex items-center space-x-2">
                    <div className="flex-grow">
                      <Combobox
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
          <Button variant="outline" onClick={onClose}>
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
  projectName: string
): Blob => {
  const wb = XLSX.utils.book_new();

  // Sheet 1: XDR-Event
  const eventWorksheetData: any[][] = [
    [
      "Goal",
      "KPI Category",
      "KPI",
      "Metric",
      "Event",
      "Adobe analytics name",
      "Type",
      "Visibility",
      "Unique Event Recording",
      "Description",
    ],
  ];

  // data.forEach(kpiData => {
  //   kpiData.metrics.forEach(metric => {
  //     metric.events.forEach(event => {
  //       eventWorksheetData.push([
  //         kpiData.goalName,
  //         kpiData.kpiCategoryName,
  //         kpiData.kpiName,
  //         metric.metric_name,
  //         event.name,
  //         event.adobe_analytics_name || "",
  //         event.type || "",
  //         event.visibility || "",
  //         event.unique_event_recording || "",
  //         event.description || ""
  //       ]);
  //     });
  //   });
  // });

  data.forEach((kpiData) => {
    if (kpiData.metrics.length === 0) {
      // Add a placeholder row if no metrics
      eventWorksheetData.push([
        kpiData.goalName,
        kpiData.kpiCategoryName,
        kpiData.kpiName,
        "No metrics available",
        "",
        "",
        "",
        "",
        "",
        "",
      ]);
    } else {
      kpiData.metrics.forEach((metric) => {
        if (metric.events.length === 0) {
          // Add a placeholder row if no events
          eventWorksheetData.push([
            kpiData.goalName,
            kpiData.kpiCategoryName,
            kpiData.kpiName,
            metric.metric_name,
            "No events available",
            "",
            "",
            "",
            "",
            "",
          ]);
        } else {
          metric.events.forEach((event) => {
            eventWorksheetData.push([
              kpiData.goalName,
              kpiData.kpiCategoryName,
              kpiData.kpiName,
              metric.metric_name,
              event.name,
              event.adobe_analytics_name || "",
              event.type || "",
              event.visibility || "",
              event.unique_event_recording || "",
              event.description || "",
            ]);
          });
        }
      });
    }
  });

  const wsEvents = XLSX.utils.aoa_to_sheet(eventWorksheetData);
  wsEvents["!cols"] = [
    { wch: 30 },
    { wch: 30 },
    { wch: 30 },
    { wch: 30 }, // Goal, KPI Category, KPI, Metric
    { wch: 20 },
    { wch: 30 },
    { wch: 15 },
    { wch: 20 }, // Event, Adobe analytics name, Type, Visibility
    { wch: 25 },
    { wch: 40 }, // Unique Event Recording, Description
  ];
  XLSX.utils.book_append_sheet(wb, wsEvents, "XDR-Event");

  // Sheet 2: XDR-Evar
  const evarWorksheetData: any[][] = [
    [
      "Goal",
      "KPI Category",
      "KPI",
      "Dimension",
      "Evar",
      "Adobe Analytics Name",
      "Allocation",
      "Expiration",
      "Type",
      "Status",
      "Description",
    ],
  ];

  // data.forEach(kpiData => {
  //   kpiData.dimensions.forEach(dimension => {
  //     dimension.evars.forEach(evar => {
  //       evarWorksheetData.push([
  //         kpiData.goalName,
  //         kpiData.kpiCategoryName,
  //         kpiData.kpiName,
  //         dimension.dimension_name,
  //         evar.name,
  //         evar.adobe_analytics_name || `eVar${evar.id}`,
  //         evar.allocation || "Most Recent (Last)",
  //         evar.expiration || "Visit",
  //         evar.type || "Text String",
  //         evar.status || "Enabled",
  //         evar.description || "" // Added Description column
  //       ]);
  //     });
  //   });
  // });

  data.forEach((kpiData) => {
    if (kpiData.dimensions.length === 0) {
      // Add a placeholder row if no dimensions
      evarWorksheetData.push([
        kpiData.goalName,
        kpiData.kpiCategoryName,
        kpiData.kpiName,
        "No dimensions available",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
      ]);
    } else {
      kpiData.dimensions.forEach((dimension) => {
        if (dimension.evars.length === 0) {
          // Add a placeholder row if no evars
          evarWorksheetData.push([
            kpiData.goalName,
            kpiData.kpiCategoryName,
            kpiData.kpiName,
            dimension.dimension_name,
            "No eVars available",
            "",
            "",
            "",
            "",
            "",
            "",
          ]);
        } else {
          dimension.evars.forEach((evar) => {
            evarWorksheetData.push([
              kpiData.goalName,
              kpiData.kpiCategoryName,
              kpiData.kpiName,
              dimension.dimension_name,
              evar.name,
              evar.adobe_analytics_name || `eVar${evar.id}`,
              evar.allocation || "Most Recent (Last)",
              evar.expiration || "Visit",
              evar.type || "Text String",
              evar.status || "Enabled",
              evar.description || "",
            ]);
          });
        }
      });
    }
  });

  const wsEvars = XLSX.utils.aoa_to_sheet(evarWorksheetData);
  wsEvars["!cols"] = [
    { wch: 30 },
    { wch: 30 },
    { wch: 30 },
    { wch: 30 }, // Goal, KPI Category, KPI, Dimension
    { wch: 15 },
    { wch: 20 },
    { wch: 15 },
    { wch: 15 }, // Evar, Adobe Name, Allocation, Expiration
    { wch: 25 },
    { wch: 15 },
    { wch: 40 }, // Type, Status, Description
  ];
  XLSX.utils.book_append_sheet(wb, wsEvars, "XDR-Evar");

  const wbout = XLSX.write(wb, { bookType: "xlsx", type: "array" });
  return new Blob([wbout], { type: "application/octet-stream" });
};

const generateDatalayerDoc = async (
  data: PreviewKpiData[],
  projectName: string
): Promise<Blob> => {
  // Extract all unique metrics and their events
  const allMetrics = new Map<
    number,
    {
      id: number;
      name: string;
      events: any[];
      context: string[];
    }
  >();

  // Process the data to extract metrics and their events
  // data.forEach(kpiData => {
  //   // Extract metrics and their events
  //   kpiData.metrics.forEach(metric => {
  //     if (!allMetrics.has(metric.metric_id)) {
  //       allMetrics.set(metric.metric_id, {
  //         id: metric.metric_id,
  //         name: metric.metric_name,
  //         events: metric.events,
  //         context: [`Goal: ${kpiData.goalName}`, `KPI Category: ${kpiData.kpiCategoryName}`, `KPI: ${kpiData.kpiName}`]
  //         });
  //       }
  //     });
  //   });

  data.forEach((kpiData) => {
    // Handle case where no metrics exist
    if (kpiData.metrics.length === 0) {
      // Create a placeholder metric entry
      const placeholderKey = `placeholder_${kpiData.kpiId}`;
      allMetrics.set(parseInt(placeholderKey), {
        id: kpiData.kpiId,
        name: `${kpiData.kpiName} (No metrics available)`,
        events: [],
        context: [
          `Goal: ${kpiData.goalName}`,
          `KPI Category: ${kpiData.kpiCategoryName}`,
          `KPI: ${kpiData.kpiName}`,
        ],
      });
    } else {
      kpiData.metrics.forEach((metric) => {
        if (!allMetrics.has(metric.metric_id)) {
          allMetrics.set(metric.metric_id, {
            id: metric.metric_id,
            name: metric.metric_name,
            events: metric.events,
            context: [
              `Goal: ${kpiData.goalName}`,
              `KPI Category: ${kpiData.kpiCategoryName}`,
              `KPI: ${kpiData.kpiName}`,
            ],
          });
        }
      });
    }
  });

  // Convert to array for easier processing
  const metricsArray = Array.from(allMetrics.values());

  // Create simplified event structures based on metric names
  const gtmEvents = metricsArray.map((metric) => {
    // Create a simplified event name from the metric name
    const eventName = metric.name
      .toLowerCase()
      .replace(/[^a-z0-9]/g, "")
      .replace(/\s+/g, "")
      .substring(0, 30); // Limit length for GTM

    // Create event-specific data structure based on metric name
    // let dataLayerStructure: any = {
    //   event: eventName || `metric${metric.id}`
    // };

    // // Add event-specific data based on the metric name
    // if (metric.name.toLowerCase().includes('form loaded')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>"
    //   };
    // } else if (metric.name.toLowerCase().includes('form started')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>"
    //   };
    // } else if (metric.name.toLowerCase().includes('form completed')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>"
    //   };
    // } else if (metric.name.toLowerCase().includes('form steps completed')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>"
    //   };
    // } else if (metric.name.toLowerCase().includes('abandonment')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>",
    //     fieldAbandonment: "<Field Abandonment>"
    //   };
    // } else if (metric.name.toLowerCase().includes('form completion time')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>"
    //   };
    // } else if (metric.name.toLowerCase().includes('validation errors')) {
    //   dataLayerStructure.form = {
    //     name: "<Name>",
    //     category: "<Category>",
    //     applicationStatus: "<Application Status>",
    //     validationError: "<Validation Error>"
    //   };
    // } else if (metric.name.toLowerCase().includes('internal campaign clicks')) {
    //   dataLayerStructure.internalCampaign = {
    //     category: "<Category>"
    //   };
    // } else if (metric.name.toLowerCase().includes('searches with result')) {
    //   dataLayerStructure.searches = {
    //     withResult: "<Searches With Result With Result>",
    //     withoutResult: "<Searches With Result Without Result>"
    //   };
    //   dataLayerStructure.search = {
    //     resultClick: "<Searches With Result Result Click>"
    //   };
    // } else if (metric.name.toLowerCase().includes('searches without result')) {
    //   dataLayerStructure.searches = {
    //     withResult: "<Searches Without Result With Result>",
    //     withoutResult: "<Searches Without Result Without Result>"
    //   };
    //   dataLayerStructure.search = {
    //     resultClick: "<Searches Without Result Result Click>"
    //   };
    // } else if (metric.name.toLowerCase().includes('search result click')) {
    //   dataLayerStructure.searches = {
    //     withResult: "<Search Result Click With Result>",
    //     withoutResult: "<Search Result Click Without Result>"
    //   };
    //   dataLayerStructure.search = {
    //     resultClick: "<Search Result Click Result Click>"
    //   };
    // }

    // return {
    //   eventName: eventName || `metric${metric.id}`,
    //   originalMetricName: metric.name,
    //   metricId: metric.id,
    //   description: `Triggered when: ${metric.name}`,
    //   context: metric.context,
    //   dataLayerStructure
    // };

    // REPLACE the existing dataLayerStructure logic with this:

    // Create event-specific data structure based on metric name
    let dataLayerStructure: any = {
      event: eventName || `metric${metric.id}`,
    };

    // Add standard data layer structure based on metric name patterns
    if (metric.events.length === 0) {
      dataLayerStructure.note = "No events configured for this metric";
    } else if (metric.name.toLowerCase().includes("form loaded")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
      };
    } else if (metric.name.toLowerCase().includes("form started")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
      };
    } else if (metric.name.toLowerCase().includes("form completed")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
      };
    } else if (metric.name.toLowerCase().includes("form steps completed")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
      };
    } else if (metric.name.toLowerCase().includes("abandonment")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
        fieldAbandonment: "<Field Abandonment>",
      };
    } else if (metric.name.toLowerCase().includes("form completion time")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
      };
    } else if (metric.name.toLowerCase().includes("validation errors")) {
      dataLayerStructure.form = {
        name: "<Name>",
        category: "<Category>",
        applicationStatus: "<Application Status>",
        validationError: "<Validation Error>",
      };
    } else if (metric.name.toLowerCase().includes("internal campaign clicks")) {
      dataLayerStructure.internalCampaign = {
        category: "<Category>",
      };
    } else if (metric.name.toLowerCase().includes("searches with result")) {
      dataLayerStructure.searches = {
        withResult: "<Searches With Result With Result>",
        withoutResult: "<Searches With Result Without Result>",
      };
      dataLayerStructure.search = {
        resultClick: "<Searches With Result Result Click>",
      };
    } else if (metric.name.toLowerCase().includes("searches without result")) {
      dataLayerStructure.searches = {
        withResult: "<Searches Without Result With Result>",
        withoutResult: "<Searches Without Result Without Result>",
      };
      dataLayerStructure.search = {
        resultClick: "<Searches Without Result Result Click>",
      };
    } else if (metric.name.toLowerCase().includes("search result click")) {
      dataLayerStructure.searches = {
        withResult: "<Search Result Click With Result>",
        withoutResult: "<Search Result Click Without Result>",
      };
      dataLayerStructure.search = {
        resultClick: "<Search Result Click Result Click>",
      };
    } else {
      // Default structure for other metrics
      dataLayerStructure.data = {
        category: "<Category>",
        action: "<Action>",
        label: "<Label>",
      };
    }

    return {
      eventName: eventName || `metric${metric.id}`,
      originalMetricName: metric.name,
      metricId: metric.id,
      description: `Triggered when: ${metric.name}`,
      context: metric.context,
      dataLayerStructure,
    };
  });

  const children: (Paragraph | Table)[] = [
    new Paragraph({
      text: `Datalayer Documentation`,
      heading: HeadingLevel.TITLE,
    }),
    new Paragraph({
      text: projectName,
      heading: HeadingLevel.HEADING_1,
      spacing: { after: 200 },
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

  // Generate event sections with simplified structure
  gtmEvents.forEach((event) => {
    children.push(
      new Paragraph({
        text: event.originalMetricName,
        heading: HeadingLevel.HEADING_2,
        spacing: { before: 300, after: 150 },
      })
    );

    // Data Layer Code
    const jsonString = JSON.stringify(event.dataLayerStructure, null, 4);
    const codeText = `window.dataLayer.push(${jsonString});`;

    codeText.split("\n").forEach((line) => {
      children.push(
        new Paragraph({
          children: [new TextRun({ text: line })],
          style: "code",
        })
      );
    });

    children.push(
      new Paragraph({
        text: "",
        spacing: { after: 200 },
      })
    );
  });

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
            size: 20,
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
  projectName: string
): Promise<Blob> => {
  const techSpecSections = [
    {
      title: "1. On Form Load",
      code: [
        's.pageName = <"Form page loaded">',
        's.events = "event40";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "2. On Internal Campaign Click",
      code: [
        's.pageName = <"Internal Campaign Clicks">',
        's.events = "event20";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
        's.eVar20 = "<Internal Campaign Category>";',
      ],
    },
    {
      title: "3. On Search Keyword",
      code: [
        's.pageName = <"Search Keyword">',
        's.events = "event21";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
        's.eVar21 = "<Internal Campaign Title>";',
      ],
    },
    {
      title: "4. On Field Focus",
      code: [
        's.pageName = <"First interaction in form">',
        's.events = "event41";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "5. On Successful Form Completion",
      code: [
        's.pageName = <"User completed the form">',
        's.events = "event42";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "6. On Successful Step Form Completion",
      code: [
        's.pageName = <"Form Steps Completed">',
        's.events = "event43";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "7. On Form Abandonment",
      code: [
        's.pageName = <"Exited without completion">',
        's.events = "event44";',
        's.eVar44 = "<Field Abandonment>";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "8. On Form Completion Time",
      code: [
        's.pageName = <"Time taken for current step ">',
        's.events = "event45";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
    {
      title: "9. On Form Validation Error",
      code: [
        's.pageName = <"Error shown on field">',
        's.events = "event46";',
        's.eVar47 = "<Validation Error Name with Field Name>";',
        's.eVar41 = "<Form Name>";',
        's.eVar42 = "<Form Category>";',
        's.eVar43 = "<Application Status>";',
      ],
    },
  ];

  const children: Paragraph[] = [
    new Paragraph({
      text: `Adobe Analytics Tech Spec`,
      heading: HeadingLevel.TITLE,
    }),
    new Paragraph({
      text: projectName,
      heading: HeadingLevel.HEADING_1,
      spacing: { after: 200 },
    }),
    new Paragraph({
      text: "_".repeat(80),
      spacing: { after: 400 },
    }),
  ];

  techSpecSections.forEach((section) => {
    children.push(
      new Paragraph({
        text: section.title,
        heading: HeadingLevel.HEADING_2,
        spacing: { before: 300, after: 150 },
      })
    );
    section.code.forEach((line) => {
      children.push(
        new Paragraph({
          children: [new TextRun({ text: line })],
          style: "code",
        })
      );
    });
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

function getExportFileName(projectName: string) {
  const now = new Date();
  const pad = (n: number) => n.toString().padStart(2, "0");
  const dateStr = `${now.getFullYear()}_${pad(now.getMonth() + 1)}_${pad(
    now.getDate()
  )}_${pad(now.getHours())}_${pad(now.getMinutes())}`;
  const safeProjectName = projectName.replace(/[^a-zA-Z0-9]/g, "_");
  return `${safeProjectName}_${dateStr}`;
}
