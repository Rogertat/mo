"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { SidebarTrigger } from "@/components/ui/sidebar";
import {
  Tag,
  CheckCircle,
  AlertTriangle,
  Upload,
  Plus,
  Search,
  Filter,
  ArrowDownWideNarrow,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { useEffect, useState, useMemo } from "react";
import {
  getProjects,
  type Project,
  type ProjectStage,
  type ProjectStatus,
} from "@/app/actions";
import { Input } from "@/components/ui/input";
import { useRouter } from "next/navigation";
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

const getStatusColor = (status: ProjectStatus) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800";
    case "Completed":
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
    case "Auto-Tag":
      return "bg-blue-100 text-blue-800";
    case "Xrapper":
      return "bg-purple-100 text-purple-800";
    case "XDR":
      return "bg-orange-100 text-orange-800";
    default:
      return "bg-gray-100 text-gray-800";
  }
};

export default function AutoTagPage() {
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isConfigureModalOpen, setIsConfigureModalOpen] = useState(false); // New state for configure modal
  const [selectedProjectForConfigure, setSelectedProjectForConfigure] =
    useState<Project | null>(null); // New state for selected project
  const [allProjects, setAllProjects] = useState<Project[]>([]); // Renamed to avoid conflict with local 'projects'
  const [searchTerm, setSearchTerm] = useState("");
  const [filterIndustry, setFilterIndustry] = useState("");
  const [filterPlatform, setFilterPlatform] = useState("");
  const [filterTool, setFilterTool] = useState("");
  const [filterStage, setFilterStage] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">(
    "newest"
  );
  const router = useRouter();

  const { setCurrentMainStep, setCurrentSubStep } = useProgress();

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);

  useEffect(() => {
    const fetchProjects = async () => {
      console.log("🔄 Fetching projects for Auto-Tag dashboard...");
      const fetchedProjects = await getProjects();
      console.log(
        "📋 All fetched projects:",
        fetchedProjects.map((p) => ({
          id: p.id,
          name: p.name,
          stage: p.stage,
          status: p.status,
        }))
      );

      // Filter projects to show only those where XDR is complete (xdr_status >= 100)
      const autoTagEligibleProjects = fetchedProjects.filter((project) => {
        const isEligible =
          project.stage === "Auto-Tag" || project.stage === "Complete";
        console.log(
          `Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`
        );
        return isEligible;
      });

      console.log(
        "✅ Auto-Tag eligible projects:",
        autoTagEligibleProjects.map((p) => ({
          id: p.id,
          name: p.name,
          stage: p.stage,
        }))
      );
      setAllProjects(autoTagEligibleProjects);
    };
    fetchProjects();
    setCurrentMainStep("auto-tag");
    setCurrentSubStep("configure");
  }, []);

  // Listen for project status updates
  useEffect(() => {
    const channel = new BroadcastChannel("project-updates");
    channel.onmessage = (event) => {
      console.log("📡 Auto-Tag dashboard received broadcast:", event.data);
      if (event.data.type === "PROJECT_STATUS_UPDATED") {
        console.log("🔄 Refreshing Auto-Tag dashboard due to status update...");
        // Refresh the projects list when status is updated
        const fetchProjects = async () => {
          const fetchedProjects = await getProjects();
          console.log(
            "📋 Refreshed projects:",
            fetchedProjects.map((p) => ({
              id: p.id,
              name: p.name,
              stage: p.stage,
              status: p.status,
            }))
          );

          // Filter projects to show only those where XDR is complete (xdr_status >= 100)
          const autoTagEligibleProjects = fetchedProjects.filter((project) => {
            const isEligible =
              project.stage === "Auto-Tag" || project.stage === "Complete";
            console.log(
              `Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`
            );
            return isEligible;
          });

          console.log(
            "✅ Updated Auto-Tag eligible projects:",
            autoTagEligibleProjects.map((p) => ({
              id: p.id,
              name: p.name,
              stage: p.stage,
            }))
          );
          setAllProjects(autoTagEligibleProjects);
        };
        fetchProjects();
      }
    };

    return () => {
      channel.close();
    };
  }, []);

  const filteredAndSortedProjects = useMemo(() => {
    let currentProjects = [...allProjects];

    // Apply search term
    if (searchTerm) {
      currentProjects = currentProjects.filter(
        (project) =>
          project.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
          project.domain.toLowerCase().includes(searchTerm.toLowerCase()) ||
          project.analyticsTool.toLowerCase().includes(searchTerm.toLowerCase())
      );
    }

    // Apply filters
    if (filterIndustry) {
      currentProjects = currentProjects.filter(
        (project) => project.industry === filterIndustry
      );
    }
    if (filterPlatform) {
      currentProjects = currentProjects.filter(
        (project) => project.platform === filterPlatform
      );
    }
    if (filterTool) {
      currentProjects = currentProjects.filter(
        (project) => project.analyticsTool === filterTool
      );
    }
    if (filterStage) {
      currentProjects = currentProjects.filter(
        (project) => project.stage === filterStage
      );
    }
    if (filterStatus) {
      currentProjects = currentProjects.filter(
        (project) => project.status === filterStatus
      );
    }

    // Apply sort
    if (sortOrder === "newest") {
      currentProjects.sort(
        (a, b) =>
          new Date(b.createdDate).getTime() - new Date(a.createdDate).getTime()
      );
    } else if (sortOrder === "oldest") {
      currentProjects.sort(
        (a, b) =>
          new Date(a.createdDate).getTime() - new Date(b.createdDate).getTime()
      );
    }

    return currentProjects;
  }, [
    allProjects,
    searchTerm,
    filterIndustry,
    filterPlatform,
    filterTool,
    filterStage,
    filterStatus,
    sortOrder,
  ]);

  // Calculate paginated projects
  const paginatedProjects = useMemo(() => {
    const startIdx = (currentPage - 1) * pageSize;
    return filteredAndSortedProjects.slice(startIdx, startIdx + pageSize);
  }, [filteredAndSortedProjects, currentPage, pageSize]);

  // Calculate total pages
  const totalPages =
    Math.ceil(filteredAndSortedProjects.length / pageSize) || 1;

  // Reset to first page if filters/search change and current page is out of range
  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(1);
    }
  }, [filteredAndSortedProjects, totalPages]);

  // Extract unique values for filter options
  const uniqueIndustries = useMemo(
    () => [...new Set(allProjects.map((p) => p.industry))],
    [allProjects]
  );
  const uniquePlatforms = useMemo(
    () => [...new Set(allProjects.map((p) => p.platform))],
    [allProjects]
  );
  const uniqueTools = useMemo(
    () => [...new Set(allProjects.map((p) => p.analyticsTool))],
    [allProjects]
  );
  const uniqueStages = useMemo(
    () => [...new Set(allProjects.map((p) => p.stage))],
    [allProjects]
  );
  const uniqueStatuses = useMemo(
    () => [...new Set(allProjects.map((p) => p.status))],
    [allProjects]
  );

  const handleOpenConfigureModal = async (project: Project) => {
    try {
      // Use the ProjectsApi method instead of direct fetch
      const { ProjectsApi } = await import("@/lib/api/projects-api");
      const projectCompleteDetails =
        await ProjectsApi.getProjectCompleteDetails(project.id);
      // Format date as 'Month DD, YYYY'
      const formatDate = (dateStr: string) => {
        const date = new Date(dateStr);
        return date.toLocaleDateString("en-US", {
          year: "numeric",
          month: "long",
          day: "2-digit",
        });
      };
      // Build the structure exactly as required
      const goals =
        projectCompleteDetails.details && projectCompleteDetails.details.goals
          ? projectCompleteDetails.details.goals
          : projectCompleteDetails.goals || [];
      const details = {
        goals,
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
        created_date: formatDate(project.createdDate || ""),
        updated_date: formatDate(project.createdDate || ""),
      };
      // Store the complete details in session storage
      sessionStorage.setItem(
        "project_complete_details",
        JSON.stringify(fullDetails)
      );
      console.log(
        "✅ Project complete details stored in session:",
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
      // You might want to show a toast notification here
      // toast({
      //   title: "Warning",
      //   description: "Failed to fetch project details. Some features may be limited.",
      //   variant: "destructive",
      // });
    }
  };

  const handleCloseConfigureModal = () => {
    setIsConfigureModalOpen(false);
    setSelectedProjectForConfigure(null);
  };

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
        <div>
          <div className="flex items-center space-x-2">
            <SidebarTrigger />
            <h2 className="text-3xl font-bold tracking-tight">
              Auto-Tag Dashboard
            </h2>
          </div>
          <div className="flex items-center space-x-2 mt-1">
            <p className="text-sm text-muted-foreground">
              Automate full-site analytics tagging with zero manual effort
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-2">
          <Dialog open={isCreateModalOpen} onOpenChange={setIsCreateModalOpen}>
            <DialogTrigger asChild>
              <Button>
                <Plus className="mr-2 h-4 w-4" />
                Create Auto-Tag
              </Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-[600px] max-h-[90vh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>Upload Auto-Tag Configuration</DialogTitle>
                <DialogDescription>
                  Upload an existing tag configuration file.
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-6 py-4">
                {/* Only show Upload Configuration */}
                <Card>
                  <CardContent className="flex flex-col items-center justify-center gap-4 p-6 border-2 border-dashed rounded-md">
                    <Upload className="h-12 w-12 text-muted-foreground" />
                    <p className="text-muted-foreground">
                      Drag and drop your file here, or click to browse
                    </p>
                    <Input type="file" className="max-w-xs" />
                    <Button variant="outline" disabled>
                      Upload File
                    </Button>
                  </CardContent>
                </Card>
              </div>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Auto Tags Initiated
            </CardTitle>
            <Tag className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">18</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Tags Published
            </CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">14</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Integration Errors
            </CardTitle>
            <AlertTriangle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">2</div>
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
            <div className="text-2xl font-bold">16</div>
          </CardContent>
        </Card>
      </div>

      {/* Projects List */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight">
              Auto-Tag Projects
            </h3>
          </div>
          <div className="flex items-center gap-2 w-full sm:w-auto">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                type="search"
                placeholder="Search projects..."
                className="w-full rounded-lg bg-background pl-8"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="shrink-0">
                  <Filter className="h-4 w-4" />
                  <span className="sr-only">Filter projects</span>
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
                          {tool}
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
                  <span className="sr-only">Sort projects</span>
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
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Project Name</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Industry</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Created Date</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {paginatedProjects.map((project) => (
                <TableRow key={project.id}>
                  <TableCell className="font-medium">{project.name}</TableCell>
                  <TableCell>{project.analyticsTool}</TableCell>
                  <TableCell>{project.platform}</TableCell>
                  <TableCell>{project.industry}</TableCell>
                  <TableCell>
                    <Badge className={getStatusColor(project.status)}>
                      {project.status}
                    </Badge>
                  </TableCell>
                  <TableCell>{project.createdDate}</TableCell>
                  <TableCell>
                    <div className="flex items-center space-x-2">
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
        <ProjectPagination
          currentPage={currentPage}
          totalPages={totalPages}
          totalCount={filteredAndSortedProjects.length}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={(size) => {
            setPageSize(size);
            setCurrentPage(1); // Reset to first page on page size change
          }}
        />
      </div>

      {/* Configure Auto-Tag Modal */}
      <Dialog
        open={isConfigureModalOpen}
        onOpenChange={setIsConfigureModalOpen}
      >
        <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              Configure Auto-Tag: {selectedProjectForConfigure?.name}
            </DialogTitle>
            <DialogDescription>
              Set up the tag configuration for this project.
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
