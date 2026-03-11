"use client"

import { useEffect, useState } from "react"
import { getProjectById, updateProjectTagConfig, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ArrowLeft, Save, ArrowRight } from "lucide-react"
import { Link } from "react-router-dom"
import { useParams, useNavigate } from "react-router-dom"
import { toast } from "@/components/ui/use-toast"

const getStageColor = (stage: string) => {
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

export default function AutoTagConfigurePage() {
  const params = useParams()
  const projectId = Number.parseInt(params.id as string)
  const navigate = useNavigate()
  const [project, setProject] = useState<Project | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Form states for credentials
  const [bearerToken, setBearerToken] = useState("")
  const [organizationId, setOrganizationId] = useState("")
  const [companyId, setCompanyId] = useState("")
  const [secretKey, setSecretKey] = useState("")

  // Form states for tag configuration
  const [propertyName, setPropertyName] = useState("")
  const [reportSuiteName1, setReportSuiteName1] = useState("")
  const [reportSuiteName2, setReportSuiteName2] = useState("")
  const [dataLayerName, setDataLayerName] = useState("")

  const [state, setState] = useState<{ success?: boolean; message?: string } | null>(null)
  const [isPending, setIsPending] = useState(false)

  const handleSubmitConfig = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const formData = new FormData(form)
    if (!formData.get("reportSuiteName1") && reportSuiteName1) {
      formData.set("reportSuiteName1", reportSuiteName1)
    }
    setIsPending(true)
    setState(null)
    const result = await updateProjectTagConfig(projectId, formData)
    setState(result)
    setIsPending(false)
  }

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoading(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          // Initialize form fields with existing data
          setBearerToken(fetchedProject.analyticsToolCredentials?.bearerToken ?? "")
          setOrganizationId(fetchedProject.analyticsToolCredentials?.organizationId ?? "")
          setCompanyId(fetchedProject.analyticsToolCredentials?.companyId ??"")
          setSecretKey(fetchedProject.analyticsToolCredentials?.secretKey ?? "")

          setPropertyName(fetchedProject.tagConfig?.propertyName ?? "")
          setReportSuiteName1(fetchedProject.tagConfig?.reportSuiteName1 ?? "")
          setReportSuiteName2(fetchedProject.tagConfig?.reportSuiteName2 ?? "")
          setDataLayerName(fetchedProject.tagConfig?.dataLayerName ?? "")
        } else {
          setError("Project not found.")
        }
      } catch (err) {
        setError("Failed to load project details.")
        console.error(err)
      } finally {
        setLoading(false)
      }
    }

    if (projectId) {
      fetchProject()
    }
  }, [projectId])

  useEffect(() => {
    if (state?.success) {
      toast({
        title: "Configuration Saved!",
        description: state.message,
        variant: "default",
      })
      // Optionally re-fetch project to update UI with new stage/status
      const fetchUpdatedProject = async () => {
        const updatedProject = await getProjectById(projectId)
        if (updatedProject) {
          setProject(updatedProject)
        }
      }
      fetchUpdatedProject()
    } else if (state?.message && !state.success) {
      toast({
        title: "Error",
        description: state.message,
        variant: "destructive",
      })
    }
  }, [state, projectId])

  if (loading) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p>Loading project configuration...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p className="text-red-500">{error}</p>
      </div>
    )
  }

  if (!project) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p>Project data is unavailable.</p>
      </div>
    )
  }

  const isGA4 = project.analyticsTool === "GA4"
  const isMatomo = project.analyticsTool === "Matomo"

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <Link to="/auto-tag">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Deploy Dashboard
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">Configure Deploy: {project.name}</h2>
      </div>

      {/* Project Summary */}
      <Card>
        <CardHeader>
          <CardTitle>Project Summary</CardTitle>
          <CardDescription>Overview of the selected project.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <div>
              <p className="text-sm text-muted-foreground">Project Name</p>
              <p className="font-medium">{project.name}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground ">Website Domains</p>
              <p className="font-medium break-all whitespace-normal">{project.domain || "Not specified"}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Analytics Tool</p>
              <p className="font-medium">{project.analyticsTool}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Platform</p>
              <p className="font-medium">{project.platform}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Industry</p>
              <p className="font-medium">{project.industry || "N/A"}</p>
            </div>
          </div>
          <div className="mt-4">
            <Badge className={getStageColor(project.stage)}>Stage: {project.stage}</Badge>
            <span className="ml-2 text-sm text-muted-foreground">Created: {project.createdDate}</span>
          </div>
        </CardContent>
      </Card>

      <form onSubmit={handleSubmitConfig} className="space-y-6">
        {/* Step 1: Analytics Tool Integration Setup */}
        <Card>
          <CardHeader>
            <CardTitle>Step 1: Analytics Tool Integration Setup</CardTitle>
            <CardDescription>
              Enter credentials for {project.analyticsTool}. This is required for the first-time setup. This is a
              one-time setup, but you can update it anytime from the settings.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(isGA4 || isMatomo) && (
              <div className="space-y-2">
                <Label htmlFor="bearerToken">{isGA4 ? "Bearer Token" : "Matomo API Token"}</Label>
                <Input
                  id="bearerToken"
                  name="bearerToken"
                  type="password"
                  placeholder={isGA4 ? "Enter GA4 Bearer Token" : "Enter Matomo API Token"}
                  value={bearerToken}
                  onChange={(e) => setBearerToken(e.target.value)}
                />
              </div>
            )}
            <div className="space-y-2">
              <Label htmlFor="organizationId">Organization ID</Label>
              <Input
                id="organizationId"
                name="organizationId"
                placeholder="Enter Organization ID"
                value={organizationId}
                onChange={(e) => setOrganizationId(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="companyId">Company ID</Label>
              <Input
                id="companyId"
                name="companyId"
                placeholder="Enter Company ID"
                value={companyId}
                onChange={(e) => setCompanyId(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="secretKey">Secret Key</Label>
              <Input
                id="secretKey"
                name="secretKey"
                type="password"
                placeholder="Enter Secret Key"
                value={secretKey}
                onChange={(e) => setSecretKey(e.target.value)}
              />
            </div>
          </CardContent>
        </Card>

        {/* Step 2: Tag Configuration */}
        <Card>
          <CardHeader>
            <CardTitle>Step 2: Tag Configuration</CardTitle>
            <CardDescription>Configure the tag properties for your analytics tool.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="propertyName">Property Name</Label>
              <Input
                id="propertyName"
                name="propertyName"
                placeholder="e.g., UA-12345-A or G-ABCDEFG"
                value={propertyName}
                onChange={(e) => setPropertyName(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="reportSuiteName1">Report Suite Name 1</Label>
              <Select name="reportSuiteName1" value={reportSuiteName1} onValueChange={setReportSuiteName1}>
                <SelectTrigger>
                  <SelectValue placeholder="Select Report Suite 1" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="main_prod">Main Production</SelectItem>
                  <SelectItem value="dev_test">Development/Test</SelectItem>
                  <SelectItem value="staging">Staging</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="reportSuiteName2">Report Suite Name 2</Label>
              <Input
                id="reportSuiteName2"
                name="reportSuiteName2"
                placeholder="e.g., Secondary Report Suite"
                value={reportSuiteName2}
                onChange={(e) => setReportSuiteName2(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="dataLayerName">Data Layer Name</Label>
              <Input
                id="dataLayerName"
                name="dataLayerName"
                placeholder="dataLayer"
                value={dataLayerName}
                onChange={(e) => setDataLayerName(e.target.value)}
              />
            </div>
          </CardContent>
        </Card>

        {/* Actions */}
        <div className="flex justify-end space-x-2">
          <Button type="submit" disabled={isPending}>
            <Save className="mr-2 h-4 w-4" />
            {isPending ? "Saving..." : "Save Configuration"}
          </Button>
          <Button variant="outline" onClick={() => navigate(`/auto-tag/process/${projectId}`)}>
            Create Deploy
            <ArrowRight className="ml-2 h-4 w-4" />
          </Button>
        </div>
      </form>
    </div>
  )
}
