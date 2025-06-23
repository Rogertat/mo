"use client"

import { useEffect, useState } from "react"
import { getProjectById, updateProjectTagConfig, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Save, ArrowRight } from "lucide-react"
import { useRouter } from "next/navigation"
import { useActionState } from "react"
import { toast } from "@/hooks/use-toast"

interface AutoTagConfigureFormProps {
  projectId: number
  onClose: () => void
}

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

export function AutoTagConfigureForm({ projectId, onClose }: AutoTagConfigureFormProps) {
  const router = useRouter()
  const [project, setProject] = useState<Project | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Form states for credentials
  const [bearerToken, setBearerToken] = useState("")
  const [organizationId, setOrganizationId] = useState("")
  const [companyId, setCompanyId] = useState("")
  const [secretKey, setSecretKey] = useState("")

  // Form states for tag configuration
  const [propertyName, setPropertyName] = useState("") // Changed from property1
  const [reportSuiteName1, setReportSuiteName1] = useState("") // Changed from reportSuiteName
  const [reportSuiteName2, setReportSuiteName2] = useState("") // Changed from property2
  const [reportSuiteName3, setReportSuiteName3] = useState("") // New state for Report Suite Name 3
  const [dataLayerName, setDataLayerName] = useState("")

  const [state, formAction, isPending] = useActionState(
    async (_: any, formData: FormData) => updateProjectTagConfig(projectId, formData),
    null,
  )

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoading(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          // Initialize form fields with existing data
          setBearerToken(fetchedProject.analyticsToolCredentials?.bearerToken || "")
          setOrganizationId(fetchedProject.analyticsToolCredentials?.organizationId || "")
          setCompanyId(fetchedProject.analyticsToolCredentials?.companyId || "")
          setSecretKey(fetchedProject.analyticsToolCredentials?.secretKey || "")

          setPropertyName(fetchedProject.tagConfig?.propertyName || "")
          setReportSuiteName1(fetchedProject.tagConfig?.reportSuiteName1 || "")
          setReportSuiteName2(fetchedProject.tagConfig?.reportSuiteName2 || "")
          setReportSuiteName3(fetchedProject.tagConfig?.reportSuiteName3 || "") // Initialize new state
          setDataLayerName(fetchedProject.tagConfig?.dataLayerName || "")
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
  const isAdobe = project.analyticsTool === "Adobe"
  const isMatomo = project.analyticsTool === "Matomo"

  return (
    <div className="space-y-4 py-4">
      <form action={formAction} className="space-y-6">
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
              <Input
                id="reportSuiteName1"
                name="reportSuiteName1"
                placeholder="e.g., Main Production"
                value={reportSuiteName1}
                onChange={(e) => setReportSuiteName1(e.target.value)}
              />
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
              <Label htmlFor="reportSuiteName3">Report Suite Name 3</Label>
              <Input
                id="reportSuiteName3"
                name="reportSuiteName3"
                placeholder="e.g., Tertiary Report Suite"
                value={reportSuiteName3}
                onChange={(e) => setReportSuiteName3(e.target.value)}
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
          <Button variant="outline" type="submit" disabled={isPending}>
            <Save className="mr-2 h-4 w-4" />
            {isPending ? "Saving..." : "Save Configuration"}
          </Button>
          <Button
            onClick={() => {
              onClose() // Close the modal
              router.push(`/auto-tag/process/${projectId}`) // Navigate to the new process page
            }}
          >
            Create Auto-Tag
            <ArrowRight className="ml-2 h-4 w-4" />
          </Button>
        </div>
      </form>
    </div>
  )
}
