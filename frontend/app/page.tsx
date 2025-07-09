"use client";

import { DialogTrigger, DialogFooter } from "@/components/ui/dialog";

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
import {
  Globe,
  FolderOpen,
  Tag,
  Target,
  Download,
  Eye,
  Play,
  Search,
  Filter,
  ArrowDownWideNarrow,
  Edit,
  Trash2,
  CheckCircle,
  XCircle,
  MoreHorizontal,
  X,
  Info,
  Copy
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
  DropdownMenuItem,
} from "@/components/ui/dropdown-menu";
import { CreateProjectForm } from "@/components/create-project-form";
import { useEffect, useState, useMemo } from "react";
import {
  getProjects,
  getProjectById,
  type ProjectStage,
  type ProjectStatus,
  getDashboardCounts,
} from "@/app/actions";
import { Input } from "@/components/ui/input";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ProjectsApi } from "@/lib/api/projects-api";
import { ProjectPagination } from "@/components/project-pagination";
import { useTips } from "@/context/tips-context";
import { TipCard } from "@/components/ui/tip-card";
import { toast } from "@/hooks/use-toast";

interface Project {
  id: number;
  name: string;
  platform: string;
  domain: string;
  analyticsTool: string;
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

export default function Dashboard() {
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [isDetailsModalOpen, setIsDetailsModalOpen] = useState(false);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [filterIndustry, setFilterIndustry] = useState("");
  const [filterPlatform, setFilterPlatform] = useState("");
  const [filterTool, setFilterTool] = useState("");
  const [filterStage, setFilterStage] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">(
    "newest"
  );
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);

  const [isWelcomeModalOpen, setIsWelcomeModalOpen] = useState(false);
  const [hasShownWelcome, setHasShownWelcome] = useState(false);

  const [dashboardCounts, setDashboardCounts] = useState({
    total_websites: 0,
    total_projects: 0,
    total_goals: 0,
  });

  const [projectToDelete, setProjectToDelete] = useState(null);
  const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
  const [isCopyModalOpen, setIsCopyModalOpen] = useState(false);
  const [copyContent, setCopyContent] = useState("");
  const [isManualStepModalOpen, setIsManualStepModalOpen] = useState(false);

  const queryClient = useQueryClient();

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);

  useEffect(() => {
    const fetchProjects = async () => {
      const fetchedProjects = await getProjects();
      setProjects(fetchedProjects);
    };
    fetchProjects();
  }, []);

  useEffect(() => {
    const fetchCounts = async () => {
      const counts = await getDashboardCounts();
      setDashboardCounts(counts);
      console.log("Dashboard Counts API response:", counts);
    };
    fetchCounts();
  }, []);

  useEffect(() => {
    // Check localStorage - if already shown, don't show again
    const hasSeenWelcomeBefore = localStorage.getItem("xelera:welcome_shown");

    if (!hasSeenWelcomeBefore) {
      const timer = setTimeout(() => {
        setIsWelcomeModalOpen(true);
      }, 3000); // Open after 3 seconds
      return () => clearTimeout(timer);
    }
  }, []); // Run only once on component mount

  useEffect(() => {
    // Clear localStorage when tab is closed
    const handleBeforeUnload = () => {
      localStorage.removeItem("xelera:welcome_shown");
    };

    window.addEventListener("beforeunload", handleBeforeUnload);

    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, []);

  const handleProjectCreated = async () => {
    setIsCreateModalOpen(false);
    const updatedProjects = await getProjects();
    setProjects(updatedProjects);
  };

  const handleViewProject = async (projectId: number) => {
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
  };

  const { enableTips } = useTips();

  const handleGetStarted = () => {
    setIsWelcomeModalOpen(false);
    enableTips();
    localStorage.setItem("xelera:welcome_shown", "true");
  };

  const filteredAndSortedProjects = useMemo(() => {
    let currentProjects = [...projects];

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
    projects,
    searchTerm,
    filterIndustry,
    filterPlatform,
    filterTool,
    filterStage,
    filterStatus,
    sortOrder,
  ]);

  // Extract unique values for filter options
  const uniqueIndustries = useMemo(
    () => [...new Set(projects.map((p) => p.industry))],
    [projects]
  );
  const uniquePlatforms = useMemo(
    () => [...new Set(projects.map((p) => p.platform))],
    [projects]
  );
  const uniqueTools = useMemo(
    () => [...new Set(projects.map((p) => p.analyticsTool))],
    [projects]
  );
  const uniqueStages = useMemo(
    () => [...new Set(projects.map((p) => p.stage))],
    [projects]
  );
  const uniqueStatuses = useMemo(
    () => [...new Set(projects.map((p) => p.status))],
    [projects]
  );

  const handleDeleteProject = (id: any) => {
    setProjectToDelete(id);
    setShowDeleteConfirmation(true);
    // setActiveDropdown(null);
  };

  const handleCancelDelete = () => {
    setShowDeleteConfirmation(false);
    setProjectToDelete(null);
  };

  // Delete project mutation
  const deleteProjectMutation = useMutation({
    mutationFn: ProjectsApi.deleteProject,
    onSuccess: async () => {
      const updatedProjects = await getProjects();
      setProjects(updatedProjects);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const handleConfirmDelete = () => {
    if (projectToDelete) {
      deleteProjectMutation.mutate(projectToDelete);
      setShowDeleteConfirmation(false);
      setProjectToDelete(null);
    }
  };

  // Function to copy text to clipboard and show manual step modal
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    toast({
      title: "Copied to clipboard",
      description: "The embed code has been copied to your clipboard.",
    });
    setIsCopyModalOpen(false); // Close copy modal
    setIsManualStepModalOpen(true); // Open manual step modal
  };

  // Function to open copy modal with content
  const handleCopyContent = (content: string, title: string) => {
    setCopyContent(content);
    setIsCopyModalOpen(true);
  };

  // Function to handle proceed to Xrapper
  const handleProceedToXrapper = () => {
    setIsManualStepModalOpen(false);
    // Navigate to Xrapper page
    window.location.href = "/xrapper";
  };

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

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center justify-between space-y-2 relative">
        {" "}
        {/* Added relative for positioning */}
        <div>
          <div className="flex items-center space-x-2">
            <h2 className="text-3xl font-bold tracking-tight">Dashboard</h2>
          </div>

          <div className="flex items-center space-x-2 mt-1">
            <p className="text-sm text-muted-foreground">
              Manage your entire data strategy from one unified dashboard
            </p>
          </div>
        </div>
       
        <div className="flex items-center space-x-2">
          <Dialog open={isCreateModalOpen} onOpenChange={setIsCreateModalOpen}>
            <DialogTrigger asChild>
              <Button>New Project</Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>Create New Project</DialogTitle>
                <DialogDescription>
                  Fill in the details below to create a new analytics project.
                </DialogDescription>
              </DialogHeader>
              <CreateProjectForm onSuccess={handleProjectCreated} />
            </DialogContent>
          </Dialog>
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
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Total Websites
            </CardTitle>
            <Globe className="text-[rgba(41,44,137,1)] w-7 h-7" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {dashboardCounts.total_websites}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">
              Total Projects
            </CardTitle>
            <FolderOpen className="w-7 h-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {dashboardCounts.total_projects}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Goals</CardTitle>
            <Target className="text-[rgba(41,44,137,1)] w-7 h-7" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {dashboardCounts.total_goals}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Project Table */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight">Projects</h3>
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
                      {uniqueIndustries.map((industry) => (
                        <DropdownMenuRadioItem
                          key={industry}
                          value={industry || ""}
                        >
                          {industry || "Unknown"}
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
                  onValueChange={(value) =>
                    setSortOrder(value as "newest" | "oldest" | "")
                  }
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
                <TableHead>Industry</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Stage</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {paginatedProjects.map((project) => (
                <TableRow key={project.id}>
                  <TableCell className="font-medium">{project.name}</TableCell>
                  <TableCell>{project.industry}</TableCell>
                  <TableCell>{project.platform}</TableCell>
                  <TableCell>{project.analyticsTool}</TableCell>
                  <TableCell>
                    <Badge className={getStageColor(project.stage)}>
                      {project.stage}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <Badge className={getStatusColor(project.status)}>
                      {project.status}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center space-x-2">
                      <Button
                        variant="ghost"
                        className="hover:bg-blue-200 hover:text-blue-900"
                        size="sm"
                        onClick={() => handleViewProject(project.id)}
                      >
                        {/* <Eye className="mr-2 h-4 w-4" /> */}
                        View
                      </Button>
                      {/* <Link href={`/${project.stage.toLowerCase()}/process/${project.id}`}>
                        <Button variant="ghost" size="sm">
                          <Play className="mr-2 h-4 w-4" />
                          Run
                        </Button>
                      </Link> */}
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-8 w-8 p-0"
                          >
                            <span className="sr-only">Open menu</span>
                            <MoreHorizontal className="h-4 w-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          {/* <DropdownMenuItem>
                            <Edit className="mr-2 h-4 w-4" />
                            Edit
                          </DropdownMenuItem> */}
                          <DropdownMenuItem
                            onClick={() => handleDeleteProject(project.id)}
                          >
                            <Trash2 className="mr-2 h-4 w-4" />
                            Delete
                          </DropdownMenuItem>
                          <DropdownMenuSeparator />
                          {/* <DropdownMenuItem>
                            <Download className="mr-2 h-4 w-4" />
                            Download
                          </DropdownMenuItem> */}
                        </DropdownMenuContent>
                      </DropdownMenu>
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

      {/* Project Details Modal */}
      <Dialog open={isDetailsModalOpen} onOpenChange={setIsDetailsModalOpen}>
        <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Project Details: {selectedProject?.name}</DialogTitle>
            <DialogDescription>
              Detailed information and actions for this project.
            </DialogDescription>
          </DialogHeader>
          {loadingDetails ? (
            <div className="flex items-center justify-center h-48">
              <p>Loading project details...</p>
            </div>
          ) : detailsError ? (
            <div className="flex items-center justify-center h-48">
              <p className="text-red-500">{detailsError}</p>
            </div>
          ) : selectedProject ? (
            <div className="space-y-6 py-4">
              {/* Project Details */}
              <Card>
                <CardHeader>
                  <CardTitle>Project Details</CardTitle>
                </CardHeader>
                <CardContent className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  <div>
                    <p className="text-sm text-muted-foreground">
                      Project Name
                    </p>
                    <p className="font-medium">{selectedProject.name}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">
                      Analytics Tool
                    </p>
                    <p className="font-medium">
                      {selectedProject.analyticsTool}
                    </p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Platform</p>
                    <p className="font-medium">{selectedProject.platform}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Industry</p>
                    <p className="font-medium">
                      {selectedProject.industry || "N/A"}
                    </p>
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
                    <p className="text-sm text-muted-foreground">
                      Created Date
                    </p>
                    <p className="font-medium">{selectedProject.createdDate}</p>
                  </div>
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
                      <div
                        key={index}
                        className="border-b pb-4 last:border-b-0 last:pb-0"
                      >
                        <h4 className="font-semibold text-lg mb-2">
                          {goal.name}
                        </h4>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          <div>
                            <p className="text-sm text-muted-foreground">
                              KPI Category
                            </p>
                            <p className="font-medium">{goal.kpiCategory}</p>
                          </div>
                          <div>
                            <p className="text-sm text-muted-foreground">
                              KPIs
                            </p>
                            <div className="flex flex-wrap gap-1">
                              {goal.kpis.map((kpi) => (
                                <Badge key={kpi} variant="outline">
                                  {kpi}
                                </Badge>
                              ))}
                            </div>
                          </div>
                          <div>
                            <p className="text-sm text-muted-foreground">
                              Metrics
                            </p>
                            <div className="flex flex-wrap gap-1">
                              {goal.metrics.map((metric) => (
                                <Badge key={metric} variant="outline">
                                  {metric}
                                </Badge>
                              ))}
                            </div>
                          </div>
                          <div>
                            <p className="text-sm text-muted-foreground">
                              Dimensions
                            </p>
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

              {/* Tag Configuration (for Auto-Tag and Xrapper stages) */}
              {/* {(selectedProject.stage === "Auto-Tag" ||
                selectedProject.stage === "Xrapper" ||
                selectedProject.stage === "Complete") &&
                selectedProject.tagConfig && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Tag Configuration</CardTitle>
                    </CardHeader>
                    <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div>
                        <p className="text-sm text-muted-foreground">Property Name</p>
                        <p className="font-medium">{selectedProject.tagConfig.propertyName || "N/A"}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Report Suite Name 1</p>
                        <p className="font-medium">{selectedProject.tagConfig.reportSuiteName1 || "N/A"}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Report Suite Name 2</p>
                        <p className="font-medium">{selectedProject.tagConfig.reportSuiteName2 || "N/A"}</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Data Layer Name</p>
                        <p className="font-medium">{selectedProject.tagConfig.dataLayerName || "N/A"}</p>
                      </div>
                    </CardContent>
                  </Card>
                )} */}

              {/* Validation Results (for Xrapper stage) */}
              {(selectedProject.stage === "Xrapper" ||
                selectedProject.stage === "Complete") &&
                selectedProject.validationResults && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Validation Results</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div>
                        <p className="text-sm text-muted-foreground">
                          Overall Status
                        </p>
                        <Badge
                          className={getStatusColor(
                            selectedProject.validationResults.overallStatus
                          )}
                        >
                          {selectedProject.validationResults.overallStatus}
                        </Badge>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">
                          Total Log Count
                        </p>
                        <p className="font-medium">
                          {selectedProject.validationResults.logCount}
                        </p>
                      </div>

                      {selectedProject.validationResults.errorLogs.length >
                        0 && (
                        <div>
                          <p className="text-sm text-muted-foreground mb-1">
                            Error Logs
                          </p>
                          <ul className="list-disc list-inside text-sm text-red-600">
                            {selectedProject.validationResults.errorLogs.map(
                              (log, index) => (
                                <li key={index}>{log}</li>
                              )
                            )}
                          </ul>
                        </div>
                      )}

                      {selectedProject.validationResults.breakdown.length >
                        0 && (
                        <div>
                          <p className="text-sm text-muted-foreground mb-1">
                            Breakdown: Expected vs Actual Tag Events
                          </p>
                          <div className="rounded-md border">
                            <table className="w-full text-sm">
                              <thead>
                                <tr className="border-b">
                                  <th className="text-left p-2 font-medium">
                                    Tag
                                  </th>
                                  <th className="text-left p-2 font-medium">
                                    Expected
                                  </th>
                                  <th className="text-left p-2 font-medium">
                                    Actual
                                  </th>
                                  <th className="text-left p-2 font-medium">
                                    Status
                                  </th>
                                </tr>
                              </thead>
                              <tbody>
                                {selectedProject.validationResults.breakdown.map(
                                  (item, index) => (
                                    <tr
                                      key={index}
                                      className="border-b last:border-b-0"
                                    >
                                      <td className="p-2">{item.tag}</td>
                                      <td className="p-2">{item.expected}</td>
                                      <td className="p-2">{item.actual}</td>
                                      <td className="p-2">
                                        {item.expected === item.actual ? (
                                          <CheckCircle className="h-4 w-4 text-green-500" />
                                        ) : (
                                          <XCircle className="h-4 w-4 text-red-500" />
                                        )}
                                      </td>
                                    </tr>
                                  )
                                )}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                )}

              {/* Action CTAs */}
              <div className="flex justify-end space-x-2">
                {selectedProject.stage === "XDR" && (
                  <>
                    {/* <Button variant="outline">
                      <Edit className="mr-2 h-4 w-4" />
                      Edit
                    </Button> */}
                    {/* <Button variant="destructive">
                      <Trash2 className="mr-2 h-4 w-4" />
                      Delete
                    </Button> */}
                    {/* <Link href="/auto-tag">
                      <Button>Step 2 - Auto-Tag</Button>
                    </Link> */}
                  </>
                )}
                {selectedProject.stage === "Auto-Tag" &&
                  selectedProject.status !== "Completed" && (
                    <>
                      <Button variant="outline">
                        <Download className="mr-2 h-4 w-4" />
                        Download Logs
                      </Button>
                    </>
                  )}
                {selectedProject.stage === "Auto-Tag" &&
                  selectedProject.status === "Completed" && (
                    <>
                      <Button variant="outline">
                        <Download className="mr-2 h-4 w-4" />
                        Download Logs
                      </Button>
                      <Button 
                        variant="outline"
                        onClick={() => handleCopyContent(
                          `<script src="https://example.com/embed-${selectedProject.id}.js"></script>`,
                          "Embed Code"
                        )}
                      >
                        <Copy className="mr-2 h-4 w-4" />
                        Copy Embed Code
                      </Button>
                    </>
                  )}
                {(selectedProject.stage === "Xrapper" ||
                  selectedProject.stage === "Complete") && (
                  <>
                    <Button variant="outline">
                      <Play className="mr-2 h-4 w-4" />
                      Revalidate
                    </Button>
                    <Button variant="outline">
                      <Download className="mr-2 h-4 w-4" />
                      Download Logs
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      {/* Welcome Modal */}
      <Dialog open={isWelcomeModalOpen} onOpenChange={setIsWelcomeModalOpen}>
        <DialogContent className="sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle className="flex items-center justify-between text-xl font-semibold">
              Welcome to Xelera
            </DialogTitle>
            <DialogDescription className="text-base text-muted-foreground mb-6">
              Start by selecting or creating a project. Once your project is
              ready, follow these 3 simple steps:
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-6 py-4">
            {/* Step 1: XDR */}
            <div className="flex items-start space-x-3">
              <div className="flex-shrink-0">
                <div className="w-8 h-8 rounded-full bg-green-100 flex items-center justify-center">
                  <CheckCircle className="w-5 h-5 text-green-600" />
                </div>
              </div>
              <div className="flex-1">
                <h3 className="font-semibold text-base text-gray-900 mb-1">
                  Step 1: XDR
                </h3>
                <p className="text-sm text-muted-foreground mb-2">
                  Define your Goals and KPIs, then download the XDR spec file.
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
                  Step 2: Auto-Tag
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
                  Step 3: Run Xrapper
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
      {/* Delete Confirmation Modal */}
      {showDeleteConfirmation && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-4 max-w-sm w-full mx-4">
            <h3 className="text-lg font-medium mb-2">Confirm Deletion</h3>
            <p className="text-sm text-gray-600 mb-4">
              Are you sure you want to delete this project? This action cannot
              be undone.
            </p>
            <div className="flex justify-end space-x-2">
              <button
                onClick={handleCancelDelete}
                className="px-3 py-1 text-sm border border-gray-300 rounded hover:bg-gray-100"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmDelete}
                className="px-3 py-1 text-sm bg-red-500 text-white rounded hover:bg-red-600"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Copy Modal */}
      <Dialog open={isCopyModalOpen} onOpenChange={setIsCopyModalOpen}>
        <DialogContent className="sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-xl">Copy Embed Code</DialogTitle>
            <DialogDescription>
              Copy the embed code below and paste it into the &lt;head&gt; section of your website.
            </DialogDescription>
          </DialogHeader>
          
          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-sm font-medium">Embed Code</label>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-8"
                  onClick={() => copyToClipboard(copyContent)}
                >
                  <Copy className="h-4 w-4 mr-1" />
                  Copy
                </Button>
              </div>
              <div className="relative">
                <pre className="bg-gray-50 border rounded-lg p-4 text-sm overflow-x-auto">
                  <code className="text-gray-800">{copyContent}</code>
                </pre>
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setIsCopyModalOpen(false)}>
              Close
            </Button>
            <Button onClick={() => copyToClipboard(copyContent)}>
              <Copy className="mr-2 h-4 w-4" />
              Copy Code
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Manual Step Required Modal */}
      <Dialog open={isManualStepModalOpen} onOpenChange={setIsManualStepModalOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader className="text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-green-100 mb-4">
              <div className="flex space-x-1">
                <div className="w-1 h-4 bg-green-600 rounded transform -rotate-12"></div>
                <div className="w-1 h-4 bg-green-600 rounded transform rotate-12"></div>
              </div>
            </div>
            <DialogTitle className="text-xl font-semibold">Manual Step Required</DialogTitle>
            <DialogDescription className="text-center text-gray-600 mt-2">
              Paste the embed code inside the &lt;head&gt; tag of your landing page. 
              This is a manual step required to activate the auto-tag setup. 
              Once you've added the code and published your changes, you can proceed.
            </DialogDescription>
          </DialogHeader>
          
          <DialogFooter className="sm:justify-center mt-6">
            <Button 
              onClick={handleProceedToXrapper}
              className="bg-green-600 hover:bg-green-700 text-white px-6"
            >
              I'm Done, Proceed to Xrapper
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
