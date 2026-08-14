"use client";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { asString } from "@/lib/as-string"
// Import icons individually for better tree-shaking
import {
  Trash2,
  Globe,
  Sparkles,
  Square,
  Lock,
} from "lucide-react";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle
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
  getProjectById,
  type ProjectStage,
  type ProjectStatus,
  getIndustries,
} from "@/app/actions";
import { ProjectsApi } from "@/lib/api/projects-api";
import { useToast } from "@/components/ui/use-toast";
import { getStoredUserFirstName } from "@/lib/dashboard-ui";
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog";
import { UrlListAuditDialog } from "@/components/url-list-audit-dialog";
import { AuditApiService, resolveDiscoveryModeForApi, type AuditType } from "@/lib/audit-api";
import { ensureScanUrl, validateScanUrlInput } from "@/lib/audit-url-normalize";
import {
  buildMultiPlatformAuditPageUrl,
  startAnalyticsPresenceAudit,
} from "@/lib/audit-multi-platform";
import { saveActiveAuditSession, sessionsToStoredPayload } from "@/lib/active-audit-session";
import {
  getDetectedTools,
  isAepWebSdkDetectedFromScan,
  persistDetectedAuditTypesForProject,
} from "@/lib/quick-scan-detected-tools";
import { resolveReAuditDialogTypesFromProject, inferAuditTypeFromProjectTool } from "@/lib/audit-reaudit-dialog-types";
import {
  persistProjectSelectedTool,
  resolveProjectAnalyticsToolFromSelection,
} from "@/lib/project-analytics-tool";
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog";
import { useDiagnoseProjectRollback } from "@/hooks/use-diagnose-project-rollback";
import { ApiError } from "@/lib/api-config";
import {
  canAuditAnySite,
  getStoredUserRole,
  isViewerRole,
} from "@/lib/user-roles";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";

const CreateProjectForm = React.lazy(() => import("@/components/create-project-form").then((mod) => ({ default: mod.CreateProjectForm })));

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
  const tool = asString(toolRaw);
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


function isDnsDomainErrorMessage(errorMessage: string): boolean {
  const lower = errorMessage.toLowerCase()
  return (
    lower.includes("name not resolved") ||
    lower.includes("err_name_not_resolved") ||
    (lower.includes("domain") && lower.includes("could not be found")) ||
    lower.includes("dns")
  )
}

function dnsErrorToastDescription(errorMessage: string): string {
  if (errorMessage.includes("Domain")) return errorMessage
  return "The domain could not be found. Please check that the domain name is correct and exists."
}

function resolveAuditTypesFromDetectedTool(resolvedAnalyticsTool: string, isWebSdk: boolean): {
  detectedAuditType: "adobe_launch" | "aep_websdk" | "gtm"
  selectedAnalyticsType: "adobe_analytics" | "aep_websdk"
} {
  const resolvedLower = resolvedAnalyticsTool.toLowerCase()
  if (resolvedLower.includes("experience platform web sdk")) {
    return { detectedAuditType: "aep_websdk", selectedAnalyticsType: "aep_websdk" }
  }
  if (
    resolvedLower.includes("google tag manager") ||
    resolvedLower === "google analytics"
  ) {
    return { detectedAuditType: "gtm", selectedAnalyticsType: "adobe_analytics" }
  }
  return {
    detectedAuditType: isWebSdk ? "aep_websdk" : "adobe_launch",
    selectedAnalyticsType: isWebSdk ? "aep_websdk" : "adobe_analytics",
  }
}

type ScanToast = (opts: {
  title: string
  description: string
  variant?: "default" | "destructive"
}) => void

type QuickScanResultsHandlers = {
  projectId: number
  results: any
  toast: ScanToast
  handleDiagnoseConflict: (error: unknown) => boolean
  setDetectedAuditType: (v: "adobe_launch" | "aep_websdk" | "gtm") => void
  setSelectedAnalyticsType: (v: "adobe_analytics" | "aep_websdk") => void
  setCreatedProject: React.Dispatch<
    React.SetStateAction<{
      id: number
      name: string
      url: string
      analyticsTool?: string
      detectedTools?: string
    } | null>
  >
  setProjects: React.Dispatch<React.SetStateAction<Project[]>>
  setIsCreatingProject: (v: boolean) => void
}

async function applyMultiToolScanDetection(
  handlers: QuickScanResultsHandlers,
  resolvedDetectedTools: string
): Promise<void> {
  const { projectId, setCreatedProject, setDetectedAuditType } = handlers
  try {
    await ProjectsApi.updateProject(projectId, {
      detectedTools: resolvedDetectedTools,
    })
  } catch (toolUpdateError) {
    console.warn("Failed to persist detected analytics tools:", toolUpdateError)
  }
  setCreatedProject((prev) =>
    prev ? { ...prev, detectedTools: resolvedDetectedTools } : prev
  )
  const multiToolResolution = resolveReAuditDialogTypesFromProject({
    id: projectId,
    project_detected_tools: resolvedDetectedTools,
  })
  setDetectedAuditType(multiToolResolution.alignedReAuditType)
}

