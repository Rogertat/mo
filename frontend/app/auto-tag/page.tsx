"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { asString } from "@/lib/as-string"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  CheckCircle,
  Search,
  Filter,
  ArrowDownWideNarrow,
  Play,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useEffect, useState, useMemo, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { fetchActiveImplementations } from "@/lib/api/autotag-api";
import {
  getProjectsPage,
  type Project,
  type ProjectStage,
  getAutotagStats,
} from "@/app/actions";
import { Input } from "@/components/ui/input";
import { AutoTagConfigureForm } from "@/components/auto-tag-configure-form"; // Import the new component
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  DropdownMenuSub,
  DropdownMenuSubTrigger,
  DropdownMenuSubContent,
} from "@/components/ui/dropdown-menu";

import { useProgress } from "@/context/progress-context";
import { ProjectPagination } from "@/components/project-pagination";
import { StatCardValue } from "@/components/stat-card-value";

// Helper functions to reduce nesting levels

// Helper function to get deploy-specific status based on tagxpert_status only
const getDeployStatus = (tagxpertStatus: number): "Deployed" | "In Progress" => {
  return tagxpertStatus === 100 ? "Deployed" : "In Progress";
};

const getStatusColor = (status: string) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800";
    case "Completed":
      return "bg-green-100 text-green-800";
    case "Deployed":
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

const PROJECT_STAGES: ProjectStage[] = ["Design", "Deploy", "Validate", "Complete"];
const DEPLOY_STATUSES = ["Deployed", "In Progress"] as const;

import { formatRegionalDate } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"

const formatDate = (dateStr: string) => formatRegionalDate(dateStr)

const createProjectDetails = (project: Project) => {
  return {
    project_title: project.name,
    project_domain: project.domain,
    project_platform: project.platform,
    project_details: null,
  };
};

const createFullProjectDetails = (project: Project, details: any) => {
  return {
    project_id: project.id,
    project_title: project.name,
    project_platform: project.platform,
    project_domain: project.domain,
    details,
    created_date: formatDate(project.createdDate ?? ""),
    updated_date: formatDate(project.createdDate ?? ""),
  };
};

