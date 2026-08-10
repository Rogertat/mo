"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Target, BarChart3, Plus, Search, Filter, ArrowDownWideNarrow, Play, CheckCircle } from "lucide-react"
import { Link } from "react-router-dom"
import { useEffect, useState, useMemo, useCallback } from "react"
import { getProjectsPage, type Project, type ProjectStage, getXdrDashboardCounts } from "@/app/actions"
import { asString } from "@/lib/as-string"
import {
  Dialog,
  DialogContent,
  DialogTrigger,
} from "@/components/ui/dialog" // Added Dialog imports
import { CreateProjectForm } from "@/components/create-project-form" // Added CreateProjectForm import
import { Input } from "@/components/ui/input"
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
} from "@/components/ui/dropdown-menu"
import { useProgress } from "@/context/progress-context"
import { ProjectPagination } from "@/components/project-pagination"
import { StatCardValue } from "@/components/stat-card-value"
import { TipCard } from '@/components/ui/tip-card'


// Removed the hardcoded 'projects' array as it will be fetched dynamically

// Helper function to get goal-specific status based on xdr_status only
const getGoalStatus = (xdrStatus: number): "Goal Defined" | "In Progress" => {
  return xdrStatus === 100 ? "Goal Defined" : "In Progress";
};

const getStatusColor = (status: string) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800"
    case "Completed":
      return "bg-green-100 text-green-800"
    case "Goal Defined":
      return "bg-green-100 text-green-800"
    case "In Progress":
      return "bg-blue-100 text-blue-800"
    case "Warning":
      return "bg-yellow-100 text-yellow-800"
    case "Issue":
      return "bg-red-100 text-red-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

