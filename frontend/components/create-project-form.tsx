"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import * as z from "zod"
import { Button } from "@/components/ui/button"
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ProjectsApi } from "@/lib/api/projects-api"
import { useEffect, useState } from "react"
import { useToast } from "@/components/ui/use-toast"
import { getAnalyticsTools, getEnvironments, getIndustries, getPlatforms, getProjects} from "@/app/actions"

// Form validation schema based on backend requirements
// const formSchema = z.object({
//   projectName: z.string()
//     .min(3, "Project name must be at least 3 characters")
//     .max(100, "Project name must be less than 100 characters")
//     .regex(/^[a-zA-Z0-9\s]+$/, "Project name can only contain letters, numbers, and spaces")
//     .refine((val) => !/^\s+|\s+$/.test(val), "Project name cannot start or end with spaces"),
//   platform: z.string().min(1, "Please select a platform"),
//   domainUrl: z.string()
//     .min(1, "Domain URL is required")
//     .regex(/^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$/, "Please enter a valid domain URL (eg., www.example.com)")
//     .refine(val => !val.includes('://'), "Do not include http:// or https://"),
//   analyticsTool: z.string().min(1, "Please select an analytics tool"),
//   description: z.string()
//     .max(200, "Description must be less than 200 characters")
//     .optional(),
//   industry: z.string().min(1, "Please select an industry"),
//   industryId: z.number().optional(),
//   environment: z.string().min(1, "Please select an environment"),
// })
const formSchema = z.object({
  projectName: z.string()
    .min(3, "Project name must be at least 3 characters")
    .max(100, "Project name must be less than 100 characters")
    .regex(/^[a-zA-Z0-9\s]+$/, "Project name can only contain letters, numbers, and spaces")
    .refine((val) => !/^(\s+|\s+)$/.test(val), "Project name cannot start or end with spaces")
    .refine(async (name) => {
      if (!name || name.trim() === '') return false;
      
      try {
        const existingProjects = await getProjects();
        const nameExists = existingProjects.some(
          project => project.name.toLowerCase().trim() === name.toLowerCase().trim()
        );
        return !nameExists; // Return true if name doesn't exist (valid), false if exists (invalid)
      } catch (error) {
        console.error('Error validating project name:', error);
        return false;
      }
    }, {
      message: "A project with this name already exists. Please choose a different name.",
    }),
  platform: z.string().min(1, "Please select a platform"),
  domainUrl: z.string()
    .min(1, "Domain URL is required")
    .regex(/^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$/, "Please enter a valid domain URL (eg., www.example.com)")
    .refine(val => !val.includes('://'), "Do not include http:// or https://"),
  analyticsTool: z.string().min(1, "Please select an analytics tool"),
  tagManagementType: z.string().min(1, "Please select a tag management type"),
  description: z.string()
    .max(200, "Description must be less than 200 characters")
    .optional(),
  industry: z.string().min(1, "Please select an industry"),
  industryId: z.number().optional(),
  environment: z.string().min(1, "Please select an environment"),
})

type ProjectFormValues = z.infer<typeof formSchema>

interface CreateProjectFormProps {
  readonly onSuccess: () => void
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
    mode: "onChange",
    defaultValues: {
      projectName: "",
      platform: "",
      domainUrl: "",
      analyticsTool: "",
      tagManagementType: "",
      description: "",
      industry: "",
      industryId: undefined,
      environment: "",
    },
  })

  async function onSubmit(values: ProjectFormValues) {
    setIsLoading(true)
    try {
      await ProjectsApi.createProject(values)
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
            <FormItem className="relative mb-8">
              <FormLabel>Project Name</FormLabel>
              <FormControl>
                <Input placeholder="Enter project name" {...field} />
              </FormControl>
              <div className="flex justify-between items-center">
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                <span className="text-xs text-muted-foreground">
                  {field.value?.length || 0}/100
                </span>
              </div>
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="description"
          render={({ field }) => (
            <FormItem className="relative mb-8">
              <FormLabel>Description</FormLabel>
              <FormControl>
                <Textarea 
                  placeholder="Enter project description (optional)" 
                  {...field} 
                  rows={3}
                />
              </FormControl>
              <div className="flex justify-between items-center">
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                <span className="text-xs text-muted-foreground">
                  {field.value?.length || 0}/200
                </span>
              </div>
            </FormItem>
          )}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <FormField
            control={form.control}
            name="industry"
            render={({ field }) => (
              <FormItem className="relative mb-8">
                <FormLabel className="text-gray-900">Industry</FormLabel>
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
                      <SelectItem 
                        key={industry.id} 
                        value={industry.name}
                        disabled={industry.name !== "Banking"}
                      >
                        {industry.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="platform"
            render={({ field }) => (
              <FormItem className="relative mb-8">
                <FormLabel className="text-gray-900">Platform</FormLabel>
                <FormControl>
                  <Select onValueChange={field.onChange} defaultValue={field.value}>
                    <FormControl>
                      <SelectTrigger>
                        <SelectValue placeholder="Select platform" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      {platforms.map((platform) => (
                        <SelectItem key={platform.id} value={platform.name} disabled={platform.name !== "Web"}>
                          {platform.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </FormControl>
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
              </FormItem>
            )}
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <FormField
            control={form.control}
            name="tagManagementType"
            render={({ field }) => (
              <FormItem className="relative mb-8">
                <FormLabel className="text-gray-900">Tag Management Type</FormLabel>
                <FormControl>
                  <Select onValueChange={field.onChange} defaultValue={field.value}>
                    <FormControl>
                      <SelectTrigger>
                        <SelectValue placeholder="Select type" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      <SelectItem value="new">New Tag Management</SelectItem>
                      <SelectItem value="existing">Existing Tag Management</SelectItem>
                    </SelectContent>
                  </Select>
                </FormControl>
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
              </FormItem>
            )}
          />
        </div>

        <FormField
          control={form.control}
          name="domainUrl"
          render={({ field }) => (
            <FormItem className="relative mb-8">
              <FormLabel className="text-gray-900">Domain URL</FormLabel>
              <FormControl>
                <Input placeholder="www.example.com" {...field} />
              </FormControl>
              <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
            </FormItem>
          )}
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <FormField
            control={form.control}
            name="environment"
            render={({ field }) => (
              <FormItem className="relative mb-8">
                <FormLabel className="text-gray-900">Environment</FormLabel>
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
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
              </FormItem>
            )}
          />

          <FormField
            control={form.control}
            name="analyticsTool"
            render={({ field }) => (
              <FormItem className="relative mb-8">
                <FormLabel className="text-gray-900">Analytics Tool</FormLabel>
                <Select onValueChange={field.onChange} defaultValue={field.value}>
                  <FormControl>
                    <SelectTrigger>
                      <SelectValue placeholder="Select analytics tool" />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {analyticsTools.map((tool) => (
                      <SelectItem key={tool.id} value={tool.name} disabled={tool.name !== "Adobe Analytics"}>
                        {tool.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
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
