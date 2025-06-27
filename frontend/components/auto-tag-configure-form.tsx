"use client";

import { useEffect, useState } from "react";
import { getProjectById, type Project } from "@/app/actions";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Save, ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "@/hooks/use-toast";
import { autotagApi } from "@/lib/api/autotag-api";
import { API_CONFIG } from "../lib/api-config";

// Interface for Adobe IMS OAuth response
interface AdobeOAuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

interface AutoTagConfigureFormProps {
  projectId: number;
  onClose: () => void;
}

interface AutotagFormData {
  name: string;
  description?: string;
  property_id?: string;
  company_id?: string;
  report_suite_dev?: string;
  report_suite_staging?: string;
  report_suite_prod?: string;
}

const getStageColor = (stage: string) => {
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

// Function to generate property name using new naming convention
const generatePropertyName = (domain: string, platform: string): string => {
  // Remove protocol if present
  let cleanDomain = domain.replace(/^https?:\/\//, '');
  
  // Remove www. prefix
  cleanDomain = cleanDomain.replace(/^www\./, '');
  
  // Clean the domain (remove any trailing slashes or paths)
  cleanDomain = cleanDomain.split('/')[0];
  
  // Use the new naming convention: staticvalue|domain_name without www.|platform
  return `01|${cleanDomain}|${platform}`;
};

export function AutoTagConfigureForm({
  projectId,
  onClose,
}: AutoTagConfigureFormProps) {
  const router = useRouter();
  const [step, setStep] = useState<number>(1);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);

  // Form states for credentials (Step 1)
  const [clientId, setClientId] = useState("e6658088e43947e1a735fb03d55a22bc");
  const [clientSecret, setClientSecret] = useState("p8e-gFEJ3oP4Rcr4YnkYwMI3usR1BxG-fQDB");
  const [scope, setScope] = useState("AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles");

  // Form states for tag configuration (Step 2)
  const [propertyName, setPropertyName] = useState("");
  const [organizationId, setOrganizationId] = useState("71A2F92C57DB73627F000101@AdobeOrg");
  const [companyId, setCompanyId] = useState("COb1810b6d6b6e44b396ec27f59817a292");
  const [domain, setDomain] = useState("");
  const [reportSuiteName1, setReportSuiteName1] = useState("");
  const [reportSuiteName2, setReportSuiteName2] = useState("");
  const [reportSuiteName3, setReportSuiteName3] = useState("");

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoading(true);
        const fetchedProject = await getProjectById(projectId);
        if (fetchedProject) {
          setProject(fetchedProject);
          // Initialize domain with project's domain from API
          setDomain(fetchedProject.domain || "");
          
          // Auto-generate property name using the new naming convention
          if (fetchedProject.domain && fetchedProject.platform) {
            const generatedPropertyName = generatePropertyName(fetchedProject.domain, fetchedProject.platform);
            setPropertyName(generatedPropertyName);
          }
        } else {
          setError("Project not found.");
        }
      } catch (err) {
        setError("Failed to load project details.");
        console.error(err);
      } finally {
        setLoading(false);
      }
    };

    if (projectId) {
      fetchProject();
    }
  }, [projectId]);

  const handleNextStep = async () => {
    if (step === 1) {
      setIsSubmitting(true);
      try {
        // OAuth call through backend proxy to avoid CORS issues
        const oauthResponse = await fetch(`${API_CONFIG.BASE_URL}/autotag/oauth`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            client_id: clientId,
            client_secret: clientSecret,
            scope: scope
          }),
        });
        
        if (!oauthResponse.ok) {
          const errorData = await oauthResponse.json();
          console.error("OAuth error response:", errorData);
          throw new Error(errorData.detail || `OAuth failed: ${oauthResponse.status} ${oauthResponse.statusText}`);
        }
        
        const authData: AdobeOAuthResponse = await oauthResponse.json();
        console.log("OAuth successful:", authData);
        
        const accessToken = authData.access_token;
        
        if (!accessToken) {
          throw new Error("Failed to retrieve access token from OAuth response");
        }
        
        // Store the token for later use
        setToken(accessToken);
        
        // Store step 1 form data in session storage
        sessionStorage.setItem('autotag_step1_clientId', clientId);
        sessionStorage.setItem('autotag_step1_clientSecret', clientSecret);
        sessionStorage.setItem('autotag_step1_scope', scope);
        sessionStorage.setItem('autotag_step1_token', accessToken);
        
        toast({
          title: "Authentication Successful",
          description: "Adobe authentication completed successfully",
          variant: "default",
        });
        
        // Move to next step
        setStep(2);
      } catch (error) {
        console.error("Error authenticating with Adobe:", error);
        toast({
          title: "Authentication Failed",
          description: error instanceof Error ? error.message : "Failed to authenticate with Adobe",
          variant: "destructive",
        });
      } finally {
        setIsSubmitting(false);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      // Get stored values for API calls
      const storedClientId = sessionStorage.getItem('autotag_step1_clientId') || clientId;
      const storedClientSecret = sessionStorage.getItem('autotag_step1_clientSecret') || clientSecret;
      const storedScope = sessionStorage.getItem('autotag_step1_scope') || scope;
      const storedToken = sessionStorage.getItem('autotag_step1_token') || token;

      if (!storedToken) {
        throw new Error('Missing authentication token. Please complete step 1 first.');
      }

      // Create property first
      const propertyResponse = await fetch('/api/autotag/property', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          access_token: storedToken,
          client_id: storedClientId,
          organization_id: organizationId,
          company_id: companyId,
          property_name: propertyName,
          domains: [domain]
        }),
      });

      if (!propertyResponse.ok) {
        const errorData = await propertyResponse.json();
        throw new Error(`Property creation failed: ${errorData.detail || propertyResponse.statusText}`);
      }

      const propertyData = await propertyResponse.json();
      const propertyId = propertyData.data?.id || propertyData.property?.data?.id || propertyData.property_id;

      if (!propertyId) {
        throw new Error('Failed to extract property ID from response');
      }

      // Now create the autotag configuration
      const response = await fetch('/api/autotag', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          project_id: projectId,
          name: propertyName,
          description: `Auto-Tag configuration for ${propertyName}`,
          property_id: propertyId,
          company_id: companyId,
          status: 'pending',
          progress: 0,
          is_active: true,
          // Adobe Authentication fields
          ims: organizationId, // IMS Organization ID
          client_id: storedClientId || clientId,
          client_secret: storedClientSecret || clientSecret,
          scopes: storedScope || scope,
          // Report Suite fields
          report_suite_dev: reportSuiteName1,
          report_suite_staging: reportSuiteName2,
          report_suite_prod: reportSuiteName3,
          // Legacy report_suites field (keeping for backward compatibility)
          report_suites: JSON.stringify({
            development: reportSuiteName1,
            staging: reportSuiteName2,
            production: reportSuiteName3
          })
        }),
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(`Error creating/updating autotag configuration: ${error.detail}`);
      }

      const result = await response.json();
      
      // Store necessary data in session storage
      sessionStorage.setItem('autotag_property_id', propertyId);
      sessionStorage.setItem('autotag_report_suite_dev', reportSuiteName1);
      sessionStorage.setItem('autotag_report_suite_staging', reportSuiteName2);
      sessionStorage.setItem('autotag_report_suite_prod', reportSuiteName3);
      sessionStorage.setItem('autotag_project_id', projectId.toString());
      sessionStorage.setItem('autotag_config_id', result.id.toString());
      
      // Store authentication data with correct keys for extension creation
      sessionStorage.setItem('autotag_access_token', storedToken);
      sessionStorage.setItem('autotag_client_id', storedClientId || clientId);
      sessionStorage.setItem('autotag_organization_id', organizationId);
      sessionStorage.setItem('autotag_company_id', companyId);

      toast({
        title: "Success",
        description: "Auto-tag configuration saved successfully",
      });

      router.push(`/auto-tag/process/${projectId}`);
    } catch (error) {
      console.error('❌ Database save error:', error);
      toast({
        title: "Error",
        description: error instanceof Error ? error.message : "Failed to save configuration",
        variant: "destructive",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="w-full max-w-5xl mx-auto">
      {loading ? (
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-gray-900"></div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-6">
          {/* Project Summary */}
          {project && (
            <Card>
              <CardHeader>
                <CardTitle>Project Summary</CardTitle>
                <CardDescription>Overview of the selected project for tag configuration.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                  <div>
                    <p className="text-sm text-muted-foreground">Project Name</p>
                    <p className="font-medium">{project.name}</p>
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Website Domain</p>
                    <p className="font-medium">{project.domain || "Not specified"}</p>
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
          )}

          {/* Step 1: Adobe Analytics Credentials */}
          {step === 1 && (
            <Card>
              <CardHeader>
                <CardTitle>Adobe Analytics Credentials</CardTitle>
                <CardDescription>
                  Enter your Adobe Analytics API credentials to authenticate with Adobe IMS.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="clientId">Client ID</Label>
                  <Input
                    id="clientId"
                    name="clientId"
                    placeholder="Enter your Adobe Client ID"
                    value={clientId}
                    onChange={(e) => setClientId(e.target.value)}
                    required
                  />
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="clientSecret">Client Secret</Label>
                  <Input
                    id="clientSecret"
                    name="clientSecret"
                    type="password"
                    placeholder="Enter your Adobe Client Secret"
                    value={clientSecret}
                    onChange={(e) => setClientSecret(e.target.value)}
                    required
                  />
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="scope">Scope</Label>
                  <Input
                    id="scope"
                    name="scope"
                    placeholder="Enter API scope"
                    value={scope}
                    onChange={(e) => setScope(e.target.value)}
                    required
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Step 2: Tag Configuration */}
          {step === 2 && (
            <Card>
              <CardHeader>
                <CardTitle>Tag Configuration</CardTitle>
                <CardDescription>
                  Configure the Adobe Launch tag properties and report suites.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="organizationId">Organization ID</Label>
                  <Input
                    id="organizationId"
                    name="organizationId"
                    placeholder="Enter your Adobe Organization ID"
                    value={organizationId}
                    onChange={(e) => setOrganizationId(e.target.value)}
                    required
                  />
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="companyId">Company ID</Label>
                  <Input
                    id="companyId"
                    name="companyId"
                    placeholder="Enter your Adobe Company ID"
                    value={companyId}
                    onChange={(e) => setCompanyId(e.target.value)}
                    required
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="propertyName">Property Name</Label>
                  <Input
                    id="propertyName"
                    name="propertyName"
                    placeholder="Auto-generated property name"
                    value={propertyName}
                    onChange={(e) => setPropertyName(e.target.value)}
                    required
                    className="bg-gray-50"
                  />
                  <p className="text-sm text-muted-foreground">
                    Property name is auto-generated using the format: 01|domain|platform from your project data.
                  </p>
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="domain">Website Domain</Label>
                  <Input
                    id="domain"
                    name="domain"
                    placeholder="e.g., demo.xerago.com"
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                    required
                    disabled={true}
                  />
                  {project?.domain && (
                    <p className="text-sm text-muted-foreground">
                      Domain pre-filled from project: {project.domain}
                    </p>
                  )}
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="reportSuiteDev">Development Report Suite</Label>
                  <Input
                    id="reportSuiteDev"
                    name="reportSuiteDev"
                    placeholder="Enter development report suite ID"
                    value={reportSuiteName1}
                    onChange={(e) => setReportSuiteName1(e.target.value)}
                    required
                  />
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="reportSuiteStaging">Staging Report Suite</Label>
                  <Input
                    id="reportSuiteStaging"
                    name="reportSuiteStaging"
                    placeholder="Enter staging report suite ID"
                    value={reportSuiteName2}
                    onChange={(e) => setReportSuiteName2(e.target.value)}
                    required
                  />
                </div>
                
                <div className="space-y-2">
                  <Label htmlFor="reportSuiteProd">Production Report Suite</Label>
                  <Input
                    id="reportSuiteProd"
                    name="reportSuiteProd"
                    placeholder="Enter production report suite ID"
                    value={reportSuiteName3}
                    onChange={(e) => setReportSuiteName3(e.target.value)}
                    required
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Actions */}
          <div className="flex justify-between mt-6">
            {step > 1 && (
              <Button 
                type="button" 
                variant="outline" 
                onClick={() => setStep(step - 1)}
              >
                Back
              </Button>
            )}
            
            <div className="ml-auto">
              {step === 1 ? (
                <Button 
                  type="button" 
                  onClick={handleNextStep}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? "Authenticating..." : "Next"}
                  <ArrowRight className="w-4 h-4 ml-2" />
                </Button>
              ) : (
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? "Creating Property..." : "Create Property & Save"}
                  <Save className="w-4 h-4 ml-2" />
                </Button>
              )}
            </div>
          </div>

          {/* Progress indicator */}
          <div className="flex items-center justify-center mt-8">
            <div className="flex items-center space-x-4">
              <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
                step >= 1 ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-600'
              }`}>
                1
              </div>
              <div className={`w-16 h-1 ${step > 1 ? 'bg-blue-600' : 'bg-gray-200'}`}></div>
              <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
                step >= 2 ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-600'
              }`}>
                2
              </div>
            </div>
          </div>
          
          <div className="flex items-center justify-center mt-2">
            <div className="flex space-x-4 text-sm text-gray-600">
              <span className={step >= 1 ? 'text-blue-600 font-medium' : ''}>Credentials</span>
              <span className={step >= 2 ? 'text-blue-600 font-medium' : ''}>Configuration</span>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