async function applySingleToolScanDetection(
  handlers: QuickScanResultsHandlers,
  resolvedAnalyticsTool: string,
  resolvedDetectedTools: string,
  isWebSdk: boolean
): Promise<"conflict" | "ok"> {
  const {
    projectId,
    handleDiagnoseConflict,
    setDetectedAuditType,
    setSelectedAnalyticsType,
    setCreatedProject,
    setProjects,
    setIsCreatingProject,
  } = handlers

  const resolvedTypes = resolveAuditTypesFromDetectedTool(resolvedAnalyticsTool, isWebSdk)
  setDetectedAuditType(resolvedTypes.detectedAuditType)
  setSelectedAnalyticsType(resolvedTypes.selectedAnalyticsType)

  try {
    await ProjectsApi.updateProject(projectId, {
      analyticsTool: resolvedAnalyticsTool,
      detectedTools: resolvedDetectedTools,
    })
    setCreatedProject((prev) =>
      prev
        ? {
            ...prev,
            analyticsTool: resolvedAnalyticsTool,
            detectedTools: resolvedDetectedTools,
          }
        : prev
    )
    setProjects((prev) =>
      prev.map((p) =>
        p.id === projectId
          ? { ...p, analyticsTool: resolvedAnalyticsTool, detectedTools: resolvedDetectedTools }
          : p
      )
    )
  } catch (toolUpdateError) {
    if (handleDiagnoseConflict(toolUpdateError)) {
      setIsCreatingProject(false)
      return "conflict"
    }
    console.warn("Failed to persist detected analytics tool:", toolUpdateError)
  }
  return "ok"
}

async function handleQuickScanCompleted(
  handlers: QuickScanResultsHandlers,
  scanUrl: string,
  persistDetectedAuditTypes: (projectId: number, results: any) => void
): Promise<"conflict" | "ok"> {
  const { projectId, results, toast, setIsCreatingProject } = handlers
  persistDetectedAuditTypes(projectId, results)

  const detectedTools = getDetectedTools(results)
  const hasAnyAnalytics = detectedTools.count > 0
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
  })
  const isWebSdk = isAepWebSdkDetectedFromScan(results)
  const resolvedDetectedTools =
    detectedTools.count > 0
      ? detectedTools.tools.map((tool) => tool.value).join(", ")
      : "No analytics implemented"

  if (detectedTools.count > 1) {
    await applyMultiToolScanDetection(handlers, resolvedDetectedTools)
  } else {
    const resolvedAnalyticsTool =
      detectedTools.count === 1 && detectedTools.tools[0]?.value
        ? detectedTools.tools[0].value
        : "No analytics implemented"
    const outcome = await applySingleToolScanDetection(
      handlers,
      resolvedAnalyticsTool,
      resolvedDetectedTools,
      isWebSdk
    )
    if (outcome === "conflict") return "conflict"
  }

  if (!hasAnyAnalytics) {
    console.info(
      "[diagnose] No analytics tools detected — UI will show diagnostic message and disable Audit/Download."
    )
    toast({
      title: "No analytics detected",
      description:
        "This site has no analytics implementation. You can continue with Design, but Audit/Download will stay disabled until analytics is implemented.",
    })
  }
  setIsCreatingProject(false)
  return "ok"
}

async function handleQuickScanFailedStatus(options: {
  errorMessage: string
  toast: ScanToast
  abortDiagnoseScan: (opts?: { clearDomain?: boolean }) => Promise<void>
}): Promise<"handled" | "throw"> {
  const { errorMessage, toast, abortDiagnoseScan } = options
  if (!isDnsDomainErrorMessage(errorMessage)) return "throw"

  toast({
    title: "Domain Not Found",
    description: dnsErrorToastDescription(errorMessage),
    variant: "default",
  })
  await abortDiagnoseScan({ clearDomain: true })
  return "handled"
}

async function handleMissingScanSessionWarmup(options: {
  startTime: number
  interval: number
  toast: ScanToast
  abortDiagnoseScan: (opts?: { clearDomain?: boolean }) => Promise<void>
  scheduleScanPoll: (fn: () => void, delay: number) => void
  poll: () => void
  isCancelled: () => boolean
}): Promise<void> {
  const {
    startTime,
    interval,
    toast,
    abortDiagnoseScan,
    scheduleScanPoll,
    poll,
    isCancelled,
  } = options
  const elapsed = Date.now() - startTime
  const warmupWindowMs = 10_000
  if (elapsed < warmupWindowMs) {
    console.warn(
      "Scan session not found yet; treating as warm-up and continuing to poll."
    )
    if (!isCancelled()) {
      scheduleScanPoll(poll, interval)
    }
    return
  }
  console.warn("Scan session not found - treating as expired after warm-up window.")
  toast({
    title: "Scan Session Expired",
    description:
      "The scan session is no longer available. Please try starting a new scan.",
    variant: "default",
  })
  await abortDiagnoseScan({ clearDomain: true })
}

