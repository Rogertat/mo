"use client";

import { useEffect, useState } from "react";
import { getProjectById, type Project, updateProjectStatus } from "@/app/actions";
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
import { Save, ArrowRight, Database, Settings } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "@/hooks/use-toast";
import { API_CONFIG } from "@/lib/api-config";
import { 
  getAutotagByProject, 
  updateConfigDirect, 
  triggerDynamicImplementation,
  prepareNewAutotagProject
} from "@/lib/api/autotag-api";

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

// Default scope for Adobe API
const defaultScope = "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles";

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
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [scope, setScope] = useState("");
  const [bearerToken, setBearerToken] = useState("");
  const [secretKey, setSecretKey] = useState("");

  // Form states for tag configuration (Step 2)
  const [propertyName, setPropertyName] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [domain, setDomain] = useState("");
  const [reportSuiteName1, setReportSuiteName1] = useState("");
  const [reportSuiteName2, setReportSuiteName2] = useState("");
  const [reportSuiteName3, setReportSuiteName3] = useState("");
  const [dataLayerName, setDataLayerName] = useState("");

  // Add new state for the toggle buttons
  const [isSavingConfig, setIsSavingConfig] = useState<boolean>(false);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [configSaved, setConfigSaved] = useState<boolean>(false);

  // Add new state for the floating step tip
  const [showStepTip, setShowStepTip] = useState(true);

  // Initialize form and clean up old data
  useEffect(() => {
    const initializeForm = async () => {
      try {
        setLoading(true);
        
        // Clean up old data and prepare for new project
        await prepareNewAutotagProject(projectId);
        
        // Load any existing configuration
        const existingConfig = await getAutotagByProject(projectId);
        if (existingConfig) {
          // Load the most recent configuration if it exists
          const latestConfig = existingConfig.configurations[0];
          if (latestConfig) {
            const schemaDetails = JSON.parse(latestConfig.auto_tag_schema_details || '{}');
            setClientId(schemaDetails.client_id || '');
            setClientSecret(schemaDetails.client_secret || '');
            setScope(schemaDetails.scope || defaultScope);
            setOrganizationId(schemaDetails.organization_id || '');
            setCompanyId(schemaDetails.company_id || '');
            
            // Store loaded data in session
            sessionStorage.setItem('autotag_step1_clientId', schemaDetails.client_id || '');
            sessionStorage.setItem('autotag_step1_clientSecret', schemaDetails.client_secret || '');
            sessionStorage.setItem('autotag_step1_scope', schemaDetails.scope || defaultScope);
            sessionStorage.setItem('autotag_step1_organizationId', schemaDetails.organization_id || '');
            sessionStorage.setItem('autotag_step1_companyId', schemaDetails.company_id || '');
          }
        }
      } catch (error) {
        console.error('Error initializing form:', error);
        toast({
          title: "Error",
          description: "Failed to initialize form. Please try again.",
          variant: "destructive",
        });
      } finally {
        setLoading(false);
      }
    };

    initializeForm();
  }, [projectId]);

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoading(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          
          // Initialize domain from project data
          const projectDomain = fetchedProject.domain || ""
          setDomain(projectDomain)
          
          // Auto-generate property name using the new naming convention
          if (projectDomain && fetchedProject.platform) {
            const generatedPropertyName = generatePropertyName(projectDomain, fetchedProject.platform)
            setPropertyName(generatedPropertyName)
            console.log('✅ Domain extracted from project:', projectDomain)
            console.log('✅ Property name auto-generated:', generatedPropertyName)
          } else {
            console.log('⚠️ Missing domain or platform for property name generation:', { domain: projectDomain, platform: fetchedProject.platform })
          }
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

  const handleNextStep = async () => {
    if (step === 1) {
      setIsSubmitting(true);
      try {
        // Store a mock token for session management (not making actual OAuth call)
        const mockToken = 'mock_access_token_' + Date.now();
        setToken(mockToken);
        
        toast({
          title: "Step 1 Completed",
          description: "Credentials entered successfully. Moving to configuration step.",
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
      // Store all form data in session storage without making API calls
      const autotagSessionData = {
        // Project data
        project_id: projectId,
        project_name: project?.name || `Project ${projectId}`,
        
        // Step 1 data (Adobe credentials) - use current form values
        client_id: clientId,
        client_secret: clientSecret,
        scope: scope,
        access_token: token,
        
        // Step 2 data (Property configuration) - use current form values
        property_name: propertyName,
        organization_id: organizationId,
        company_id: companyId,
        domain: domain,
        
        // Report suites - use current form values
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
      sessionStorage.setItem('autotag_access_token', token || '');
      sessionStorage.setItem('autotag_client_id', clientId);
      sessionStorage.setItem('autotag_organization_id', organizationId);
      sessionStorage.setItem('autotag_company_id', companyId);

      console.log('✅ Session data stored:', autotagSessionData);

      // Update project status to indicate Auto-Tag configuration is complete
      try {
        const statusResult = await updateProjectStatus(projectId, { tagxpert_status: 100 });
        if (!statusResult.success) {
          console.warn("⚠️ Project status update failed:", statusResult.message);
        }
      } catch (statusError) {
        console.warn("⚠️ Project status update failed:", statusError);
        // Continue with the process even if status update fails
      }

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
    // Clear all autotag session data
    const autotagKeys = [
      'autotag_complete_session_data',
      'autotag_property_id',
      'autotag_report_suite_dev',
      'autotag_report_suite_staging',
      'autotag_report_suite_prod',
      'autotag_project_id',
      'autotag_config_id',
      'autotag_access_token',
      'autotag_client_id',
      'autotag_organization_id',
      'autotag_company_id',
      'autotag_step1_clientId',
      'autotag_step1_clientSecret',
      'autotag_step1_scope',
      'autotag_step1_organizationId',
      'autotag_step1_companyId',
      'autotag_property_name',
      'autotag_step1_token'
    ];
    
    autotagKeys.forEach(key => sessionStorage.removeItem(key));
    
    toast({
      title: "Session Data Cleared",
      description: "All autotag session data has been cleared",
      variant: "default",
    });
  };

  // Add onBlur handlers to save data to session storage for configure API
  const handleClientIdBlur = () => {
    if (clientId.trim()) {
      sessionStorage.setItem('autotag_step1_clientId', clientId.trim());
      console.log('✅ Client ID saved to session:', clientId.trim());
    }
  };

  const handleClientSecretBlur = () => {
    if (clientSecret.trim()) {
      sessionStorage.setItem('autotag_step1_clientSecret', clientSecret.trim());
      console.log('✅ Client Secret saved to session');
    }
  };

  const handleScopeBlur = () => {
    if (scope.trim()) {
      sessionStorage.setItem('autotag_step1_scope', scope.trim());
      console.log('✅ Scope saved to session:', scope.trim());
    }
  };

  const handleOrganizationIdBlur = () => {
    if (organizationId.trim()) {
      sessionStorage.setItem('autotag_step1_organizationId', organizationId.trim());
      console.log('✅ Organization ID saved to session:', organizationId.trim());
    }
  };

  const handleCompanyIdBlur = () => {
    if (companyId.trim()) {
      sessionStorage.setItem('autotag_step1_companyId', companyId.trim());
      console.log('✅ Company ID saved to session:', companyId.trim());
    }
  };

  const handleReportSuiteDevBlur = () => {
    if (reportSuiteName1.trim()) {
      sessionStorage.setItem('autotag_report_suite_dev', reportSuiteName1.trim());
      console.log('✅ Development Report Suite saved to session:', reportSuiteName1.trim());
    }
  };

  const handleReportSuiteStagingBlur = () => {
    if (reportSuiteName2.trim()) {
      sessionStorage.setItem('autotag_report_suite_staging', reportSuiteName2.trim());
      console.log('✅ Staging Report Suite saved to session:', reportSuiteName2.trim());
    }
  };

  const handleReportSuiteProdBlur = () => {
    if (reportSuiteName3.trim()) {
      sessionStorage.setItem('autotag_report_suite_prod', reportSuiteName3.trim());
      console.log('✅ Production Report Suite saved to session:', reportSuiteName3.trim());
    }
  };

  const handlePropertyNameBlur = () => {
    if (propertyName.trim()) {
      sessionStorage.setItem('autotag_property_name', propertyName.trim());
      console.log('✅ Property Name saved to session:', propertyName.trim());
    }
  };

  const handleTokenBlur = () => {
    if (token && token.trim()) {
      sessionStorage.setItem('autotag_step1_token', token.trim());
      console.log('✅ Token saved to session');
    }
  };

  // Add new function to handle saving configuration
  const handleSaveConfiguration = async () => {
    setIsSavingConfig(true);
    try {
      // Use current form values instead of session storage
      const currentClientId = clientId;
      const currentClientSecret = clientSecret;
      const currentScope = scope;
      const currentToken = token;
      const currentOrganizationId = organizationId;
      const currentCompanyId = companyId;
      
      // Use current report suite values
      const currentReportSuiteDev = reportSuiteName1;
      const currentReportSuiteStaging = reportSuiteName2;
      const currentReportSuiteProd = reportSuiteName3;
      
      // Get project complete details from session storage
      const projectDetailsStr = sessionStorage.getItem('project_complete_details');
      
      // Create auto_tag_schema_details from current form data
      const autoTagSchemaDetails = {
        // Step 1 data (Adobe credentials) - use current form values
        client_id: currentClientId,
        client_secret: currentClientSecret,
        scope: currentScope,
        access_token: currentToken,
        organization_id: currentOrganizationId,
        company_id: currentCompanyId,
        
        // Step 2 data (Property configuration) - use current form values
        property_name: propertyName,
        property_id: `mock_property_${Date.now()}`,
        domain: domain,
        
        // Report suites - use current form values
        report_suite_dev: currentReportSuiteDev,
        report_suite_staging: currentReportSuiteStaging,
        report_suite_prod: currentReportSuiteProd,
        
        // Project metadata
        project_id: projectId,
        project_name: project?.name || `Project ${projectId}`,
        created_at: new Date().toISOString()
      };
      
      // Parse project details if available
      const projectDetails = projectDetailsStr ? JSON.parse(projectDetailsStr) : {};
      
      // Prepare the payload
      const payload = {
        project_id: projectId,
        auto_tag_schema_details: autoTagSchemaDetails,
        auto_tag_project_details: projectDetails
      };
      
      console.log('📤 Sending configuration payload:', payload);
      console.log('🌐 Making direct request to Python backend:', `${API_CONFIG.BASE_URL}/autotag/configure`);
      
      // Call the Python backend using environment-based URL
      const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/configure`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      });
      
      console.log('📥 Response status:', response.status);
      console.log('📥 Response headers:', Object.fromEntries(response.headers.entries()));
      
      if (!response.ok) {
        let errorData;
        try {
          errorData = await response.json();
        } catch (e) {
          errorData = { detail: `HTTP ${response.status}: ${response.statusText}` };
        }
        console.error('❌ Backend error response:', errorData);
        throw new Error(errorData.detail || errorData.message || `HTTP ${response.status}: ${response.statusText}`);
      }
      
      const result = await response.json();
      console.log('✅ Configuration saved:', result);
      
      // Set configSaved to true when we get a successful response (201)
      setConfigSaved(true);
      
      // Also store the complete session data for future use
      const completeSessionData = {
        ...autoTagSchemaDetails,
        config_id: `config_${result.id}`,
        status: 'saved',
        progress: 0
      };
      
      sessionStorage.setItem('autotag_complete_session_data', JSON.stringify(completeSessionData));
      
      toast({
        title: "Configuration Saved",
        description: "Configuration has been saved to the database successfully.",
        variant: "default",
      });
      
    } catch (error) {
      console.error('❌ Error saving configuration:', error);
      toast({
        title: "Error",
        description: error instanceof Error ? error.message : "Failed to save configuration",
        variant: "destructive",
      });
    } finally {
      setIsSavingConfig(false);
    }
  };

  // add new function to handle processing (placeholder for now)
  const handleProcessConfiguration = async () => {
    setIsProcessing(true);
    try {
      // Step 1: Get the latest configuration for this project
      const result = await getAutotagByProject(projectId);
      const configurations = result.configurations || [];

      if (!configurations || configurations.length === 0) {
        throw new Error('No configuration found for this project. Please save configuration first.');
      }

      // Get the latest configuration
      const latestConfig = configurations[0];
      console.log('📋 Using configuration:', latestConfig);

      // Step 2: Extract auto_tag_schema_details and auto_tag_project_details
      const schemaDetails = latestConfig.auto_tag_schema_details || {};
      const projectDetails = latestConfig.auto_tag_project_details || {};

      console.log('🔧 Schema Details:', schemaDetails);
      console.log('📊 Project Details:', projectDetails);

      // Step 3: Update config files with the extracted data
      const configUpdateResult = await updateConfigDirect({
        credentials: {
          client_secret: schemaDetails.client_secret || '',
          api_key: schemaDetails.client_id || '',
          ims_org: schemaDetails.organization_id || '',
          technical_account_id: schemaDetails.company_id || '',
          ims: "ims-na1.adobelogin.com",
          scopes: schemaDetails.scope || "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
          company_id: schemaDetails.company_id || ''
        },
        xdr_config: {
          project_id: projectDetails.project_id || projectId,
          created_date: new Date().toISOString(),
          updated_date: new Date().toISOString(),
          project_title: projectDetails.project_title || project?.name || `Project ${projectId}`,
          project_domain: projectDetails.project_domain || project?.domain || '',
          project_platform: projectDetails.project_platform || project?.platform || 'Web',
          details: projectDetails.details || null,
          goals: projectDetails.goals || [],
          project_details: null
        }
      });

      console.log('✅ Config files updated:', configUpdateResult);

      // Step 4: Trigger dynamic implementation with autotag_integrated.py
      const dynamicResult = await triggerDynamicImplementation({
        xdr_config: {
          project_id: projectDetails.project_id || projectId,
          created_date: new Date().toISOString(),
          updated_date: new Date().toISOString(),
          project_title: projectDetails.project_title || project?.name || `Project ${projectId}`,
          project_domain: projectDetails.project_domain || project?.domain || '',
          project_platform: projectDetails.project_platform || project?.platform || 'Web',
          details: projectDetails.details || null,
          goals: projectDetails.goals || [],
          project_details: projectDetails.project_details || null
        },
        credentials: {
          client_secret: schemaDetails.client_secret || '',
          api_key: schemaDetails.client_id || '',
          ims_org: schemaDetails.organization_id || '',
          technical_account_id: schemaDetails.company_id || '',
          ims: "ims-na1.adobelogin.com",
          scopes: schemaDetails.scope || "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
          company_id: schemaDetails.company_id || ''
        },
        config_structure: 'auto',
        credentials_structure: 'auto'
      });

      console.log('🚀 Dynamic implementation triggered:', dynamicResult);

      toast({
        title: "Dynamic Implementation Started",
        description: "Auto-tag implementation has been triggered successfully using dynamic integration. You can monitor progress in the process page.",
        variant: "default",
      });
      
      // redirect to process page with implementation id
      router.push(`/auto-tag/process/${projectId}?implementationId=${dynamicResult.implementation_id}`);
      
    } catch (error) {
      console.error('❌ Error processing configuration:', error);
      toast({
        title: "Error",
        description: error instanceof Error ? error.message : "Failed to process configuration",
        variant: "destructive",
      });
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div className="relative">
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
                    onBlur={handleClientIdBlur}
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
                    onBlur={handleClientSecretBlur}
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
                    onBlur={handleScopeBlur}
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
                    onBlur={handleOrganizationIdBlur}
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
                    onBlur={handleCompanyIdBlur}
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
                    onBlur={handlePropertyNameBlur}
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
                    className="bg-gray-50"
                  />
                  {project?.domain && (
                    <p className="text-sm text-muted-foreground">
                      Domain automatically extracted from project data: {project.domain}
                    </p>
                  )}
                  {!project?.domain && (
                    <p className="text-sm text-muted-foreground">
                      Domain will be extracted from project data when available.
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
                    onBlur={handleReportSuiteDevBlur}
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
                    onBlur={handleReportSuiteStagingBlur}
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
                    onBlur={handleReportSuiteProdBlur}
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Configuration Saved Success Indicator */}
          {configSaved && (
            <Card className="border-green-200 bg-green-50">
              <CardContent className="pt-6">
                <div className="flex items-center space-x-2">
                  <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                  <p className="text-sm text-green-700 font-medium">
                    ✅ Configuration saved successfully! You can now implement auto-tag.
                  </p>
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
            
            <div className="ml-auto space-x-2">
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
                <>
                  {!configSaved && (
                    <Button 
                      type="button" 
                      variant="outline"
                      onClick={handleSaveConfiguration}
                      disabled={isSavingConfig}
                    >
                      {isSavingConfig ? "Saving..." : "Save Configuration"}
                      <Database className="w-4 h-4 ml-2" />
                    </Button>
                  )}
                  {configSaved && (
                    <Button 
                      type="button"
                      onClick={handleProcessConfiguration}
                      disabled={isProcessing}
                    >
                      {isProcessing ? "Processing..." : "Implement Auto-Tag"}
                      <Settings className="w-4 h-4 ml-2" />
                    </Button>
                  )}
                </>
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
      
      {/* Floating Step 2 Tip Card */}
      {showStepTip && (
        <div
          className="fixed bottom-8 right-8 z-50 bg-[#fff] text-black rounded shadow-lg p-6 max-w-sm w-full"
        >
          <button
            onClick={() => setShowStepTip(false)}
            className="absolute top-2 right-2 text-black hover:text-gray-400 focus:outline-none"
            aria-label="Close tip"
            style={{ lineHeight: 0 }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
          <div className="font-bold text-base mb-1">Step 2: Set up integration & tagging</div>
          <div className="text-sm">Connect your analytics platform and configure tag properties for this project. You'll only need to do this once, as this setup is a one-time task. The setup happens once, but you're free to make updates later from the Settings menu.</div>
        </div>
      )}
    </div>
  );
}
