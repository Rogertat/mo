"use client";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
// Import icons individually for better tree-shaking
import { Tag, Target, Trash2, CheckCircle, Globe, Sparkles } from "lucide-react";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogFooter
} from "@/components/ui/dialog";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import React, { useEffect, useState, useMemo, useCallback, useRef, Suspense } from "react";
import {
  getProjects,
  getProjectById,
  type ProjectStage,
  type ProjectStatus,
  getDashboardCounts,
  getDeployStatusConfigurationsCount,
  getXrapperValidatedProjectsCount,
  getAutotagStats,
  getIndustries,
} from "@/app/actions";
import { ProjectsApi } from "@/lib/api/projects-api";
import { useTips } from "@/context/tips-context";
import { useToast } from "@/components/ui/use-toast";
import { deferToIdle, deferNonCritical } from "@/lib/performance-utils";
import { DashboardSectionDivider } from "@/components/dashboard-section-divider";
import { getStoredUserFirstName } from "@/lib/dashboard-ui";
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog";
import { UrlListAuditDialog } from "@/components/url-list-audit-dialog";
import { AuditApiService, resolveDiscoveryModeForApi } from "@/lib/audit-api";
import { getDetectedTools } from "@/lib/quick-scan-detected-tools";
import { resolveReAuditDialogTypesFromProject, inferAuditTypeFromProjectTool } from "@/lib/audit-reaudit-dialog-types";
import {
  persistProjectSelectedTool,
  resolveProjectAnalyticsToolFromSelection,
} from "@/lib/project-analytics-tool";
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog";
import { useDiagnoseProjectRollback } from "@/hooks/use-diagnose-project-rollback";
import { saveActiveAuditSession } from "@/lib/active-audit-session";
import { ApiError } from "@/lib/api-config";
import {
  canAuditAnySite,
  getStoredUserRole,
  isAdminRole,
  isViewerRole,
} from "@/lib/user-roles";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";

const CreateProjectForm = React.lazy(() => import("@/components/create-project-form").then((mod) => ({ default: mod.CreateProjectForm })));
const WelcomeCard = React.lazy(() => import("@/components/welcome-card").then((mod) => ({ default: mod.WelcomeCard })));
const RecentProjectsSummary = React.lazy(() =>
  import("@/components/recent-projects-summary").then((mod) => ({
    default: mod?.RecentProjectsSummary || mod?.default || (() => <div className="p-4 text-center text-muted-foreground">Failed to load.</div>),
  }))
);
const RecentAuditResults = React.lazy(() =>
  import("@/components/recent-audit-results").then((mod) => ({ default: mod.RecentAuditResults }))
);
const TipCard = React.lazy(() => import("@/components/ui/tip-card").then((mod) => ({ default: mod.TipCard })));

const LoadingFallback = () => <div className="p-4 text-center text-muted-foreground"><div className="animate-pulse space-y-4"><div className="h-4 bg-gray-200 rounded w-32 mx-auto" /><div className="h-32 bg-gray-200 rounded" /></div></div>;

interface Project {
  id: number;
  name: string;
  platform: string;
  domain: string;
  analyticsTool: string;
  detectedTools?: string;
  stage: ProjectStage;
  status: ProjectStatus;
  createdDate: string;
  description?: string;
  industry?: string;
  environment?: string;
  // Goal Definition
  goals?: {
    name: string;
    kpiCategory: string;
    kpis: string[];
    metrics: string[];
    dimensions: string[];
  }[];
  // Tag Configuration
  tagConfig?: {
    propertyName?: string; // Changed from propertyName
    reportSuiteName1?: string; // New field
    reportSuiteName2?: string; // New field
    dataLayerName?: string;
  };
  // Validation Results
  validationResults?: {
    overallStatus: ProjectStatus;
    logCount: number;
    errorLogs: string[];
    breakdown: {
      expected: number;
      actual: number;
      tag: string;
    }[];
  };
}

const displayAnalyticsToolLabel = (toolRaw: unknown): string => {
  const tool = String(toolRaw ?? "").trim();
  const lower = tool.toLowerCase();
  if (
    lower === "adobe experience platform web sdk" ||
    lower.includes("experience platform web sdk") ||
    lower.includes("aep web sdk") ||
    lower === "adobe web sdk"
  ) {
    return "AEP";
  }
  return tool;
};

const getStatusColor = (status: ProjectStatus) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800";
    case "In Progress":
      return "bg-blue-100 text-blue-800";
    case "Warning":
      return "bg-yellow-100 text-yellow-800";
    case "Issue":
      return "bg-red-100 text-red-800";
    default:
      return "bg-gray-100 text-gray-800";
  }
};

const getStageColor = (stage: ProjectStage) => {
  switch (stage) {
    case "Complete":
      return "bg-green-100 text-green-800";
    case "Deploy":
      return "bg-teal-100 text-teal-800";
    case "Validate":
      return "bg-purple-100 text-purple-800";
    case "Design":
      return "bg-orange-100 text-orange-800";
    default:
      return "bg-gray-100 text-gray-800";
  }
};

