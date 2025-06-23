"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import * as z from "zod"
import { Button } from "@/components/ui/button"
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ProjectsApi, ReferenceDataApi } from "@/lib/api/projects-api"
import { useEffect, useState } from "react"
import { useToast } from "@/components/ui/use-toast"
import { getAnalyticsTools, getEnvironments, getIndustries, getPlatforms } from "@/app/actions"

// Form validation schema based on backend requirements
const formSchema = z.object({
  projectName: z.string().min(2, "Project name must be at least 2 characters"),
  platform: z.string().min(1, "Please select a platform"),
  domainUrl: z.string().url("Please enter a valid URL"),
  analyticsTool: z.string().min(1, "Please select an analytics tool"),
  description: z.string().optional(),
  industry: z.string().min(1, "Please select an industry"),
  industryId: z.number().optional(),
  environment: z.string().min(1, "Please select an environment"),
})

type ProjectFormValues = z.infer<typeof formSchema>

interface CreateProjectFormProps {
  onSuccess: () => void
}

interface SelectOption {
  id: number
  name: string
}

export function CreateProjectForm({ onSuccess }: CreateProjectFormProps) {
  const { toast } = useToast()
  const [isLoading, setIsLoading] = useState(false)
  const [industries, setIndustries] = useState<SelectOption[]>([])
  const [platforms, setPlatforms] = useState<SelectOption[]>([])
  const [environments, setEnvironments] = useState<SelectOption[]>([])
  const [analyticsTools, setAnalyticsTools] = useState<SelectOption[]>([])

  useEffect(() => {
    const fetchDropdownData = async () => {
      try {
        const [
            fetchedIndustries,
            fetchedPlatforms,
            fetchedEnvironments,
            fetchedAnalyticsTools
        ] = await Promise.all([
            getIndustries(),
            getPlatforms(),
            getEnvironments(),
            getAnalyticsTools()
        ]);
        setIndustries(fetchedIndustries || []);
        setPlatforms(fetchedPlatforms || []);
        setEnvironments(fetchedEnvironments || []);
        setAnalyticsTools(fetchedAnalyticsTools || []);
      } catch (error) {
        console.error("Failed to fetch form data:", error)
        toast({
          title: "Error",
          description: "Failed to load necessary form data.",
          variant: "destructive",
        })
      }
    }
    fetchDropdownData()
  }, [])

  const form = useForm<ProjectFormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      projectName: "",
      platform: "",
      domainUrl: "",
      analyticsTool: "",
      description: "",
      industry: "",
      industryId: undefined,
      environment: "",
    },
  })

  async function onSubmit(values: ProjectFormValues) {
    setIsLoading(true)
    try {
      await ProjectsApi.createProject({
        projectName: values.projectName,
        platform: values.platform,
        domainUrl: values.domainUrl,
        analyticsTool: values.analyticsTool,
        description: values.description,
        industry: values.industry,
        industryId: values.industryId,
        environment: values.environment,
      })
      toast({
        title: "Success!",
        description: "Project created successfully.",
      })
      onSuccess()
    } catch (error) {
      console.error("Failed to create project:", error)
      toast({
        title: "Error",
        description: "Failed to create project. Please try again.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
        <FormField
          control={form.control}
          name="projectName"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Project Name</FormLabel>
              <FormControl>
                <Input placeholder="Enter project name" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="description"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Description</FormLabel>
              <FormControl>
                <Textarea placeholder="Describe your project" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <FormField
            control={form.control}
            name="industry"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Industry</FormLabel>
                <Select 
                  onValueChange={(value) => {
                    const selectedIndustry = industries.find(ind => ind.name === value);
                    field.onChange(value);
                    form.setValue('industryId', selectedIndustry?.id);
                  }} 
                  defaultValue={field.value}
                >
                  <FormControl>
                    <SelectTrigger>
                      <SelectValue placeholder="Select industry" />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {industries.map((industry) => (
                      <SelectItem key={industry.id} value={industry.name}>
                        {industry.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="platform"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Platform</FormLabel>
                <Select onValueChange={field.onChange} defaultValue={field.value}>
                  <FormControl>
            <SelectTrigger>
              <SelectValue placeholder="Select platform" />
            </SelectTrigger>
                  </FormControl>
            <SelectContent>
                    {platforms.map((platform) => (
                      <SelectItem key={platform.id} value={platform.name}>
                        {platform.name}
                      </SelectItem>
                    ))}
            </SelectContent>
          </Select>
                <FormMessage />
              </FormItem>
            )}
          />
      </div>

        <FormField
          control={form.control}
          name="domainUrl"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Domain URL</FormLabel>
              <FormControl>
                <Input placeholder="https://example.com" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <FormField
            control={form.control}
            name="environment"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Environment</FormLabel>
                <Select onValueChange={field.onChange} defaultValue={field.value}>
                  <FormControl>
            <SelectTrigger>
              <SelectValue placeholder="Select environment" />
            </SelectTrigger>
                  </FormControl>
            <SelectContent>
                    {environments.map((env) => (
                      <SelectItem key={env.id} value={env.name}>
                        {env.name}
                      </SelectItem>
                    ))}
            </SelectContent>
          </Select>
                <FormMessage />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="analyticsTool"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Analytics Tool</FormLabel>
                <Select onValueChange={field.onChange} defaultValue={field.value}>
                  <FormControl>
            <SelectTrigger>
              <SelectValue placeholder="Select analytics tool" />
            </SelectTrigger>
                  </FormControl>
            <SelectContent>
                    {analyticsTools.map((tool) => (
                      <SelectItem key={tool.id} value={tool.name}>
                        {tool.name}
                      </SelectItem>
                    ))}
            </SelectContent>
          </Select>
                <FormMessage />
              </FormItem>
            )}
          />
      </div>

        <div className="flex justify-end">
          <Button type="submit" disabled={isLoading}>
            {isLoading ? "Creating..." : "Create Project"}
        </Button>
      </div>
    </form>
    </Form>
  )
}