async function handleQuickScanPollError(options: {
  error: unknown
  startTime: number
  interval: number
  toast: ScanToast
  abortDiagnoseScan: (opts?: { clearDomain?: boolean }) => Promise<void>
  scheduleScanPoll: (fn: () => void, delay: number) => void
  poll: () => void
  isCancelled: () => boolean
}): Promise<void> {
  const {
    error,
    startTime,
    interval,
    toast,
    abortDiagnoseScan,
    scheduleScanPoll,
    poll,
    isCancelled,
  } = options
  if (isCancelled()) return

  const errorMessage =
    error instanceof Error ? error.message : "Failed to complete scan"

  const isMissingSession =
    error instanceof ApiError &&
    error.status === 404 &&
    errorMessage.toLowerCase().includes("scan session not found")

  if (isMissingSession) {
    await handleMissingScanSessionWarmup({
      startTime,
      interval,
      toast,
      abortDiagnoseScan,
      scheduleScanPoll,
      poll,
      isCancelled,
    })
    return
  }

  if (isDnsDomainErrorMessage(errorMessage)) {
    toast({
      title: "Domain Not Found",
      description: dnsErrorToastDescription(errorMessage),
      variant: "default",
    })
    await abortDiagnoseScan({ clearDomain: true })
    return
  }

  console.error("Scan error:", error)
  await abortDiagnoseScan()
  toast({
    title: "Scan Error",
    description: errorMessage,
    variant: "destructive",
  })
}

