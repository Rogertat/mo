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
import { Save, ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "@/hooks/use-toast";
import { autotagApi } from "@/lib/api/adobe-api";
import { API_CONFIG } from "../lib/api-config";
import { AdobeAuthRequest } from "../lib/api/adobe-auth-api";

interface AutoTagConfigureFormProps {
  projectId: number;
  onClose: () => void;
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
  const [ims, setIms] = useState("ims-na1.adobelogin.com"); // Default value
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [scope, setScope] = useState("AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles"); // Default value

  // Form states for tag configuration (Step 2)
  const [propertyName, setPropertyName] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [domain, setDomain] = useState("demo.xerago.com"); // Default value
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
          // Initialize form fields with existing data
          setIms(
            fetchedProject.analyticsToolCredentials?.ims ||
              "ims-na1.adobelogin.com"
          );
          setClientId(fetchedProject.analyticsToolCredentials?.clientId || "");
          setClientSecret(
            fetchedProject.analyticsToolCredentials?.clientSecret || ""
          );
          setScope(fetchedProject.analyticsToolCredentials?.scope || "");
          setOrganizationId(
            fetchedProject.analyticsToolCredentials?.organizationId || ""
          );
          setCompanyId(
            fetchedProject.analyticsToolCredentials?.companyId || ""
          );

          setPropertyName(fetchedProject.tagConfig?.propertyName || "");
          setReportSuiteName1(fetchedProject.tagConfig?.reportSuiteName1 || "");
          setReportSuiteName2(fetchedProject.tagConfig?.reportSuiteName2 || "");
          setReportSuiteName3(fetchedProject.tagConfig?.reportSuiteName3 || "");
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
        // Generate Adobe authentication token
        const authRequest: AdobeAuthRequest = {
          ims: ims.startsWith("https://") ? ims : `https://${ims}`,
          api_key: clientId,
          client_secret: clientSecret,
          scopes: scope,
        };
        const authResponse = await autotagApi.generateAdobeToken(authRequest);
        
        // Log the response structure for debugging
        console.log("Adobe auth response:", authResponse);
        
        // Extract the token from the response
        // The response structure might vary between API versions, so handle both possibilities
        const accessToken = authResponse.access_token;
        
        if (!accessToken) {
          throw new Error("Failed to retrieve access token from response");
        }
        
        // Store the token for later use
        setToken(accessToken);
        
        // Store step 1 form data in session storage
        sessionStorage.setItem('autotag_step1_ims', ims);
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
      // Get step 1 data from session storage
      const storedIms = sessionStorage.getItem('autotag_step1_ims') || '';
      const storedClientId = sessionStorage.getItem('autotag_step1_clientId') || '';
      const storedClientSecret = sessionStorage.getItem('autotag_step1_clientSecret') || '';
      const storedScope = sessionStorage.getItem('autotag_step1_scope') || '';
      const accessToken = sessionStorage.getItem('autotag_step1_token') || '';
      
      if (!accessToken) {
        throw new Error("Authentication token not found. Please complete step 1 again.");
      }
      
      console.log("Form submission with token:", accessToken);
      
      // Create property directly using the Adobe API - Use the correct endpoint URL
      const propertyResponse = await fetch(`${API_CONFIG.BASE_URL}/adobe/companies/${companyId}/properties`, {
        method: 'POST',
        headers: {
          'Accept': 'application/vnd.api+json;revision=1',
          'Content-Type': 'application/vnd.api+json',
          'Authorization': `Bearer ${accessToken}`,
          'X-Api-Key': storedClientId,
          'X-Gw-Ims-Org-Id': organizationId
        },
        body: JSON.stringify({
          data: {
            attributes: {
              name: propertyName || `${Date.now().toString().slice(-3)}|Xerago|Web|Service`,
              domains: [domain],
              platform: "web"
            },
            type: "properties"
          }
        })
      });
      
      if (!propertyResponse.ok) {
        const errorText = await propertyResponse.text();
        console.error("Property creation error response:", errorText);
        let errorMessage;
        try {
          // Try to parse as JSON if possible
          const errorData = JSON.parse(errorText);
          errorMessage = errorData.detail || errorData.message || propertyResponse.statusText;
        } catch (e) {
          // If not JSON, use the raw text
          errorMessage = errorText || propertyResponse.statusText;
        }
        throw new Error(`Failed to create property: ${errorMessage}`);
      }
      
      const propertyData = await propertyResponse.json();
      console.log("Property created successfully:", propertyData);
      
      const propertyId = propertyData.data?.id;
      
      if (!propertyId) {
        throw new Error("Property ID not found in response");
      }
      
      // Now save the configuration to the database using the autotagApi
      const autotagData = await autotagApi.createAutotagConfig({
        project_id: projectId,
        ims: storedIms,
        client_id: storedClientId,
        client_secret: storedClientSecret,
        scopes: storedScope,
        company_id: companyId,
        property_id: propertyId,
        report_suite_dev: reportSuiteName1,
        report_suite_staging: reportSuiteName2,
        report_suite_prod: reportSuiteName3,
        is_active: true
      });
      
      console.log("Autotag configuration saved:", autotagData);
      
      toast({
        title: "Success",
        description: "Adobe authentication and configuration saved successfully",
        variant: "default",
      });
      
      // Store the property ID and token in localStorage for the process page
      localStorage.setItem(`autotag_${projectId}_property_id`, propertyId);
      localStorage.setItem(`autotag_${projectId}_access_token`, accessToken);
      localStorage.setItem(`autotag_${projectId}_client_id`, storedClientId);
      localStorage.setItem(`autotag_${projectId}_org_id`, organizationId);
      
      // Navigate to the process page
      router.push(`/auto-tag/process/${projectId}`);
    } catch (error) {
      console.error("Error submitting form:", error);
      toast({
        title: "Error",
        description: error instanceof Error ? error.message : "An unexpected error occurred",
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
          {/* Step 1: Analytics Tool Credentials */}
          {step === 1 && (
            <Card>
              <CardHeader>
                <CardTitle>Adobe Analytics Credentials</CardTitle>
                <CardDescription>
                  Enter your Adobe Analytics API credentials to connect with your account.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="ims">IMS</Label>
                  <Input
                    id="ims"
                    name="ims"
                    value={ims}
                    onChange={(e) => setIms(e.target.value)}
                    disabled
                  />
                </div>
                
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
                    placeholder="Enter your Adobe Launch property name"
                    value={propertyName}
                    onChange={(e) => setPropertyName(e.target.value)}
                    required
                  />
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
                  />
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
            
            <div className="ml-auto flex space-x-2">
              <Button 
                type="button" 
                variant="outline" 
                onClick={onClose}
              >
                Cancel
              </Button>
              
              {step < 2 ? (
                <Button 
                  type="button" 
                  onClick={handleNextStep}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? (
                    <div className="flex items-center">
                      <div className="animate-spin mr-2 h-4 w-4 border-2 border-b-0 border-white rounded-full"></div>
                      Authenticating...
                    </div>
                  ) : (
                    <>
                      Next
                      <ArrowRight className="ml-2 h-4 w-4" />
                    </>
                  )}
                </Button>
              ) : (
                <Button 
                  type="submit"
                  disabled={isSubmitting}
                >
                  {isSubmitting ? (
                    <div className="flex items-center">
                      <div className="animate-spin mr-2 h-4 w-4 border-2 border-b-0 border-white rounded-full"></div>
                      Saving...
                    </div>
                  ) : (
                    <>
                      Save Configuration
                      <Save className="ml-2 h-4 w-4" />
                    </>
                  )}
                </Button>
              )}
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