export default function AutoTagPage() {
  useRegionalTime()
  const [isConfigureModalOpen, setIsConfigureModalOpen] = useState(false); // New state for configure modal
  const [selectedProjectForConfigure, setSelectedProjectForConfigure] =
    useState<Project | null>(null); // New state for selected project
  const [projects, setProjects] = useState<Project[]>([]);
  const [eligibleProjectIds, setEligibleProjectIds] = useState<number[]>([]);
  const [isProjectsLoading, setIsProjectsLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [filterIndustry, setFilterIndustry] = useState("");
  const [filterPlatform, setFilterPlatform] = useState("");
  const [filterTool, setFilterTool] = useState("");
  const [filterStage, setFilterStage] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">(
    "newest"
  );

  // Autotag stats state
  const [autotagStats, setAutotagStats] = useState({
    auto_tags_initiated: 0,
    successful_integrations: 0,
    integration_errors: 0,
  });
  const [isStatsLoading, setIsStatsLoading] = useState(true);

  const { setCurrentMainStep, setCurrentSubStep } = useProgress();
  const navigate = useNavigate();

  /** Deploy jobs still running server-side (for resume / redirect). */
  const [activeImplementations, setActiveImplementations] = useState<
    { project_id: number; implementation_id: string; config_id: number | null }[]
  >([]);
  const [isNonAdminUser, setIsNonAdminUser] = useState(false);

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [totalCount, setTotalCount] = useState(0);
  const [totalPages, setTotalPages] = useState(1);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchTerm), 300);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  useEffect(() => {
    setCurrentPage(1);
  }, [debouncedSearch, filterIndustry, filterPlatform, filterTool, filterStage, filterStatus, sortOrder]);

  const fetchProjectsPage = useCallback(async () => {
    setIsProjectsLoading(true);
    try {
      const result = await getProjectsPage({
        q: debouncedSearch ?? undefined,
        industry: filterIndustry ?? undefined,
        platform: filterPlatform ?? undefined,
        analyticsTool: filterTool ?? undefined,
        stage: filterStage ?? undefined,
        excludeStages: isNonAdminUser ? undefined : "Design",
        sort: sortOrder ?? "newest",
        page: currentPage,
        pageSize,
      });
      let pageProjects = result.projects;
      if (filterStatus) {
        pageProjects = pageProjects.filter(
          (project) => getDeployStatus(project.tagxpertStatus) === filterStatus
        );
      }
      setProjects(pageProjects);
      setTotalCount(result.count);
      setTotalPages(result.totalPages);
    } finally {
      setIsProjectsLoading(false);
    }
  }, [
    debouncedSearch,
    filterIndustry,
    filterPlatform,
    filterTool,
    filterStage,
    filterStatus,
    sortOrder,
    currentPage,
    pageSize,
    isNonAdminUser,
  ]);

  const fetchEligibleProjectIds = useCallback(async () => {
    if (isNonAdminUser) {
      setEligibleProjectIds([]);
      return;
    }
    try {
      const result = await getProjectsPage({
        excludeStages: "Design",
        pageSize: 500,
        page: 1,
      });
      setEligibleProjectIds(result.projects.map((p) => p.id));
    } catch {
      setEligibleProjectIds([]);
    }
  }, [isNonAdminUser]);

  useEffect(() => {
    const userData = sessionStorage.getItem("user") ?? localStorage.getItem("user");
    if (userData) {
      try {
        const parsed = JSON.parse(userData);
        const role = asString(parsed?.role).toLowerCase();
        setIsNonAdminUser(role.length > 0 && role !== "admin");
      } catch {
        setIsNonAdminUser(false);
      }
    } else {
      setIsNonAdminUser(false);
    }
  }, []);

  useEffect(() => {
    const fetchAutotagStats = async () => {
      try {
        const stats = await getAutotagStats();
        setAutotagStats(stats);
      } finally {
        setIsStatsLoading(false);
      }
    };

    void fetchAutotagStats();
    setCurrentMainStep("auto-tag");
    setCurrentSubStep("configure");
  }, [setCurrentMainStep, setCurrentSubStep]);

  useEffect(() => {
    fetchProjectsPage().catch(() => {});
  }, [fetchProjectsPage]);

  useEffect(() => {
    fetchEligibleProjectIds().catch(() => {});
  }, [fetchEligibleProjectIds]);

  const refreshActiveImplementations = useCallback(async () => {
    try {
      const active = await fetchActiveImplementations();
      setActiveImplementations(active);
    } catch (e) {
      console.warn("Could not load active implementations:", e);
      setActiveImplementations([]);
    }
  }, []);

  useEffect(() => {
    refreshActiveImplementations().catch(() => {});
  }, [refreshActiveImplementations]);

  useEffect(() => {
    if (eligibleProjectIds.length === 0 || activeImplementations.length === 0) {
      return;
    }
    const eligibleIds = new Set(eligibleProjectIds);
    const matches = activeImplementations.filter((a) =>
      eligibleIds.has(a.project_id)
    );
    if (matches.length === 1) {
      const m = matches[0];
      navigate(
        `/deploy/process/${m.project_id}?implementationId=${encodeURIComponent(m.implementation_id)}`,
        { replace: true }
      );
    }
  }, [eligibleProjectIds, activeImplementations, navigate]);

  // Listen for project status updates
  useEffect(() => {
    const channel = new BroadcastChannel("project-updates");
    channel.onmessage = (event) => {
      if (event.data.type === "PROJECT_STATUS_UPDATED") {
        fetchProjectsPage().catch(() => {});
        fetchEligibleProjectIds().catch(() => {});
        getAutotagStats().then(setAutotagStats).catch(() => {});
        refreshActiveImplementations().catch(() => {});
      }
    };

    return () => {
      channel.close();
    };
  }, [fetchProjectsPage, fetchEligibleProjectIds, refreshActiveImplementations]);

  const uniqueIndustries = useMemo(() => {
    const values = projects.map((p) => p.industry).filter(Boolean) as string[];
    if (filterIndustry) values.push(filterIndustry);
    return [...new Set(values)];
  }, [projects, filterIndustry]);
  const uniquePlatforms = useMemo(() => {
    const values = projects.map((p) => p.platform).filter(Boolean);
    if (filterPlatform) values.push(filterPlatform);
    return [...new Set(values)];
  }, [projects, filterPlatform]);
  const uniqueTools = useMemo(() => {
    const values = projects.map((p) => p.analyticsTool).filter(Boolean);
    if (filterTool) values.push(filterTool);
    return [...new Set(values)];
  }, [projects, filterTool]);
  const uniqueStages = PROJECT_STAGES;
  const uniqueStatuses = DEPLOY_STATUSES;

  const handleOpenConfigureModal = async (project: Project) => {
    const active = activeImplementations.find(
      (a) => a.project_id === project.id
    );
    if (active) {
      navigate(
        `/deploy/process/${project.id}?implementationId=${encodeURIComponent(active.implementation_id)}`
      );
      return;
    }
    try {
      // Use the ProjectsApi method instead of direct fetch
      const { ProjectsApi } = await import("@/lib/api/projects-api");
      const projectCompleteDetails =
        await ProjectsApi.getProjectCompleteDetails(project.id);
      
      // Build the structure exactly as required
      const goals =
        projectCompleteDetails.details?.goals ?? projectCompleteDetails.goals ?? [];
      const details = {
        goals,
        ...createProjectDetails(project),
      };
      const fullDetails = createFullProjectDetails(project, details);
      
      // Store the complete details in session storage
      sessionStorage.setItem(
        "project_complete_details",
        JSON.stringify(fullDetails)
      );
      console.log(
        " Project complete details stored in session:",
        fullDetails
      );
      // Set the selected project and open the modal
      setSelectedProjectForConfigure(project);
      setIsConfigureModalOpen(true);
    } catch (error) {
      console.error("❌ Error fetching project complete details:", error);
      // Still open the modal even if API call fails
      setSelectedProjectForConfigure(project);
      setIsConfigureModalOpen(true);
    }
  };

  const handleCloseConfigureModal = () => {
    setIsConfigureModalOpen(false);
    setSelectedProjectForConfigure(null);
  };

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="flex items-center justify-between space-y-2">
        <div>
          <div className="flex items-center space-x-2">
            <h2 className="text-xl md:text-2xl font-bold tracking-tight">
              Deploy Dashboard
            </h2>
          </div>
          <div className="flex items-center space-x-2 mt-1">
            <p className="text-sm text-muted-foreground">
            </p>
          </div>
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Deploys Initiated
            </CardTitle>
            <Play className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <StatCardValue
              isLoading={isStatsLoading}
              value={autotagStats.auto_tags_initiated}
              className="text-xl font-bold"
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Successful Integrations
            </CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <StatCardValue
              isLoading={isStatsLoading}
              value={autotagStats.successful_integrations}
              className="text-xl font-bold"
            />
          </CardContent>
        </Card>
      </div>

      {/* Websites List */}
      <div className="space-y-4 border border-gray-200 rounded-md p-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-lg font-semibold tracking-tight">
              Websites
            </h3>
          </div>
          <div className="flex items-center gap-2 w-full sm:w-auto">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                type="search"
                placeholder="Search websites..."
                className="w-full rounded-lg bg-background pl-8"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="shrink-0">
                  <Filter className="h-4 w-4" />
                  <span className="sr-only">Filter websites</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[200px]">
                <DropdownMenuLabel>Filter by</DropdownMenuLabel>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Industry</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup
                      value={filterIndustry}
                      onValueChange={setFilterIndustry}
                    >
                      <DropdownMenuRadioItem value="">
                        All
                      </DropdownMenuRadioItem>
                      {uniqueIndustries.filter(Boolean).map((industry) => (
                        <DropdownMenuRadioItem key={industry} value={industry!}>
                          {industry}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Platform</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup
                      value={filterPlatform}
                      onValueChange={setFilterPlatform}
                    >
                      <DropdownMenuRadioItem value="">
                        All
                      </DropdownMenuRadioItem>
                      {uniquePlatforms.map((platform) => (
                        <DropdownMenuRadioItem key={platform} value={platform}>
                          {platform}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>
                    Analytics Tool
                  </DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup
                      value={filterTool}
                      onValueChange={setFilterTool}
                    >
                      <DropdownMenuRadioItem value="">
                        All
                      </DropdownMenuRadioItem>
                      {uniqueTools.map((tool) => (
                        <DropdownMenuRadioItem key={tool} value={tool}>
                          {displayAnalyticsToolLabel(tool)}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Stage</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup
                      value={filterStage}
                      onValueChange={setFilterStage}
                    >
                      <DropdownMenuRadioItem value="">
                        All
                      </DropdownMenuRadioItem>
                      {uniqueStages.map((stage) => (
                        <DropdownMenuRadioItem key={stage} value={stage}>
                          {stage}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Status</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup
                      value={filterStatus}
                      onValueChange={setFilterStatus}
                    >
                      <DropdownMenuRadioItem value="">
                        All
                      </DropdownMenuRadioItem>
                      {uniqueStatuses.map((status) => (
                        <DropdownMenuRadioItem key={status} value={status}>
                          {status}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
              </DropdownMenuContent>
            </DropdownMenu>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="shrink-0">
                  <ArrowDownWideNarrow className="h-4 w-4" />
                  <span className="sr-only">Sort websites</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[180px]">
                <DropdownMenuLabel>Sort by</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuRadioGroup
                  value={sortOrder}
                  onValueChange={setSortOrder as (value: string) => void}
                >
                  <DropdownMenuRadioItem value="newest">
                    Newest First
                  </DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="oldest">
                    Oldest First
                  </DropdownMenuRadioItem>
                </DropdownMenuRadioGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
        <div className="rounded-md border border-gray-200">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-7">Website Name</TableHead>
                <TableHead className="text-center">Analytics Tool</TableHead>
                <TableHead className="text-center">Platform</TableHead>
                <TableHead className="text-center">Industry</TableHead>
                <TableHead className="text-center">Status</TableHead>
                <TableHead className="text-center">Created Date</TableHead>
                <TableHead className="text-center">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isProjectsLoading && (
                <TableRow>
                  <TableCell colSpan={7} className="text-center py-8 text-muted-foreground">
                    Loading projects...
                  </TableCell>
                </TableRow>
              )}
              {!isProjectsLoading && projects.length === 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="text-center py-8 text-muted-foreground">
                    No projects found
                  </TableCell>
                </TableRow>
              )}
              {!isProjectsLoading && projects.length > 0 &&
                projects.map((project) => (
                  <TableRow key={project.id}>
                    <TableCell className="font-medium pl-7">{project.name}</TableCell>
                    <TableCell className="text-center">{displayAnalyticsToolLabel(project.analyticsTool)}</TableCell>
                    <TableCell className="text-center">{project.platform}</TableCell>
                    <TableCell className="text-center">{project.industry}</TableCell>
                    <TableCell className="text-center">
                      <Badge className={getStatusColor(getDeployStatus(project.tagxpertStatus))}>
                        {getDeployStatus(project.tagxpertStatus)}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-center">{project.createdDate}</TableCell>
                    <TableCell className="text-center">
                      <div className="flex items-center justify-center flex-wrap gap-2">
                        {activeImplementations.some(
                          (a) => a.project_id === project.id
                        ) && (
                          <Button
                            variant="default"
                            size="sm"
                            onClick={() => {
                              const a = activeImplementations.find(
                                (x) => x.project_id === project.id
                              );
                              if (a) {
                                navigate(
                                  `/deploy/process/${project.id}?implementationId=${encodeURIComponent(a.implementation_id)}`
                                );
                              }
                            }}
                          >
                            Resume deploy
                          </Button>
                        )}
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleOpenConfigureModal(project)}
                          className="text-primary"
                        >
                          Configure
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        </div>
        {/* Pagination Controls */}
        {!isProjectsLoading && totalCount > 0 && (
          <ProjectPagination
            currentPage={currentPage}
            totalPages={totalPages}
            totalCount={totalCount}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
            onPageSizeChange={(size) => {
              setPageSize(size);
              setCurrentPage(1); // Reset to first page on page size change
            }}
          />
        )}
      </div>

      {/* Configure Auto-Tag Modal */}
      <Dialog
        open={isConfigureModalOpen}
        onOpenChange={setIsConfigureModalOpen}
      >
        <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              Buy Product Pack Conqure:
            </DialogTitle>
            <DialogDescription>
            </DialogDescription>
          </DialogHeader>
          {selectedProjectForConfigure && (
            <AutoTagConfigureForm
              projectId={selectedProjectForConfigure.id}
              onClose={handleCloseConfigureModal}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
// Test

