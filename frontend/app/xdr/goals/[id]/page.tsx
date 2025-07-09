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
  updateProjectStatus,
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
  AlignmentType,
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

import { useProgress } from "@/context/progress-context";
import { ProjectsApi } from "@/lib/api/projects-api";
import { useTips } from "@/context/tips-context";
import { TipCard } from "@/components/ui/tip-card";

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

  const [isGoalSaved, setIsGoalSaved] = useState(false); // NEW STATE
  const [showStepTip, setShowStepTip] = useState(true); // Step 1 tip card state

  const { setCurrentMainStep, setCurrentSubStep } = useProgress();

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
                      datalayer_path: e.datalayer_path || [],
                      unique_event_recording: "",
                      event_scope: e.event_scope || "Global",
                      event_trigger_type: e.event_trigger_type || "Pageload",
                    })),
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
                      datalayer_path: ev.data_layer_path || [],
                    })),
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
                    })) as Property[],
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

  const handleGoalChange = (goalId: number, checked: boolean) => {
    if (!checked) {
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
    } else {
      // When checking a goal, just add it to selectedGoals
      setSelectedGoals((prev) => [...prev, goalId]);
    }
  };

  const handleKpiCategoryChange = (mappingId: number, checked: boolean) => {
    if (!checked) {
      // When unchecking a KPI category, remove all associated KPIs and their relationships

      // 1. Find the category info for this mapping
      const categoryInfo = kpiCategories.find(
        (cat) => cat.mapping_id === mappingId
      );

      if (categoryInfo) {
        console.log("Unchecking category:", categoryInfo.kpi_category_name);
        console.log("Category ID:", categoryInfo.kpi_category_id);
        console.log("Goal ID:", categoryInfo.associated_goal_id);

        // 2. Find all KPI IDs that belong to this category AND goal combination
        const kpiIdsToRemove = kpis
          .filter(
            (kpi) =>
              kpi.kpi_category_id === categoryInfo.kpi_category_id &&
              kpi.kpi_goal_id === categoryInfo.associated_goal_id
          )
          .map((kpi) => kpi.kpi_id);

        console.log("KPI IDs to remove:", kpiIdsToRemove);

        // 3. Remove from selectedKpis
        setSelectedKpis((prev) =>
          prev.filter((kpiId) => !kpiIdsToRemove.includes(kpiId))
        );

        // 4. Remove KPI relationships
        setKpiRelationships((prev) => {
          const updated = { ...prev };
          kpiIdsToRemove.forEach((kpiId) => {
            delete updated[kpiId];
          });
          return updated;
        });
      }

      // 5. Remove from selectedMappings
      setSelectedMappings((prev) => prev.filter((id) => id !== mappingId));
    } else {
      // When checking a KPI category, just add it to selectedMappings
      setSelectedMappings((prev) => [...prev, mappingId]);
    }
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
                    datalayer_path: e.datalayer_path || [], // Added datalayer_path
                    datalayer_event_name: e.datalayer_event_name,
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
                    data_layer_path: ev.datalayer_path || [], // Added datalayer_path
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
      goals: goalDetails,
    };

    console.log("Saving payload:", JSON.stringify(payload, null, 2));

    try {
      const result = await saveProjectCompleteDetailsAction(projectId, payload);
      if (result.success) {
        console.log(
          "✅ Project complete details saved, updating XDR status..."
        );

        // Update project status to indicate XDR goals are saved
        const statusResult = await updateProjectStatus(projectId, {
          xdr_status: 100,
        });
        if (statusResult.success) {
          console.log("✅ XDR status updated successfully");
        } else {
          console.error(
            "❌ Failed to update XDR status:",
            statusResult.message
          );
        }

        setIsGoalSaved(true); // ENABLE AUTO-TAG BUTTON ON SUCCESS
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

      // 4. Generate Datalayer JSON file
      const datalayerJsonData = generateDatalayerJson(data);
      const datalayerJsonBlob = new Blob(
        [JSON.stringify(datalayerJsonData, null, 2)],
        {
          type: "application/json",
        }
      );
      // zip.file(`${baseFileName}_Datalayer.json`, datalayerJsonBlob);

      // 5. Generate Excel JSON file
      const excelJsonData = generateExcelJson(data);
      const excelJsonBlob = new Blob([JSON.stringify(excelJsonData, null, 2)], {
        type: "application/json",
      });
      // zip.file(`${baseFileName}_Excel_Data.json`, excelJsonBlob);

      // 6. Update project with xrapper data
      try {
        // Wrap arrays in proper objects for backend API
        const xdrExcelJsonPayload = {
          project_title: project.name,
          goals: excelJsonData, // The array becomes the 'goals' property
        };

        const datalayerJsonPayload = {
          project_title: project.name,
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
        console.log("✅ TagXpert status updated successfully");
      } else {
        console.error(
          "❌ Failed to update TagXpert status:",
          statusResult.message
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
          "✅ Project complete details stored in session:",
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

  const handleFormSubmit = async (formData: any) => {
    try {
      // Note: submitAutoTagForm should be implemented in the AutoTagConfigureForm component
      // For now, just close the modal on success
      setCurrentMainStep("auto-tag");
      setCurrentSubStep("paste-code");

      // Close the modal
      handleCloseAutoTagModal();
    } catch (error) {
      console.error("Error submitting auto-tag form:", error);
    }
  };

  const handleFormCancel = () => {
    // Don't update progress, just close
    handleCloseAutoTagModal();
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
            <Button
              disabled={selectedKpis.length === 0}
              onClick={handlePreview}
            >
              Preview
            </Button>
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
                          data.metrics.map((metric) => (
                            <div
                              key={metric.metric_id}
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
                          data.dimensions.map((dimension) => (
                            <div
                              key={dimension.dimension_id}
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

          {/* Save My Goal button only shows in Step 2 (Preview) */}
          {currentStep === 2 && (
            <Button variant="outline" onClick={handleSave} disabled={isSaving}>
              {isSaving ? "Saving..." : "Save My Goal"}
            </Button>
          )}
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
                // onOpenChange={setIsConfigureModalOpen}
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

        if (usedByMetric) {
          showMessage(
            `This event is currently used by "${usedByMetric?.metric_name}" in another goal. Selecting it will swap the assignments.`
          );
        }
      }
    } else {
      setShowSwapMessage(false);
      setPendingGlobalUpdates(null);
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
        if (
          isSameKpiSwap &&
          usedByMetric &&
          listItem.metric_id === usedByMetric.metric_id
        ) {
          // Handle same-KPI swap locally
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
    }

    // Handle cross-KPI conflict resolution (remove duplicate from other KPI)
    if (
      isAlreadyUsed &&
      newValue !== previousValueInSlot &&
      usedByKpiId &&
      !isSameKpiSwap &&
      usedByMetric
    ) {
      const swapUpdates: Record<number, KpiRelationshipData> = {};
      if (allKpiRelationships[usedByKpiId]) {
        swapUpdates[usedByKpiId] = {
          ...allKpiRelationships[usedByKpiId],
          metrics: allKpiRelationships[usedByKpiId].metrics.map((metric) => {
            if (metric.metric_id === usedByMetric.metric_id && metric.events) {
              // Find the slot where the event is used in the other metric
              const swappedEvents = metric.events.map((e: any) => {
                if (e.id === newValue) {
                  // Swap in the previous value from the current metric
                  const prevItem = availableEvents.find(
                    (ae) => ae.id === previousValueInSlot
                  );
                  return prevItem
                    ? { ...prevItem }
                    : { ...e, id: undefined, name: "" };
                }
                return e;
              });
              return {
                ...metric,
                events: swappedEvents,
              };
            }
            return metric;
          }),
        };
      }
      setPendingGlobalUpdates(swapUpdates);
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
      setPendingGlobalUpdates(null);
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

    // Handle cross-KPI conflict resolution (remove duplicate from other KPI)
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
          dimensions: allKpiRelationships[usedByKpiId].dimensions.map(
            (dimension) => {
              if (
                dimension.dimension_id === usedByDimension.dimension_id &&
                dimension.evars
              ) {
                // Find the slot where the eVar is used in the other dimension
                const swappedEVars = dimension.evars.map((e: any) => {
                  if (e.id === newValue) {
                    // Swap in the previous value from the current dimension
                    const prevItem = availableEVars.find(
                      (av) => av.id === previousValueInSlot
                    );
                    return prevItem
                      ? { ...prevItem }
                      : { ...e, id: undefined, name: "" };
                  }
                  return e;
                });
                return {
                  ...dimension,
                  evars: swappedEVars,
                };
              }
              return dimension;
            }
          ),
        };
      }
      setPendingGlobalUpdates(swapUpdates);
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
        // if (!open) onClose();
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

// const generateSdrExcel = (
//   data: PreviewKpiData[],
//   projectName: string
// ): Blob => {
//   const wb = XLSX.utils.book_new();

//   // Sheet 1: XDR-Event
//   const eventWorksheetData: any[][] = [
//     [
//       "Goal",
//       "KPI Category",
//       "KPI",
//       "Metric",
//       "Event",
//       "Adobe analytics name",
//       "Type",
//       "Visibility",
//       "Unique Event Recording",
//       "Description",
//     ],
//   ];

//   data.forEach((kpiData) => {
//     if (!kpiData.metrics || kpiData.metrics.length === 0) {
//       // Add a placeholder row if no metrics
//       eventWorksheetData.push([
//         kpiData.goalName,
//         kpiData.kpiCategoryName,
//         kpiData.kpiName,
//         "No metrics available",
//         "",
//         "",
//         "",
//         "",
//         "",
//         "",
//       ]);
//     } else {
//       kpiData.metrics.forEach((metric) => {
//         if (!metric.events || metric.events.length === 0) {
//           // Add a placeholder row if no events
//           eventWorksheetData.push([
//             kpiData.goalName,
//             kpiData.kpiCategoryName,
//             kpiData.kpiName,
//             metric.metric_name,
//             "No events available",
//             "",
//             "",
//             "",
//             "",
//             "",
//           ]);
//         } else {
//           metric.events.forEach((event) => {
//             eventWorksheetData.push([
//               kpiData.goalName,
//               kpiData.kpiCategoryName,
//               kpiData.kpiName,
//               metric.metric_name,
//               event.name || "N/A",
//               event.adobe_analytics_name || "",
//               event.type || "",
//               event.visibility || "",
//               event.unique_event_recording || "",
//               event.description || "",
//             ]);
//           });
//         }
//       });
//     }
//   });

//   const wsEvents = XLSX.utils.aoa_to_sheet(eventWorksheetData);
//   wsEvents["!cols"] = [
//     { wch: 30 },
//     { wch: 30 },
//     { wch: 30 },
//     { wch: 30 }, // Goal, KPI Category, KPI, Metric
//     { wch: 20 },
//     { wch: 30 },
//     { wch: 15 },
//     { wch: 20 }, // Event, Adobe analytics name, Type, Visibility
//     { wch: 25 },
//     { wch: 40 }, // Unique Event Recording, Description
//   ];
//   XLSX.utils.book_append_sheet(wb, wsEvents, "XDR-Event");

//   // Sheet 2: XDR-Evar
//   const evarWorksheetData: any[][] = [
//     [
//       "Goal",
//       "KPI Category",
//       "KPI",
//       "Dimension",
//       "Evar",
//       "Adobe Analytics Name",
//       "Allocation",
//       "Expiration",
//       "Type",
//       "Status",
//       "Description",
//     ],
//   ];

//   data.forEach((kpiData) => {
//     if (kpiData.dimensions.length === 0) {
//       // Add a placeholder row if no dimensions
//       evarWorksheetData.push([
//         kpiData.goalName,
//         kpiData.kpiCategoryName,
//         kpiData.kpiName,
//         "No dimensions available",
//         "",
//         "",
//         "",
//         "",
//         "",
//         "",
//         "",
//       ]);
//     } else {
//       kpiData.dimensions.forEach((dimension) => {
//         if (dimension.evars.length === 0) {
//           // Add a placeholder row if no evars
//           evarWorksheetData.push([
//             kpiData.goalName,
//             kpiData.kpiCategoryName,
//             kpiData.kpiName,
//             dimension.dimension_name,
//             "No eVars available",
//             "",
//             "",
//             "",
//             "",
//             "",
//             "",
//           ]);
//         } else {
//           dimension.evars.forEach((evar) => {
//             evarWorksheetData.push([
//               kpiData.goalName,
//               kpiData.kpiCategoryName,
//               kpiData.kpiName,
//               dimension.dimension_name,
//               evar.name,
//               evar.adobe_analytics_name || `eVar${evar.id}`,
//               evar.allocation || "Most Recent (Last)",
//               evar.expiration || "Visit",
//               evar.type || "Text String",
//               evar.status || "Enabled",
//               evar.description || "",
//             ]);
//           });
//         }
//       });
//     }
//   });

//   const wsEvars = XLSX.utils.aoa_to_sheet(evarWorksheetData);
//   wsEvars["!cols"] = [
//     { wch: 30 },
//     { wch: 30 },
//     { wch: 30 },
//     { wch: 30 }, // Goal, KPI Category, KPI, Dimension
//     { wch: 15 },
//     { wch: 20 },
//     { wch: 15 },
//     { wch: 15 }, // Evar, Adobe Name, Allocation, Expiration
//     { wch: 25 },
//     { wch: 15 },
//     { wch: 40 }, // Type, Status, Description
//   ];
//   XLSX.utils.book_append_sheet(wb, wsEvars, "XDR-Evar");

//   const wbout = XLSX.write(wb, { bookType: "xlsx", type: "array" });
//   return new Blob([wbout], { type: "application/octet-stream" });
// };

const generateSdrExcel = (
  data: PreviewKpiData[],
  projectName: string
): Blob => {
  const wb = XLSX.utils.book_new();

  // Helper function to safely get nested properties
  const safeGet = (obj: any, path: string, defaultValue: any = "") => {
    return path.split(".").reduce((current, key) => {
      return current && current[key] !== undefined
        ? current[key]
        : defaultValue;
    }, obj);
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
    const headers = [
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

    // Process data with enhanced error handling
    data.forEach((kpiData) => {
      const goalName = kpiData.goalName || "Unknown Goal";
      const categoryName = kpiData.kpiCategoryName || "Unknown Category";
      const kpiName = kpiData.kpiName || "Unknown KPI";

      // Handle case where no metrics exist
      if (!kpiData.metrics || kpiData.metrics.length === 0) {
        eventWorksheetData.push([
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
        ]);
        return;
      }

      // Process each metric
      kpiData.metrics.forEach((metric) => {
        const metricName = metric.metric_name || "Unknown Metric";

        // Handle case where no events exist
        if (!metric.events || metric.events.length === 0) {
          eventWorksheetData.push([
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
          ]);
          return;
        }

        // Process each event
        metric.events.forEach((event) => {
          const eventName = event.name || "Unknown Event";
          const eventKey = `${goalName}-${categoryName}-${kpiName}-${metricName}-${eventName}`;

          // Avoid duplicates
          if (processedEvents.has(eventKey)) {
            return;
          }
          processedEvents.add(eventKey);

          const row = [
            goalName,
            categoryName,
            kpiName,
            metricName,
            eventName,
            safeGet(event, "adobe_analytics_name", eventName),
            safeGet(event, "type", "Custom Event"),
            safeGet(event, "visibility", "Visible"),
            safeGet(event, "unique_event_recording", "Once Per Visit"),
            getDescription(event, "event", eventName),
          ];

          eventWorksheetData.push(row);
        });
      });
    });

    // Sort data by Goal -> Category -> KPI -> Metric -> Event
    const dataRows = eventWorksheetData.slice(1);
    dataRows.sort((a, b) => {
      for (let i = 0; i < 5; i++) {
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
    ws["!cols"] = [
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
    const headers = [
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
        evarWorksheetData.push([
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
        ]);
        return;
      }

      // Process each dimension
      kpiData.dimensions.forEach((dimension) => {
        const dimensionName = dimension.dimension_name || "Unknown Dimension";

        // Handle case where no eVars exist
        if (!dimension.evars || dimension.evars.length === 0) {
          evarWorksheetData.push([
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
          ]);
          return;
        }

        // Process each eVar
        dimension.evars.forEach((evar) => {
          const evarName = evar.name || "Unknown eVar";
          const evarKey = `${goalName}-${categoryName}-${kpiName}-${dimensionName}-${evarName}`;

          // Avoid duplicates
          if (processedEVars.has(evarKey)) {
            return;
          }
          processedEVars.add(evarKey);

          const row = [
            goalName,
            categoryName,
            kpiName,
            dimensionName,
            evarName,
            safeGet(evar, "adobe_analytics_name", `eVar${evar.id || ""}`),
            safeGet(evar, "allocation", "Most Recent (Last)"),
            safeGet(evar, "expiration", "Visit"),
            safeGet(evar, "type", "Text String"),
            safeGet(evar, "status", "Enabled"),
            getDescription(evar, "evar", evarName),
          ];

          evarWorksheetData.push(row);
        });
      });
    });

    // Sort data by Goal -> Category -> KPI -> Dimension -> eVar
    const dataRows = evarWorksheetData.slice(1);
    dataRows.sort((a, b) => {
      for (let i = 0; i < 5; i++) {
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
    ws["!cols"] = [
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
    XLSX.utils.book_append_sheet(wb, eventsSheet, "XDR-Event");
    XLSX.utils.book_append_sheet(wb, evarsSheet, "XDR-Evar");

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
  projectName: string
): Promise<Blob> => {
  // Debug: Log the actual data structure
  console.log("=== DATALAYER DEBUG ===");
  console.log("Project Name:", projectName);
  console.log("Data received:", JSON.stringify(data, null, 2));
  console.log("Data length:", data.length);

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

  // FIXED: Function to get event name from datalayer_event_name or fallback to transformed metric name
  const getEventName = (metric: any, events: any[] = []): string => {
    console.log("Getting event name for metric:", metric);
    console.log("Events data:", events);

    // Method 1: Check if metric has datalayer_event_name field directly
    if (
      metric.datalayer_event_name &&
      typeof metric.datalayer_event_name === "string"
    ) {
      console.log(
        "Using metric's datalayer_event_name:",
        metric.datalayer_event_name
      );
      return metric.datalayer_event_name.trim();
    }

    // Method 2: Check if metric has events with datalayer_event_name
    if (metric.events && metric.events.length > 0) {
      const firstEvent = metric.events[0];
      if (
        firstEvent.datalayer_event_name &&
        typeof firstEvent.datalayer_event_name === "string"
      ) {
        console.log(
          "Using event's datalayer_event_name:",
          firstEvent.datalayer_event_name
        );
        return firstEvent.datalayer_event_name.trim();
      }
    }

    // Method 3: Look for the metric in the database events data by metric_name
    if (events && events.length > 0 && metric.metric_name) {
      const dbEvent = events.find(
        (e) =>
          e.tech_spec_trigger &&
          e.tech_spec_trigger
            .toLowerCase()
            .includes(metric.metric_name.toLowerCase())
      );

      if (dbEvent && dbEvent.datalayer_event_name) {
        console.log(
          "Using database event's datalayer_event_name:",
          dbEvent.datalayer_event_name
        );
        return dbEvent.datalayer_event_name.trim();
      }
    }

    // Fallback: Transform metric name to lowercase with no spaces (not camelCase)
    if (metric.metric_name && typeof metric.metric_name === "string") {
      const fallbackName = metric.metric_name
        .toLowerCase()
        .replace(/[^a-zA-Z0-9\s]/g, "")
        .replace(/\s+/g, ""); // Remove spaces but don't convert to camelCase
      console.log("Using fallback event name:", fallbackName);
      return fallbackName;
    }

    return "customEvent";
  };

  // Helper function to generate proper heading from metric name
  const generateHeading = (metricName: string, kpiName: string): string => {
    console.log("Generating heading for metric:", metricName, "KPI:", kpiName);

    if (!metricName || typeof metricName !== "string") {
      return `On ${kpiName || "Event Trigger"}`;
    }

    // Clean the metric name for display
    const cleanName = metricName.trim();
    const heading = `On ${cleanName}`;
    console.log("Generated heading:", heading);
    return heading;
  };

  // Helper function to dynamically extract context wrapper from datalayer_path
  const extractContextFromDatalayerPath = (metric: any): string => {
    // Get all datalayer paths from events
    const datalayerPaths =
      metric.events?.flatMap((event: any) => event.datalayer_path || []) || [];

    console.log("Extracting context from paths:", datalayerPaths);

    // Count context occurrences
    const contextCounts: Record<string, number> = {};

    datalayerPaths.forEach((path: string) => {
      if (typeof path === "string" && path.includes(".")) {
        const contextPart = path.split(".")[0];
        if (contextPart && contextPart.trim()) {
          contextCounts[contextPart.trim()] =
            (contextCounts[contextPart.trim()] || 0) + 1;
        }
      }
    });

    // Return the most common context
    if (Object.keys(contextCounts).length > 0) {
      const mostCommonContext = Object.entries(contextCounts).sort(
        ([, a], [, b]) => b - a
      )[0][0];
      console.log("Most common context:", mostCommonContext);
      return mostCommonContext;
    }

    return "data"; // fallback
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

  // Helper function to dynamically extract property keys from datalayer_path
  const extractPropertyKeyFromDatalayerPath = (
    dimension: any,
    metric: any
  ): string | null => {
    console.log(
      "Extracting property key for dimension:",
      dimension.dimension_name
    );

    // Get all datalayer paths from the metric's events
    const eventDatalayerPaths =
      metric.events?.flatMap((event: any) => event.datalayer_path || []) || [];

    // Get all datalayer paths from the dimension's evars
    const evarDatalayerPaths =
      dimension.evars?.flatMap((evar: any) => evar.data_layer_path || []) || [];

    // Combine all paths
    const allDatalayerPaths = [...eventDatalayerPaths, ...evarDatalayerPaths];

    console.log("All available datalayer paths:", allDatalayerPaths);

    if (allDatalayerPaths.length === 0) {
      console.log("No datalayer paths found, using dimension name as fallback");
      return (
        dimension.dimension_name?.toLowerCase().replace(/\s+/g, "") ||
        "property"
      );
    }

    // Extract all property keys from all paths
    const allPropertyKeys = allDatalayerPaths
      .filter((path) => typeof path === "string" && path.includes("."))
      .map((path) => {
        const parts = path.split(".");
        return parts[parts.length - 1]; // Get the last part (property name)
      })
      .filter((key) => key && key.trim());

    console.log("Extracted property keys:", allPropertyKeys);

    // If we have property keys, try to find the best match for this dimension
    if (allPropertyKeys.length > 0) {
      const dimensionNameLower =
        dimension.dimension_name?.toLowerCase().replace(/\s+/g, "") || "";

      // Look for exact or partial matches
      for (const propertyKey of allPropertyKeys) {
        const propertyKeyLower = propertyKey.toLowerCase().replace(/\s+/g, "");

        // Try various matching strategies
        if (
          propertyKeyLower === dimensionNameLower ||
          propertyKeyLower.includes(dimensionNameLower) ||
          dimensionNameLower.includes(propertyKeyLower) ||
          // Check for semantic matches (remove common words)
          dimensionNameLower
            .replace(/form|field|error|name|with/g, "")
            .includes(propertyKeyLower) ||
          propertyKeyLower
            .replace(/form|field|error|name|with/g, "")
            .includes(dimensionNameLower)
        ) {
          console.log(
            `Matched dimension "${dimension.dimension_name}" with property key "${propertyKey}"`
          );
          return propertyKey;
        }
      }

      // If no specific match found, return the first property key
      console.log(
        `No specific match found for "${dimension.dimension_name}", using first property key: "${allPropertyKeys[0]}"`
      );
      return allPropertyKeys[0];
    }

    // Final fallback: use dimension name
    console.log("No property keys found, using dimension name as fallback");
    return (
      dimension.dimension_name?.toLowerCase().replace(/\s+/g, "") || "property"
    );
  };

  // Helper function to build dynamic properties from dimensions
  const buildDynamicProperties = (
    dimensions: any[],
    metric: any
  ): Record<string, string> => {
    console.log(
      "Building properties from dimensions for metric:",
      metric.metric_name
    );

    const properties: Record<string, string> = {};

    if (!dimensions || dimensions.length === 0) {
      console.log("No dimensions found, returning empty properties");
      return properties;
    }

    // Get the datalayer paths specifically for this metric
    const metricDatalayerPaths =
      metric.events?.flatMap((event: any) => event.datalayer_path || []) || [];
    console.log("Metric datalayer paths:", metricDatalayerPaths);

    // Extract property keys that are available for this specific metric
    const availablePropertyKeys: string[] = [];
    metricDatalayerPaths.forEach((path: string) => {
      if (typeof path === "string" && path.includes(".")) {
        const propertyKey = path.split(".")[1]; // Get the property part (after context)
        if (propertyKey) {
          availablePropertyKeys.push(propertyKey);
        }
      }
    });

    console.log(
      "Available property keys for this metric:",
      availablePropertyKeys
    );

    // For each available property key, assign it to the corresponding dimension
    availablePropertyKeys.forEach((propertyKey, index) => {
      // Simply use the dimension at the same index, or find any available dimension
      const dimension = dimensions[index] || dimensions[0];

      if (dimension) {
        const propertyValue = `<${dimension.dimension_name}>`;
        console.log(`Property: ${propertyKey} = ${propertyValue}`);
        properties[propertyKey] = propertyValue;
      }
    });

    console.log("Final properties for metric:", properties);
    return properties;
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
      const eventName = getEventName(metric);
      const heading = generateHeading(metric.metric_name, kpiData.kpiName);
      const eventKey = `${kpiData.kpiId}-${metric.metric_id}-${eventName}`;

      console.log("Event details:", { eventName, heading, eventKey });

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
      const dynamicProperties = buildDynamicProperties(
        kpiData.dimensions || [],
        metric
      );

      // Detect context wrapper dynamically
      const contextWrapper = detectContextWrapper(
        kpiData.dimensions || [],
        metric.metric_name,
        kpiData.kpiCategoryName,
        metric
      );

      // Build the datalayer object dynamically
      const dataLayerObj: any = {
        event: eventName, // FIXED: Now uses the actual datalayer_event_name
      };

      console.log("Context wrapper:", contextWrapper);
      console.log("Dynamic properties:", dynamicProperties);

      const shouldFlattenContext = (
        contextWrapper: string,
        properties: Record<string, string>
      ): boolean => {
        // If there's only one property and it's a simple key like "keyword", flatten it
        const propertyKeys = Object.keys(properties);
        if (propertyKeys.length === 1) {
          const singleKey = propertyKeys[0];
          // Common single-property contexts that should be flattened
          const flattenableKeys = [
            "keyword",
            "query",
            "term",
            "value",
            "result",
          ];
          return flattenableKeys.includes(singleKey.toLowerCase());
        }
        return false;
      };

      // Add properties with dynamic wrapper or directly
      if (Object.keys(dynamicProperties).length > 0) {
        // Check if we should flatten the context for single properties
        if (shouldFlattenContext(contextWrapper, dynamicProperties)) {
          // Add properties directly to the main object
          Object.assign(dataLayerObj, dynamicProperties);
          console.log("Flattened properties directly to main object");
        } else if (contextWrapper && contextWrapper !== "data") {
          // Use the actual context wrapper from datalayer_path
          dataLayerObj[contextWrapper] = dynamicProperties;
          console.log(
            `Added properties under context wrapper: ${contextWrapper}`
          );
        } else {
          // Add properties directly to the main object
          Object.assign(dataLayerObj, dynamicProperties);
          console.log("Added properties directly to main object");
        }
      }

      console.log("Final datalayer object:", dataLayerObj);

      // Generate properly formatted JSON code
      const jsonString = JSON.stringify(dataLayerObj, null, 2);
      const codeText = `adobeDataLayer(${jsonString});`;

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
  projectName: string
): Promise<Blob> => {
  const children: Paragraph[] = [
    new Paragraph({
      text: `Adobe Analytics Tech Spec`,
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
    // children.push(
    //   new Paragraph({
    //     text: `${idx + 1}. ${kpiData.kpiName}`,
    //     heading: HeadingLevel.HEADING_2,
    //     spacing: { before: 300, after: 150 },
    //   })
    // );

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

        // Output all events for this metric
        if (metric.events && metric.events.length > 0) {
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
          // Fallback if no events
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

        // Output all eVars for this metric's dimensions
        if (kpiData.dimensions && kpiData.dimensions.length > 0) {
          console.log("DIMENSIONS DATA---->", kpiData.dimensions);
          kpiData.dimensions.forEach((dimension) => {
            if (dimension.evars && dimension.evars.length > 0) {
              dimension.evars.forEach((evar) => {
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

    // Dimensions section (if you want separate dimension sections)
    if (kpiData.dimensions && kpiData.dimensions.length > 0) {
      children.push(
        new Paragraph({
          text: `${idx + 1}.${
            (kpiData.metrics?.length || 0) + 1
          } Dimensions & Context`,
          heading: HeadingLevel.HEADING_3,
          spacing: { before: 200, after: 100 },
        })
      );

      kpiData.dimensions.forEach((dimension) => {
        children.push(
          new Paragraph({
            children: [
              new TextRun({
                text: `${dimension.dimension_name}`,
                font: "Courier New",
                size: 20,
                italics: true,
              }),
            ],
            spacing: { after: 50 },
          })
        );

        // Add eVars for this dimension
        if (dimension.evars && dimension.evars.length > 0) {
          dimension.evars.forEach((evar) => {
            children.push(
              new Paragraph({
                children: [
                  new TextRun({
                    text: `s.${evar.name} = "<${dimension.dimension_name}>";`,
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

      // Add blank line after dimensions section
      children.push(
        new Paragraph({
          text: "",
          spacing: { after: 200 },
        })
      );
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

  // Helper function to convert metric name to camelCase event name
  const toCamelCase = (str: string): string => {
    if (!str || typeof str !== "string") return "customEvent";
    return str
      .toLowerCase()
      .replace(/[^a-zA-Z0-9\s]/g, "")
      .replace(/\s+(.)/g, (_, char) => char.toUpperCase())
      .replace(/^\w/, (char) => char.toLowerCase());
  };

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
          if (contextPart && contextPart.trim()) {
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
        metric.events && metric.events.length > 0 ? metric.events[0] : null;
      const eventName =
        firstEventForDatalayer && firstEventForDatalayer.datalayer_event_name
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

      // Process each dimension for this metric
      if (kpiData.dimensions && kpiData.dimensions.length > 0) {
        kpiData.dimensions.forEach((dimension) => {
          if (!dimension.dimension_name) return;

          const itemKey = `${kpiData.kpiId}-${metric.metric_id}-${dimension.dimension_id}`;
          if (processedItems.has(itemKey)) return;
          processedItems.add(itemKey);

          // Get event info - use the actual name from database, not just ID
          const firstEvent =
            metric.events && metric.events.length > 0 ? metric.events[0] : null;
          const eventCode = firstEvent ? firstEvent.name : "";

          // Get datalayer event name from database, fallback to generated camelCase
          const eventName =
            firstEvent && firstEvent.datalayer_event_name
              ? firstEvent.datalayer_event_name
              : metric.metric_name
                  .toLowerCase()
                  .replace(/[^a-zA-Z0-9\s]/g, "")
                  .replace(/\s+(.)/g, (_, char) => char.toUpperCase())
                  .replace(/^\w/, (char) => char.toLowerCase());

          // Get eVar info - use the actual name from database, not just ID
          const firstEVar =
            dimension.evars && dimension.evars.length > 0
              ? dimension.evars[0]
              : null;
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
      } else {
        // Handle metrics without dimensions
        const itemKey = `${kpiData.kpiId}-${metric.metric_id}-no-dimension`;
        if (!processedItems.has(itemKey)) {
          processedItems.add(itemKey);

          const firstEvent =
            metric.events && metric.events.length > 0 ? metric.events[0] : null;
          const eventCode = firstEvent ? firstEvent.name : "";

          const eventName =
            firstEvent && firstEvent.datalayer_event_name
              ? firstEvent.datalayer_event_name
              : metric.metric_name
                  .toLowerCase()
                  .replace(/[^a-zA-Z0-9\s]/g, "")
                  .replace(/\s+(.)/g, (_, char) => char.toUpperCase())
                  .replace(/^\w/, (char) => char.toLowerCase());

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
