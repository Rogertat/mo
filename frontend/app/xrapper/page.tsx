"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { CheckCircle, XCircle, Clock, Play, AlertTriangle, Search, Filter, ArrowDownWideNarrow } from "lucide-react"
import Link from "next/link"
import { useEffect, useState, useMemo } from "react"
import { getProjects, type Project, type ProjectStage, type ProjectStatus, updateProjectStatus } from "@/app/actions"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog" // Added imports for Dialog
import { Input } from "@/components/ui/input" // Added Input import
import { Label } from "@/components/ui/label" // Added Label import
import { useRouter } from "next/navigation" // Added useRouter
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
import { ProjectPagination } from "@/components/project-pagination";


const getStatusIcon = (status: string) => {
  switch (status) {
    case "Validated":
      return <CheckCircle className="h-4 w-4 text-green-500" />
    case "Completed":
      return <CheckCircle className="h-4 w-4 text-green-500" />
    case "In Progress":
      return <Clock className="h-4 w-4 text-blue-500" />
    case "Warning":
      return <AlertTriangle className="h-4 w-4 text-yellow-500" />
    case "Issue":
      return <XCircle className="h-4 w-4 text-red-500" />
    default:
      return <AlertTriangle className="h-4 w-4 text-gray-500" />
  }
}

const getStatusColor = (status: ProjectStatus) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800"
    case "Completed":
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
    case "Auto-Tag":
      return "bg-blue-100 text-blue-800"
    case "Xrapper":
      return "bg-purple-100 text-purple-800"
    case "XDR":
      return "bg-orange-100 text-orange-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

