"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Eye, ChevronLeft, ChevronRight, Search, Rocket } from "lucide-react";
import { useState, useMemo, useEffect } from "react";
import { useNavigate } from "react-router-dom";

interface Project {
  readonly id: number;
  readonly name: string;
  readonly platform: string;
  readonly domain: string;
  readonly analyticsTool?: string;
  readonly detectedTools?: string;
  readonly stage: string;
  readonly status: string;
  readonly createdDate: string;
  readonly description?: string;
  readonly industry?: string;
}

/** Match audit-dashboard: shorter labels for stored analytics tool strings. */
const displayAnalyticsToolLabel = (toolRaw: unknown): string => {
  const tool = String(toolRaw ?? "").trim();
  const lower = tool.toLowerCase();
  if (lower === "adobe experience platform web sdk" || lower.includes("experience platform web sdk")) {
    return "AEP";
  }
  if (lower === "aep web sdk" || lower === "adobe web sdk") return "AEP";
  return tool;
};

const DETECTED_AUDIT_TYPES_UPDATED_EVENT = "detected_audit_types_updated";

type AuditTypeKey = "adobe_launch" | "aep_websdk" | "gtm";

interface RecentProjectsSummaryProps {
  readonly projects: Project[];
  readonly isLoading?: boolean;
  readonly onViewProject?: (projectId: number) => void;
  readonly isAdminUser?: boolean;
}

const getStatusColor = (status: string) => {
  switch (status) {
    case "Completed":
      return "bg-green-100 text-green-800";
    case "In Progress":
      return "bg-blue-100 text-blue-800";
    // case "Warning":
    //   return "bg-yellow-100 text-yellow-800";
    // case "Issue":
    //   return "bg-red-100 text-red-800";
    default:
      return "bg-gray-100 text-gray-800";
  }
};