const getStageColor = (stage: ProjectStage) => {
  switch (stage) {
    case "Complete":
      return "bg-green-100 text-green-800"
    case "Deploy":
      return "bg-teal-100 text-teal-800"
    case "Validate":
      return "bg-purple-100 text-purple-800"
    case "Design":
      return "bg-orange-100 text-orange-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

const displayAnalyticsToolLabel = (toolRaw: unknown): string => {
  const tool = asString(toolRaw)
  const lower = tool.toLowerCase()
  if (
    lower === "adobe experience platform web sdk" ||
    lower.includes("experience platform web sdk") ||
    lower.includes("aep web sdk") ||
    lower === "adobe web sdk"
  ) {
    return "AEP"
  }
  return tool
}

const PROJECT_STAGES: ProjectStage[] = ["Design", "Deploy", "Validate", "Complete"]
const GOAL_STATUSES = ["Goal Defined", "In Progress"] as const

export default function DesignPage() {
  const [projects, setProjects] = useState<Project[]>([]) // State for projects
  const [isProjectsLoading, setIsProjectsLoading] = useState(true)
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false) // State for modal visibility
  const [searchTerm, setSearchTerm] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")
  const [filterIndustry, setFilterIndustry] = useState("")
  const [filterPlatform, setFilterPlatform] = useState("")
  const [filterTool, setFilterTool] = useState("")
  const [filterStage, setFilterStage] = useState("")
  const [filterStatus, setFilterStatus] = useState("")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("newest")
  const [dashboardCounts, setDashboardCounts] = useState({
    total_projects: 0,
    total_goals_mapped: 0,
    total_kpis_mapped: 0,
  });
  const [isCountsLoading, setIsCountsLoading] = useState(true)

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [totalCount, setTotalCount] = useState(0);
  const [totalPages, setTotalPages] = useState(1);

  const { setCurrentMainStep, setCurrentSubStep } = useProgress()

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchTerm), 300)
    return () => clearTimeout(timer)
  }, [searchTerm])

  useEffect(() => {
    setCurrentPage(1)
  }, [debouncedSearch, filterIndustry, filterPlatform, filterTool, filterStage, filterStatus, sortOrder])

  const fetchProjectsPage = useCallback(async () => {
    setIsProjectsLoading(true)
    try {
      const result = await getProjectsPage({
        q: debouncedSearch || undefined,
        industry: filterIndustry || undefined,
        platform: filterPlatform || undefined,
        analyticsTool: filterTool || undefined,
        stage: filterStage || undefined,
        xdrGoalStatus: filterStatus || undefined,
        sort: sortOrder || "newest",
        page: currentPage,
        pageSize,
      })
      setProjects(result.projects)
      setTotalCount(result.count)
      setTotalPages(result.totalPages)
    } finally {
      setIsProjectsLoading(false)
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
  ])

  const fetchDashboardCounts = useCallback(async () => {
    try {
      const fetchedCounts = await getXdrDashboardCounts()
      setDashboardCounts(fetchedCounts)
      console.log("XDR Dashboard Counts API response:", fetchedCounts)
    } finally {
      setIsCountsLoading(false)
    }
  }, [])

  useEffect(() => {
    setCurrentMainStep("xdr")
    setCurrentSubStep("define-goals")
    fetchDashboardCounts().catch(() => {})
  }, [fetchDashboardCounts, setCurrentMainStep, setCurrentSubStep])

  useEffect(() => {
    fetchProjectsPage().catch(() => {})
  }, [fetchProjectsPage])

  const fetchDashboardData = useCallback(async () => {
    try {
      await Promise.all([fetchProjectsPage(), fetchDashboardCounts()])
      console.log("Dashboard data refreshed")
    } catch (error) {
      console.error("Failed to refresh dashboard data:", error)
    }
  }, [fetchProjectsPage, fetchDashboardCounts])

  useEffect(() => {
    const handleVisibilityChange = () => {
      if (!document.hidden) {
        fetchDashboardData().catch(() => {})
      }
    }

    const handleFocus = () => {
      fetchDashboardData().catch(() => {})
    }

    const channel = new BroadcastChannel("project-updates")
    channel.onmessage = (event) => {
      if (event.data.type === "PROJECT_CREATED" || event.data.type === "PROJECT_STATUS_UPDATED") {
        fetchDashboardData().catch(() => {})
      }
    }

    document.addEventListener("visibilitychange", handleVisibilityChange)
    window.addEventListener("focus", handleFocus)

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange)
      window.removeEventListener("focus", handleFocus)
      channel.close()
    }
  }, [fetchDashboardData])

  const uniqueIndustries = useMemo(() => ["Banking"], [])
  const uniquePlatforms = useMemo(() => {
    const values = projects.map((p) => p.platform).filter(Boolean)
    if (filterPlatform) values.push(filterPlatform)
    return [...new Set(values)]
  }, [projects, filterPlatform])
  const uniqueTools = useMemo(() => {
    const values = projects.map((p) => p.analyticsTool).filter(Boolean)
    if (filterTool) values.push(filterTool)
    return [...new Set(values)]
  }, [projects, filterTool])
  const uniqueStages = PROJECT_STAGES
  const uniqueStatuses = GOAL_STATUSES

  const handleProjectCreated = async () => {
    setIsCreateModalOpen(false)
    await fetchDashboardData()
    
    // Broadcast to other tabs/windows
    const channel = new BroadcastChannel('project-updates');
    channel.postMessage({ type: 'PROJECT_CREATED' });
    channel.close();
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6 overflow-x-hidden max-w-full">
      <div className="flex items-center justify-between space-y-2 relative">
        <div>
        <div className="flex items-center space-x-2">
          <h2 className="text-xl md:text-2xl font-bold tracking-tight">Goals Dashboard</h2>
        </div>
        <div className="flex items-center space-x-2 mt-1">
            <p className="text-sm text-muted-foreground">
            </p>
          </div>
          </div>
        <div className="flex items-center space-x-2">
          {/* <Dialog open={isCreateModalOpen} onOpenChange={setIsCreateModalOpen}>
            <DialogTrigger asChild>
              <Button>
                <Plus className="mr-2 h-4 w-4" />
                Create Design
              </Button>
            </DialogTrigger>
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
              <CreateProjectForm onSuccess={handleProjectCreated} />
            </DialogContent>
          </Dialog> */}
          {/* <TipCard
            id="xdr-create-project"
            title="Didn't create a project earlier? You can still do it now."
            position="top-right"
            showDontShowAgain={true}
          >
            If you missed creating a project earlier, now's the time. Create your XDR project right here and move directly into defining your goals and KPIs.
          </TipCard> */}
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Projects Initiated</CardTitle>
            <Play className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <StatCardValue
              isLoading={isCountsLoading}
              value={dashboardCounts.total_projects}
              className="text-xl font-bold"
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Goals Defined</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <StatCardValue
              isLoading={isCountsLoading}
              value={dashboardCounts.total_goals_mapped}
              className="text-xl font-bold"
            />
          </CardContent>
        </Card>
        {/* <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">KPIs Mapped</CardTitle>
            <BarChart3 className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-xl font-bold">{dashboardCounts.total_kpis_mapped}</div>
          </CardContent>
        </Card> */}
      </div>

      {/* Projects List */}
      <div className="space-y-4 relative border border-gray-200 rounded-md p-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-lg font-semibold tracking-tight">Projects</h3>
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
                    <DropdownMenuRadioGroup value={filterIndustry} onValueChange={setFilterIndustry}>
                      {uniqueIndustries.map((industry) => (
                        <DropdownMenuRadioItem key={industry} value={industry}>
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
                    <DropdownMenuRadioGroup value={filterPlatform} onValueChange={setFilterPlatform}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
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
                  <DropdownMenuSubTrigger>Analytics Tool</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterTool} onValueChange={setFilterTool}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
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
                    <DropdownMenuRadioGroup value={filterStage} onValueChange={setFilterStage}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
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
                    <DropdownMenuRadioGroup value={filterStatus} onValueChange={setFilterStatus}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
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
                <DropdownMenuRadioGroup value={sortOrder} onValueChange={(value) => setSortOrder(value as "newest" | "oldest" | "")}>
                  <DropdownMenuRadioItem value="newest">Newest First</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="oldest">Oldest First</DropdownMenuRadioItem>
                </DropdownMenuRadioGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
        <div className="rounded-md border border-gray-200">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-7">Project Name</TableHead>
                <TableHead className="text-center">Analytics Tool</TableHead>
                <TableHead className="text-center">Platform</TableHead>
                <TableHead className="text-center">Industry</TableHead>
                {/* <TableHead className="text-center">Stage</TableHead> */}
                <TableHead className="text-center">Status</TableHead>
                <TableHead className="text-center">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isProjectsLoading && (
                <TableRow>
                  <TableCell colSpan={6} className="text-center py-8 text-muted-foreground">
                    Loading projects...
                  </TableCell>
                </TableRow>
              )}
              {!isProjectsLoading && projects.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="text-center py-8 text-muted-foreground">
                    No projects found
                  </TableCell>
                </TableRow>
              )}
              {!isProjectsLoading &&
                projects.length > 0 &&
                projects.map((project) => (
                  <TableRow key={project.id}>
                    <TableCell className="font-medium pl-7">{project.name}</TableCell>
                    <TableCell className="text-center">{displayAnalyticsToolLabel(project.analyticsTool)}</TableCell>
                    <TableCell className="text-center">{project.platform}</TableCell>
                    <TableCell className="text-center">{project.industry}</TableCell>
                    <TableCell className="text-center">
                      <Badge className={getStatusColor(getGoalStatus(project.xdrStatus))}>
                        {getGoalStatus(project.xdrStatus)}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-center">
                      <div className="flex items-center justify-center space-x-2">
                        <Link to={`/define-goal/goals/${project.id}`}>
                          <Button variant="ghost" size="sm" className="text-primary">
                            Define Goals
                          </Button>
                        </Link>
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
        {/* Floating Step 1 Tip Card */}
        <TipCard
          id="xdr-step-1-goals"
          title="Step 1: Define your goals"
          position="floating"
          showDontShowAgain={true}
        >
          Define what success looks like! Choose your primary goals, pick relevant KPIs, and select the metrics and dimensions you want to track. This forms the base of your analytics journey.
        </TipCard>
      </div>
    </div>
  )
}
