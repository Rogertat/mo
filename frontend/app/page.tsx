"use client";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
// Import icons individually for better tree-shaking
import { Tag, Target, Trash2, CheckCircle } from "lucide-react";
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
import { useEffect, useState, useMemo, useCallback } from "react";
import dynamic from "next/dynamic";
import {
  getProjects,
  getProjectById,
  type ProjectStage,
  type ProjectStatus,
  getDashboardCounts,
  getDeployStatusConfigurationsCount,
} from "@/app/actions";
import { ProjectsApi } from "@/lib/api/projects-api";
import { useTips } from "@/context/tips-context";
import { useToast } from "@/components/ui/use-toast";
import { deferToIdle, deferNonCritical } from "@/lib/performance-utils";

// Dynamic imports for heavy components - load only when needed
const CreateProjectForm = dynamic(() => import("@/components/create-project-form").then(mod => ({ default: mod.CreateProjectForm })), {
  loading: () => <div>Loading...</div>,
  ssr: false,
});

const WelcomeCard = dynamic(() => import("@/components/welcome-card").then(mod => ({ default: mod.WelcomeCard })), {
  ssr: false,
});

const RecentProjectsSummary = dynamic(
  () => import("@/components/recent-projects-summary")
    .then((mod) => {
      if (!mod || !mod.RecentProjectsSummary) {
        throw new Error('RecentProjectsSummary export not found');
      }
      return { default: mod.RecentProjectsSummary };
    })
    .catch((err) => {
      console.error('[Dashboard] Failed to load RecentProjectsSummary:', err);
      // Return a fallback component
      return { 
        default: ({ projects, onViewProject }: any) => (
          <div className="p-4 text-center text-muted-foreground">
            Failed to load recent projects. Please refresh the page.
            {process.env.NODE_ENV === 'development' && (
              <div className="mt-2 text-xs text-red-500">{String(err)}</div>
            )}
          </div>
        )
      };
    }),
  {
    ssr: false,
    loading: () => <div className="p-4 text-center text-muted-foreground">Loading recent projects...</div>,
  }
);

const TipCard = dynamic(() => import("@/components/ui/tip-card").then(mod => ({ default: mod.TipCard })), {
  ssr: false,
});

const BentoGridItem = dynamic(() => import("@/components/ui/bento-grid").then(mod => ({ default: mod.BentoGridItem })), {
  ssr: false,
});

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
    case "Deploy":
      return "bg-blue-100 text-blue-800";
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

  const [configurationsCount, setConfigurationsCount] = useState(0);

  // Critical: Fetch projects immediately (needed for main content)
  useEffect(() => {
    const fetchProjects = async () => {
      const fetchedProjects = await getProjects();
      setProjects(fetchedProjects);
    };
    fetchProjects();
  }, []);

  // Non-critical: Defer dashboard counts (can load after initial render)
  useEffect(() => {
    const fetchCounts = async () => {
      const counts = await getDashboardCounts();
      setDashboardCounts(counts);
      console.log("Dashboard Counts API response:", counts);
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

  const { enableTips } = useTips();
  const { toast } = useToast();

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
  }, [toast]);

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
              <p className="font-medium">{selectedProject.analyticsTool}</p>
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

  return (
    <div className="flex-1 space-y-6 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      {/* Bento Grid Layout */}
      <div className="grid grid-cols-12 gap-6">
        {/* Welcome Card - Large section (8 columns) */}
        <div className="col-span-12 lg:col-span-8">
          <BentoGridItem className="min-h-[300px]">
            <WelcomeCard 
              dashboardCounts={dashboardCounts} 
              onCreateProject={() => setIsCreateModalOpen(true)}
            />
          </BentoGridItem>
          </div>

        {/* Status Dashboard Cards - Right sidebar (4 columns) */}
        <div className="col-span-12 lg:col-span-4 space-y-4">
          {/* Module Status Cards */}
          <BentoGridItem className="min-h-[140px]" icon={<Target />} title="Design Status">
            <div className="space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-sm text-muted-foreground">Projects Created</span>
                <span className="font-bold">{dashboardCounts.total_projects}</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-sm text-muted-foreground">Goals Defined</span>
                <span className="font-bold">{dashboardCounts.total_goals}</span>
              </div>
            </div>
          </BentoGridItem>

          <BentoGridItem className="min-h-[140px]" icon={<Tag />} title="Deploy Status">
            <div className="space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-sm text-muted-foreground">Total Active Configurations</span>
                <span className="font-bold">{configurationsCount}</span>
              </div>
          </div>
          </BentoGridItem>
        </div>
       
        {/* Recent Projects Summary - Full width second row */}
        <div className="col-span-12">
          <BentoGridItem className="min-h-[400px]">
            <RecentProjectsSummary 
              projects={projects} 
              onViewProject={handleViewProject}
            />
          </BentoGridItem>
        </div>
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
              <CreateProjectForm onSuccess={handleProjectCreated} onProjectCreated={refreshProjectsList} />
            </DialogContent>
          </Dialog>

      {/* Tip Card for Dashboard */}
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
            <DialogTitle className="flex items-center justify-between text-xl font-semibold">
              Welcome to AutoAnalytics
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
                  Step 2: Deploy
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
                  Step 3: Validate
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
        className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
      >
        <Trash2 className="mr-2 h-4 w-4" />
        Delete
      </AlertDialogAction>
    </AlertDialogFooter>
  </AlertDialogContent>
</AlertDialog>

    </div>
  );
}
