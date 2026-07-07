"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Eye, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useState, useMemo, useEffect } from "react";
import {
  getStageBadgeClasses,
  getStatusBadgeClasses,
} from "@/lib/dashboard-ui";
import {
  anySourceIndicatesAepWebSdk,
  appendAepWebSdkToLabel,
} from "@/lib/quick-scan-detected-tools";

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

const getDashboardStatus = (stage: string): "Completed" | "In Progress" => {
  return stage === "Complete" ? "Completed" : "In Progress";
};

export function RecentProjectsSummary({
  projects,
  isLoading = false,
  onViewProject,
}: RecentProjectsSummaryProps) {
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterIndustry, setFilterIndustry] = useState<string>("all");
  const [filterStage, setFilterStage] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [detectedAuditTypesByProject, setDetectedAuditTypesByProject] = useState<Record<string, AuditTypeKey[]>>({});

  const safeProjects = Array.isArray(projects) ? projects : [];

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
    const resolveBaseLabel = (): string => {
      const labels: string[] = [];
      if (normalized.includes("gtm")) labels.push("Google Tag Manager");
      if (normalized.includes("adobe_launch")) labels.push("Adobe Analytics");
      if (normalized.includes("aep_websdk")) labels.push("AEP Web SDK");
      if (labels.length > 0) return labels.join(", ");
      const detectedFallback = String(project.detectedTools ?? "").trim();
      if (detectedFallback) return detectedFallback;
      const fallback = String(project.analyticsTool ?? "").trim();
      if (fallback) return displayAnalyticsToolLabel(fallback);
      return "Not specified";
    };
    // A stale first-hit source (old scan) must not hide AEP seen by another source.
    const base = resolveBaseLabel();
    const hasAep = anySourceIndicatesAepWebSdk(
      [normalized],
      [project.detectedTools, project.analyticsTool]
    );
    return hasAep ? appendAepWebSdkToLabel(base) : base;
  };

  const uniqueIndustries = useMemo(() => {
    return safeProjects
      .map((p) => p.industry)
      .filter((industry): industry is string => Boolean(industry))
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
  }, [safeProjects]);

  const uniqueStages = useMemo(() => {
    return safeProjects
      .map((p) => p.stage)
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
  }, [safeProjects]);

  const uniqueStatuses = useMemo(() => {
    return safeProjects
      .map((p) => getDashboardStatus(p.stage))
      .filter((value, index, self) => self.indexOf(value) === index)
      .sort();
  }, [safeProjects]);

  const filteredAndSortedProjects = useMemo(() => {
    let filtered = [...safeProjects];

    if (searchQuery.trim()) {
      const query = searchQuery.toLowerCase().trim();
      filtered = filtered.filter(
        (project) =>
          project.name.toLowerCase().includes(query) ||
          (project.domain && project.domain.toLowerCase().includes(query))
      );
    }

    if (filterIndustry !== "all") {
      filtered = filtered.filter((project) => project.industry === filterIndustry);
    }

    if (filterStage !== "all") {
      filtered = filtered.filter((project) => project.stage === filterStage);
    }

    if (filterStatus !== "all") {
      filtered = filtered.filter((project) => getDashboardStatus(project.stage) === filterStatus);
    }

    return filtered.sort((a, b) => {
      const dateA = a.createdDate ? new Date(a.createdDate).getTime() : 0;
      const dateB = b.createdDate ? new Date(b.createdDate).getTime() : 0;
      return dateB - dateA;
    });
  }, [safeProjects, searchQuery, filterIndustry, filterStage, filterStatus]);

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

  const hasActiveFilters =
    searchQuery.trim() !== "" ||
    filterIndustry !== "all" ||
    filterStage !== "all" ||
    filterStatus !== "all";

  const paginatedProjects = useMemo(() => {
    const startIdx = (currentPage - 1) * pageSize;
    return filteredAndSortedProjects.slice(startIdx, startIdx + pageSize);
  }, [filteredAndSortedProjects, currentPage, pageSize]);

  const totalPages = Math.ceil(filteredAndSortedProjects.length / pageSize) || 1;

  return (
    <div className="website-list-panel min-w-0">
      {/* Panel header */}
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <h3 className="text-base font-semibold text-[#202124]">Your Website List</h3>
          <p className="mt-1 text-[13px] text-[#5F6368]">
            Showing {paginatedProjects.length} of {filteredAndSortedProjects.length}
          </p>
        </div>
        <span className="shrink-0 text-[13px] text-[#5F6368]">
          Page {currentPage} of {totalPages}
        </span>
      </div>

      {/* Filter box */}
      <div className="website-list-filter-box mb-5 space-y-3">
        <div className="relative">
          <Search
            className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
            strokeWidth={1.5}
          />
          <Input
            placeholder="Search"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              handleFilterChange();
            }}
            className="h-10 rounded-lg border-[#E8ECEF] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <label className="text-[10px] font-semibold uppercase tracking-[0.06em] text-[#8D949C]">
              Industry
            </label>
            <Select
              value={filterIndustry}
              onValueChange={(value) => {
                setFilterIndustry(value);
                handleFilterChange();
              }}
            >
              <SelectTrigger className="h-10 rounded-lg border-[#E8ECEF] bg-white text-[13px] font-normal text-[#202124] shadow-none">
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

          <div className="flex flex-col gap-1.5">
            <label className="text-[10px] font-semibold uppercase tracking-[0.06em] text-[#8D949C]">
              Stage
            </label>
            <Select
              value={filterStage}
              onValueChange={(value) => {
                setFilterStage(value);
                handleFilterChange();
              }}
            >
              <SelectTrigger className="h-10 rounded-lg border-[#E8ECEF] bg-white text-[13px] font-normal text-[#202124] shadow-none">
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

          <div className="flex flex-col gap-1.5">
            <label className="text-[10px] font-semibold uppercase tracking-[0.06em] text-[#8D949C]">
              Status
            </label>
            <Select
              value={filterStatus}
              onValueChange={(value) => {
                setFilterStatus(value);
                handleFilterChange();
              }}
            >
              <SelectTrigger className="h-10 rounded-lg border-[#E8ECEF] bg-white text-[13px] font-normal text-[#202124] shadow-none">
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

      {isLoading ? (
        <div className="py-12 text-center text-sm text-[#5F6368]">Loading projects...</div>
      ) : filteredAndSortedProjects.length === 0 ? (
        <div className="py-12 text-center">
          <p className="text-sm text-[#5F6368]">
            {hasActiveFilters ? "No projects match your filters" : "No projects found"}
          </p>
          <p className="mt-1 text-[13px] text-[#9AA0A6]">
            {hasActiveFilters
              ? "Try adjusting your search or filters"
              : "Diagnose a site above to get started"}
          </p>
          {hasActiveFilters && (
            <Button variant="outline" size="sm" onClick={clearFilters} className="mt-4 rounded-lg">
              Clear All Filters
            </Button>
          )}
        </div>
      ) : (
        <>
          {/* Table with outer border */}
          <div className="overflow-x-auto rounded-lg border border-[#D1D5DB]">
            <table className="w-full min-w-[960px] border-collapse">
              <thead>
                <tr className="website-list-table-head border-b border-[#D1D5DB]">
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Name</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Industry</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Platform</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Detected Tools</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Selected Tool</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Status</th>
                  <th className="dashboard-table-head px-4 py-3 text-left font-semibold">Stage</th>
                  <th className="dashboard-table-head px-4 py-3 text-center font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody>
                {paginatedProjects.map((project) => {
                  const dashboardStatus = getDashboardStatus(project.stage);
                  return (
                    <tr
                      key={project.id}
                      className="border-b border-[#D1D5DB] last:border-b-0 hover:bg-[#FAFBFB]"
                    >
                      <td className="px-4 py-4 align-middle">
                        <div className="min-w-0">
                          <div className="truncate text-[13px] font-semibold text-[#202124]">
                            {project.name}
                          </div>
                          {project.domain && (
                            <div className="mt-0.5 truncate text-[11px] text-[#9AA0A6]">
                              {project.domain}
                            </div>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-4 align-middle">
                        <span className="text-[13px] font-medium text-primary">
                          {project.industry || "Other"}
                        </span>
                      </td>
                      <td className="px-4 py-4 align-middle text-[13px] text-[#202124]">
                        {project.platform}
                      </td>
                      <td className="max-w-[200px] px-4 py-4 align-middle">
                        <span className="line-clamp-2 text-[13px] leading-snug text-[#202124]">
                          {formatDetectedToolsLabel(project)}
                        </span>
                      </td>
                      <td className="px-4 py-4 align-middle text-[13px] text-[#202124]">
                        {project.analyticsTool?.trim() ? project.analyticsTool : "Not specified"}
                      </td>
                      <td className="px-4 py-4 align-middle">
                        <span
                          className={`inline-flex rounded-full px-3 py-1 text-[11px] font-medium ${getStatusBadgeClasses(dashboardStatus)}`}
                        >
                          {dashboardStatus}
                        </span>
                      </td>
                      <td className="px-4 py-4 align-middle">
                        <span
                          className={`inline-flex rounded-full px-3 py-1 text-[11px] font-medium ${getStageBadgeClasses(project.stage)}`}
                        >
                          {project.stage}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-center align-middle">
                        <button
                          type="button"
                          onClick={() => onViewProject?.(project.id)}
                          className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[#9AA0A6] transition-colors hover:bg-[#F3F4F4] hover:text-[#5F6368]"
                          title="View Details"
                        >
                          <Eye className="h-4 w-4" strokeWidth={1.5} />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination footer */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-[#E8ECEF] pt-4">
            <div className="flex items-center gap-2">
              <span className="text-[13px] text-[#5F6368]">Rows per page:</span>
              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setCurrentPage(1);
                }}
                className="h-8 rounded-lg border border-[#E8ECEF] bg-white px-2 text-[13px] text-[#202124]"
              >
                <option value={5}>5</option>
                <option value={10}>10</option>
                <option value={20}>20</option>
                <option value={50}>50</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setCurrentPage((prev) => Math.max(prev - 1, 1))}
                disabled={currentPage === 1}
                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#E8ECEF] bg-white px-3 text-[13px] text-[#5F6368] transition-colors hover:bg-[#FAFBFB] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ChevronLeft className="h-4 w-4" strokeWidth={1.5} />
                Previous
              </button>

              <div className="flex items-center gap-1">
                {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                  let pageNum: number;
                  if (totalPages <= 5) {
                    pageNum = i + 1;
                  } else if (currentPage <= 3) {
                    pageNum = i + 1;
                  } else if (currentPage >= totalPages - 2) {
                    pageNum = totalPages - 4 + i;
                  } else {
                    pageNum = currentPage - 2 + i;
                  }

                  const isActive = currentPage === pageNum;
                  return (
                    <button
                      key={pageNum}
                      type="button"
                      onClick={() => setCurrentPage(pageNum)}
                      className={`flex h-8 w-8 items-center justify-center rounded-lg text-[13px] font-medium transition-colors ${
                        isActive
                          ? "bg-primary text-white"
                          : "border border-[#E8ECEF] bg-white text-[#5F6368] hover:bg-[#FAFBFB]"
                      }`}
                    >
                      {pageNum}
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                onClick={() => setCurrentPage((prev) => Math.min(prev + 1, totalPages))}
                disabled={currentPage === totalPages}
                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#E8ECEF] bg-white px-3 text-[13px] text-[#5F6368] transition-colors hover:bg-[#FAFBFB] disabled:cursor-not-allowed disabled:opacity-50"
              >
                Next
                <ChevronRight className="h-4 w-4" strokeWidth={1.5} />
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default RecentProjectsSummary;