export default function Dashboard() {
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [isProjectsLoading, setIsProjectsLoading] = useState(true);
  const [isDetailsModalOpen, setIsDetailsModalOpen] = useState(false);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);
  const [projectToDelete, setProjectToDelete] = useState<number | null>(null);
  const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);

  const [isWelcomeModalOpen, setIsWelcomeModalOpen] = useState(false);

  const [dashboardCounts, setDashboardCounts] = useState({
    total_websites: 0,
    total_projects: 0,
    total_goals: 0,
  });
  const [isProjectCountsLoading, setIsProjectCountsLoading] = useState(true);
  const [isValidatedCountLoading, setIsValidatedCountLoading] = useState(true);
  const [isDeployCountLoading, setIsDeployCountLoading] = useState(true);

  const [configurationsCount, setConfigurationsCount] = useState(0);
  const [validatedCount, setValidatedCount] = useState(0);
  const [deployCount, setDeployCount] = useState(0);

  const navigate = useNavigate();
  
  const [domainUrl, setDomainUrl] = useState("");
  const [createdProject, setCreatedProject] = useState<{ id: number; name: string; url: string; analyticsTool?: string; detectedTools?: string } | null>(null);
  const [selectedAnalyticsType, setSelectedAnalyticsType] = useState<"adobe_analytics" | "aep_websdk">("adobe_analytics");
  const [detectedAuditType, setDetectedAuditType] = useState<"adobe_launch" | "aep_websdk" | "gtm">("adobe_launch");
  const [scanResults, setScanResults] = useState<any>(null);
  const [isCreatingProject, setIsCreatingProject] = useState(false);
  const [industries, setIndustries] = useState<{ id: number; name: string }[]>([]);
  const [isAnalyzingIndustry, setIsAnalyzingIndustry] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [scanProgress, setScanProgress] = useState(0);
  const [currentActivity, setCurrentActivity] = useState("");
  const scanPollCancelledRef = useRef(false);
  const scanPollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [showAuditDepthDialog, setShowAuditDepthDialog] = useState(false);
  const [showUrlListAuditDialog, setShowUrlListAuditDialog] = useState(false);
  const [urlListFromWizard, setUrlListFromWizard] = useState(false);
  const [pendingWizardInfra, setPendingWizardInfra] = useState(true);
  const [diagnosisInteractionScope, setDiagnosisInteractionScope] = useState<string[]>([]);
  const [isAdminUser, setIsAdminUser] = useState(false);
  const [userRole, setUserRole] = useState("");
  const canAuditAnySiteUser = canAuditAnySite(userRole);

  useEffect(() => {
    if (domainUrl.trim()) return;
    const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!rawUser) return;
    try {
      const parsed = JSON.parse(rawUser) as { allowed_domain?: string; role?: string };
      const role = getStoredUserRole() || String(parsed?.role || "").trim().toLowerCase();
      if (!isViewerRole(role)) return;
      const allowedDomain = String(parsed?.allowed_domain || "").trim();
      if (allowedDomain) {
        setDomainUrl(allowedDomain);
      }
    } catch {
      // Ignore bad storage payloads and keep manual entry behavior.
    }
  }, [domainUrl]);

  const clearScanPoll = useCallback(() => {
    scanPollCancelledRef.current = true;
    if (scanPollTimeoutRef.current) {
      clearTimeout(scanPollTimeoutRef.current);
      scanPollTimeoutRef.current = null;
    }
  }, []);

  const scheduleScanPoll = useCallback((fn: () => void, delay: number) => {
    if (scanPollTimeoutRef.current) {
      clearTimeout(scanPollTimeoutRef.current);
    }
    scanPollTimeoutRef.current = setTimeout(fn, delay);
  }, []);

  useEffect(() => () => clearScanPoll(), [clearScanPoll]);
  
  // Form schema for project creation
  const projectFormSchema = z.object({
    projectName: z.string()
      .min(3, "Project name must be at least 3 characters")
      .max(100, "Project name must be less than 100 characters")
      .regex(/^[a-zA-Z0-9\s]+$/, "Project name can only contain letters, numbers, and spaces")
      .refine((val) => !/^(\s+|\s+)$/.test(val), "Project name cannot start or end with spaces"),
    industry: z.string().min(1, "Please select an industry"),
    industryId: z.number().optional(),
  });

  type ProjectFormValues = z.infer<typeof projectFormSchema>;

  // Form for project creation
  const projectForm = useForm<ProjectFormValues>({
    resolver: zodResolver(projectFormSchema),
    mode: "onBlur",
    defaultValues: {
      projectName: "",
      industry: "",
      industryId: undefined,
    },
  });

  // Critical: Fetch projects immediately (needed for main content)
  useEffect(() => {
    const fetchProjects = async () => {
      try {
        const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user");
        let ownerFilter: string | undefined;
        if (rawUser) {
          try {
            const parsed = JSON.parse(rawUser) as { role?: string; email?: string };
            const role = getStoredUserRole() || String(parsed?.role || "").toLowerCase();
            setUserRole(role);
            setIsAdminUser(isAdminRole(role));
            if (!isAdminRole(role) && parsed?.email) {
              ownerFilter = parsed.email;
            }
          } catch {
            // If user parsing fails, fall back to unfiltered call.
          }
        }

        const fetchedProjects = await getProjects(ownerFilter);
        setProjects(fetchedProjects);
      } finally {
        setIsProjectsLoading(false);
      }
    };
    fetchProjects();
  }, []);

  // Non-critical: Defer dashboard counts (can load after initial render)
  useEffect(() => {
    const fetchCounts = async () => {
      try {
        const counts = await getDashboardCounts();
        setDashboardCounts(counts);
        console.log("Dashboard Counts API response:", counts);
      } finally {
        setIsProjectCountsLoading(false);
      }
    };
    // Defer to idle to avoid blocking main thread
    deferToIdle(fetchCounts);
  }, []);

  // Non-critical: Defer configurations count (can load after initial render)
  useEffect(() => {
    const fetchConfigurationsCount = async () => {
      const count = await getDeployStatusConfigurationsCount();
      setConfigurationsCount(count);
      console.log("Deploy Status Configurations Count:", count);
    };
    // Defer to idle to avoid blocking main thread
    deferToIdle(fetchConfigurationsCount);
  }, []);

  // Non-critical: Defer validated projects count (can load after initial render)
  useEffect(() => {
    const fetchValidatedCount = async () => {
      try {
        const { validated_projects_count } = await getXrapperValidatedProjectsCount();
        setValidatedCount(validated_projects_count ?? 0);
        console.log("Validated Projects Count:", validated_projects_count);
      } finally {
        setIsValidatedCountLoading(false);
      }
    };
    // Defer to idle to avoid blocking main thread
    deferToIdle(fetchValidatedCount);
  }, []);

  // Non-critical: Defer deploy count (can load after initial render)
  useEffect(() => {
    const fetchDeployCount = async () => {
      try {
        const stats = await getAutotagStats();
        setDeployCount(stats.successful_integrations || 0);
        console.log("Deploy Count:", stats.successful_integrations);
      } catch (error) {
        console.error("Error fetching deploy count:", error);
        setDeployCount(0);
      } finally {
        setIsDeployCountLoading(false);
      }
    };
    // Defer to idle to avoid blocking main thread
    deferToIdle(fetchDeployCount);
  }, []);

  // Non-critical: Welcome modal can be deferred
  useEffect(() => {
    // Check localStorage - if already shown, don't show again
    const hasSeenWelcomeBefore = localStorage.getItem("xelera:welcome_shown");

    if (!hasSeenWelcomeBefore) {
      // Defer welcome modal to avoid blocking initial render
      deferNonCritical(() => {
        setIsWelcomeModalOpen(true);
      }, 3000); // Open after 3 seconds (deferred)
    }
  }, []); // Run only once on component mount

  useEffect(() => {
    // Use pagehide instead of beforeunload to allow bfcache
    // This doesn't block back/forward cache restoration
    const handlePageHide = () => {
      // Only clear if it's a real navigation, not bfcache
      if (document.visibilityState === 'hidden') {
        localStorage.removeItem("xelera:welcome_shown");
      }
    };

    window.addEventListener("pagehide", handlePageHide);

    return () => {
      window.removeEventListener("pagehide", handlePageHide);
    };
  }, []);

  const { enableTips } = useTips();
  const { toast } = useToast();
  const {
    beginFlow: beginDiagnoseFlow,
    clearFlow: clearDiagnoseFlow,
    markDuplicateBlocked: markDiagnoseDuplicateBlocked,
    clearDuplicateBlocked: clearDiagnoseDuplicateBlocked,
    setDepthDialogOpen,
    handleDuplicateAcknowledge,
    handleDepthDialogClose,
  } = useDiagnoseProjectRollback({
    onRolledBack: (projectId) => {
      setCreatedProject(null);
      setScanResults(null);
      setProjects((prev) => prev.filter((p) => p.id !== projectId));
    },
  });
  const { handleConflict: baseHandleConflict, dialog: duplicateProjectDialog } =
    useDuplicateProjectToolDialog({
      onAcknowledge: handleDuplicateAcknowledge,
    });
  const handleDiagnoseConflict = useCallback(
    (error: unknown) => {
      const handled = baseHandleConflict(error);
      if (handled) markDiagnoseDuplicateBlocked();
      return handled;
    },
    [baseHandleConflict, markDiagnoseDuplicateBlocked]
  );

  useEffect(() => {
    setDepthDialogOpen(showAuditDepthDialog);
  }, [showAuditDepthDialog, setDepthDialogOpen]);

  // Fetch industries on mount
  useEffect(() => {
    const fetchIndustries = async () => {
      try {
        const fetchedIndustries = await getIndustries();
        setIndustries(fetchedIndustries || []);
      } catch (error) {
        console.error("Failed to fetch industries:", error);
        toast({
          title: "Error",
          description: "Failed to load industries. Please refresh the page.",
          variant: "destructive",
        });
      }
    };
    fetchIndustries();
  }, []);

  // Generate suggested project name from domain
  const generateProjectName = (url: string): string => {
    try {
      // Remove protocol and www
      let domain = url.replace(/^https?:\/\//, '').replace(/^www\./, '');
      // Remove path and query
      domain = domain.split('/')[0];
      // Remove port
      domain = domain.split(':')[0];
      // Capitalize first letter of each part
      const parts = domain.split('.');
      const mainPart = parts[0] || domain;
      return mainPart.charAt(0).toUpperCase() + mainPart.slice(1);
    } catch {
      return "New";
    }
  };

  // Suggest industry based on domain keywords
  const suggestIndustryFromDomain = async (url: string): Promise<{ id: number; name: string } | null> => {
    if (!url || industries.length === 0) return null;

    try {
      setIsAnalyzingIndustry(true);
      
      // Extract domain from URL
      let domain = url.replace(/^https?:\/\//, '').replace(/^www\./, '');
      domain = domain.split('/')[0].split(':')[0].toLowerCase();
      
      // Keyword mapping for industries
      const industryKeywords: Record<string, string[]> = {
        'Banking': ['bank', 'banking', 'financial', 'finance', 'credit', 'loan', 'mortgage', 'investment', 'wealth', 'capital', 'trading', 'broker', 'insurance', 'hlb'],
        'E-commerce': ['shop', 'store', 'buy', 'cart', 'checkout', 'product', 'sale', 'retail', 'merchant', 'marketplace', 'ecommerce', 'e-commerce'],
        'Healthcare': ['health', 'medical', 'hospital', 'clinic', 'pharmacy', 'doctor', 'patient', 'care', 'wellness', 'therapy'],
        'Education': ['school', 'university', 'college', 'education', 'learn', 'course', 'student', 'academy', 'training'],
        'Technology': ['tech', 'software', 'app', 'digital', 'cloud', 'data', 'ai', 'it', 'developer', 'code', 'cyber', 'security', 'secure', 'network', 'internet', 'connect', 'connectivity', 'broadband', 'telecom', 'fiber', 'fibre', 'mssp', 'viewqwest', 'qwest'],
        'Retail': ['retail', 'shop', 'store', 'boutique', 'outlet', 'mall'],
        'Travel': ['travel', 'hotel', 'flight', 'trip', 'vacation', 'booking', 'resort', 'tour'],
        'Food & Beverage': ['food', 'restaurant', 'cafe', 'dining', 'beverage', 'bar', 'kitchen'],
        'Real Estate': ['real estate', 'property', 'home', 'house', 'apartment', 'rent', 'lease'],
        'Entertainment': ['entertainment', 'movie', 'music', 'game', 'sport', 'event', 'ticket'],
      };

      // Find matching industry
      for (const [industryName, keywords] of Object.entries(industryKeywords)) {
        const matchedKeyword = keywords.find(keyword => domain.includes(keyword));
        if (matchedKeyword) {
          const industry = industries.find(ind => 
            ind.name.toLowerCase() === industryName.toLowerCase()
          );
          if (industry) {
            return industry;
          }
        }
      }

      // If no direct match, try to fetch website content for better analysis
      // This is a fallback - you could enhance this with an API call to fetch page content
      return null;
    } catch (error) {
      console.error("Error suggesting industry:", error);
      return null;
    } finally {
      setIsAnalyzingIndustry(false);
    }
  };

  // Handle Start Smart Scan button click (Step 1 -> Step 2, auto-creates project)
  const handleStartSmartScan = async () => {
    const url = domainUrl.trim();
    if (!url) {
      toast({
        title: "Error",
        description: "Please enter a domain URL",
        variant: "destructive",
      });
      return;
    }

    // Clear previous scan results when starting a new scan
    setScanResults(null);
    setIsCreatingProject(true);
    console.info("[diagnose] Starting smart scan for URL:", url);
    try {
      // Generate suggested project name
      const suggestedName = generateProjectName(url);
      
      // Suggest and auto-select industry based on domain keywords
      const suggestedIndustry = await suggestIndustryFromDomain(url);
      
      // Use detected industry or safely fall back to "Other" before using the first available option.
      const fallbackIndustry =
        industries.find((industry) => industry.name.toLowerCase() === "other") || industries[0];
      const industryName = suggestedIndustry?.name || fallbackIndustry?.name || "";
      const industryId = suggestedIndustry?.id || fallbackIndustry?.id;

      if (!industryName || !industryId) {
        toast({
          title: "Error",
          description: "No industries available. Please refresh the page.",
          variant: "destructive",
        });
        setIsCreatingProject(false);
        return;
      }

      const project = await ProjectsApi.createProject({
        projectName: suggestedName,
        platform: "Web",
        prodUrl: url,
        industry: industryName,
        industryId: industryId,
      });
      console.info("[diagnose] Project created:", {
        projectId: project.id,
        domain: project.project_domain_url || url,
      });

      setCreatedProject({
        id: project.id,
        name: project.name ?? project.project_name ?? suggestedName,
        url: project.project_domain_url || url,
        // Do not default analytics tool while detection is in progress.
        // It will be persisted after scan completes (or user selects tool if multiple detected).
        analyticsTool: project.project_analytics_tool,
        detectedTools: project.project_detected_tools,
      });
      beginDiagnoseFlow(project.id);

      // Refresh list in background — do not block diagnose on slow remote DB
      void refreshProjectsList().catch(() => {});

      // Start scanning immediately
      setIsScanning(true);
      setScanProgress(0);
      setCurrentActivity("Initializing...");
      
      // Start the scan
      startSmartScan(project.id, project.project_domain_url || url);
    } catch (error: any) {
      console.error("[diagnose] Failed to create project:", error);
      toast({
        title: "Error",
        description: error?.message || "Failed to create project. Please try again.",
        variant: "destructive",
      });
      setIsCreatingProject(false);
    }
  };

  // Start smart scan and track progress
  const startSmartScan = async (projectId: number, url: string) => {
    try {
      clearScanPoll();
      scanPollCancelledRef.current = false;

      const { AuditApiService } = await import("@/lib/audit-api");
      
      // Ensure URL has protocol
      let scanUrl = url.trim();
      if (!scanUrl.startsWith('http://') && !scanUrl.startsWith('https://')) {
        scanUrl = `https://${scanUrl}`;
      }
      
      // Start the quick scan
      const scanResponse = await AuditApiService.quickAnalyticsScan({
        project_id: projectId,
        url: scanUrl,
      });

      if (!scanResponse.scan_session_id) {
        throw new Error("Failed to start scan: No session ID returned");
      }

      // Poll for progress
      const maxDuration = 5 * 60 * 1000; // 5 minutes
      const startTime = Date.now();
      const interval = 500; // 500ms

      const poll = async () => {
        if (scanPollCancelledRef.current) return;

        try {
          const status = await AuditApiService.getQuickScanStatus(
            scanResponse.scan_session_id
          );

          if (scanPollCancelledRef.current) return;

          setScanProgress(status.progress_percentage || 0);
          setCurrentActivity(status.current_activity || "Scanning...");

          if (status.status === "COMPLETED") {
            if (scanPollCancelledRef.current) return;

            setIsScanning(false);
            setScanProgress(100);
            setCurrentActivity("Scan complete");
            
            // Get final results
            const results = await AuditApiService.getQuickScanResults(
              scanResponse.scan_session_id
            );

            if (scanPollCancelledRef.current) return;
            
            setScanResults(results);
            persistDetectedAuditTypes(projectId, results);

            const detectedTools = getDetectedTools(results);
            const hasAnyAnalytics = detectedTools.count > 0;
            console.info("[diagnose] Quick scan completed:", {
              projectId,
              url: scanUrl,
              detectedToolCount: detectedTools.count,
              detectedTools: detectedTools.tools.map((t) => t.value),
              raw: {
                gtm: results?.gtm_detected,
                ga: results?.ga_detected,
                launch: results?.launch_container_detected,
                websdk: results?.websdk_detected,
                tealium: results?.tealium_detected,
                beacons: results?.beacon_count,
              },
            });
            const isWebSdk = !!results?.websdk_detected;
            const hasAdobe = !!results?.adobe_beacons_detected || !!results?.launch_container_detected;
            const resolvedDetectedTools = detectedTools.count > 0
              ? detectedTools.tools.map((tool) => tool.value).join(", ")
              : "No analytics implemented";
            // Multiple stacks: user picks tool in audit wizard; persist detected list now.
            if (detectedTools.count > 1) {
              try {
                await ProjectsApi.updateProject(projectId, {
                  detectedTools: resolvedDetectedTools,
                });
              } catch (toolUpdateError) {
                console.warn("Failed to persist detected analytics tools:", toolUpdateError);
              }
              setCreatedProject((prev) =>
                prev ? { ...prev, detectedTools: resolvedDetectedTools } : prev
              );
              const multiToolResolution = resolveReAuditDialogTypesFromProject({
                id: projectId,
                project_detected_tools: resolvedDetectedTools,
              });
              setDetectedAuditType(multiToolResolution.alignedReAuditType);
            } else {
              const resolvedAnalyticsTool =
                detectedTools.count === 1 && detectedTools.tools[0]?.value
                  ? detectedTools.tools[0].value
                  : "No analytics implemented";

              const resolvedLower = resolvedAnalyticsTool.toLowerCase();
              if (resolvedLower.includes("experience platform web sdk")) {
                setDetectedAuditType("aep_websdk");
                setSelectedAnalyticsType("aep_websdk");
              } else if (
                resolvedLower.includes("google tag manager") ||
                resolvedLower === "google analytics"
              ) {
                setDetectedAuditType("gtm");
                setSelectedAnalyticsType("adobe_analytics");
              } else {
                setDetectedAuditType(isWebSdk ? "aep_websdk" : "adobe_launch");
                setSelectedAnalyticsType(isWebSdk ? "aep_websdk" : "adobe_analytics");
              }

              try {
                await ProjectsApi.updateProject(projectId, {
                  analyticsTool: resolvedAnalyticsTool,
                  detectedTools: resolvedDetectedTools,
                });
                setCreatedProject((prev) =>
                  prev
                    ? {
                        ...prev,
                        analyticsTool: resolvedAnalyticsTool,
                        detectedTools: resolvedDetectedTools,
                      }
                    : prev
                );
                setProjects((prev) =>
                  prev.map((p) =>
                    p.id === projectId
                      ? { ...p, analyticsTool: resolvedAnalyticsTool, detectedTools: resolvedDetectedTools }
                      : p
                  )
                );
              } catch (toolUpdateError) {
                if (handleDiagnoseConflict(toolUpdateError)) {
                  setIsCreatingProject(false);
                  return;
                }
                console.warn("Failed to persist detected analytics tool:", toolUpdateError);
              }
            }

            if (!hasAnyAnalytics) {
              console.info(
                "[diagnose] No analytics tools detected — UI will show diagnostic message and disable Audit/Download.",
              );
              toast({
                title: "No analytics detected",
                description:
                  "This site has no analytics implementation. You can continue with Design, but Audit/Download will stay disabled until analytics is implemented.",
              });
            }
            setIsCreatingProject(false);
            setShowAuditDepthDialog(true);
            return;
          }

          if (status.status === "FAILED") {
            if (scanPollCancelledRef.current) return;

            setIsScanning(false);
            setIsCreatingProject(false);
            
            // Check if it's a DNS/domain error (user input issue, not system error)
            const errorMessage = status.error || "Scan failed";
            const isDnsError = (
              errorMessage.toLowerCase().includes('name not resolved') ||
              errorMessage.toLowerCase().includes('err_name_not_resolved') ||
              errorMessage.toLowerCase().includes('domain') && errorMessage.toLowerCase().includes('could not be found') ||
              errorMessage.toLowerCase().includes('dns')
            );
            
            if (isDnsError) {
              // Handle DNS errors gracefully - show user-friendly message and reset form
              toast({
                title: "Domain Not Found",
                description: errorMessage.includes("Domain") 
                  ? errorMessage 
                  : `The domain could not be found. Please check that the domain name is correct and exists.`,
                variant: "default",
              });
              setDomainUrl("");
              setCreatedProject(null);
              setScanResults(null);
              return;
            }
            
            // For other errors, throw normally
            throw new Error(errorMessage);
          }

          if (Date.now() - startTime < maxDuration) {
            if (!scanPollCancelledRef.current) {
              scheduleScanPoll(poll, interval);
            }
          } else {
            if (scanPollCancelledRef.current) return;

            setIsScanning(false);
            setIsCreatingProject(false);
            throw new Error("Scan timeout");
          }
        } catch (error: any) {
          if (scanPollCancelledRef.current) return;

          setIsScanning(false);
          setIsCreatingProject(false);
          
          const errorMessage = error?.message || "Failed to complete scan";
          
          // Handle "Scan session not found" error with a short warm-up window
          if (
            error instanceof ApiError &&
            error.status === 404 &&
            errorMessage.toLowerCase().includes("scan session not found")
          ) {
            // During the first few seconds after starting the scan, the backend
            // may still be initializing the session (or a different worker may
            // not yet see it). Treat early 404s as transient and keep polling.
            const elapsed = Date.now() - startTime;
            const warmupWindowMs = 10_000; // 10 seconds

            if (elapsed < warmupWindowMs) {
              console.warn(
                "Scan session not found yet; treating as warm-up and continuing to poll."
              );
              if (!scanPollCancelledRef.current) {
                scheduleScanPoll(poll, interval);
              }
              return;
            }

            // After the warm-up window, treat 404 as an expired/missing session
            console.warn(
              "Scan session not found - treating as expired after warm-up window."
            );
            toast({
              title: "Scan Session Expired",
              description:
                "The scan session is no longer available. Please try starting a new scan.",
              variant: "default",
            });
            // Reset so user can start a new scan
            setDomainUrl("");
            setCreatedProject(null);
            setScanResults(null);
            return;
          }
          
          // Handle DNS/domain errors gracefully
          const isDnsError = (
            errorMessage.toLowerCase().includes('name not resolved') ||
            errorMessage.toLowerCase().includes('err_name_not_resolved') ||
            errorMessage.toLowerCase().includes('domain') && errorMessage.toLowerCase().includes('could not be found') ||
            errorMessage.toLowerCase().includes('dns')
          );
          
          if (isDnsError) {
            toast({
              title: "Domain Not Found",
              description: errorMessage.includes("Domain") 
                ? errorMessage 
                : "The domain could not be found. Please check that the domain name is correct and exists.",
              variant: "default",
            });
            // Reset so user can enter a correct domain
            setDomainUrl("");
            setCreatedProject(null);
            setScanResults(null);
            return;
          }
          
          console.error("Scan error:", error);
          toast({
            title: "Scan Error",
            description: errorMessage,
            variant: "destructive",
          });
        }
      };

      poll();
    } catch (error: any) {
      setIsScanning(false);
      setIsCreatingProject(false);
      console.error("Failed to start scan:", error);
      toast({
        title: "Error",
        description: error?.message || "Failed to start scan. Please try again.",
        variant: "destructive",
      });
    }
  };

  const persistDetectedAuditTypes = useCallback((projectId: number, results: any) => {
    if (!projectId) return;
    try {
      const detected: Array<"adobe_launch" | "aep_websdk" | "gtm"> = [];
      const hasLaunch = !!results?.launch_container_detected || !!results?.js_objects?.hasSatellite;
      const hasWebSdk = !!results?.websdk_detected || !!results?.js_objects?.hasAlloy;
      const hasGtm = !!results?.gtm_detected || !!results?.js_objects?.hasDataLayer || !!results?.js_objects?.hasGoogleTagManager;

      if (hasLaunch) detected.push("adobe_launch");
      if (hasWebSdk) detected.push("aep_websdk");
      if (hasGtm) detected.push("gtm");

      if (detected.length === 0) return;

      const storageKey = "detected_audit_types_by_project";
      const existingRaw = localStorage.getItem(storageKey);
      const existing = existingRaw ? JSON.parse(existingRaw) : {};
      existing[String(projectId)] = Array.from(new Set(detected));
      localStorage.setItem(storageKey, JSON.stringify(existing));
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("detected_audit_types_updated")); // keep in sync with RecentProjectsSummary
      }
    } catch (err) {
      console.warn("Could not persist detected audit types:", err);
    }
  }, []);

  /** Scan results in localStorage + project tool — drives Select Audit Depth / URL list platform options */
  const dashboardAuditDialogResolution = useMemo(() => {
    if (!createdProject) {
      return {
        alignedReAuditType: "adobe_launch" as const,
        resolvedAllowedTypes: ["adobe_launch", "aep_websdk", "gtm"] as const,
      };
    }
    return resolveReAuditDialogTypesFromProject({
      id: createdProject.id,
      project_analytics_tool: createdProject.analyticsTool,
      project_detected_tools: createdProject.detectedTools,
    });
  }, [createdProject, scanResults]);

  const applySelectedAnalyticsTool = useCallback(
    async (projectId: number, analyticsTool: string) => {
      const trimmed = String(analyticsTool || "").trim();
      if (!projectId || !trimmed) return;
      try {
        await persistProjectSelectedTool(projectId, trimmed);
        clearDiagnoseDuplicateBlocked();
        setCreatedProject((prev) =>
          prev?.id === projectId ? { ...prev, analyticsTool: trimmed } : prev
        );
        setProjects((prev) =>
          prev.map((p) => (p.id === projectId ? { ...p, analyticsTool: trimmed } : p))
        );
      } catch (error) {
        if (handleDiagnoseConflict(error)) {
          throw error;
        }
        console.error("Failed to persist selected analytics tool:", error);
        toast({
          title: "Could not save selected tool",
          description:
            error instanceof Error
              ? error.message
              : "The selected analytics tool could not be saved to this project.",
          variant: "destructive",
        });
        throw error;
      }
    },
    [toast, handleDiagnoseConflict, clearDiagnoseDuplicateBlocked]
  );

  /** Shared path for dashboard “Run audit” after depth (or non-admin default 25-page audit). */
  const runDashboardPresenceAudit = useCallback(
    async (
      depth: string,
      auditType?: string,
      interactionScope?: string[],
      showInfrastructureIssues = true,
      urls?: string[],
      discoveryMode = resolveDiscoveryModeForApi()
    ): Promise<boolean> => {
      if (!createdProject) {
        toast({
          title: "Error",
          description: "Project information is missing. Please try again.",
          variant: "destructive",
        });
        return false;
      }

      const cleanDepth =
        depth === "manual_entry" ? "single" : String(depth).trim();
      if (!cleanDepth) {
        toast({
          title: "Error",
          description: "Please select an audit depth.",
          variant: "destructive",
        });
        return false;
      }

      const cleanAuditType =
        auditType === "aep_websdk"
          ? "aep_websdk"
          : auditType === "gtm"
            ? "gtm"
            : "launch";

      try {
        let auditUrl = createdProject.url;
        if (!auditUrl.startsWith("http://") && !auditUrl.startsWith("https://")) {
          auditUrl = `https://${auditUrl}`;
        }

        const result = await AuditApiService.runAnalyticsPresenceAudit({
          project_id: createdProject.id,
          url: auditUrl,
          ...(urls && urls.length > 0 ? { urls } : {}),
          enable_proxy_rotation: true,
          max_concurrent: 3,
          audit_depth: cleanDepth,
          audit_type: cleanAuditType,
          ...(interactionScope && interactionScope.length > 0
            ? {
                interaction_scope: interactionScope,
                show_infrastructure_issues: showInfrastructureIssues,
              }
            : {}),
          discovery_mode: resolveDiscoveryModeForApi(discoveryMode),
        });

        toast({
          title: "Audit Started!",
          description: "Your audit has been started successfully. Redirecting...",
        });

        if (result.audit_session_id) {
          saveActiveAuditSession({
            auditSessionId: result.audit_session_id,
            auditId: result.audit_id ?? null,
            projectId: createdProject.id,
            auditDepth: cleanDepth,
            auditType: String(cleanAuditType),
            interactionScope,
            showInfrastructureIssues,
          });
        }

        setTimeout(() => {
          const scopeParam =
            interactionScope && interactionScope.length > 0
              ? `&interactionScope=${encodeURIComponent(interactionScope.join(","))}`
              : "";
          const auditPageUrl = `/audit?fromNewTab=true&projectId=${createdProject.id}&auditId=${result.audit_id ?? ""}&auditSessionId=${result.audit_session_id ?? ""}&auditDepth=${encodeURIComponent(cleanDepth)}&auditType=${encodeURIComponent(cleanAuditType)}${scopeParam}`;
          navigate(auditPageUrl);
        }, 500);
        clearDiagnoseFlow();
        return true;
      } catch (error: unknown) {
        console.error("Failed to start audit:", error);
        const message = error instanceof Error ? error.message : "Unknown error";
        toast({
          title: "Error",
          description: `Failed to start audit: ${message}. Please try again.`,
          variant: "destructive",
        });
        return false;
      }
    },
    [createdProject, navigate, toast, clearDiagnoseFlow],
  );

  const handleUrlListAuditConfirm = async (
    urls: string[],
    selectedAuditType?: "adobe_launch" | "aep_websdk" | "gtm",
    selectedAuditDepth?: "single" | "10" | "25" | "50" | "100" | "all" | "entire",
    interactionScope?: string[]
  ) => {
    if (!createdProject) {
      toast({
        title: "Error",
        description: "Project information is missing. Please try again.",
        variant: "destructive",
      });
      return;
    }

    if (!urls.length) {
      toast({
        title: "Error",
        description: "Please provide at least one URL.",
        variant: "destructive",
      });
      return;
    }

    const scope = (interactionScope && interactionScope.length > 0
      ? interactionScope
      : diagnosisInteractionScope
    ).filter(Boolean)
    if (scope.length === 0) {
      toast({
        title: "Select interactions",
        description: "Choose at least one interaction type to diagnose before starting the audit.",
        variant: "destructive",
      });
      return;
    }

    const resolvedAuditType = selectedAuditType ?? detectedAuditType;
    const cleanAuditType =
      resolvedAuditType === "aep_websdk"
        ? "aep_websdk"
        : resolvedAuditType === "gtm"
          ? "gtm"
          : "launch";

    const resolvedAuditDepth = selectedAuditDepth === "entire" ? "all" : (selectedAuditDepth ?? "single");

    try {
      let auditUrl = createdProject.url;
      if (!auditUrl.startsWith("http://") && !auditUrl.startsWith("https://")) {
        auditUrl = `https://${auditUrl}`;
      }

      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: createdProject.id,
        url: auditUrl,
        urls,
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: resolvedAuditDepth,
        audit_type: cleanAuditType,
        interaction_scope: scope,
        show_infrastructure_issues: urlListFromWizard ? pendingWizardInfra : true,
      });

      toast({
        title: "URL List Audit Started",
        description: `Started audit for ${urls.length} URL${urls.length > 1 ? "s" : ""}. Redirecting...`,
      });

      setUrlListFromWizard(false);

      if (result.audit_session_id) {
        saveActiveAuditSession({
          auditSessionId: result.audit_session_id,
          auditId: result.audit_id ?? null,
          projectId: createdProject.id,
          auditDepth: resolvedAuditDepth,
          auditType: String(cleanAuditType),
          interactionScope: scope,
        });
      }

      setTimeout(() => {
        const scopeParam =
          scope.length > 0 ? `&interactionScope=${encodeURIComponent(scope.join(","))}` : "";
        const auditPageUrl = `/audit?fromNewTab=true&projectId=${createdProject.id}&auditId=${result.audit_id ?? ""}&auditSessionId=${result.audit_session_id ?? ""}&auditDepth=${encodeURIComponent(resolvedAuditDepth)}&auditType=${encodeURIComponent(cleanAuditType)}${scopeParam}`;
        navigate(auditPageUrl);
      }, 500);
    } catch (error: any) {
      console.error("Failed to start URL list audit:", error);
      toast({
        title: "Error",
        description: `Failed to start URL list audit: ${error?.message || "Unknown error"}. Please try again.`,
        variant: "destructive",
      });
    }
  };

  // Handle Audit Depth Confirm (Dialog -> Redirect)
  const handleAuditDepthConfirm = async (payload: AuditDepthConfirmPayload) => {
    if (createdProject) {
      const analyticsTool = resolveProjectAnalyticsToolFromSelection({
        selectedToolIds: payload.selectedToolIds,
        auditType: payload.auditType,
      });
      if (analyticsTool) {
        try {
          await applySelectedAnalyticsTool(createdProject.id, analyticsTool);
        } catch {
          return;
        }
      }
    }

    const ok = await runDashboardPresenceAudit(
      payload.depth,
      payload.auditType,
      payload.interactionScope,
      payload.showInfrastructureIssues,
      payload.urls,
      resolveDiscoveryModeForApi(payload.discoveryMode)
    );
    if (ok) {
      setShowAuditDepthDialog(false);
    }
  };

  const CircularProgress = ({ progress, size = 40 }: { progress: number; size?: number }) => {
    const radius = (size - 8) / 2;
    const circumference = 2 * Math.PI * radius;
    const offset = circumference - (progress / 100) * circumference;

    return (
      <div className="relative" style={{ width: size, height: size }}>
        <svg
          className="transform -rotate-90"
          width={size}
          height={size}
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            stroke="currentColor"
            strokeWidth="4"
            fill="none"
            className="text-gray-200"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            stroke="currentColor"
            strokeWidth="4"
            fill="none"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="text-green-600 transition-all duration-300"
            strokeLinecap="round"
          />
        </svg>
      </div>
    );
  };

  // Memoize callbacks to prevent unnecessary re-renders
  const handleProjectCreated = useCallback(async () => {
    setIsCreateModalOpen(false);
    const updatedProjects = await getProjects();
    setProjects(updatedProjects);
  }, []);

  const refreshProjectsList = useCallback(async () => {
    const updatedProjects = await getProjects();
    setProjects(updatedProjects);
  }, []);

  const handleViewProject = useCallback(async (projectId: number) => {
    setLoadingDetails(true);
    setDetailsError(null);
    try {
      const projectDetails = await getProjectById(projectId);
      if (projectDetails) {
        setSelectedProject(projectDetails);
        setIsDetailsModalOpen(true);
      } else {
        setDetailsError("Project not found.");
      }
    } catch (err) {
      setDetailsError("Failed to load project details.");
      console.error(err);
    } finally {
      setLoadingDetails(false);
    }
  }, []);

  const handleDeleteProject = useCallback((id: number) => {
    setProjectToDelete(id);
    setShowDeleteConfirmation(true);
  }, []);

  const confirmDeleteProject = useCallback(async () => {
    if (!projectToDelete) return;

    try {
      await ProjectsApi.deleteProject(projectToDelete);
      
      // Update local state to remove the deleted project
      setProjects(prev => prev.filter(p => p.id !== projectToDelete));
      
      // Update dashboard counts immediately
      setDashboardCounts(prev => ({
        ...prev,
        total_projects: Math.max(0, prev.total_projects - 1)
      }));
      
      // Close all dialogs
      setShowDeleteConfirmation(false);
      setIsDetailsModalOpen(false);
      setProjectToDelete(null);
      setSelectedProject(null);
      
      // Show success toast
      toast({
        title: "Project Deleted",
        description: "The project has been successfully deleted.",
        variant: "default",
      });
      
    } catch (error) {
      console.error("Failed to delete project:", error);
      toast({
        title: "Error",
        description: "Failed to delete the project. Please try again.",
        variant: "destructive",
      });
    }
  }, [toast, projectToDelete]);

  const handleGetStarted = useCallback(() => {
    setIsWelcomeModalOpen(false);
    enableTips();
    localStorage.setItem("xelera:welcome_shown", "true");
  }, [enableTips]);

  // Memoize project details content to avoid re-rendering
  const projectDetailsContent = useMemo(() => {
    if (loadingDetails) {
      return (
        <div className="flex items-center justify-center h-48">
          <p>Loading project details...</p>
        </div>
      );
    }
    if (detailsError) {
      return (
        <div className="flex items-center justify-center h-48">
          <p className="text-red-500">{detailsError}</p>
        </div>
      );
    }
    if (selectedProject) {
      return (
      <div className="space-y-6 py-4">
        {/* Project Details */}
        <Card>
          <CardHeader>
            <CardTitle>Project Details</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <div>
              <p className="text-sm text-muted-foreground">Project Name</p>
              <p className="font-medium">{selectedProject.name}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Analytics Tool</p>
              <p className="font-medium">{displayAnalyticsToolLabel(selectedProject.analyticsTool)}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Platform</p>
              <p className="font-medium">{selectedProject.platform}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Industry</p>
              <p className="font-medium">{selectedProject.industry || "N/A"}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Stage</p>
              <Badge className={getStageColor(selectedProject.stage)}>
                {selectedProject.stage}
              </Badge>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Status</p>
              <Badge className={getStatusColor(selectedProject.status)}>
                {selectedProject.status}
              </Badge>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Created Date</p>
              <p className="font-medium">{selectedProject.createdDate}</p>
            </div>
            {selectedProject.domain && (
              <div>
                <p className="text-sm text-muted-foreground">Domain</p>
                <p className="font-medium">{selectedProject.domain}</p>
              </div>
            )}
            {selectedProject.description && (
              <div className="md:col-span-2 lg:col-span-3">
                <p className="text-sm text-muted-foreground">Description</p>
                <p className="font-medium">{selectedProject.description}</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Goal Definition */}
        {selectedProject.goals && selectedProject.goals.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Goal Definition</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {selectedProject.goals.map((goal, index) => (
                <div key={goal.name} className="border-b pb-4 last:border-b-0 last:pb-0">
                  <h4 className="font-semibold text-lg mb-2">{goal.name}</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <p className="text-sm text-muted-foreground">KPI Category</p>
                      <p className="font-medium">{goal.kpiCategory}</p>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">KPIs</p>
                      <div className="flex flex-wrap gap-1">
                        {goal.kpis.map((kpi) => (
                          <Badge key={kpi} variant="outline">
                            {kpi}
                          </Badge>
                        ))}
                      </div>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Metrics</p>
                      <div className="flex flex-wrap gap-1">
                        {goal.metrics.map((metric) => (
                          <Badge key={metric} variant="outline">
                            {metric}
                          </Badge>
                        ))}
                      </div>
                    </div>
                    <div>
                      <p className="text-sm text-muted-foreground">Dimensions</p>
                      <div className="flex flex-wrap gap-1">
                        {goal.dimensions.map((dimension) => (
                          <Badge key={dimension} variant="outline">
                            {dimension}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Delete Button */}
        <div className="flex justify-end gap-4">
          <Button
            variant="destructive"
            onClick={() => handleDeleteProject(selectedProject.id)}
          >
            Delete Project
          </Button>
        </div>
      </div>
      );
    }
    return null;
  }, [loadingDetails, detailsError, selectedProject, handleDeleteProject]);

  const userFirstName = getStoredUserFirstName();

  return (
    <div className="flex-1 overflow-x-hidden bg-page-bg">
      <div className="mx-auto max-w-[1280px] space-y-10 px-6 py-8 md:px-8">
        {/* Diagnose hero banner */}
        <header className="diagnose-hero-banner flex flex-col gap-5 md:flex-row md:items-center md:justify-between md:gap-8">
          <div className="min-w-0 md:shrink-0">
            {isProjectsLoading ? (
              <>
                <div className="h-4 w-32 animate-pulse rounded bg-gray-200/80" />
                <div className="mt-2 h-10 w-72 max-w-full animate-pulse rounded bg-gray-200/80" />
              </>
            ) : (
              <div className="space-y-1">
                <p className="text-xs font-medium text-primary">
                  Welcome back, {userFirstName}
                </p>
                <h1 className="text-[26px] font-bold leading-snug tracking-tight text-[#202124] sm:text-[30px] lg:text-[34px] lg:whitespace-nowrap">
                  What site should we{" "}
                  <span className="text-primary">diagnose</span>?
                </h1>
              </div>
            )}
          </div>

          <div className="w-full md:min-w-[360px] md:max-w-[520px] md:flex-1 md:flex md:justify-end">
            <div className="flex h-12 w-full items-center gap-2 rounded-full border border-[#E8ECEF] bg-white py-1 pl-4 pr-1 shadow-sm">
              <Globe className="h-5 w-5 shrink-0 text-[#9AA0A6]" strokeWidth={1.5} />
              <input
                id="domainUrl"
                name="domainUrl"
                type="text"
                placeholder="https://www.example.com"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                value={domainUrl}
                onChange={(e) => setDomainUrl(e.target.value)}
                disabled={isScanning || isCreatingProject}
                className="min-w-0 flex-1 bg-transparent text-[15px] text-[#5F6368] placeholder:text-[#9AA0A6] focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !isScanning && !isCreatingProject) {
                    handleStartSmartScan();
                  }
                }}
              />
              {isScanning && <CircularProgress progress={scanProgress} size={32} />}
              <Button
                onClick={handleStartSmartScan}
                disabled={!domainUrl.trim() || isCreatingProject || isScanning}
                className="h-10 shrink-0 gap-1.5 rounded-full bg-primary px-5 text-sm font-medium text-white shadow-none hover:bg-primary-600 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" strokeWidth={1.5} />
                {isCreatingProject ? "Diagnosing..." : isScanning ? "Scanning..." : "Diagnose"}
              </Button>
            </div>
          </div>
        </header>

        {/* Activity stats */}
        {dashboardCounts.total_projects > 0 && (
          <section className="space-y-6">
            <DashboardSectionDivider title="YOUR ACTIVITY" />
            <Suspense fallback={<LoadingFallback />}>
              <WelcomeCard
                dashboardCounts={dashboardCounts}
                deployCount={deployCount}
                validatedCount={validatedCount}
                isLoading={
                  isProjectCountsLoading || isValidatedCountLoading || isDeployCountLoading
                }
              />
            </Suspense>
          </section>
        )}

        {/* Recent audits */}
        {dashboardCounts.total_projects > 0 && (
          <section>
            <Suspense fallback={<LoadingFallback />}>
              <RecentAuditResults limit={5} />
            </Suspense>
          </section>
        )}

        {/* Website list */}
        {dashboardCounts.total_projects > 0 && (
          <section className="space-y-6">
            <DashboardSectionDivider title="YOUR WEBSITES" />
            <Suspense fallback={<LoadingFallback />}>
              <RecentProjectsSummary
                projects={projects}
                isLoading={isProjectsLoading}
                onViewProject={handleViewProject}
                isAdminUser={isAdminUser}
              />
            </Suspense>
          </section>
        )}
      </div>

      {/* Hidden Create Project Modal */}
          <Dialog open={isCreateModalOpen} onOpenChange={setIsCreateModalOpen}>
            <DialogContent 
              className="sm:max-w-[750px] w-[90vw] h-[85vh] max-h-[85vh] p-0 overflow-hidden"
              onInteractOutside={(e) => {
                // Prevent closing when clicking outside
                e.preventDefault()
              }}
              onEscapeKeyDown={(e) => {
                // Prevent closing on Escape key
                e.preventDefault()
              }}
            >
              <DialogTitle className="sr-only">Create New Project</DialogTitle>
              <Suspense fallback={<LoadingFallback />}>
                <CreateProjectForm onSuccess={handleProjectCreated} onProjectCreated={refreshProjectsList} />
              </Suspense>
            </DialogContent>
          </Dialog>

      {/* Tip Card for Dashboard */}
          <Suspense fallback={null}>
          <TipCard
            id="dashboard-create-project"
            title="Create your first or next project with ease"
            position="top-right"
            showDontShowAgain={true}
          >
            <ul className="space-y-2">
              <li>
                Whether this is your first time or you're setting up a new site,
                begin by entering a project name, selecting the platform you
                use, and connecting your domain.
              </li>
              <li>
                Once saved, your project will appear at the top of the list
                below, ready for integration, tracking, and validation.
              </li>
            </ul>
          </TipCard>
          </Suspense>

      {/* Project Details Modal */}
      <Dialog open={isDetailsModalOpen} onOpenChange={setIsDetailsModalOpen}>
  <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
    <DialogHeader>
      <DialogTitle>Project Details: {selectedProject?.name}</DialogTitle>
      <DialogDescription>
        Detailed information and actions for this project.
      </DialogDescription>
    </DialogHeader>

    {projectDetailsContent}
  </DialogContent>
</Dialog>

{/* Welcome Modal */}
<Dialog open={isWelcomeModalOpen} onOpenChange={setIsWelcomeModalOpen}>
        <DialogContent className="sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">
              Welcome to TrueMeasure
            </DialogTitle>
            <DialogDescription className="text-base text-muted-foreground mb-6">
              Start by selecting or creating a project. Once your project is
              ready, follow these 3 simple steps:
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-6 py-4">
            {/* Step 1: Design */}
            <div className="flex items-start space-x-3">
              <div className="flex-shrink-0">
                <div className="w-8 h-8 rounded-full bg-green-100 flex items-center justify-center">
                  <CheckCircle className="w-5 h-5 text-green-600" />
                </div>
              </div>
              <div className="flex-1">
                <h3 className="font-semibold text-base text-gray-900 mb-1">
                  Step 1: Design
                </h3>
                <p className="text-sm text-muted-foreground mb-2">
                  Define your Goals and KPIs, then download the spec file.
                </p>
              </div>
            </div>

            {/* Step 2: Auto-Tag */}
            <div className="flex items-start space-x-3">
              <div className="flex-shrink-0">
                <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center">
                  <Tag className="w-5 h-5 text-blue-600" />
                </div>
              </div>
              <div className="flex-1">
                <h3 className="font-semibold text-base text-gray-900 mb-1">
                  Step 2: Deploys Initiated
                </h3>
                <p className="text-sm text-muted-foreground mb-2">
                  Configure and generate tags automatically. <br />
                  Integrate them into your website using the provided code.
                </p>
              </div>
            </div>

            {/* Step 3: Run Xrapper */}
            <div className="flex items-start space-x-3">
              <div className="flex-shrink-0">
                <div className="w-8 h-8 rounded-full bg-purple-100 flex items-center justify-center">
                  <Target className="w-5 h-5 text-purple-600" />
                </div>
              </div>
              <div className="flex-1">
                <h3 className="font-semibold text-base text-gray-900 mb-1">
                  Step 3: Validates Performed
                </h3>
                <p className="text-sm text-muted-foreground mb-2">
                  Validate your implementation with automated tag checks. <br />
                  Monitor real-time results, fix any issues, and finalize your
                  setup.
                </p>
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button onClick={handleGetStarted}>Get Started</Button>
            <Button onClick={handleGetStarted}>Don't Show Message Again</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

{/* Delete Confirmation Dialog */}
<AlertDialog open={showDeleteConfirmation} onOpenChange={setShowDeleteConfirmation}>
  <AlertDialogContent>
    <AlertDialogHeader>
      <AlertDialogTitle>Delete</AlertDialogTitle>
      <AlertDialogDescription>
        Are you sure you want to delete this project? This action cannot be undone and will permanently remove all project data, goals, and configurations.
      </AlertDialogDescription>
    </AlertDialogHeader>
    <AlertDialogFooter>
      <AlertDialogCancel>Cancel</AlertDialogCancel>
      <AlertDialogAction
        onClick={confirmDeleteProject}
        className="min-w-[110px] bg-red-600 text-white hover:bg-red-700 focus-visible:ring-red-500"
      >
        <Trash2 className="mr-2 h-4 w-4" />
        Delete
      </AlertDialogAction>
    </AlertDialogFooter>
  </AlertDialogContent>
</AlertDialog>

      {/* Audit Depth Dialog */}
      <AuditDepthDialog
        open={showAuditDepthDialog}
        onClose={() => {
          setShowAuditDepthDialog(false);
          handleDepthDialogClose();
        }}
        onConfirm={handleAuditDepthConfirm}
        projectName={createdProject?.name}
        projectId={createdProject?.id}
        defaultAuditType={detectedAuditType}
        allowedAuditTypes={[...dashboardAuditDialogResolution.resolvedAllowedTypes]}
        detectedToolsRaw={createdProject?.detectedTools}
        projectAnalyticsTool={createdProject?.analyticsTool}
        initialInteractionScope={diagnosisInteractionScope}
        startStep={1}
        skipReviewStep
        baseUrl={createdProject?.url || domainUrl}
        allowAnyDomain={canAuditAnySiteUser}
        maxManualUrls={100}
        onDuplicateToolConflict={markDiagnoseDuplicateBlocked}
        onToolPersistSuccess={clearDiagnoseDuplicateBlocked}
      />

      <UrlListAuditDialog
        open={showUrlListAuditDialog}
        onClose={() => {
          setShowUrlListAuditDialog(false);
          setUrlListFromWizard(false);
        }}
        onConfirm={handleUrlListAuditConfirm}
        baseUrl={createdProject?.url || domainUrl}
        maxUrls={100}
        allowAuditTypeSelection={
          !urlListFromWizard && dashboardAuditDialogResolution.resolvedAllowedTypes.length > 1
        }
        defaultAuditType={detectedAuditType}
        allowedAuditTypes={[...dashboardAuditDialogResolution.resolvedAllowedTypes]}
        manualEntryOnly={urlListFromWizard || !canAuditAnySiteUser}
        allowAnyDomain={canAuditAnySiteUser}
        projectId={createdProject?.id}
        interactionScope={diagnosisInteractionScope}
        onInteractionScopeChange={setDiagnosisInteractionScope}
        hideInteractionPicker={urlListFromWizard}
        dialogTitle={urlListFromWizard ? "Manual URL entry" : "URL List Audit"}
        auditTypeLabel={
          urlListFromWizard
            ? detectedAuditType === "gtm"
              ? "Google Tag Manager (GTM)"
              : detectedAuditType === "aep_websdk"
                ? "AEP Web SDK"
                : "Adobe Launch"
            : undefined
        }
      />

      {duplicateProjectDialog}
    </div>
  );
}