const getStageColor = (stage: string) => {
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

// Helper function to get dashboard-specific status based on stage
const getDashboardStatus = (stage: string): "Completed" | "In Progress" => {
  return stage === "Complete" ? "Completed" : "In Progress";
};

export function RecentProjectsSummary({
  projects,
  isLoading = false,
  onViewProject,
  isAdminUser = false,
}: RecentProjectsSummaryProps) {
  const navigate = useNavigate();
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterIndustry, setFilterIndustry] = useState<string>("all");
  const [filterStage, setFilterStage] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [detectedAuditTypesByProject, setDetectedAuditTypesByProject] = useState<Record<string, AuditTypeKey[]>>({});

  // Ensure projects is always an array
  const safeProjects = Array.isArray(projects) ? projects : [];

  // Re-sync when project rows change (e.g. analytics tool after scan) — not only when count changes.
  const projectsStorageSyncKey = useMemo(
    () =>
      [...safeProjects]
        .sort((a, b) => a.id - b.id)
        .map((p) => `${p.id}:${String(p.analyticsTool ?? "").trim()}`)
        .join("|"),
    [safeProjects]
  );

  useEffect(() => {
    const loadFromStorage = () => {
      try {
        const raw = localStorage.getItem("detected_audit_types_by_project");
        const parsed = raw ? JSON.parse(raw) : {};
        setDetectedAuditTypesByProject(parsed && typeof parsed === "object" ? parsed : {});
      } catch {
        setDetectedAuditTypesByProject({});
      }
    };
    loadFromStorage();
    if (typeof window === "undefined") return;
    window.addEventListener(DETECTED_AUDIT_TYPES_UPDATED_EVENT, loadFromStorage);
    return () => window.removeEventListener(DETECTED_AUDIT_TYPES_UPDATED_EVENT, loadFromStorage);
  }, [projectsStorageSyncKey]);

  const formatDetectedToolsLabel = (project: Project): string => {
    const types = Array.isArray(detectedAuditTypesByProject[String(project.id)])
      ? detectedAuditTypesByProject[String(project.id)]
      : [];
    const normalized = Array.from(new Set(types.map((t) => String(t || "").trim().toLowerCase())));
    const labels: string[] = [];
    if (normalized.includes("gtm")) labels.push("Google Tag Manager");
    if (normalized.includes("adobe_launch")) labels.push("Adobe Launch");
    if (normalized.includes("aep_websdk")) labels.push("AEP Web SDK");
    if (labels.length > 0) return labels.join(" + ");
    const detectedFallback = String(project.detectedTools ?? "").trim();
    if (detectedFallback) return detectedFallback;
    const fallback = String(project.analyticsTool ?? "").trim();
    if (fallback) return displayAnalyticsToolLabel(fallback);
    return "Not specified";
  };

  // Get unique values for filters
  const uniqueIndustries = useMemo(() => {
    const industries = safeProjects
      .map(p => p.industry)
      .filter((industry): industry is string => Boolean(industry))
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
    return industries;
  }, [safeProjects]);

  const uniqueStages = useMemo(() => {
    const stages = safeProjects
      .map(p => p.stage)
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
    return stages;
  }, [safeProjects]);

  const uniqueStatuses = useMemo(() => {
    const statuses = safeProjects
      .map(p => getDashboardStatus(p.stage))
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
    return statuses;
  }, [safeProjects]);

  // Filter and sort projects
  const filteredAndSortedProjects = useMemo(() => {
    let filtered = [...safeProjects];

    // Apply search filter (project name or domain)
    if (searchQuery.trim()) {
      const query = searchQuery.toLowerCase().trim();
      filtered = filtered.filter(project => 
        project.name.toLowerCase().includes(query) ||
        (project.domain && project.domain.toLowerCase().includes(query))
      );
    }

    // Apply industry filter
    if (filterIndustry !== "all") {
      filtered = filtered.filter(project => project.industry === filterIndustry);
    }

    // Apply stage filter
    if (filterStage !== "all") {
      filtered = filtered.filter(project => project.stage === filterStage);
    }

    // Apply status filter
    if (filterStatus !== "all") {
      filtered = filtered.filter(project => getDashboardStatus(project.stage) === filterStatus);
    }

    // Sort by creation date (newest first)
    return filtered.sort((a, b) => {
      const dateA = a.createdDate ? new Date(a.createdDate).getTime() : 0;
      const dateB = b.createdDate ? new Date(b.createdDate).getTime() : 0;
      return dateB - dateA;
    });
  }, [safeProjects, searchQuery, filterIndustry, filterStage, filterStatus]);

  // Reset to page 1 when filters change
  const handleFilterChange = () => {
    setCurrentPage(1);
  };

  const clearFilters = () => {
    setSearchQuery("");
    setFilterIndustry("all");
    setFilterStage("all");
    setFilterStatus("all");
    setCurrentPage(1);
  };

  const hasActiveFilters = searchQuery.trim() !== "" || filterIndustry !== "all" || filterStage !== "all" || filterStatus !== "all";

  // Calculate paginated projects
  const paginatedProjects = useMemo(() => {
    const startIdx = (currentPage - 1) * pageSize;
    return filteredAndSortedProjects.slice(startIdx, startIdx + pageSize);
  }, [filteredAndSortedProjects, currentPage, pageSize]);

  // Calculate total pages
  const totalPages = Math.ceil(filteredAndSortedProjects.length / pageSize) || 1;

  return (
    <div className="min-w-0 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-lg font-semibold">Your Website List</h3>
          <p className="text-sm text-muted-foreground">
            Showing {paginatedProjects.length} of {filteredAndSortedProjects.length}
            {safeProjects.length !== filteredAndSortedProjects.length && (
              <span> (filtered from {safeProjects.length} total)</span>
            )}
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <span className="text-sm text-muted-foreground">
            Page {currentPage} of {totalPages}
          </span>
        </div>
      </div>

      {/* Search and Filters */}
      {isAdminUser && (
        <div className="space-y-3 p-4 bg-muted/30 rounded-lg border border-border/50">
          <div className="flex flex-col sm:flex-row gap-3">
            {/* Search Bar */}
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  handleFilterChange();
                }}
                className="pl-9 bg-background"
              />
            </div>
            
          </div>

          {/* Filter Dropdowns */}
          <div className="flex flex-wrap gap-3">
            {/* Industry Filter */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-muted-foreground">Industry</label>
              <Select
                value={filterIndustry}
                onValueChange={(value) => {
                  setFilterIndustry(value);
                  handleFilterChange();
                }}
              >
                <SelectTrigger className="w-[180px] bg-background">
                  <SelectValue placeholder="All Industries" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Industries</SelectItem>
                  {uniqueIndustries.map((industry) => (
                    <SelectItem key={industry} value={industry}>
                      {industry}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Stage Filter */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-muted-foreground">Stage</label>
              <Select
                value={filterStage}
                onValueChange={(value) => {
                  setFilterStage(value);
                  handleFilterChange();
                }}
              >
                <SelectTrigger className="w-[180px] bg-background">
                  <SelectValue placeholder="All Stages" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stages</SelectItem>
                  {uniqueStages.map((stage) => (
                    <SelectItem key={stage} value={stage}>
                      {stage}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Status Filter */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-muted-foreground">Status</label>
              <Select
                value={filterStatus}
                onValueChange={(value) => {
                  setFilterStatus(value);
                  handleFilterChange();
                }}
              >
                <SelectTrigger className="w-[180px] bg-background">
                  <SelectValue placeholder="All Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  {uniqueStatuses.map((status) => (
                    <SelectItem key={status} value={status}>
                      {status}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="text-center py-8">
          <p className="text-muted-foreground">Loading projects...</p>
        </div>
      ) : filteredAndSortedProjects.length === 0 ? (
        <div className="text-center py-8">
          <p className="text-muted-foreground">
            {hasActiveFilters ? "No projects match your filters" : "No projects found"}
          </p>
          <p className="text-sm text-muted-foreground">
            {hasActiveFilters 
              ? "Try adjusting your search or filters" 
              : "Create your first project to get started"}
          </p>
          {hasActiveFilters && (
            <Button
              variant="outline"
              size="sm"
              onClick={clearFilters}
              className="mt-4"
            >
              Clear All Filters
            </Button>
          )}
        </div>
      ) : (
        <>
          <div className="max-w-full rounded-lg border border-border/50 bg-card shadow-sm overflow-hidden">
            <Table className="table-fixed w-full">
              <TableHeader>
                <TableRow className="border-b border-border/50">
                  <TableHead className="w-[17%] min-w-0">Name</TableHead>
                  <TableHead className="w-[10%] min-w-0 text-center">Industry</TableHead>
                  <TableHead className="w-[8%] min-w-0 text-center">Platform</TableHead>
                  <TableHead className="w-[21%] min-w-0 text-center">Detected Tools</TableHead>
                  <TableHead className="w-[16%] min-w-0 text-center">Selected Tool</TableHead>
                  <TableHead className="w-[11%] min-w-0 text-center">Status</TableHead>
                  <TableHead className="w-[9%] min-w-0 text-center">Stage</TableHead>
                  <TableHead className="w-[8%] min-w-0 text-center">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {paginatedProjects.map((project) => (
                  <TableRow key={project.id} className="border-b border-border/30">
                    <TableCell className="min-w-0 w-[17%] font-medium">
                      <div className="min-w-0">
                        <div className="truncate">{project.name}</div>
                        {project.domain && (
                          <div className="truncate text-xs text-muted-foreground">
                            {project.domain}
                          </div>
                        )}
                      </div>
                    </TableCell>
                    <TableCell className="w-[10%] min-w-0 text-center">
                      <div className="break-words text-sm">
                        {project.industry || "Not specified"}
                      </div>
                    </TableCell>
                    <TableCell className="w-[8%] min-w-0 text-center">
                      <div className="break-words text-sm">
                        {project.platform}
                      </div>
                    </TableCell>
                    <TableCell className="w-[21%] min-w-0 text-center">
                      <div className="break-words text-sm">
                        {formatDetectedToolsLabel(project)}
                      </div>
                    </TableCell>
                    <TableCell className="w-[16%] min-w-0 text-center">
                      <div className="break-words text-sm">
                        {project.analyticsTool?.trim() ? project.analyticsTool : "Not specified"}
                      </div>
                    </TableCell>
                    <TableCell className="w-[11%] min-w-0 text-center">
                      <Badge className={`${getStatusColor(getDashboardStatus(project.stage))} whitespace-nowrap`}>
                        {getDashboardStatus(project.stage)}
                      </Badge>
                    </TableCell>
                    <TableCell className="w-[9%] min-w-0 text-center">
                      <Badge className={`${getStageColor(project.stage)} whitespace-normal break-words text-center`}>
                        {project.stage}
                      </Badge>
                    </TableCell>
                    <TableCell className="w-[8%] min-w-0 text-center">
                      <div className="flex justify-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => onViewProject?.(project.id)}
                          className="h-8 w-8 p-0"
                          title="View Details"
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => navigate(`/deploy/configure/${project.id}`)}
                          className="h-8 w-8 p-0 text-primary"
                          title="Deploy"
                        >
                          <Rocket className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {/* Pagination Controls */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <span className="text-sm text-muted-foreground">
                  Rows per page:
                </span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setCurrentPage(1);
                  }}
                  className="border rounded px-2 py-1 text-sm"
                >
                  <option value={5}>5</option>
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                </select>
              </div>

              <div className="flex items-center space-x-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setCurrentPage(prev => Math.max(prev - 1, 1))}
                  disabled={currentPage === 1}
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </Button>
                
                <div className="flex items-center space-x-1">
                  {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                    let pageNum;
                    if (totalPages <= 5) {
                      pageNum = i + 1;
                    } else if (currentPage <= 3) {
                      pageNum = i + 1;
                    } else if (currentPage >= totalPages - 2) {
                      pageNum = totalPages - 4 + i;
                    } else {
                      pageNum = currentPage - 2 + i;
                    }

                    return (
                      <Button
                        key={pageNum}
                        variant={currentPage === pageNum ? "default" : "outline"}
                        size="sm"
                        onClick={() => setCurrentPage(pageNum)}
                        className="w-8 h-8 p-0"
                      >
                        {pageNum}
                      </Button>
                    );
                  })}
                </div>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setCurrentPage(prev => Math.min(prev + 1, totalPages))}
                  disabled={currentPage === totalPages}
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
} 

// Ensure both named and default exports for compatibility
export default RecentProjectsSummary; 