function generateProjectNameFromUrl(url: string): string {
  try {
    let domain = url.replace(/^https?:\/\//, "").replace(/^www\./, "")
    domain = domain.split("/")[0]
    domain = domain.split(":")[0]
    const parts = domain.split(".")
    const mainPart = parts[0] || domain
    return mainPart.charAt(0).toUpperCase() + mainPart.slice(1)
  } catch {
    return "New"
  }
}

const INDUSTRY_DOMAIN_KEYWORDS: Record<string, string[]> = {
  Banking: [
    "bank", "banking", "financial", "finance", "credit", "loan", "mortgage",
    "investment", "wealth", "capital", "trading", "broker", "insurance", "hlb",
  ],
  "E-commerce": [
    "shop", "store", "buy", "cart", "checkout", "product", "sale", "retail",
    "merchant", "marketplace", "ecommerce", "e-commerce",
  ],
  Healthcare: [
    "health", "medical", "hospital", "clinic", "pharmacy", "doctor", "patient",
    "care", "wellness", "therapy",
  ],
  Education: [
    "school", "university", "college", "education", "learn", "course", "student",
    "academy", "training",
  ],
  Technology: [
    "tech", "software", "app", "digital", "cloud", "data", "ai", "it", "developer",
    "code", "cyber", "security", "secure", "network", "internet", "connect",
    "connectivity", "broadband", "telecom", "fiber", "fibre", "mssp", "viewqwest",
    "qwest",
  ],
  Retail: ["retail", "shop", "store", "boutique", "outlet", "mall"],
  Travel: ["travel", "hotel", "flight", "trip", "vacation", "booking", "resort", "tour"],
  "Food & Beverage": [
    "food", "restaurant", "cafe", "dining", "beverage", "bar", "kitchen",
  ],
  "Real Estate": ["real estate", "property", "home", "house", "apartment", "rent", "lease"],
  Entertainment: [
    "entertainment", "movie", "music", "game", "sport", "event", "ticket",
  ],
}

function matchIndustryFromDomain(
  url: string,
  industries: Array<{ id: number; name: string }>
): { id: number; name: string } | null {
  if (!url || industries.length === 0) return null
  let domain = url.replace(/^https?:\/\//, "").replace(/^www\./, "")
  domain = domain.split("/")[0].split(":")[0].toLowerCase()

  for (const [industryName, keywords] of Object.entries(INDUSTRY_DOMAIN_KEYWORDS)) {
    const matchedKeyword = keywords.find((keyword) => domain.includes(keyword))
    if (!matchedKeyword) continue
    const industry = industries.find(
      (ind) => ind.name.toLowerCase() === industryName.toLowerCase()
    )
    if (industry) return industry
  }
  return null
}

function pickDiagnoseIndustry(
  suggested: { id: number; name: string } | null,
  industries: Array<{ id: number; name: string }>
): { id: number; name: string } | null {
  const fallback =
    industries.find((industry) => industry.name.toLowerCase() === "other") ?? industries[0]
  const industryName = suggested?.name ?? fallback?.name ?? ""
  const industryId = suggested?.id ?? fallback?.id
  if (!industryName || !industryId) return null
  return { id: industryId, name: industryName }
}

async function createDiagnoseProjectForUrl(options: {
  url: string
  industries: Array<{ id: number; name: string }>
  suggestIndustry: (url: string) => Promise<{ id: number; name: string } | null>
  isStopped: () => boolean
}): Promise<
  | { ok: true; project: Awaited<ReturnType<typeof ProjectsApi.createProject>>; suggestedName: string }
  | { ok: false; reason: "no_industry" | "stopped"; message?: string }
> {
  const suggestedName = generateProjectNameFromUrl(options.url)
  const suggestedIndustry = await options.suggestIndustry(options.url)
  const industry = pickDiagnoseIndustry(suggestedIndustry, options.industries)
  if (!industry) {
    return {
      ok: false,
      reason: "no_industry",
      message: "No industries available. Please refresh the page.",
    }
  }
  if (options.isStopped()) return { ok: false, reason: "stopped" }

  const project = await ProjectsApi.createProject({
    projectName: suggestedName,
    platform: "Web",
    prodUrl: options.url,
    industry: industry.name,
    industryId: industry.id,
  })
  return { ok: true, project, suggestedName }
}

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

  const navigate = useNavigate();

  const broadcastProjectListChange = useCallback((type: "PROJECT_CREATED" | "PROJECT_DELETED", projectId?: number) => {
    try {
      const channel = new BroadcastChannel("project-updates");
      channel.postMessage({ type, projectId, timestamp: new Date().toISOString() });
      channel.close();
    } catch {
      // BroadcastChannel unavailable — RecentProjectsSummary will refresh on next navigation.
    }
  }, []);
  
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
  const activeScanSessionIdRef = useRef<string | null>(null);
  /** Set when user hits Stop during create/scan so late create does not keep going. */
  const diagnoseStopRequestedRef = useRef(false);
  const [isStoppingScan, setIsStoppingScan] = useState(false);
  const [showAuditDepthDialog, setShowAuditDepthDialog] = useState(false);
  const [showUrlListAuditDialog, setShowUrlListAuditDialog] = useState(false);
  const [urlListFromWizard, setUrlListFromWizard] = useState(false);
  const [pendingWizardInfra, setPendingWizardInfra] = useState(false);
  const [diagnosisInteractionScope, setDiagnosisInteractionScope] = useState<string[]>([]);
  const [userRole, setUserRole] = useState("");
  const canAuditAnySiteUser = canAuditAnySite(userRole);

  useEffect(() => {
    if (domainUrl.trim()) return;
    const rawUser = sessionStorage.getItem("user") ?? localStorage.getItem("user");
    if (!rawUser) return;
    try {
      const parsed = JSON.parse(rawUser) as { allowed_domain?: string; role?: string };
      const role = getStoredUserRole() || asString(parsed?.role).toLowerCase();
      if (!isViewerRole(role)) return;
      const allowedDomain = asString(parsed?.allowed_domain);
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

  // Resolve role for diagnose permissions (website list lives on Audit dashboard).
  useEffect(() => {
    const rawUser = sessionStorage.getItem("user") ?? localStorage.getItem("user");
    if (!rawUser) {
      setIsProjectsLoading(false);
      return;
    }
    try {
      const parsed = JSON.parse(rawUser) as { role?: string };
      const role = getStoredUserRole() || asString(parsed?.role).toLowerCase();
      setUserRole(role);
    } catch {
      // Ignore invalid storage payload.
    } finally {
      setIsProjectsLoading(false);
    }
  }, []);

  const { toast } = useToast();
  const {
    beginFlow: beginDiagnoseFlow,
    clearFlow: clearDiagnoseFlow,
    markFlowCommitted: markDiagnoseFlowCommitted,
    setDepthDialogOpen,
    handleDuplicateAcknowledge,
    handleDepthDialogClose,
    rollbackIfNeeded: rollbackDiagnoseProject,
  } = useDiagnoseProjectRollback({
    onRolledBack: async (projectId) => {
      clearScanPoll();
      activeScanSessionIdRef.current = null;
      setIsScanning(false);
      setIsCreatingProject(false);
      setIsStoppingScan(false);
      setShowAuditDepthDialog(false);
      setCreatedProject(null);
      setScanResults(null);
      setProjects((prev) => prev.filter((p) => p.id !== projectId));
      broadcastProjectListChange("PROJECT_DELETED", projectId);
    },
  });
  const { handleConflict: baseHandleConflict, dialog: duplicateProjectDialog } =
    useDuplicateProjectToolDialog({
      onAcknowledge: handleDuplicateAcknowledge,
    });
  const handleDiagnoseConflict = useCallback(
    (error: unknown) => baseHandleConflict(error),
    [baseHandleConflict]
  );

  useEffect(() => {
    setDepthDialogOpen(showAuditDepthDialog);
  }, [showAuditDepthDialog, setDepthDialogOpen]);

  // Fetch industries on mount
  useEffect(() => {
    const fetchIndustries = async () => {
      try {
        const fetchedIndustries = await getIndustries();
        setIndustries(fetchedIndustries ?? []);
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

  // Suggest industry based on domain keywords
  const suggestIndustryFromDomain = async (
    url: string
  ): Promise<{ id: number; name: string } | null> => {
    if (!url || industries.length === 0) return null
    try {
      setIsAnalyzingIndustry(true)
      return matchIndustryFromDomain(url, industries)
    } catch (error) {
      console.error("Error suggesting industry:", error)
      return null
    } finally {
      setIsAnalyzingIndustry(false)
    }
  }

  /** Tear down an in-flight diagnose and delete the orphan project when still uncommitted. */
  const abortDiagnoseScan = useCallback(
    async (opts?: { clearDomain?: boolean }) => {
      diagnoseStopRequestedRef.current = true;
      clearScanPoll();
      activeScanSessionIdRef.current = null;
      setIsScanning(false);
      setIsCreatingProject(false);
      setIsStoppingScan(false);
      setScanProgress(0);
      setCurrentActivity("");
      setScanResults(null);
      if (opts?.clearDomain) {
        setDomainUrl("");
      }
      const rolledBack = await rollbackDiagnoseProject();
      if (!rolledBack) {
        clearDiagnoseFlow();
        setCreatedProject(null);
      }
    },
    [clearScanPoll, rollbackDiagnoseProject, clearDiagnoseFlow]
  );

  // Handle Start Smart Scan button click (Step 1 -> Step 2, auto-creates project)
  const handleStopQuickScan = async () => {
    if (!isScanning && !isCreatingProject) return;
    setIsStoppingScan(true);
    diagnoseStopRequestedRef.current = true;
    const sessionId = activeScanSessionIdRef.current;
    try {
      if (sessionId) {
        const { AuditApiService } = await import("@/lib/audit-api");
        await AuditApiService.cancelQuickScan(sessionId);
      }
    } catch (error) {
      console.warn("Failed to cancel quick scan on server:", error);
    } finally {
      await abortDiagnoseScan();
      setIsStoppingScan(false);
      toast({
        title: "Quick Scan stopped",
        description: "The diagnosis scan was cancelled before it completed.",
      });
    }
  };

  const handleStartSmartScan = async () => {
    const validation = validateScanUrlInput(domainUrl)
    if (!validation.ok) {
      toast({
        title: domainUrl.trim() ? "Invalid URL" : "Error",
        description: validation.error,
        variant: "destructive",
      })
      return
    }
    const url = validation.url

    diagnoseStopRequestedRef.current = false
    setScanResults(null)
    setIsCreatingProject(true)
    console.info("[diagnose] Starting smart scan for URL:", url)
    try {
      const created = await createDiagnoseProjectForUrl({
        url,
        industries,
        suggestIndustry: suggestIndustryFromDomain,
        isStopped: () => diagnoseStopRequestedRef.current,
      })
      if (!created.ok) {
        if (created.reason === "no_industry") {
          toast({
            title: "Error",
            description: created.message,
            variant: "destructive",
          })
        }
        setIsCreatingProject(false)
        return
      }

      const { project, suggestedName } = created
      console.info("[diagnose] Project created:", {
        projectId: project.id,
        domain: project.project_domain_url || url,
      })

      beginDiagnoseFlow(project.id)

      if (diagnoseStopRequestedRef.current) {
        await abortDiagnoseScan()
        return
      }

      setCreatedProject({
        id: project.id,
        name: project.name ?? project.project_name ?? suggestedName,
        url: project.project_domain_url || url,
        analyticsTool: project.project_analytics_tool,
        detectedTools: project.project_detected_tools,
      })

      refreshProjectsList().catch(() => {})
      setIsScanning(true)
      setScanProgress(0)
      setCurrentActivity("Initializing...")
      startSmartScan(project.id, project.project_domain_url || url)
    } catch (error: unknown) {
      console.error("[diagnose] Failed to create project:", error)
      toast({
        title: "Error",
        description:
          error instanceof Error ? error.message : "Failed to create project. Please try again.",
        variant: "destructive",
      })
      setIsCreatingProject(false)
    }
  }

  const persistDetectedAuditTypes = useCallback((projectId: number, results: any) => {
    // Shared with the create-project wizard — keeps RecentProjectsSummary + audit dashboard in sync.
    persistDetectedAuditTypesForProject(projectId, results);
  }, []);

  // Start smart scan and track progress
  const startSmartScan = async (projectId: number, url: string) => {
    try {
      clearScanPoll();
      scanPollCancelledRef.current = false;
      activeScanSessionIdRef.current = null;

      const { AuditApiService } = await import("@/lib/audit-api");
      
      const scanUrl = ensureScanUrl(url);
      
      // Start the quick scan
      const scanResponse = await AuditApiService.quickAnalyticsScan({
        project_id: projectId,
        url: scanUrl,
      });

      if (!scanResponse.scan_session_id) {
        throw new Error("Failed to start scan: No session ID returned");
      }
      activeScanSessionIdRef.current = scanResponse.scan_session_id;

      // Poll for progress
      const maxDuration = 5 * 60 * 1000; // 5 minutes
      const startTime = Date.now();
      const interval = 500; // 500ms
      const isCancelled = () => scanPollCancelledRef.current

      const poll = async () => {
        if (isCancelled()) return;

        try {
          const status = await AuditApiService.getQuickScanStatus(
            scanResponse.scan_session_id
          );

          if (isCancelled()) return;

          setScanProgress(status.progress_percentage ?? 0);
          setCurrentActivity(status.current_activity ?? "Scanning...");

          if (status.status === "CANCELLED") {
            setIsScanning(false);
            setIsCreatingProject(false);
            setIsStoppingScan(false);
            activeScanSessionIdRef.current = null;
            setCurrentActivity("Scan cancelled");
            return;
          }

          if (status.status === "COMPLETED") {
            if (isCancelled()) return;

            setIsScanning(false);
            setScanProgress(100);
            setCurrentActivity("Scan complete");
            
            const results = await AuditApiService.getQuickScanResults(
              scanResponse.scan_session_id
            );

            if (isCancelled()) return;
            
            setScanResults(results);
            const outcome = await handleQuickScanCompleted(
              {
                projectId,
                results,
                toast,
                handleDiagnoseConflict,
                setDetectedAuditType,
                setSelectedAnalyticsType,
                setCreatedProject,
                setProjects,
                setIsCreatingProject,
              },
              scanUrl,
              persistDetectedAuditTypes
            );
            if (outcome === "conflict") return;
            setShowAuditDepthDialog(true);
            return;
          }

          if (status.status === "FAILED") {
            if (isCancelled()) return;

            const errorMessage = status.error ?? "Scan failed";
            const failedOutcome = await handleQuickScanFailedStatus({
              errorMessage,
              toast,
              abortDiagnoseScan,
            });
            if (failedOutcome === "handled") return;
            throw new Error(errorMessage);
          }

          if (Date.now() - startTime < maxDuration) {
            if (!isCancelled()) {
              scheduleScanPoll(() => {
                void poll();
              }, interval);
            }
            return;
          }

          if (isCancelled()) return;
          throw new Error("Scan timeout");
        } catch (error: unknown) {
          await handleQuickScanPollError({
            error,
            startTime,
            interval,
            toast,
            abortDiagnoseScan,
            scheduleScanPoll,
            poll: () => {
              void poll();
            },
            isCancelled,
          });
        }
      };

      void poll();
    } catch (error: unknown) {
      console.error("Failed to start scan:", error);

      const status = error instanceof ApiError ? error.status : 0;
      const errorMessage =
        error instanceof Error
          ? error.message
          : "Failed to start scan. Please try again.";

      await abortDiagnoseScan();

      if (status === 429) {
        toast({
          title: "Too many scans running",
          description:
            "Another Quick Scan is still finishing. Wait a few seconds, then try Diagnose again.",
          variant: "destructive",
        });
        return;
      }

      toast({
        title: "Error",
        description: errorMessage,
        variant: "destructive",
      });
    }
  };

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
      const trimmed = asString(analyticsTool);
      if (!projectId || !trimmed) return;
      try {
        await persistProjectSelectedTool(projectId, trimmed);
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
    [toast, handleDiagnoseConflict]
  );

  /** Shared path for dashboard “Run audit” after depth (or non-admin default 25-page audit). */
  const runDashboardPresenceAudit = useCallback(
    async (
      depth: string,
      auditTypes: AuditType[],
      interactionScope?: string[],
      showInfrastructureIssues = false,
      urls?: string[],
      discoveryMode = resolveDiscoveryModeForApi(),
      scanType?: string,
      tierScope?: {
        mode?: string
        tierKeys?: string[]
        byTier?: Record<string, string[]>
      }
    ): Promise<boolean> => {
      if (!createdProject) {
        toast({
          title: "Error",
          description: "Project information is missing. Please try again.",
          variant: "destructive",
        });
        return false;
      }

      if (!auditTypes.length) {
        toast({
          title: "Error",
          description: "Select at least one platform to audit.",
          variant: "destructive",
        });
        return false;
      }

      const cleanDepth =
        depth === "manual_entry" ? "single" : asString(depth);
      if (!cleanDepth) {
        toast({
          title: "Error",
          description: "Please select a scan type.",
          variant: "destructive",
        });
        return false;
      }

      try {
        const auditUrl = ensureScanUrl(createdProject.url);

        const start = await startAnalyticsPresenceAudit({
          projectId: createdProject.id,
          url: auditUrl,
          urls,
          auditDepth: cleanDepth,
          auditTypes,
          interactionScope,
          interactionScopeMode: tierScope?.mode,
          interactionScopeTierKeys: tierScope?.tierKeys,
          interactionScopeByTier: tierScope?.byTier,
          showInfrastructureIssues,
          discoveryMode: resolveDiscoveryModeForApi(discoveryMode),
          scanType,
        });

        toast({
          title: "Audit Started!",
          description: "Your audit has been started successfully. Redirecting...",
        });

        const primaryPlatform = start.platforms[0] ?? auditTypes[0];
        if (start.primarySessionId) {
          saveActiveAuditSession({
            auditSessionId: start.primarySessionId,
            auditId: start.primaryAuditId ?? null,
            projectId: createdProject.id,
            auditDepth: cleanDepth,
            auditType: primaryPlatform,
            auditGroupId: start.auditGroupId,
            sessions: sessionsToStoredPayload(start.sessions),
            activePlatform: primaryPlatform,
            interactionScope,
            showInfrastructureIssues,
          });
        }

        setTimeout(() => {
          navigate(
            buildMultiPlatformAuditPageUrl({
              projectId: createdProject.id,
              auditDepth: cleanDepth,
              auditTypes,
              start,
              interactionScope,
            })
          );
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
    selectedAuditTypes: AuditType[],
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

    const resolvedAuditTypes =
      selectedAuditTypes.length > 0 ? selectedAuditTypes : [detectedAuditType];
    const resolvedAuditDepth = selectedAuditDepth === "entire" ? "all" : (selectedAuditDepth ?? "single");

    try {
      const auditUrl = ensureScanUrl(createdProject.url);

      const start = await startAnalyticsPresenceAudit({
        projectId: createdProject.id,
        url: auditUrl,
        urls,
        auditDepth: resolvedAuditDepth,
        auditTypes: resolvedAuditTypes,
        interactionScope: scope,
        showInfrastructureIssues: urlListFromWizard ? pendingWizardInfra : false,
      });

      toast({
        title: "URL List Audit Started",
        description: `Started audit for ${urls.length} URL${urls.length > 1 ? "s" : ""}. Redirecting...`,
      });

      setUrlListFromWizard(false);

      const primaryPlatform = start.platforms[0] ?? resolvedAuditTypes[0];
      if (start.primarySessionId) {
        saveActiveAuditSession({
          auditSessionId: start.primarySessionId,
          auditId: start.primaryAuditId ?? null,
          projectId: createdProject.id,
          auditDepth: resolvedAuditDepth,
          auditType: primaryPlatform,
          auditGroupId: start.auditGroupId,
          sessions: sessionsToStoredPayload(start.sessions),
          activePlatform: primaryPlatform,
          interactionScope: scope,
        });
      }

      setTimeout(() => {
        navigate(
          buildMultiPlatformAuditPageUrl({
            projectId: createdProject.id,
            auditDepth: resolvedAuditDepth,
            auditTypes: resolvedAuditTypes,
            start,
            interactionScope: scope,
          })
        );
      }, 500);
    } catch (error: any) {
      console.error("Failed to start URL list audit:", error);
      toast({
        title: "Error",
        description: `Failed to start URL list audit: ${error?.message ?? "Unknown error"}. Please try again.`,
        variant: "destructive",
      });
    }
  };

  // Handle Audit Depth Confirm (Dialog -> Redirect)
  const handleAuditDepthConfirm = async (
    payload: AuditDepthConfirmPayload
  ): Promise<boolean> => {
    markDiagnoseFlowCommitted();
    if (createdProject) {
      const analyticsTool = resolveProjectAnalyticsToolFromSelection({
        selectedToolIds: payload.selectedToolIds,
        auditType: payload.auditType,
      });
      if (analyticsTool) {
        try {
          await applySelectedAnalyticsTool(createdProject.id, analyticsTool);
        } catch {
          return false;
        }
      }
    }

    const auditTypes =
      payload.auditTypes && payload.auditTypes.length > 0
        ? payload.auditTypes
        : [(payload.auditType as AuditType) || detectedAuditType];

    const ok = await runDashboardPresenceAudit(
      payload.depth,
      auditTypes,
      payload.interactionScope,
      payload.showInfrastructureIssues,
      payload.urls,
      resolveDiscoveryModeForApi(payload.discoveryMode),
      payload.scanType,
      {
        mode: payload.interactionScopeMode,
        tierKeys: payload.interactionScopeTierKeys,
        byTier: payload.interactionScopeByTier,
      }
    );
    if (ok) {
      setShowAuditDepthDialog(false);
    }
    return ok;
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
    broadcastProjectListChange("PROJECT_CREATED");
  }, [broadcastProjectListChange]);

  const refreshProjectsList = useCallback(async () => {
    broadcastProjectListChange("PROJECT_CREATED");
  }, [broadcastProjectListChange]);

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
      broadcastProjectListChange("PROJECT_DELETED", projectToDelete);
      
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
  }, [toast, projectToDelete, broadcastProjectListChange]);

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
              <p className="font-medium">{selectedProject.industry ?? "N/A"}</p>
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

        {/* Delete Button — hidden for read-only viewers */}
        {!isViewerRole(userRole) ? (
          <div className="flex justify-end gap-4">
            <Button
              variant="destructive"
              onClick={() => handleDeleteProject(selectedProject.id)}
            >
              Delete Project
            </Button>
          </div>
        ) : null}
      </div>
      );
    }
    return null;
  }, [loadingDetails, detailsError, selectedProject, handleDeleteProject, userRole]);

  const userFirstName = getStoredUserFirstName();

  return (
    <div className="flex h-full min-h-full flex-col overflow-x-hidden bg-white">
      <div className="flex min-h-0 w-full flex-1 flex-col px-6 py-8 md:px-10 md:py-10">
        {/* Centered diagnose content */}
        <div className="flex flex-1 flex-col items-center justify-center text-center">
          {!showAuditDepthDialog ? (
            <div className="mb-8 flex w-full max-w-[420px] items-center justify-center">
              <img
                src="/welcome.png"
                alt="Website diagnosis illustration"
                className="h-auto w-full max-w-[340px] object-contain select-none sm:max-w-[380px]"
                draggable={false}
              />
            </div>
          ) : null}

          <div className="w-full max-w-[640px] space-y-3">
            {isProjectsLoading ? (
              <>
                <div className="h-4 w-40 rounded bg-gray-200/80 animate-pulse" />
                <div className="h-12 w-full max-w-md rounded bg-gray-200/80 animate-pulse" />
                <div className="h-4 w-full max-w-sm rounded bg-gray-200/80 animate-pulse" />
              </>
            ) : (
              <>
                <p className="text-sm font-medium text-[#5F6368] sm:text-base">
                  Welcome back,{" "}
                  <span className="font-semibold text-primary">{userFirstName}</span>
                </p>
                <h2 className="text-[34px] font-bold leading-[1.15] tracking-tight text-[#202124] sm:text-[40px] lg:text-[44px]">
                  {isViewerRole(userRole) ? (
                    <>Website diagnostics overview</>
                  ) : (
                    <>
                      What site should we{" "}
                      <span className="text-primary">diagnose?</span>
                    </>
                  )}
                </h2>
                <p className="mx-auto max-w-[480px] text-center text-[15px] leading-relaxed text-[#6B7280] sm:text-base">
                  Enter your website URL and we&apos;ll run a comprehensive health
                  check to identify issues and opportunities.
                </p>
              </>
            )}
          </div>

          {/* URL diagnose bar — viewers are read-only */}
          {!isViewerRole(userRole) ? (
            <div className="mt-8 w-full max-w-[720px]">
              <div className="flex h-14 w-full items-center gap-3 rounded-full border border-[#E8ECEF] bg-white py-1.5 pl-3 pr-1.5 text-left shadow-[0_8px_30px_rgba(25,135,84,0.12)] ring-1 ring-primary/10">
                <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary-50 text-primary">
                  <Globe className="h-4 w-4" strokeWidth={1.75} />
                </span>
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
                  className="min-w-0 flex-1 bg-transparent text-[15px] text-[#374151] placeholder:text-[#9AA0A6] focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !isScanning && !isCreatingProject) {
                      handleStartSmartScan();
                    }
                  }}
                />
                {isScanning && <CircularProgress progress={scanProgress} size={32} />}
                {isScanning || isStoppingScan || isCreatingProject ? (
                  <Button
                    type="button"
                    onClick={() => void handleStopQuickScan()}
                    disabled={isStoppingScan}
                    variant="destructive"
                    className="h-11 shrink-0 gap-1.5 rounded-full px-6 text-sm font-semibold shadow-none"
                    title="Stop Quick Scan"
                  >
                    <Square className="h-3.5 w-3.5 fill-current" strokeWidth={1.5} />
                    {isStoppingScan ? "Stopping..." : "Stop"}
                  </Button>
                ) : (
                  <Button
                    onClick={handleStartSmartScan}
                    disabled={!domainUrl.trim()}
                    className="h-11 shrink-0 gap-1.5 rounded-full bg-primary px-6 text-sm font-semibold text-white shadow-none hover:bg-primary-600 disabled:opacity-50"
                  >
                    <Sparkles className="h-4 w-4" strokeWidth={1.5} />
                    Diagnose Site
                  </Button>
                )}
              </div>
              {isScanning && currentActivity ? (
                <p className="mt-3 text-center text-xs text-[#5F6368]">
                  {currentActivity}
                </p>
              ) : null}
            </div>
          ) : null}

          {showAuditDepthDialog && createdProject ? (
            <div className="mt-10 w-full text-left">
              <AuditDepthDialog
                variant="inline"
                open={showAuditDepthDialog}
                onClose={() => {
                  setShowAuditDepthDialog(false)
                  handleDepthDialogClose()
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
                preselectDetectedTools
              />
            </div>
          ) : null}
        </div>

        <p className="mt-auto flex items-center justify-center gap-1.5 pb-2 pt-8 text-center text-xs text-[#9AA0A6]">
          <Lock className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
          We respect your privacy. Your data is secure and never shared.
        </p>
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
            ? (() => {
                if (detectedAuditType === "gtm") return "Google Tag Manager (GTM)"
                if (detectedAuditType === "aep_websdk") return "AEP Web SDK"
                return "Adobe Launch"
              })()
            : undefined
        }
      />

      {duplicateProjectDialog}
    </div>
  );
}
