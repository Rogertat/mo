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
        // Store step 1 form data in session storage without making API calls
        sessionStorage.setItem('autotag_step1_clientId', clientId);
        sessionStorage.setItem('autotag_step1_clientSecret', clientSecret);
        sessionStorage.setItem('autotag_step1_scope', scope);
        
        // Store a mock token for session management (not making actual OAuth call)
        const mockToken = 'mock_access_token_' + Date.now();
        sessionStorage.setItem('autotag_step1_token', mockToken);
        setToken(mockToken);
        
        toast({
          title: "Step 1 Completed",
          description: "Credentials stored in session. No API calls made.",
          variant: "default",
        });
        
        // Move to next step
        setStep(2);
      } catch (error) {
        console.error("Error in step 1:", error);
        toast({
          title: "Step 1 Error",
          description: error instanceof Error ? error.message : "Error in step 1",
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
      // Get stored values from session storage
      const storedClientId = sessionStorage.getItem('autotag_step1_clientId') || clientId;
      const storedClientSecret = sessionStorage.getItem('autotag_step1_clientSecret') || clientSecret;
      const storedScope = sessionStorage.getItem('autotag_step1_scope') || scope;
      const storedToken = sessionStorage.getItem('autotag_step1_token') || token;

      // Store all form data in session storage without making API calls
      const autotagSessionData = {
        // Project data
        project_id: projectId,
        project_name: project?.name || `Project ${projectId}`,
        
        // Step 1 data (Adobe credentials)
        client_id: storedClientId,
        client_secret: storedClientSecret,
        scope: storedScope,
        access_token: storedToken,
        
        // Step 2 data (Property configuration)
        property_name: propertyName,
        organization_id: organizationId,
        company_id: companyId,
        domain: domain,
        
        // Report suites
        report_suite_dev: reportSuiteName1,
        report_suite_staging: reportSuiteName2,
        report_suite_prod: reportSuiteName3,
        
        // Timestamp
        created_at: new Date().toISOString(),
        
        // Mock data for session management
        property_id: `mock_property_${Date.now()}`,
        config_id: `mock_config_${Date.now()}`,
        status: 'pending',
        progress: 0
      };

      // Store complete session data
      sessionStorage.setItem('autotag_complete_session_data', JSON.stringify(autotagSessionData));
      
      // Store individual items for backward compatibility
      sessionStorage.setItem('autotag_property_id', autotagSessionData.property_id);
      sessionStorage.setItem('autotag_report_suite_dev', reportSuiteName1);
      sessionStorage.setItem('autotag_report_suite_staging', reportSuiteName2);
      sessionStorage.setItem('autotag_report_suite_prod', reportSuiteName3);
      sessionStorage.setItem('autotag_project_id', projectId.toString());
      sessionStorage.setItem('autotag_config_id', autotagSessionData.config_id);
      sessionStorage.setItem('autotag_access_token', storedToken);
      sessionStorage.setItem('autotag_client_id', storedClientId);
      sessionStorage.setItem('autotag_organization_id', organizationId);
      sessionStorage.setItem('autotag_company_id', companyId);

      console.log('✅ Session data stored:', autotagSessionData);

      toast({
        title: "Configuration Stored",
        description: "All form data stored in session. No API calls made.",
        variant: "default",
      });

      router.push(`/auto-tag/process/${projectId}`);
    } catch (error) {
      console.error('❌ Session storage error:', error);
      toast({
        title: "Error",
        description: error instanceof Error ? error.message : "Failed to store configuration",
        variant: "destructive",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  // Get session data for display
  const getSessionData = () => {
    try {
      const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
      return sessionDataStr ? JSON.parse(sessionDataStr) : null;
    } catch (error) {
      console.error('Error parsing session data:', error);
      return null;
    }
  };

  const sessionData = getSessionData();

  // Clear session data
  const clearSessionData = () => {
    const keys = [
      'autotag_complete_session_data',
      'autotag_step1_clientId',
      'autotag_step1_clientSecret',
      'autotag_step1_scope',
      'autotag_step1_token',
      'autotag_property_id',
      'autotag_report_suite_dev',
      'autotag_report_suite_staging',
      'autotag_report_suite_prod',
      'autotag_project_id',
      'autotag_config_id',
      'autotag_access_token',
      'autotag_client_id',
      'autotag_organization_id',
      'autotag_company_id'
    ];
    
    keys.forEach(key => sessionStorage.removeItem(key));
    toast({
      title: "Session Data Cleared",
      description: "All autotag session data has been cleared",
      variant: "default",
    });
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

          {/* Session Data and Clear Session Data Buttons */}
          <div className="flex justify-between mt-6">
            <Button type="button" variant="outline" onClick={() => console.log(sessionData)}>
              View Session Data
            </Button>
            <Button type="button" variant="destructive" onClick={clearSessionData}>
              Clear Session Data
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
