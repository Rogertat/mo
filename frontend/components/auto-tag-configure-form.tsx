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
import { ArrowRight, Database, Settings } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "@/components/ui/use-toast";
import { API_CONFIG } from "@/lib/api-config";
import { TipCard } from '@/components/ui/tip-card'
import { 
  getAutotagByProject, 
  updateConfigDirect, 
  triggerDynamicImplementation,
  prepareNewAutotagProject
} from "@/lib/api/autotag-api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

// Interface for Adobe IMS OAuth response
interface AdobeOAuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

interface AutoTagConfigureFormProps {
  readonly projectId: number;
  readonly onClose: () => void;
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

// Helper function to check if analytics tool is Adobe Web SDK
const isWebSdk = (analyticsTool: string | undefined): boolean => {
  if (!analyticsTool) return false;
  const toolLower = analyticsTool.toLowerCase();
  return toolLower.includes('web sdk') || 
         toolLower.includes('experience platform') || 
         toolLower.includes('aep');
};

// Helper function to check if analytics tool is Tealium iQ
const isTealium = (analyticsTool: string | undefined): boolean => {
  if (!analyticsTool) return false;
  const toolLower = analyticsTool.toLowerCase();
  return toolLower.includes('tealium');
};

// Helper function to check if analytics tool is Google Tag Manager
const isGtm = (analyticsTool: string | undefined): boolean => {
  if (!analyticsTool) return false;
  const toolLower = analyticsTool.toLowerCase();
  return toolLower.includes('google tag manager') || toolLower.includes('gtm');
};

// Default scope for Adobe API
const defaultScope = "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles";

/** Survives full page redirect to Google OAuth; restored with refresh token on return. */
const GTM_OAUTH_DRAFT_CREDS_KEY = "gtm_oauth_draft_creds";

interface GtmAccountOption {
  account_id: string;
  name: string;
}

interface GtmContainerOption {
  container_id: string;
  name: string;
  public_id: string | null;
  label: string;
}

export function AutoTagConfigureForm({
  projectId,
  onClose,
}: AutoTagConfigureFormProps) {
  const navigate = useNavigate();
  const [step, setStep] = useState<number>(1);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState<string | null>(null);

  const [deployOption, setDeployOption] = useState<"adobe" | "websdk" | "tealium" | "gtm">(
    "adobe"
  );

  const selectedAnalyticsTool =
    deployOption === "tealium"
      ? "Tealium iQ"
      : deployOption === "gtm"
      ? "Google Tag Manager"
      : deployOption === "websdk"
      ? "Adobe Web SDK"
      : "Adobe Analytics";

  // Form states for credentials (Step 1)
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [scope, setScope] = useState("");
  
  // Form states for Tealium iQ credentials
  const [username, setUsername] = useState("");
  const [key, setKey] = useState("");

  // Form states for GTM credentials
  const [gtmAccountId, setGtmAccountId] = useState("");
  const [gtmContainerId, setGtmContainerId] = useState("");
  const [gtmWorkspaceId, setGtmWorkspaceId] = useState("");
  const [gtmWorkspaceName, setGtmWorkspaceName] = useState("");
  const [gtmClientId, setGtmClientId] = useState("");
  const [gtmClientSecret, setGtmClientSecret] = useState("");
  const [gtmRefreshToken, setGtmRefreshToken] = useState("");
  const [gtmMeasurementId, setGtmMeasurementId] = useState("");
  const [isGtmOAuthLoading, setIsGtmOAuthLoading] = useState(false);
  const [isGtmOAuthComplete, setIsGtmOAuthComplete] = useState(false);
  const [gtmAccountOptions, setGtmAccountOptions] = useState<GtmAccountOption[]>([]);
  const [gtmContainerOptions, setGtmContainerOptions] = useState<GtmContainerOption[]>([]);
  const [gtmAccountsLoading, setGtmAccountsLoading] = useState(false);
  const [gtmContainersLoading, setGtmContainersLoading] = useState(false);
  const [gtmListError, setGtmListError] = useState<string | null>(null);

  // Form states for tag configuration (Step 2)
  const [propertyName, setPropertyName] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [xSandboxName, setXSandboxName] = useState("");
  const [domain, setDomain] = useState("");
  const [reportSuiteName1, setReportSuiteName1] = useState("");
  const [reportSuiteName2, setReportSuiteName2] = useState("");
  const [reportSuiteName3, setReportSuiteName3] = useState("");

  // Add new state for the toggle buttons
  const [isSavingConfig, setIsSavingConfig] = useState<boolean>(false);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [configSaved, setConfigSaved] = useState<boolean>(false);

  // Tips are now managed by the TipsProvider

  // Helper function to parse schema details safely
  const parseSchemaDetails = (schemaDetailsString: string) => {
    try {
      return JSON.parse(schemaDetailsString || '{}');
    } catch (error) {
      console.warn('Failed to parse schema details:', error);
      return {};
    }
  };

  // Helper function to set form state from schema details
  const setFormStateFromSchema = (schemaDetails: any) => {
    // Load Tealium credentials if present
    if (schemaDetails.username || schemaDetails.key) {
      setUsername(schemaDetails.username || '');
      setKey(schemaDetails.key || '');
    }

    // Load GTM credentials if present
    if (schemaDetails.gtm_client_id) {
      setGtmAccountId(schemaDetails.gtm_account_id || '');
      setGtmContainerId(schemaDetails.gtm_container_id || '');
      setGtmWorkspaceId(schemaDetails.gtm_workspace_id || '');
      setGtmWorkspaceName(schemaDetails.gtm_workspace_name || '');
      setGtmClientId(schemaDetails.gtm_client_id || '');
      setGtmClientSecret(schemaDetails.gtm_client_secret || '');
      setGtmRefreshToken(schemaDetails.gtm_refresh_token || '');
      setGtmMeasurementId(schemaDetails.gtm_measurement_id || '');
      setIsGtmOAuthComplete(Boolean(schemaDetails.gtm_refresh_token));
    }
    
    // Load Adobe credentials if present
    if (schemaDetails.client_id || schemaDetails.client_secret) {
      setClientId(schemaDetails.client_id || '');
      setClientSecret(schemaDetails.client_secret || '');
      setScope(schemaDetails.scope || defaultScope);
      setOrganizationId(schemaDetails.organization_id || '');
      setCompanyId(schemaDetails.company_id || '');
      setXSandboxName(schemaDetails.x_sandbox_name || '');
    }
  };

  // Helper function to store schema details in session storage
  const storeSchemaInSession = (schemaDetails: any) => {
    // Store Tealium credentials if present
    if (schemaDetails.username || schemaDetails.key) {
      sessionStorage.setItem('autotag_step1_username', schemaDetails.username || '');
      sessionStorage.setItem('autotag_step1_key', schemaDetails.key || '');
    }

    // Store GTM credentials if present
    if (schemaDetails.gtm_client_id) {
      sessionStorage.setItem('autotag_gtm_account_id', schemaDetails.gtm_account_id || '');
      sessionStorage.setItem('autotag_gtm_container_id', schemaDetails.gtm_container_id || '');
      sessionStorage.setItem('autotag_gtm_workspace_id', schemaDetails.gtm_workspace_id || '');
      sessionStorage.setItem('autotag_gtm_workspace_name', schemaDetails.gtm_workspace_name || '');
      sessionStorage.setItem('autotag_gtm_client_id', schemaDetails.gtm_client_id || '');
      sessionStorage.setItem('autotag_gtm_client_secret', schemaDetails.gtm_client_secret || '');
      sessionStorage.setItem('autotag_gtm_refresh_token', schemaDetails.gtm_refresh_token || '');
      sessionStorage.setItem('autotag_gtm_measurement_id', schemaDetails.gtm_measurement_id || '');
    }
    
    // Store Adobe credentials if present
    if (schemaDetails.client_id || schemaDetails.client_secret) {
      sessionStorage.setItem('autotag_step1_clientId', schemaDetails.client_id || '');
      sessionStorage.setItem('autotag_step1_clientSecret', schemaDetails.client_secret || '');
      sessionStorage.setItem('autotag_step1_scope', schemaDetails.scope || defaultScope);
      sessionStorage.setItem('autotag_step1_organizationId', schemaDetails.organization_id || '');
      sessionStorage.setItem('autotag_step1_companyId', schemaDetails.company_id || '');
      sessionStorage.setItem('autotag_step1_xSandboxName', schemaDetails.x_sandbox_name || '');
    }
  };

  // Helper function to load configuration data
  const loadExistingConfiguration = async () => {
    try {
      const existingConfig = await getAutotagByProject(projectId);
      
      // null means no configuration exists yet (expected for new projects)
      if (!existingConfig?.configurations?.[0]) {
        return;
      }

      const latestConfig = existingConfig.configurations[0];
      const schemaDetails = parseSchemaDetails(latestConfig.auto_tag_schema_details);
      
      setFormStateFromSchema(schemaDetails);
      storeSchemaInSession(schemaDetails);
    } catch (error) {
      // Only log unexpected errors (404s are handled gracefully by getAutotagByProject)
      if (error instanceof Error && !error.message.includes('404')) {
        console.error('Error loading existing configuration:', error);
      }
      // Silently handle - no config exists yet, which is expected
    }
  };

  /** After Google redirect: run after loadExistingConfiguration so DB hydrate does not wipe OAuth. */
  const applyGtmOAuthReturnFromSession = () => {
    const raw = sessionStorage.getItem("gtm_oauth_pending_result");
    if (!raw) return;

    let parsed: { project_id?: number; refresh_token?: string };
    try {
      parsed = JSON.parse(raw);
    } catch {
      sessionStorage.removeItem("gtm_oauth_pending_result");
      return;
    }

    if (
      typeof parsed.project_id !== "number" ||
      parsed.project_id !== projectId ||
      !parsed.refresh_token
    ) {
      return;
    }

    const draftRaw = sessionStorage.getItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    if (draftRaw) {
      try {
        const draft = JSON.parse(draftRaw) as {
          project_id?: number;
          client_id?: string;
          client_secret?: string;
        };
        if (
          draft.project_id === projectId &&
          typeof draft.client_id === "string" &&
          typeof draft.client_secret === "string"
        ) {
          setGtmClientId(draft.client_id);
          setGtmClientSecret(draft.client_secret);
        }
      } catch {
        /* ignore */
      }
      sessionStorage.removeItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    }

    sessionStorage.removeItem("gtm_oauth_pending_result");
    setDeployOption("gtm");
    setGtmRefreshToken(parsed.refresh_token);
    setIsGtmOAuthComplete(true);
    setToken(`mock_access_token_${Date.now()}`);
    setStep(2);
    toast({
      title: "Google Consent Completed",
      description: "Opening Tag Configuration — enter account, container, and workspace details.",
      variant: "default",
    });
  };

  // Initialize form and clean up old data
  const initializeForm = async () => {
    try {
      setLoading(true);
      await prepareNewAutotagProject(projectId);
      await loadExistingConfiguration();
      applyGtmOAuthReturnFromSession();
    } catch (error) {
      // Only show error toast for unexpected errors (not 404s from missing config)
      const isExpectedError = error instanceof Error && 
        (error.message.includes('404') || error.message.includes('not found'));
      
      if (!isExpectedError) {
        console.error('Error initializing form:', error);
        toast({
          title: "Error",
          description: "Failed to initialize form. Please try again.",
          variant: "destructive",
        });
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    initializeForm();
  }, [projectId]);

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
        if (projectDomain && fetchedProject?.platform) {
          const generatedPropertyName = generatePropertyName(projectDomain, fetchedProject.platform)
          setPropertyName(generatedPropertyName)
          console.log(' Domain extracted from project:', projectDomain)
          console.log(' Property name auto-generated:', generatedPropertyName)
        } else {
          console.log('⚠️ Missing domain or platform for property name generation:', { domain: projectDomain, platform: fetchedProject?.platform })
        }
      } else {
        console.warn("Project not found.")
      }
    } catch (err) {
      console.error("Failed to load project details.", err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectId) {
      fetchProject()
    }
  }, [projectId])

  useEffect(() => {
    if (step !== 2 || deployOption !== "gtm") {
      return;
    }
    const cid = gtmClientId.trim();
    const secret = gtmClientSecret.trim();
    const rt = gtmRefreshToken.trim();
    if (!cid || !secret || !rt) {
      return;
    }

    let cancelled = false;
    setGtmListError(null);
    setGtmAccountsLoading(true);
    (async () => {
      try {
        const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/list-accounts`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            client_id: cid,
            client_secret: secret,
            refresh_token: rt,
          }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          let msg =
            typeof data.detail === "string" ? data.detail : "Failed to load GTM accounts.";
          if (response.status === 404) {
            msg =
              'Could not find /api/autotag/gtm/list-accounts on the server (404). Restart the Python backend with the latest code, or set VITE_API_URL / env so the app calls the FastAPI host (see PYTHON_API_URL in api-config).';
          }
          throw new Error(msg);
        }
        const list = (data.accounts || []) as GtmAccountOption[];
        if (!cancelled) {
          setGtmAccountOptions(list);
          setGtmListError(null);
        }
      } catch (e) {
        if (!cancelled) {
          const msg = e instanceof Error ? e.message : "Failed to load GTM accounts.";
          setGtmListError(msg);
          setGtmAccountOptions([]);
        }
      } finally {
        if (!cancelled) {
          setGtmAccountsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [step, deployOption, gtmClientId, gtmClientSecret, gtmRefreshToken]);

  useEffect(() => {
    if (step !== 2 || deployOption !== "gtm") {
      return;
    }
    const accountId = gtmAccountId.trim();
    if (!accountId) {
      setGtmContainerOptions([]);
      return;
    }
    const cid = gtmClientId.trim();
    const secret = gtmClientSecret.trim();
    const rt = gtmRefreshToken.trim();
    if (!cid || !secret || !rt) {
      return;
    }

    let cancelled = false;
    setGtmContainersLoading(true);
    (async () => {
      try {
        const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/list-containers`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            client_id: cid,
            client_secret: secret,
            refresh_token: rt,
            account_id: accountId,
          }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(
            typeof data.detail === "string" ? data.detail : "Failed to load GTM containers."
          );
        }
        const list = (data.containers || []) as GtmContainerOption[];
        if (!cancelled) {
          setGtmContainerOptions(list);
          setGtmContainerId((prev) =>
            prev && !list.some((c) => c.container_id === prev) ? "" : prev
          );
        }
      } catch (e) {
        if (!cancelled) {
          const msg = e instanceof Error ? e.message : "Failed to load GTM containers.";
          setGtmContainerOptions([]);
          toast({
            title: "Could not load GTM containers",
            description: msg,
            variant: "destructive",
          });
        }
      } finally {
        if (!cancelled) {
          setGtmContainersLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [step, deployOption, gtmAccountId, gtmClientId, gtmClientSecret, gtmRefreshToken]);

  /** Single fixed path so Google Cloud Console needs one redirect URI per environment, not per project. */
  const getGtmOAuthRedirectUri = () =>
    `${window.location.origin}/auto-tag/gtm-oauth-callback`;

  const handleStartGtmOAuth = async () => {
    if (!gtmClientId.trim() || !gtmClientSecret.trim()) {
      toast({
        title: "Missing Credentials",
        description: "Enter GTM client ID and client secret before Google consent.",
        variant: "destructive",
      });
      return;
    }

    setIsGtmOAuthLoading(true);
    try {
      sessionStorage.removeItem("gtm_oauth_pending_result");
      sessionStorage.setItem("gtm_oauth_return_project_id", String(projectId));
      sessionStorage.setItem(
        GTM_OAUTH_DRAFT_CREDS_KEY,
        JSON.stringify({
          project_id: projectId,
          client_id: gtmClientId.trim(),
          client_secret: gtmClientSecret.trim(),
        })
      );

      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/oauth/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          client_id: gtmClientId.trim(),
          client_secret: gtmClientSecret.trim(),
          redirect_uri: getGtmOAuthRedirectUri(),
        }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.auth_url) {
        sessionStorage.removeItem("gtm_oauth_return_project_id");
        sessionStorage.removeItem(GTM_OAUTH_DRAFT_CREDS_KEY);
        throw new Error(data.detail || "Failed to start Google OAuth consent.");
      }

      window.location.assign(data.auth_url);
    } catch (error) {
      toast({
        title: "OAuth Error",
        description: error instanceof Error ? error.message : "Failed to start Google OAuth consent.",
        variant: "destructive",
      });
    } finally {
      setIsGtmOAuthLoading(false);
    }
  };

  const handleNextStep = async () => {
    if (step === 1) {
      setIsSubmitting(true);
      try {
        if (isGtm(selectedAnalyticsTool) && !gtmRefreshToken.trim()) {
          throw new Error("Complete Google OAuth consent to generate refresh token before continuing.");
        }

        // Store a mock token for session management (not making actual OAuth call)
        const mockToken = 'mock_access_token_' + Date.now();
        setToken(mockToken);
        
        // For Tealium, skip Step 2 and go directly to save configuration
        if (isTealium(selectedAnalyticsTool)) {
          toast({
            title: "Credentials Entered",
            description: "Tealium iQ credentials entered successfully.",
            variant: "default",
          });
          // Directly save configuration for Tealium (no Step 2)
          await handleSaveConfiguration();
        } else {
          toast({
            title: "Step 1 Completed",
            description: "Credentials entered successfully. Moving to configuration step.",
            variant: "default",
          });
          // Move to next step for Adobe
          setStep(2);
        }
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

      console.log(' Session data stored:', autotagSessionData);

      // Update project status to indicate Auto-Tag configuration is complete
      try {
        const statusResult = await updateProjectStatus(projectId, { tagxpert_status: 100 });
        if (!statusResult.success) {
          console.warn("⚠️ Project status update failed:", 'message' in statusResult ? statusResult.message : 'Unknown error');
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

      navigate(`/auto-tag/process/${projectId}`);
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


  // Add onBlur handlers to save data to session storage for configure API
  const handleClientIdBlur = () => {
    if (clientId.trim()) {
      sessionStorage.setItem('autotag_step1_clientId', clientId.trim());
      console.log(' Client ID saved to session:', clientId.trim());
    }
  };

  const handleClientSecretBlur = () => {
    if (clientSecret.trim()) {
      sessionStorage.setItem('autotag_step1_clientSecret', clientSecret.trim());
      console.log(' Client Secret saved to session');
    }
  };

  const handleScopeBlur = () => {
    if (scope.trim()) {
      sessionStorage.setItem('autotag_step1_scope', scope.trim());
      console.log(' Scope saved to session:', scope.trim());
    }
  };

  const handleOrganizationIdBlur = () => {
    if (organizationId.trim()) {
      sessionStorage.setItem('autotag_step1_organizationId', organizationId.trim());
      console.log(' Organization ID saved to session:', organizationId.trim());
    }
  };

  const handleCompanyIdBlur = () => {
    if (companyId.trim()) {
      sessionStorage.setItem('autotag_step1_companyId', companyId.trim());
      console.log(' Company ID saved to session:', companyId.trim());
    }
  };

  const handleXSandboxNameBlur = () => {
    if (xSandboxName.trim()) {
      sessionStorage.setItem('autotag_step1_xSandboxName', xSandboxName.trim());
      console.log(' X-Sandbox-Name saved to session:', xSandboxName.trim());
    }
  };

  const handleReportSuiteDevBlur = () => {
    if (reportSuiteName1.trim()) {
      sessionStorage.setItem('autotag_report_suite_dev', reportSuiteName1.trim());
      console.log(' Development Report Suite saved to session:', reportSuiteName1.trim());
    }
  };

  const handleReportSuiteStagingBlur = () => {
    if (reportSuiteName2.trim()) {
      sessionStorage.setItem('autotag_report_suite_staging', reportSuiteName2.trim());
      console.log(' Staging Report Suite saved to session:', reportSuiteName2.trim());
    }
  };

  const handleReportSuiteProdBlur = () => {
    if (reportSuiteName3.trim()) {
      sessionStorage.setItem('autotag_report_suite_prod', reportSuiteName3.trim());
      console.log(' Production Report Suite saved to session:', reportSuiteName3.trim());
    }
  };

  const handlePropertyNameBlur = () => {
    if (propertyName.trim()) {
      sessionStorage.setItem('autotag_property_name', propertyName.trim());
      console.log(' Property Name saved to session:', propertyName.trim());
    }
  };

  // Helper function to build auto tag schema details
  const buildAutoTagSchemaDetails = () => {
    // Project metadata (common for all tools)
    const projectMetadata = {
      project_id: projectId,
      project_name: project?.name || `Project ${projectId}`,
      created_at: new Date().toISOString()
    };

    // Tealium iQ: Only username and key (no Step 2 fields)
    if (isTealium(selectedAnalyticsTool)) {
      return {
        ...projectMetadata,
        // Tealium iQ credentials only
        username: username,
        key: key,
        access_token: token,
      };
    } else if (isGtm(selectedAnalyticsTool)) {
      return {
        ...projectMetadata,
        // GTM credentials and configuration
        gtm_account_id: gtmAccountId,
        gtm_container_id: gtmContainerId,
        gtm_workspace_id: gtmWorkspaceId,
        gtm_workspace_name: gtmWorkspaceName,
        gtm_client_id: gtmClientId,
        gtm_client_secret: gtmClientSecret,
        gtm_refresh_token: gtmRefreshToken,
        gtm_measurement_id: gtmMeasurementId,
      };
    } else {
      // Adobe: Include Step 2 data
      return {
        ...projectMetadata,
        // Step 2 data (Property configuration)
        property_name: propertyName,
        property_id: `mock_property_${Date.now()}`,
        domain: domain,
        
        // Report suites (not collected in UI for Web SDK / AEP)
        report_suite_dev: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName1,
        report_suite_staging: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName2,
        report_suite_prod: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName3,
        
        // Adobe credentials
        client_id: clientId,
        client_secret: clientSecret,
        scope: scope,
        access_token: token,
        organization_id: organizationId,
        company_id: companyId,
        x_sandbox_name: xSandboxName,
      };
    }
  };

  // Helper function to handle API response processing
  const processApiResponse = async (response: Response) => {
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
    
    return await response.json();
  };

  // Helper function to store session data after successful save
  const storeSuccessSessionData = (autoTagSchemaDetails: any, resultId: string) => {
    const completeSessionData = {
      ...autoTagSchemaDetails,
      config_id: `config_${resultId}`,
      status: 'saved',
      progress: 0
    };
    
    sessionStorage.setItem('autotag_complete_session_data', JSON.stringify(completeSessionData));
    setConfigSaved(true);
  };

  // Helper function to build credentials object
  const buildCredentials = (schemaDetails: any) => {
    // Check if it's Tealium based on presence of username/key
    if (schemaDetails.username || schemaDetails.key) {
      return {
        username: schemaDetails.username || '',
        key: schemaDetails.key || '',
      };
    }
    
    // Adobe credentials
    return {
      client_secret: schemaDetails.client_secret || '',
      api_key: schemaDetails.client_id || '',
      ims_org: schemaDetails.organization_id || '',
      technical_account_id: schemaDetails.company_id || '',
      ims: "ims-na1.adobelogin.com",
      scopes: schemaDetails.scope || "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
      company_id: schemaDetails.company_id || ''
    };
  };

  // Helper function to build XDR config object
  const buildXdrConfig = (projectDetails: any) => {
    return {
      project_id: projectDetails.project_id || projectId,
      created_date: new Date().toISOString(),
      updated_date: new Date().toISOString(),
      project_title: projectDetails.project_title || project?.name || `Project ${projectId}`,
      project_domain: projectDetails.project_domain || project?.domain || '',
      project_platform: projectDetails.project_platform || project?.platform || 'Web',
      details: projectDetails.details || null,
      goals: projectDetails.goals || [],
      project_details: projectDetails.project_details || null
    };
  };

  // Helper function to validate configuration data
  const validateConfiguration = (configurations: any[]) => {
    if (!configurations || configurations.length === 0) {
      throw new Error('No configuration found for this project. Please save configuration first.');
    }
    return configurations[0];
  };

  // Add new function to handle saving configuration
  const handleSaveConfiguration = async () => {
    setIsSavingConfig(true);
    try {
      // Get project complete details from session storage
      const projectDetailsStr = sessionStorage.getItem('project_complete_details');
      const projectDetails = projectDetailsStr ? JSON.parse(projectDetailsStr) : {};
      
      // Create auto_tag_schema_details from current form data
      const autoTagSchemaDetails = buildAutoTagSchemaDetails();
      
      // Prepare the payload
      const payload = {
        project_id: projectId,
        auto_tag_schema_details: autoTagSchemaDetails,
        auto_tag_project_details: projectDetails
      };
      
      console.log('📤 Sending configuration payload:', payload);
      const configureEndpoint = isGtm(selectedAnalyticsTool)
        ? `${API_CONFIG.AUTOTAG_API_BASE}/gtm/configure`
        : `${API_CONFIG.AUTOTAG_API_BASE}/configure`;
      console.log('🌐 Making direct request to Python backend:', configureEndpoint);
      
      // Call the Python backend using environment-based URL
      const response = await fetch(configureEndpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      });
      
      const result = await processApiResponse(response);
      console.log(' Configuration saved:', result);
      
      // Store session data and update state
      storeSuccessSessionData(autoTagSchemaDetails, result.id);
      
      const gtmConnectivityMessage = isGtm(selectedAnalyticsTool) && result?.connectivity
        ? ` ${result.connectivity.credentials_details || result.connectivity.details}`
        : "";

      toast({
        title: "Configuration Saved",
        description: `Configuration has been saved to the database successfully.${gtmConnectivityMessage}`,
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
      // Step 1: Get and validate the latest configuration
      const result = await getAutotagByProject(projectId);
      const latestConfig = validateConfiguration(result.configurations || []);
      console.log('📋 Using configuration:', latestConfig);

      // GTM uses dedicated deploy trigger endpoint and the same process page/status polling.
      if (isGtm(selectedAnalyticsTool)) {
        const triggerResp = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/trigger-implementation`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            config_id: latestConfig.id,
            project_id: projectId,
          }),
        });

        if (!triggerResp.ok) {
          const errorData = await triggerResp.json().catch(() => ({}));
          throw new Error(errorData.detail || `Failed to trigger GTM implementation: ${triggerResp.status}`);
        }

        const triggerData = await triggerResp.json();
        console.log('🚀 GTM implementation triggered:', triggerData);
        toast({
          title: "GTM Implementation Started",
          description: "GTM deploy has started. You can monitor logs in the process page.",
          variant: "default",
        });
        navigate(`/auto-tag/process/${projectId}?implementationId=${triggerData.implementation_id}`);
        return;
      }

      // Step 2: Extract schema and project details
      const schemaDetails = latestConfig.auto_tag_schema_details || {};
      const projectDetails = latestConfig.auto_tag_project_details || {};

      console.log('🔧 Schema Details:', schemaDetails);
      console.log('📊 Project Details:', projectDetails);

      // Step 3: Build configuration objects using helper functions
      const credentials = buildCredentials(schemaDetails);
      const xdrConfig = buildXdrConfig(projectDetails);

      // Step 4: Update config files with the extracted data
      const configUpdateResult = await updateConfigDirect({
        credentials,
        xdr_config: { ...xdrConfig, project_details: null }
      });

      console.log(' Config files updated:', configUpdateResult);

      // Step 5: Trigger dynamic implementation
      // For Tealium, report suites are not needed (only username and key)
      const dynamicResult = await triggerDynamicImplementation({
        xdr_config: xdrConfig,
        credentials,
        config_structure: 'auto',
        credentials_structure: 'auto',
        report_suite_dev:
          isTealium(project?.analyticsTool) || isWebSdk(selectedAnalyticsTool)
            ? ""
            : reportSuiteName1,
        report_suite_staging:
          isTealium(project?.analyticsTool) || isWebSdk(selectedAnalyticsTool)
            ? ""
            : reportSuiteName2,
        report_suite_prod:
          isTealium(project?.analyticsTool) || isWebSdk(selectedAnalyticsTool)
            ? ""
            : reportSuiteName3,
      });

      console.log('🚀 Dynamic implementation triggered:', dynamicResult);

      toast({
        title: "Dynamic Implementation Started",
        description: "Auto-tag implementation has been triggered successfully using dynamic integration. You can monitor progress in the process page.",
        variant: "default",
      });
      
      // Redirect to process page with implementation id
      navigate(`/auto-tag/process/${projectId}?implementationId=${dynamicResult.implementation_id}`);
      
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
            <>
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
                  <div className="mt-4 flex items-center flex-wrap gap-2">
                    <Badge className={getStageColor(project.stage)}>Stage: {project.stage}</Badge>
                    <span className="text-sm text-muted-foreground">Created: {project.createdDate}</span>
                  </div>

                  <div className="mt-4 border-t pt-4">
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                      <span className="text-lg font-semibold text-foreground">
                        Integration
                      </span>
                      <div className="w-full sm:w-auto sm:min-w-[280px]">
                        <Label
                          htmlFor="analytical-platform-select"
                          className="text-sm text-muted-foreground mb-2 block"
                        >
                          Analytical Platform
                        </Label>
                        <Select
                          value={deployOption}
                          onValueChange={(value) => {
                            setDeployOption(value as "adobe" | "websdk" | "tealium" | "gtm");
                          }}
                          disabled={step !== 1}
                        >
                          <SelectTrigger id="analytical-platform-select" className="w-full">
                            <SelectValue placeholder="Select platform" />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="adobe">Adobe Analytics</SelectItem>
                            <SelectItem value="websdk">Web SDK</SelectItem>
                            <SelectItem value="tealium">Tealium</SelectItem>
                            <SelectItem value="gtm">GTM</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          )}

          {/* Step 1: Credentials */}
          {step === 1 && (
            <Card>
              <CardHeader>
                <CardTitle>
                  {isTealium(selectedAnalyticsTool)
                    ? "Tealium iQ Credentials"
                    : isGtm(selectedAnalyticsTool)
                    ? "Google Tag Manager Credentials"
                    : isWebSdk(selectedAnalyticsTool)
                    ? "Adobe Web SDK Credentials"
                    : "Adobe Analytics Credentials"}
                </CardTitle>
                <CardDescription>
                  {isTealium(selectedAnalyticsTool)
                    ? "Enter your Tealium iQ API credentials."
                    : isGtm(selectedAnalyticsTool)
                    ? "Enter your Google Tag Manager credentials and configuration details."
                    : isWebSdk(selectedAnalyticsTool)
                    ? "Enter your Adobe Web SDK API credentials to authenticate with Adobe IMS."
                    : "Enter your Adobe Analytics API credentials to authenticate with Adobe IMS."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isTealium(selectedAnalyticsTool) ? (
                  // Tealium iQ fields
                  <>
                    <div className="space-y-2">
                      <Label htmlFor="username">Username</Label>
                      <Input
                        id="username"
                        name="username"
                        placeholder="Enter your Tealium username"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        required
                      />
                    </div>
                    
                    <div className="space-y-2">
                      <Label htmlFor="key">Key</Label>
                      <Input
                        id="key"
                        name="key"
                        type="password"
                        placeholder="Enter your Tealium API key"
                        value={key}
                        onChange={(e) => setKey(e.target.value)}
                        required
                      />
                    </div>
                  </>
                ) : isGtm(selectedAnalyticsTool) ? (
                  // GTM fields
                  <>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label htmlFor="gtmClientId">Client ID</Label>
                        <Input
                          id="gtmClientId"
                          placeholder="Google OAuth Client ID"
                          value={gtmClientId}
                          onChange={(e) => {
                            setGtmClientId(e.target.value);
                            setIsGtmOAuthComplete(false);
                            setGtmRefreshToken("");
                          }}
                          required
                        />
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="gtmClientSecret">Client Secret</Label>
                        <Input
                          id="gtmClientSecret"
                          type="password"
                          placeholder="Google OAuth Client Secret"
                          value={gtmClientSecret}
                          onChange={(e) => {
                            setGtmClientSecret(e.target.value);
                            setIsGtmOAuthComplete(false);
                            setGtmRefreshToken("");
                          }}
                          required
                        />
                      </div>
                    </div>
                    <div className="space-y-2">
                      <Label>Google OAuth Consent</Label>
                      <div className="flex flex-col md:flex-row md:items-center gap-3">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={handleStartGtmOAuth}
                          disabled={isGtmOAuthLoading || !gtmClientId.trim() || !gtmClientSecret.trim()}
                        >
                          {isGtmOAuthLoading ? "Redirecting..." : "Authenticate with Google"}
                        </Button>
                        <span className={`text-sm ${isGtmOAuthComplete ? "text-green-700" : "text-muted-foreground"}`}>
                          {isGtmOAuthComplete ? "OAuth completed, refresh token generated." : "Consent pending. Complete Google consent to continue."}
                        </span>
                      </div>
                    </div>
                  </>
                ) : (
                  // Adobe fields
                  <>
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
                  </>
                )}
              </CardContent>
            </Card>
          )}

          {/* Step 2: Tag Configuration - Hidden only for Tealium */}
          {step === 2 && !isTealium(selectedAnalyticsTool) && (
            <Card>
              <CardHeader>
                <CardTitle>Tag Configuration</CardTitle>
                <CardDescription>
                  {isGtm(selectedAnalyticsTool)
                    ? "Together with OAuth from the previous step (client ID, secret, refresh token), these fields are everything the deploy needs: GTM account and container IDs, a workspace (existing ID or name to create/reuse), and your GA4 measurement ID."
                    : isTealium(selectedAnalyticsTool)
                    ? "Configure the Tealium iQ tag properties."
                    : isWebSdk(selectedAnalyticsTool)
                    ? "Configure the Adobe Launch tag properties."
                    : "Configure the Adobe Launch tag properties and report suites."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isGtm(selectedAnalyticsTool) && (
                  <>
                    {gtmListError && (
                      <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
                        {gtmListError}
                      </p>
                    )}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label htmlFor="gtmAccountSelect">GTM account</Label>
                        <Select
                          value={gtmAccountId || undefined}
                          onValueChange={(v) => {
                            setGtmAccountId(v);
                            setGtmContainerId("");
                            setGtmWorkspaceId("");
                            setGtmWorkspaceName("");
                          }}
                          disabled={
                            gtmAccountsLoading ||
                            gtmAccountOptions.length === 0 ||
                            !gtmRefreshToken.trim()
                          }
                          required
                        >
                          <SelectTrigger id="gtmAccountSelect" className="w-full">
                            <SelectValue
                              placeholder={
                                gtmAccountsLoading
                                  ? "Loading accounts…"
                                  : gtmAccountOptions.length === 0
                                  ? "No accounts (check OAuth)"
                                  : "Select account name"
                              }
                            />
                          </SelectTrigger>
                          <SelectContent>
                            {gtmAccountOptions.map((a) => (
                              <SelectItem key={a.account_id} value={a.account_id}>
                                {a.name} ({a.account_id})
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <p className="text-xs text-muted-foreground">
                          Loaded from the Tag Manager API (same host as your Postman requests). The numeric account ID is set automatically.
                        </p>
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="gtmContainerSelect">GTM container</Label>
                        <Select
                          value={gtmContainerId || undefined}
                          onValueChange={setGtmContainerId}
                          disabled={
                            !gtmAccountId.trim() ||
                            gtmContainersLoading ||
                            gtmContainerOptions.length === 0 ||
                            !gtmRefreshToken.trim()
                          }
                          required
                        >
                          <SelectTrigger id="gtmContainerSelect" className="w-full">
                            <SelectValue
                              placeholder={
                                !gtmAccountId.trim()
                                  ? "Select an account first"
                                  : gtmContainersLoading
                                  ? "Loading containers…"
                                  : gtmContainerOptions.length === 0
                                  ? "No containers in this account"
                                  : "Select container"
                              }
                            />
                          </SelectTrigger>
                          <SelectContent>
                            {gtmContainerOptions.map((c) => (
                              <SelectItem key={c.container_id} value={c.container_id}>
                                {c.label}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <p className="text-xs text-muted-foreground">
                          Container numeric ID is set when you choose a row (name and public ID shown).
                        </p>
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="gtmWorkspaceId">Workspace ID (Use Existing)</Label>
                        <Input id="gtmWorkspaceId" placeholder="Enter Existing GTM Workspace ID" value={gtmWorkspaceId} onChange={(e) => setGtmWorkspaceId(e.target.value)} />
                        <p className="text-xs text-muted-foreground">If provided, this workspace ID will be used directly.</p>
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="gtmWorkspaceName">Workspace Name</Label>
                        <Input id="gtmWorkspaceName" placeholder="Enter GTM Workspace Name (for create/reuse)" value={gtmWorkspaceName} onChange={(e) => setGtmWorkspaceName(e.target.value)} />
                        <p className="text-xs text-muted-foreground">Used only when workspace ID is not provided.</p>
                      </div>
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="gtmMeasurementId">Measurement ID</Label>
                      <Input id="gtmMeasurementId" placeholder="G-XXXXXXXXXX" value={gtmMeasurementId} onChange={(e) => setGtmMeasurementId(e.target.value)} required />
                      <p className="text-xs text-muted-foreground">
                        GA4 measurement ID in the form G- followed by letters and digits. Required for GA4 event tags created in this workspace.
                      </p>
                    </div>
                  </>
                )}
                {!isTealium(selectedAnalyticsTool) && !isGtm(selectedAnalyticsTool) && (
                  <>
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
                    
                    {isWebSdk(selectedAnalyticsTool) && (
                      <div className="space-y-2">
                        <Label htmlFor="xSandboxName">X-Sandbox-Name</Label>
                        <Input
                          id="xSandboxName"
                          name="xSandboxName"
                          placeholder="Enter X-Sandbox-Name"
                          value={xSandboxName}
                          onChange={(e) => setXSandboxName(e.target.value)}
                          required
                          onBlur={handleXSandboxNameBlur}
                        />
                      </div>
                    )}
                  </>
                )}

                {!isGtm(selectedAnalyticsTool) && (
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
                )}
                
                {!isGtm(selectedAnalyticsTool) && (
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
                )}
                
                {!isGtm(selectedAnalyticsTool) && !isWebSdk(selectedAnalyticsTool) && (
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
                )}
                
                {!isGtm(selectedAnalyticsTool) && !isWebSdk(selectedAnalyticsTool) && (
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
                )}
                
                {!isGtm(selectedAnalyticsTool) && !isWebSdk(selectedAnalyticsTool) && (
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
                )}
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
                     Configuration saved successfully! You can now implement Deploy.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Actions */}
          <div className="flex justify-between mt-6">
            {step > 1 && !isTealium(selectedAnalyticsTool) && (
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
                // Step 1: Show different buttons based on analytics tool
                isTealium(selectedAnalyticsTool) ? (
                  // Tealium: Show Save Configuration directly (no Step 2)
                  <>
                    {!configSaved && (
                      <Button 
                        type="button" 
                        variant="outline"
                        onClick={handleSaveConfiguration}
                        disabled={
                          isSavingConfig ||
                          !username.trim() ||
                          !key.trim()
                        }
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
                        {isProcessing ? "Processing..." : "Implement Deploy"}
                        <Settings className="w-4 h-4 ml-2" />
                      </Button>
                    )}
                  </>
                ) : (
                  // Adobe/GTM: Show Next button to go to Step 2
                  <Button 
                    type="button" 
                    onClick={handleNextStep}
                    disabled={
                      isSubmitting ||
                      (isGtm(selectedAnalyticsTool)
                        ? (!gtmClientId.trim() || !gtmClientSecret.trim() || !isGtmOAuthComplete || !gtmRefreshToken.trim())
                        : (!clientId.trim() || !clientSecret.trim() || !scope.trim()))
                    }
                  >
                    {isSubmitting ? "Authenticating..." : "Next"}
                    <ArrowRight className="w-4 h-4 ml-2" />
                  </Button>
                )
              ) : (
                // Step 2: Shown for Adobe/GTM (Tealium skips this)
                <>
                  {!configSaved && (
                    <Button 
                      type="button" 
                      variant="outline"
                      onClick={handleSaveConfiguration}
                      disabled={
                        isSavingConfig ||
                        (isGtm(selectedAnalyticsTool)
                          ? (!gtmAccountId.trim() ||
                             !gtmContainerId.trim() ||
                             (!gtmWorkspaceId.trim() && !gtmWorkspaceName.trim()) ||
                             !gtmMeasurementId.trim())
                          : (!propertyName.trim() ||
                             (!isWebSdk(selectedAnalyticsTool) &&
                               (!reportSuiteName1.trim() ||
                                 !reportSuiteName2.trim() ||
                                 !reportSuiteName3.trim())) ||
                             !organizationId.trim() ||
                             !companyId.trim() ||
                             (isWebSdk(selectedAnalyticsTool) && !xSandboxName.trim())))
                      }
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
                      {isProcessing ? "Processing..." : "Implement Deploy"}
                      <Settings className="w-4 h-4 ml-2" />
                    </Button>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Progress indicator - Show only 1 step for Tealium */}
          {!isTealium(selectedAnalyticsTool) && (
            <>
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
            </>
          )}

        </form>
      )}
      </div>
      
      {/* Floating Step 2 Tip Card - Hidden for Tealium */}
      {!isTealium(selectedAnalyticsTool) && (
        <TipCard
          id="autotag-step-2-integration"
          title="Step 2: Set up integration & tagging"
          position="floating"
          showDontShowAgain={true}
        >
          Connect your analytics platform and configure tag properties for this project. You'll only need to do this once, as this setup is a one-time task. The setup happens once, but you're free to make updates later from the Settings menu.
        </TipCard>
      )}
    </div>
  );
}