export default function XrapperPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [isRunXrapperModalOpen, setIsRunXrapperModalOpen] = useState(false) // State for the new dialog
  const [dataLayerFile, setDataLayerFile] = useState<File | null>(null)
  const [domainInput, setDomainInput] = useState("")
  const router = useRouter()

  const [searchTerm, setSearchTerm] = useState("")
  const [filterIndustry, setFilterIndustry] = useState("")
  const [filterPlatform, setFilterPlatform] = useState("")
  const [filterTool, setFilterTool] = useState("")
  const [filterStage, setFilterStage] = useState("")
  const [filterStatus, setFilterStatus] = useState("")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("newest")

  const { setCurrentMainStep, setCurrentSubStep } = useProgress()

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);


  useEffect(() => {
    const fetchProjects = async () => {
      console.log('🔄 Fetching projects for Xrapper dashboard...');
      const fetchedProjects = await getProjects()
      console.log('📋 All fetched projects:', fetchedProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage, status: p.status })));
      
      // Filter projects to show the same projects as Auto-Tag dashboard (XDR complete or Auto-Tag/Complete stage)
      const xrapperEligibleProjects = fetchedProjects.filter(project => {
        const isEligible = project.stage === "Auto-Tag" || project.stage === "Complete";
        console.log(`Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`);
        return isEligible;
      });
      
      console.log('✅ Xrapper eligible projects (same as Auto-Tag):', xrapperEligibleProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
      setProjects(xrapperEligibleProjects)
    }
    fetchProjects()
    setCurrentMainStep("xrapper")
    setCurrentSubStep("run-xrapper")
  }, [])

  // Listen for project status updates
  useEffect(() => {
    const channel = new BroadcastChannel('project-updates');
    channel.onmessage = (event) => {
      console.log('📡 Xrapper dashboard received broadcast:', event.data);
      if (event.data.type === 'PROJECT_STATUS_UPDATED') {
        console.log('🔄 Refreshing Xrapper dashboard due to status update...');
        // Refresh the projects list when status is updated
        const fetchProjects = async () => {
          const fetchedProjects = await getProjects()
          console.log('📋 Refreshed projects:', fetchedProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage, status: p.status })));
          
          // Filter projects to show the same projects as Auto-Tag dashboard (XDR complete or Auto-Tag/Complete stage)
          const xrapperEligibleProjects = fetchedProjects.filter(project => {
            const isEligible = project.stage === "Auto-Tag" || project.stage === "Complete";
            console.log(`Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`);
            return isEligible;
          });
          
          console.log('✅ Updated Xrapper eligible projects (same as Auto-Tag):', xrapperEligibleProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
          setProjects(xrapperEligibleProjects)
        }
        fetchProjects()
      }
    };

    return () => {
      channel.close();
    };
  }, []);

  const filteredAndSortedProjects = useMemo(() => {
    let currentProjects = [...projects]

    // Apply search term
    if (searchTerm) {
      currentProjects = currentProjects.filter(
        (project) =>
          project.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
          project.domain.toLowerCase().includes(searchTerm.toLowerCase()) ||
          project.analyticsTool.toLowerCase().includes(searchTerm.toLowerCase()),
      )
    }

    // Apply filters
    if (filterIndustry) {
      currentProjects = currentProjects.filter((project) => project.industry === filterIndustry)
    }
    if (filterPlatform) {
      currentProjects = currentProjects.filter((project) => project.platform === filterPlatform)
    }
    if (filterTool) {
      currentProjects = currentProjects.filter((project) => project.analyticsTool === filterTool)
    }
    if (filterStage) {
      currentProjects = currentProjects.filter((project) => project.stage === filterStage)
    }
    if (filterStatus) {
      currentProjects = currentProjects.filter((project) => project.status === filterStatus)
    }

    // Apply sort
    if (sortOrder === "newest") {
      currentProjects.sort((a, b) => new Date(b.createdDate).getTime() - new Date(a.createdDate).getTime())
    } else if (sortOrder === "oldest") {
      currentProjects.sort((a, b) => new Date(a.createdDate).getTime() - new Date(b.createdDate).getTime())
    }

    return currentProjects
  }, [projects, searchTerm, filterIndustry, filterPlatform, filterTool, filterStage, filterStatus, sortOrder])

  // Extract unique values for filter options
  const uniqueIndustries = useMemo(() => [...new Set(projects.map((p) => p.industry).filter((industry): industry is string => Boolean(industry)))], [projects])
  const uniquePlatforms = useMemo(() => [...new Set(projects.map((p) => p.platform))], [projects])
  const uniqueTools = useMemo(() => [...new Set(projects.map((p) => p.analyticsTool))], [projects])
  const uniqueStages = useMemo(() => [...new Set(projects.map((p) => p.stage))], [projects])
  const uniqueStatuses = useMemo(() => [...new Set(projects.map((p) => p.status))], [projects])

  // Find a project to use for the "Run Xrapper" button, e.g., the first one
  const defaultProjectId = projects.length > 0 ? projects[0].id : null

  const handleProceedXrapper = async () => {
    if (defaultProjectId) {
      try {
        console.log('🚀 Proceeding with Xrapper for project:', defaultProjectId);
        
        // Update project status to indicate Xrapper process has started
        const statusResult = await updateProjectStatus(defaultProjectId, { tagxpert_status: 100 });
        if (statusResult.success) {
          console.log('✅ Project status updated successfully for Xrapper');
        } else {
          console.error('❌ Failed to update project status:', statusResult.message);
        }
        
        // Store the uploaded data layer file and domain in session storage
        if (dataLayerFile) {
          sessionStorage.setItem(`xrapper_dataLayer_${defaultProjectId}`, dataLayerFile.name)
        }
        if (domainInput) {
          sessionStorage.setItem(`xrapper_domain_${defaultProjectId}`, domainInput)
        }
        
        console.log("Data Layer File:", dataLayerFile?.name)
        console.log("Domain:", domainInput)
        console.log("Starting analytics process for project:", defaultProjectId)
        
        setIsRunXrapperModalOpen(false) // Close the dialog
        router.push(`/xrapper/process/${defaultProjectId}`) // Navigate to the process page
      } catch (error) {
        console.error('❌ Error proceeding with Xrapper:', error);
        // Still proceed with navigation even if status update fails
        setIsRunXrapperModalOpen(false);
        router.push(`/xrapper/process/${defaultProjectId}`);
      }
    }
  }

  // Calculate paginated projects
  const paginatedProjects = useMemo(() => {
    const startIdx = (currentPage - 1) * pageSize;
    return filteredAndSortedProjects.slice(startIdx, startIdx + pageSize);
  }, [filteredAndSortedProjects, currentPage, pageSize]);

  // Calculate total pages
  const totalPages = Math.ceil(filteredAndSortedProjects.length / pageSize) || 1;

  // Reset to first page if filters/search change and current page is out of range
  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(1);
    }
  }, [filteredAndSortedProjects, totalPages]);

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
        <div className="flex items-center space-x-2">
          <h2 className="text-3xl font-bold tracking-tight">Xrapper Dashboard</h2>
        </div>
        <div className="flex items-center space-x-2">
          {defaultProjectId && (
            <Dialog open={isRunXrapperModalOpen} onOpenChange={setIsRunXrapperModalOpen}>
              <DialogTrigger asChild>
                <Button>
                  <Play className="mr-2 h-4 w-4" />
                  Run Xrapper
                </Button>
              </DialogTrigger>
              <DialogContent className="sm:max-w-[425px]">
                <DialogHeader>
                  <DialogTitle>Run Xrapper Process</DialogTitle>
                  <DialogDescription>
                    Upload your data layer and provide the domain to start the Xrapper validation.
                  </DialogDescription>
                </DialogHeader>
                <div className="grid gap-4 py-4">
                  <div className="space-y-2">
                    <Label htmlFor="dataLayerUpload">Upload Data Layer</Label>
                    <Input
                      id="dataLayerUpload"
                      type="file"
                      onChange={(e) => setDataLayerFile(e.target.files ? e.target.files[0] : null)}
                    />
                    {dataLayerFile && <p className="text-sm text-muted-foreground">Selected: {dataLayerFile.name}</p>}
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="domainInput">Give Domain</Label>
                    <Input
                      id="domainInput"
                      placeholder="https://your-website.com"
                      value={domainInput}
                      onChange={(e) => setDomainInput(e.target.value)}
                    />
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button onClick={handleProceedXrapper}>Proceed Xrapper</Button>
                </div>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Projects Validated</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">8</div>
            <p className="text-xs text-muted-foreground">+2 from last month</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Tags Passed</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">156</div>
            <p className="text-xs text-muted-foreground">+24 from last month</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Tags Failed</CardTitle>
            <XCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">12</div>
            <p className="text-xs text-muted-foreground">-3 from last month</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Pending Validations</CardTitle>
            <Clock className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">4</div>
            <p className="text-xs text-muted-foreground">+1 from last month</p>
          </CardContent>
        </Card>
      </div>

      {/* Projects List */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight">Validation Projects</h3>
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
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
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
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Project Name</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Industry</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Progress</TableHead>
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
                    <Badge className={getStatusColor(project.status)}>{project.status}</Badge>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <Progress value={project.status === "Validated" ? 100 : project.status === "In Progress" ? 50 : 25} className="w-16" />
                      <span className="text-xs text-muted-foreground">{project.status === "Validated" ? 100 : project.status === "In Progress" ? 50 : 25}%</span>
                    </div>
                  </TableCell>
                  <TableCell>{project.createdDate}</TableCell>
                  <TableCell>
                    <div className="flex items-center space-x-2">
                      <Link href={`/xrapper/process/${project.id}`} className="text-primary hover:underline">
                        Proceed Xrapper
                      </Link>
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
    </div>
  )
}
