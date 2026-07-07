"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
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
import { ArrowRight, Database, Settings } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "@/components/ui/use-toast";
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config";
import { TipCard } from '@/components/ui/tip-card'
import { 
  getAutotagByProject, 
  updateConfigDirect, 
  triggerDynamicImplementation,
  prepareNewAutotagProject
} from "@/lib/api/autotag-api";
import {
  clearGtmOAuthResumeStep2,
  hasGtmOAuthPendingForProject,
  peekGtmOAuthResumeStep2,
  saveGtmOAuthResumeStep2,
  storeGtmOAuthAuditReturnUrl,
} from "@/lib/audit-gtm-connection";
import {
  deployPlatformLabel,
  isDeployConfigurationSaved,
} from "@/lib/audit-deploy-connection";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import {
  AdobeLaunchConfigureSection,
} from "@/components/adobe-launch-configure-section";
import {
  type AdobeLaunchEmbedEnvironment,
  isUsableLaunchPropertyId,
  resolveConfiguredLaunchPropertyId,
} from "@/lib/adobe-launch-setup";
import { buildDeployCredentials } from "@/lib/audit-deploy-credentials";
import {
  autoSelectDatastreamId,
  autoSelectEnvironmentId,
  datastreamOptionLabel,
  environmentOptionLabel,
  parseAepSchemasResponse,
  parseAepSetupResponse,
  type AepDatastreamOption,
  type AepEnvironmentOption,
  type AepSchemaOption,
} from "@/lib/aep-connect-options";

function FormFieldLabel({
  htmlFor,
  children,
  required,
  optional,
}: {
  htmlFor?: string;
  children: ReactNode;
  required?: boolean;
  optional?: boolean;
}) {
  return (
    <Label htmlFor={htmlFor}>
      {children}
      {required ? <span className="text-red-500"> *</span> : null}
      {!required && optional ? (
        <span className="text-xs font-normal text-muted-foreground"> (optional)</span>
      ) : null}
    </Label>
  );
}

// Interface for Adobe IMS OAuth response
interface AdobeOAuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

interface AutoTagConfigureFormProps {
  readonly projectId: number;
  readonly onClose: () => void;
  /** Pre-select deploy platform (e.g. audit Auto Heal opens GTM only). */
  readonly defaultDeployOption?: "adobe" | "websdk" | "tealium" | "gtm";
  /** Save configuration only — hide Implement Deploy (audit Auto Heal gate). */
  readonly connectOnly?: boolean;
  readonly onConfigurationSaved?: () => void;
  /** Audit results URL to return to after Google OAuth (audit Auto Heal popup). */
  readonly oauthAuditReturnUrl?: string;
  /** Notifies parent when user is on credentials vs tag configuration step. */
  readonly onSetupPhaseChange?: (phase: "credentials" | "configuration" | "saved") => void;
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

/** IMS host for client_credentials token (matches AEP Postman collection). */
const ADOBE_IMS_ORIGIN = "https://ims-na1.adobelogin.com";

/** Middle segment of `prefix|domain|platform` Launch property naming. */
const extractDomainFromPropertyString = (propertyString: string): string => {
  if (!propertyString?.trim()) return "";
  const parts = propertyString.split("|");
  return parts.length >= 2 ? parts[1].trim() : "";
};

/** Adobe Reactor API: property resource in JSON:API list responses. */
interface AdobeReactorPropertyRow {
  id: string;
  name: string;
  domains?: string[];
}

/** Normalize Reactor JSON:API `data` into selectable rows; drop invalid entries and sort by name. */
function parseReactorPropertiesData(rawData: unknown): AdobeReactorPropertyRow[] {
  const items: unknown[] = Array.isArray(rawData)
    ? rawData
    : rawData && typeof rawData === "object" && rawData !== null && "id" in (rawData as object)
      ? [rawData]
      : [];
  const rows: AdobeReactorPropertyRow[] = [];
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const o = item as {
      id?: unknown;
      attributes?: { name?: unknown; domains?: unknown };
    };
    const id = String(o.id ?? "").trim();
    const name = String(o.attributes?.name ?? "").trim();
    const domRaw = o.attributes?.domains;
    const domains = Array.isArray(domRaw)
      ? domRaw.map((d) => String(d).trim()).filter(Boolean)
      : undefined;
    if (!id || !name) continue;
    rows.push(domains?.length ? { id, name, domains } : { id, name });
  }
  rows.sort((a, b) => a.name.localeCompare(b.name));
  return rows;
}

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

function readInitialGtmConnectFormState(projectId: number) {
  const resume = peekGtmOAuthResumeStep2(projectId);
  if (resume?.refresh_token) {
    return {
      step: 2,
      gtmRefreshToken: resume.refresh_token,
      isGtmOAuthComplete: true,
      gtmClientId: resume.client_id || "",
      gtmClientSecret: resume.client_secret || "",
      gtmDeploySide: resume.gtm_deploy_side === "server" ? ("server" as const) : ("client" as const),
    };
  }

  try {
    const raw = sessionStorage.getItem("gtm_oauth_pending_result");
    if (raw) {
      const parsed = JSON.parse(raw) as { project_id?: number; refresh_token?: string };
      if (parsed.project_id === projectId && parsed.refresh_token) {
        let gtmClientId = "";
        let gtmClientSecret = "";
        let gtmDeploySide: "client" | "server" = "client";
        const draftRaw = sessionStorage.getItem(GTM_OAUTH_DRAFT_CREDS_KEY);
        if (draftRaw) {
          try {
            const draft = JSON.parse(draftRaw) as {
              project_id?: number;
              client_id?: string;
              client_secret?: string;
              deploy_option?: string;
              gtm_deploy_side?: "client" | "server";
            };
            if (
              draft.project_id === projectId &&
              typeof draft.client_id === "string" &&
              typeof draft.client_secret === "string"
            ) {
              gtmClientId = draft.client_id;
              gtmClientSecret = draft.client_secret;
              if (draft.gtm_deploy_side === "server" || draft.deploy_option === "gtm_server") {
                gtmDeploySide = "server";
              }
            }
          } catch {
            /* ignore */
          }
        }
        return {
          step: 2,
          gtmRefreshToken: parsed.refresh_token,
          isGtmOAuthComplete: true,
          gtmClientId,
          gtmClientSecret,
          gtmDeploySide,
        };
      }
    }
  } catch {
    /* ignore */
  }

  return null;
}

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
  defaultDeployOption,
  connectOnly = false,
  onConfigurationSaved,
  oauthAuditReturnUrl,
  onSetupPhaseChange,
}: AutoTagConfigureFormProps) {
  const navigate = useNavigate();
  const initialGtmConnect =
    connectOnly && (defaultDeployOption === "gtm" || defaultDeployOption === undefined)
      ? readInitialGtmConnectFormState(projectId)
      : null;
  const [step, setStep] = useState<number>(initialGtmConnect?.step ?? 1);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const initInFlightRef = useRef(false);
  const [token, setToken] = useState<string | null>(null);
  const [aepSandboxName, setAepSandboxName] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return sessionStorage.getItem("autotag_aep_sandbox_name") || "";
  });

  const [deployOption, setDeployOption] = useState<"adobe" | "websdk" | "tealium" | "gtm">(
    defaultDeployOption ?? (initialGtmConnect ? "gtm" : "adobe")
  );
  const [gtmDeploySide, setGtmDeploySide] = useState<"client" | "server">(
    initialGtmConnect?.gtmDeploySide ?? "client"
  );
  const [deployOptionTouched, setDeployOptionTouched] = useState(!!defaultDeployOption);
  const isGtmDeployOption = deployOption === "gtm";
  const gtmDeployType: "client" | "server" = deployOption === "gtm" ? gtmDeploySide : "client";

  const selectedAnalyticsTool =
    deployOption === "tealium"
      ? "Tealium iQ"
      : isGtmDeployOption
      ? "Google Tag Manager"
      : deployOption === "websdk"
      ? "AEP"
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
  const [gtmContainerName, setGtmContainerName] = useState("");
  const [gtmWorkspaceId, setGtmWorkspaceId] = useState("");
  const [gtmWorkspaceName, setGtmWorkspaceName] = useState("");
  const [gtmClientId, setGtmClientId] = useState(initialGtmConnect?.gtmClientId ?? "");
  const [gtmClientSecret, setGtmClientSecret] = useState(initialGtmConnect?.gtmClientSecret ?? "");
  const [gtmRefreshToken, setGtmRefreshToken] = useState(initialGtmConnect?.gtmRefreshToken ?? "");
  const [gtmMeasurementId, setGtmMeasurementId] = useState("");
  const [gtmWebContainerPublicId, setGtmWebContainerPublicId] = useState("");
  const [gtmServerTaggingUrl, setGtmServerTaggingUrl] = useState("");
  const [isGtmOAuthLoading, setIsGtmOAuthLoading] = useState(false);
  const [isGtmOAuthComplete, setIsGtmOAuthComplete] = useState(
    initialGtmConnect?.isGtmOAuthComplete ?? false
  );
  const [gtmAccountOptions, setGtmAccountOptions] = useState<GtmAccountOption[]>([]);
  const [gtmContainerOptions, setGtmContainerOptions] = useState<GtmContainerOption[]>([]);
  const [gtmWebContainerOptions, setGtmWebContainerOptions] = useState<GtmContainerOption[]>([]);
  const [gtmAccountsLoading, setGtmAccountsLoading] = useState(false);
  const [gtmContainersLoading, setGtmContainersLoading] = useState(false);
  const [gtmWebContainersLoading, setGtmWebContainersLoading] = useState(false);
  const [gtmListError, setGtmListError] = useState<string | null>(null);

  // Form states for tag configuration (Step 2)
  const [propertyName, setPropertyName] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [domain, setDomain] = useState("");
  const [reportSuiteName1, setReportSuiteName1] = useState("");
  const [reportSuiteName2, setReportSuiteName2] = useState("");
  const [reportSuiteName3, setReportSuiteName3] = useState("");

  // Default "existing": heals attach to the property the site already loads — creating a
  // fresh property is the rare case (user decision 2026-07-05).
  const [propertyMode, setPropertyMode] = useState<"existing" | "new">("existing");
  const [selectedProperty, setSelectedProperty] = useState("");
  const [existingProperties, setExistingProperties] = useState<
    AdobeReactorPropertyRow[]
  >([]);
  const [loadingProperties, setLoadingProperties] = useState(false);
  const [propertiesFetchError, setPropertiesFetchError] = useState<string | null>(
    null
  );
  const [adobeStep2Hydrated, setAdobeStep2Hydrated] = useState(false);
  const [launchEmbedEnvironment, setLaunchEmbedEnvironment] =
    useState<AdobeLaunchEmbedEnvironment>("staging");

  // AEP connect options — auto-fetched so the user SELECTS instead of typing.
  // The schema binding is required for live deploys (Adobe rejects data elements
  // without one); environments/datastreams come from the selected property; the
  // tenant is auto-detected from the Schema Registry.
  const [aepSchemas, setAepSchemas] = useState<AepSchemaOption[]>([]);
  const [selectedAepSchemaId, setSelectedAepSchemaId] = useState("");
  const [aepTenantId, setAepTenantId] = useState("");
  const [aepSchemasLoading, setAepSchemasLoading] = useState(false);
  const [aepSchemasError, setAepSchemasError] = useState<string | null>(null);
  const [aepEnvironments, setAepEnvironments] = useState<AepEnvironmentOption[]>([]);
  const [selectedAepEnvironmentId, setSelectedAepEnvironmentId] = useState("");
  const [aepDatastreams, setAepDatastreams] = useState<AepDatastreamOption[]>([]);
  const [selectedAepDatastreamId, setSelectedAepDatastreamId] = useState("");
  const [aepWebsdkInstalled, setAepWebsdkInstalled] = useState<boolean | null>(null);
  const [aepSetupLoading, setAepSetupLoading] = useState(false);
  const [aepSetupError, setAepSetupError] = useState<string | null>(null);

  // Add new state for the toggle buttons
  const [isSavingConfig, setIsSavingConfig] = useState<boolean>(false);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [configSaved, setConfigSaved] = useState<boolean>(false);
  const [isDeployLockedForUser, setIsDeployLockedForUser] = useState<boolean>(false);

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
      setGtmContainerName(schemaDetails.gtm_container_name || '');
      setGtmWorkspaceId(schemaDetails.gtm_workspace_id || '');
      setGtmWorkspaceName(schemaDetails.gtm_workspace_name || '');
      setGtmClientId(schemaDetails.gtm_client_id || '');
      setGtmClientSecret(schemaDetails.gtm_client_secret || '');
      setGtmRefreshToken(schemaDetails.gtm_refresh_token || '');
      setGtmMeasurementId(schemaDetails.gtm_measurement_id || '');
      setGtmWebContainerPublicId(schemaDetails.gtm_web_container_public_id || '');
      setGtmServerTaggingUrl(schemaDetails.gtm_server_tagging_url || '');
      setIsGtmOAuthComplete(Boolean(schemaDetails.gtm_refresh_token));
      const storedDeployType = String(schemaDetails.gtm_deploy_type || "").trim().toLowerCase();
      if (storedDeployType === "server") {
        setDeployOption("gtm");
        setGtmDeploySide("server");
        setDeployOptionTouched(true);
      } else if (storedDeployType === "client") {
        setDeployOption("gtm");
        setGtmDeploySide("client");
        setDeployOptionTouched(true);
      }
    }
    
    // Load Adobe credentials if present
    if (schemaDetails.client_id || schemaDetails.client_secret) {
      setClientId(schemaDetails.client_id || '');
      setClientSecret(schemaDetails.client_secret || '');
      setScope(schemaDetails.scope || defaultScope);
      setOrganizationId(schemaDetails.organization_id || '');
      setCompanyId(schemaDetails.company_id || '');
      if (schemaDetails.property_mode === "existing") {
        setPropertyMode("existing");
        const resolvedPropertyId = resolveConfiguredLaunchPropertyId(schemaDetails);
        const displayName = schemaDetails.property_name || "";
        setSelectedProperty(
          isUsableLaunchPropertyId(resolvedPropertyId) ? resolvedPropertyId : ""
        );
        setPropertyName(displayName);
        setDomain(
          schemaDetails.domain ||
            extractDomainFromPropertyString(displayName) ||
            ""
        );
      } else {
        setPropertyMode("new");
        setSelectedProperty("");
        if (schemaDetails.property_name)
          setPropertyName(schemaDetails.property_name);
        if (schemaDetails.domain != null && schemaDetails.domain !== "")
          setDomain(schemaDetails.domain);
      }
      if (schemaDetails.report_suite_dev)
        setReportSuiteName1(String(schemaDetails.report_suite_dev));
      if (schemaDetails.report_suite_staging)
        setReportSuiteName2(String(schemaDetails.report_suite_staging));
      if (schemaDetails.report_suite_prod)
        setReportSuiteName3(String(schemaDetails.report_suite_prod));
      const storedEmbed = String(schemaDetails.launch_embed_environment || "").trim().toLowerCase();
      if (storedEmbed === "development" || storedEmbed === "staging" || storedEmbed === "production") {
        setLaunchEmbedEnvironment(storedEmbed);
      }
      // AEP connect options (saved by the AEP Web SDK path)
      if (schemaDetails.aep_schema_id) setSelectedAepSchemaId(String(schemaDetails.aep_schema_id));
      if (schemaDetails.aep_tenant) setAepTenantId(String(schemaDetails.aep_tenant));
      if (schemaDetails.publish_environment_id)
        setSelectedAepEnvironmentId(String(schemaDetails.publish_environment_id));
      if (schemaDetails.datastream_id)
        setSelectedAepDatastreamId(String(schemaDetails.datastream_id));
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
      sessionStorage.setItem('autotag_gtm_container_name', schemaDetails.gtm_container_name || '');
      sessionStorage.setItem('autotag_gtm_workspace_id', schemaDetails.gtm_workspace_id || '');
      sessionStorage.setItem('autotag_gtm_workspace_name', schemaDetails.gtm_workspace_name || '');
      sessionStorage.setItem('autotag_gtm_client_id', schemaDetails.gtm_client_id || '');
      sessionStorage.setItem('autotag_gtm_client_secret', schemaDetails.gtm_client_secret || '');
      sessionStorage.setItem('autotag_gtm_refresh_token', schemaDetails.gtm_refresh_token || '');
      sessionStorage.setItem('autotag_gtm_measurement_id', schemaDetails.gtm_measurement_id || '');
      sessionStorage.setItem('autotag_gtm_web_container_public_id', schemaDetails.gtm_web_container_public_id || '');
      sessionStorage.setItem('autotag_gtm_server_tagging_url', schemaDetails.gtm_server_tagging_url || '');
    }
    
    // Store Adobe credentials if present
    if (schemaDetails.client_id || schemaDetails.client_secret) {
      sessionStorage.setItem('autotag_step1_clientId', schemaDetails.client_id || '');
      sessionStorage.setItem('autotag_step1_clientSecret', schemaDetails.client_secret || '');
      sessionStorage.setItem('autotag_step1_scope', schemaDetails.scope || defaultScope);
      sessionStorage.setItem('autotag_step1_organizationId', schemaDetails.organization_id || '');
      sessionStorage.setItem('autotag_step1_companyId', schemaDetails.company_id || '');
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
      if (schemaDetails.client_id || schemaDetails.client_secret) {
        setAdobeStep2Hydrated(true);
      }
      storeSchemaInSession(schemaDetails);
      const deployAuditType =
        defaultDeployOption === "gtm"
          ? "gtm"
          : defaultDeployOption === "websdk"
            ? "aep_websdk"
            : "adobe_launch";
      if (isDeployConfigurationSaved(existingConfig, deployAuditType)) {
        setConfigSaved(true);
      }
    } catch (error) {
      // Only log unexpected errors (404s are handled gracefully by getAutotagByProject)
      if (error instanceof Error && !error.message.includes('404')) {
        console.error('Error loading existing configuration:', error);
      }
      // Silently handle - no config exists yet, which is expected
    }
  };

  const applyGtmOAuthResumeStep2 = (resume: ReturnType<typeof peekGtmOAuthResumeStep2>): boolean => {
    if (!resume) return false
    if (resume.client_id) setGtmClientId(resume.client_id)
    if (resume.client_secret) setGtmClientSecret(resume.client_secret)
    const oauthReturnSide = resume.gtm_deploy_side === "server" ? "server" : "client"
    setDeployOption("gtm")
    setGtmDeploySide(oauthReturnSide)
    setDeployOptionTouched(true)
    setGtmRefreshToken(resume.refresh_token)
    setIsGtmOAuthComplete(true)
    setToken(`mock_access_token_${Date.now()}`)
    setStep(2)
    onSetupPhaseChange?.("configuration")
    return true
  }

  /** After Google redirect: run after loadExistingConfiguration so DB hydrate does not wipe OAuth. */
  const applyGtmOAuthReturnFromSession = (): boolean => {
    const raw = sessionStorage.getItem("gtm_oauth_pending_result");
    if (!raw) return false;

    let parsed: { project_id?: number; refresh_token?: string };
    try {
      parsed = JSON.parse(raw);
    } catch {
      sessionStorage.removeItem("gtm_oauth_pending_result");
      return false;
    }

    if (
      typeof parsed.project_id !== "number" ||
      parsed.project_id !== projectId ||
      !parsed.refresh_token
    ) {
      return false;
    }

    let oauthReturnSide: "client" | "server" = "client";
    let resumeClientId = gtmClientId.trim();
    let resumeClientSecret = gtmClientSecret.trim();
    const draftRaw = sessionStorage.getItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    if (draftRaw) {
      try {
        const draft = JSON.parse(draftRaw) as {
          project_id?: number;
          client_id?: string;
          client_secret?: string;
          deploy_option?: string;
          gtm_deploy_side?: "client" | "server";
        };
        if (
          draft.project_id === projectId &&
          typeof draft.client_id === "string" &&
          typeof draft.client_secret === "string"
        ) {
          resumeClientId = draft.client_id;
          resumeClientSecret = draft.client_secret;
          setGtmClientId(draft.client_id);
          setGtmClientSecret(draft.client_secret);
          if (draft.gtm_deploy_side === "server" || draft.deploy_option === "gtm_server") {
            oauthReturnSide = "server";
          }
        }
      } catch {
        /* ignore */
      }
      sessionStorage.removeItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    }

    sessionStorage.removeItem("gtm_oauth_pending_result");
    const resumePayload = {
      project_id: projectId,
      refresh_token: parsed.refresh_token,
      client_id: resumeClientId || undefined,
      client_secret: resumeClientSecret || undefined,
      gtm_deploy_side: oauthReturnSide,
    };
    saveGtmOAuthResumeStep2(resumePayload);
    applyGtmOAuthResumeStep2(resumePayload);
    toast({
      title: "Google Consent Completed",
      description: "Choose your GTM account, container, and workspace — then save configuration.",
      variant: "default",
    });
    return true;
  };

  const restoreGtmConnectStateAfterHydrate = (): boolean => {
    if (applyGtmOAuthReturnFromSession()) return true
    const resume = peekGtmOAuthResumeStep2(projectId)
    if (resume && applyGtmOAuthResumeStep2(resume)) return true
    return false
  };

  // Initialize form and clean up old data
  const initializeForm = async () => {
    if (initInFlightRef.current) return
    initInFlightRef.current = true
    try {
      setLoading(true);
      setAdobeStep2Hydrated(false);
      await prepareNewAutotagProject(projectId);
      await loadExistingConfiguration();
      restoreGtmConnectStateAfterHydrate();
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
      initInFlightRef.current = false;
    }
  };

  useEffect(() => {
    initializeForm();
  }, [projectId]);

  useEffect(() => {
    if (connectOnly && configSaved) {
      onSetupPhaseChange?.("saved");
      return;
    }
    if (
      connectOnly &&
      (hasGtmOAuthPendingForProject(projectId) || peekGtmOAuthResumeStep2(projectId))
    ) {
      onSetupPhaseChange?.("configuration");
      return;
    }
    if (step >= 2 && isGtm(selectedAnalyticsTool) && gtmRefreshToken.trim()) {
      onSetupPhaseChange?.("configuration");
      return;
    }
    onSetupPhaseChange?.("credentials");
  }, [
    connectOnly,
    configSaved,
    step,
    selectedAnalyticsTool,
    gtmRefreshToken,
    onSetupPhaseChange,
    projectId,
  ]);

  const fetchProject = async () => {
    try {
      const fetchedProject = await getProjectById(projectId)
      if (fetchedProject) {
        setProject(fetchedProject)
      } else {
        console.warn("Project not found.")
      }
    } catch (err) {
      console.error("Failed to load project details.", err)
    }
  }

  useEffect(() => {
    if (projectId) {
      fetchProject()
    }
  }, [projectId])

  useEffect(() => {
    const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!rawUser) {
      setIsDeployLockedForUser(false);
      return;
    }
    try {
      const parsed = JSON.parse(rawUser);
      const role = String(parsed?.role || "").toLowerCase();
      setIsDeployLockedForUser(role.length > 0 && role !== "admin");
    } catch {
      setIsDeployLockedForUser(false);
    }
  }, []);

  // Auto-select Analytical Platform from the project's analytics tool (do not override manual user selection).
  useEffect(() => {
    if (!project || deployOptionTouched) return;
    const tool = project.analyticsTool;
    // Keep restored GTM deploy type (client/server) instead of re-forcing client.
    if (isGtm(tool) && deployOption === "gtm") {
      return;
    }
    const next: typeof deployOption =
      isGtm(tool) ? "gtm" : isTealium(tool) ? "tealium" : isWebSdk(tool) ? "websdk" : "adobe";
    if (next !== deployOption) {
      setDeployOption(next);
      if (next === "gtm") {
        setGtmDeploySide("client");
      }
    }
  }, [project, deployOptionTouched, deployOption]);

  // Sync Launch property name + domain from project when creating a new property (skip if DB schema already applied).
  useEffect(() => {
    if (!project || propertyMode !== "new" || adobeStep2Hydrated) return;
    const projectDomain = project.domain || "";
    setDomain(projectDomain);
    if (projectDomain && project.platform) {
      const generated = generatePropertyName(projectDomain, project.platform);
      setPropertyName(generated);
      console.log(" Domain extracted from project:", projectDomain);
      console.log(" Property name auto-generated:", generated);
    } else {
      console.log(" Missing domain or platform for property name generation:", {
        domain: projectDomain,
        platform: project.platform,
      });
    }
  }, [project, propertyMode, adobeStep2Hydrated]);

  const formScrollRootRef = useRef<HTMLDivElement>(null);

  // Step 2 mounts many required fields; the browser may scroll to the first invalid
  // control inside the modal. Reset scroll so the Tag Configuration header stays visible.
  useEffect(() => {
    if (step !== 2) return;
    const resetScroll = () => {
      let node: HTMLElement | null = formScrollRootRef.current;
      while (node) {
        if (node.scrollHeight > node.clientHeight + 1) {
          node.scrollTop = 0;
        }
        node = node.parentElement;
      }
      window.scrollTo(0, 0);
    };
    let raf2 = 0;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(resetScroll);
    });
    return () => {
      cancelAnimationFrame(raf1);
      cancelAnimationFrame(raf2);
    };
  }, [step]);

  const fetchExistingProperties = useCallback(async () => {
    const cid = companyId.trim();
    const org = organizationId.trim();
    const apiKey = clientId.trim();
    const accessToken = token?.trim() ?? "";
    if (!cid || !org || !apiKey || !accessToken) {
      const msg =
        "Enter Company ID, Organization ID, Client ID, and finish Step 1 before loading properties.";
      setPropertiesFetchError(msg);
      setExistingProperties([]);
      console.warn("Skipping Reactor properties request:", msg);
      return;
    }
    try {
      setLoadingProperties(true);
      setPropertiesFetchError(null);
      const listUrl = `${API_CONFIG.BASE_URL}/adobe/reactor/companies/${encodeURIComponent(cid)}/properties/list`;
      const response = await fetch(listUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          access_token: accessToken,
          api_key: apiKey,
          ims_org: org,
        }),
      });
      const data = (await response.json().catch(() => ({}))) as {
        data?: Array<{ id?: string; attributes?: { name?: string } }> | { id?: string; attributes?: { name?: string } };
        detail?: string;
        errors?: Array<{ detail?: string }>;
      };
      if (!response.ok) {
        const detail =
          typeof data?.detail === "string"
            ? data.detail
            : typeof data?.errors?.[0]?.detail === "string"
              ? data.errors[0].detail
              : `HTTP ${response.status}`;
        throw new Error(detail);
      }
      const rows = parseReactorPropertiesData(data?.data);
      setExistingProperties(rows);
      console.log("Loaded Adobe Reactor properties count:", rows.length);
    } catch (error) {
      console.error("Failed to fetch properties:", error);
      setExistingProperties([]);
      setPropertiesFetchError("Failed to load Adobe properties");
      toast({
        title: "Failed to load Adobe properties",
        description:
          error instanceof Error ? error.message : "Request failed.",
        variant: "destructive",
      });
    } finally {
      setLoadingProperties(false);
    }
  }, [companyId, organizationId, clientId, token]);

  useEffect(() => {
    if (propertyMode !== "existing") return;
    if (step !== 2) return;
    if (
      isGtm(selectedAnalyticsTool) ||
      isTealium(selectedAnalyticsTool)
    ) {
      return;
    }
    void fetchExistingProperties();
  }, [
    propertyMode,
    step,
    fetchExistingProperties,
    selectedAnalyticsTool,
  ]);

  /** AEP: auto-fetch the sandbox's XDM schemas + tenant id for the schema dropdown. */
  const fetchAepSchemas = useCallback(async () => {
    const apiKey = clientId.trim();
    const org = organizationId.trim();
    const accessToken = token?.trim() ?? "";
    if (!apiKey || !org || !accessToken) {
      setAepSchemasError(
        "Enter Organization ID and finish Step 1 before loading schemas."
      );
      return;
    }
    try {
      setAepSchemasLoading(true);
      setAepSchemasError(null);
      const response = await fetch(`${API_CONFIG.BASE_URL}/adobe/aep/schemas/list`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          access_token: accessToken,
          api_key: apiKey,
          ims_org: org,
          sandbox_name: aepSandboxName.trim(),
        }),
      });
      const data = (await response.json().catch(() => ({}))) as { detail?: string };
      if (!response.ok) {
        throw new Error(
          typeof data?.detail === "string" ? data.detail : `HTTP ${response.status}`
        );
      }
      const parsed = parseAepSchemasResponse(data);
      setAepSchemas(parsed.schemas);
      if (parsed.tenantId) setAepTenantId(parsed.tenantId);
      if (parsed.schemas.length === 1) setSelectedAepSchemaId(parsed.schemas[0].id);
    } catch (error) {
      console.error("Failed to fetch AEP schemas:", error);
      setAepSchemas([]);
      setAepSchemasError(
        error instanceof Error ? error.message : "Failed to load AEP schemas"
      );
    } finally {
      setAepSchemasLoading(false);
    }
  }, [clientId, organizationId, token, aepSandboxName]);

  /** AEP: auto-fetch the selected property's environments + alloy datastream bindings. */
  const fetchAepPropertySetup = useCallback(
    async (propertyId: string) => {
      const pid = propertyId.trim();
      const apiKey = clientId.trim();
      const org = organizationId.trim();
      const accessToken = token?.trim() ?? "";
      if (!pid || !apiKey || !org || !accessToken) return;
      try {
        setAepSetupLoading(true);
        setAepSetupError(null);
        const response = await fetch(
          `${API_CONFIG.BASE_URL}/adobe/reactor/properties/${encodeURIComponent(pid)}/aep-setup`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              access_token: accessToken,
              api_key: apiKey,
              ims_org: org,
            }),
          }
        );
        const data = (await response.json().catch(() => ({}))) as { detail?: string };
        if (!response.ok) {
          throw new Error(
            typeof data?.detail === "string" ? data.detail : `HTTP ${response.status}`
          );
        }
        const parsed = parseAepSetupResponse(data);
        setAepEnvironments(parsed.environments);
        setAepDatastreams(parsed.datastreams);
        setAepWebsdkInstalled(parsed.websdkInstalled);
        // Keep a saved/valid choice; otherwise preselect only when unambiguous.
        setSelectedAepEnvironmentId((prev) =>
          prev && parsed.environments.some((e) => e.id === prev)
            ? prev
            : autoSelectEnvironmentId(parsed.environments)
        );
        setSelectedAepDatastreamId((prev) =>
          prev && parsed.datastreams.some((d) => d.id === prev)
            ? prev
            : autoSelectDatastreamId(parsed.datastreams)
        );
      } catch (error) {
        console.error("Failed to fetch property AEP setup:", error);
        setAepEnvironments([]);
        setAepDatastreams([]);
        setAepWebsdkInstalled(null);
        setAepSetupError(
          error instanceof Error ? error.message : "Failed to load property setup"
        );
      } finally {
        setAepSetupLoading(false);
      }
    },
    [clientId, organizationId, token]
  );

  // AEP: load schemas when the Web SDK step 2 opens (the schema dropdown's
  // onOpenChange re-fetches after sandbox edits, so this only needs to run on entry).
  useEffect(() => {
    if (step !== 2 || !isWebSdk(selectedAnalyticsTool)) return;
    if (!token || !organizationId.trim() || !clientId.trim()) return;
    void fetchAepSchemas();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, selectedAnalyticsTool, token]);

  // AEP: load the environments + datastreams whenever an existing property is picked.
  useEffect(() => {
    if (step !== 2 || !isWebSdk(selectedAnalyticsTool)) return;
    if (propertyMode !== "existing" || !selectedProperty.trim()) return;
    void fetchAepPropertySetup(selectedProperty);
  }, [step, selectedAnalyticsTool, propertyMode, selectedProperty, fetchAepPropertySetup]);

  useEffect(() => {
    if (propertyMode !== "existing" || loadingProperties) return;
    if (!selectedProperty.trim()) return;
    if (
      existingProperties.length > 0 &&
      !existingProperties.some((p) => p.id === selectedProperty) &&
      !isUsableLaunchPropertyId(selectedProperty)
    ) {
      setSelectedProperty("");
      setPropertyName("");
      setDomain("");
    }
  }, [
    existingProperties,
    loadingProperties,
    propertyMode,
    selectedProperty,
  ]);

  useEffect(() => {
    if (step !== 2 || !isGtmDeployOption) {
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
  }, [step, isGtmDeployOption, gtmClientId, gtmClientSecret, gtmRefreshToken]);

  useEffect(() => {
    if (step !== 2 || !isGtmDeployOption) {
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
  }, [step, isGtmDeployOption, gtmAccountId, gtmClientId, gtmClientSecret, gtmRefreshToken, gtmContainerId]);

  useEffect(() => {
    if (step !== 2 || !isGtmDeployOption || gtmDeployType !== "server") {
      return;
    }
    const accountId = gtmAccountId.trim();
    if (!accountId) {
      setGtmWebContainerOptions([]);
      return;
    }
    const cid = gtmClientId.trim();
    const secret = gtmClientSecret.trim();
    const rt = gtmRefreshToken.trim();
    if (!cid || !secret || !rt) {
      return;
    }

    let cancelled = false;
    setGtmWebContainersLoading(true);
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
            usage_context: "web",
          }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(
            typeof data.detail === "string" ? data.detail : "Failed to load web GTM containers."
          );
        }
        const list = (data.containers || []) as GtmContainerOption[];
        if (!cancelled) {
          setGtmWebContainerOptions(list);
          setGtmWebContainerPublicId((prev) =>
            prev && !list.some((c) => c.public_id && c.public_id === prev) ? "" : prev
          );
        }
      } catch (e) {
        if (!cancelled) {
          setGtmWebContainerOptions([]);
        }
      } finally {
        if (!cancelled) {
          setGtmWebContainersLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [step, isGtmDeployOption, gtmDeployType, gtmAccountId, gtmClientId, gtmClientSecret, gtmRefreshToken]);

  /** Single fixed path so Google Cloud Console needs one redirect URI per environment, not per project. */
  const getGtmOAuthRedirectUri = () =>
    `${window.location.origin}/deploy/gtm-oauth-callback`;

  const handleStartGtmOAuth = async () => {
    if (isDeployLockedForUser) {
      toast({
        title: "Payment Required",
        description:
          "Deploy is locked for your account. Please complete payment to unlock this feature.",
        variant: "default",
      });
      return;
    }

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
      if (oauthAuditReturnUrl?.trim()) {
        storeGtmOAuthAuditReturnUrl(oauthAuditReturnUrl.trim());
      }
      sessionStorage.setItem("gtm_oauth_return_project_id", String(projectId));
      sessionStorage.setItem(
        GTM_OAUTH_DRAFT_CREDS_KEY,
        JSON.stringify({
          project_id: projectId,
          client_id: gtmClientId.trim(),
          client_secret: gtmClientSecret.trim(),
          deploy_option: "gtm",
          gtm_deploy_side: gtmDeploySide,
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
    if (isDeployLockedForUser) {
      toast({
        title: "Payment Required",
        description:
          "Deploy is locked for your account. Please complete payment to unlock this feature.",
        variant: "default",
      });
      return;
    }

    if (step === 1) {
      setIsSubmitting(true);
      try {
        if (isGtm(selectedAnalyticsTool) && !gtmRefreshToken.trim()) {
          throw new Error("Complete Google OAuth consent to generate refresh token before continuing.");
        }

        if (isTealium(selectedAnalyticsTool)) {
          const sessionToken = `mock_access_token_${Date.now()}`;
          setToken(sessionToken);
          toast({
            title: "Credentials Entered",
            description: "Tealium iQ credentials entered successfully.",
            variant: "default",
          });
          await handleSaveConfiguration();
          return;
        }

        if (isGtm(selectedAnalyticsTool)) {
          const sessionToken = `mock_access_token_${Date.now()}`;
          setToken(sessionToken);
          toast({
            title: "Step 1 Completed",
            description: "Moving to tag configuration.",
            variant: "default",
          });
          setStep(2);
          onSetupPhaseChange?.("configuration");
          return;
        }

        const tokenRes = await fetch(
          `${API_CONFIG.BASE_URL}/adobe/auth/token/dynamic`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ims: ADOBE_IMS_ORIGIN,
              api_key: clientId.trim(),
              client_secret: clientSecret.trim(),
              scopes: scope.trim(),
            }),
          }
        );
        const tokenJson = (await tokenRes.json().catch(() => ({}))) as {
          access_token?: string;
          detail?: string;
        };
        if (!tokenRes.ok) {
          throw new Error(
            typeof tokenJson.detail === "string"
              ? tokenJson.detail
              : `Adobe IMS token failed (${tokenRes.status})`
          );
        }
        if (!tokenJson.access_token?.trim()) {
          throw new Error("IMS response did not include access_token");
        }
        setToken(tokenJson.access_token);
        console.log(" Adobe IMS access token issued for Launch / AEP calls");
        toast({
          title: "Access token generated",
          variant: "default",
        });
        setStep(2);
        onSetupPhaseChange?.("configuration");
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
        
        property_mode: propertyMode,
        selected_existing_property:
          propertyMode === "existing" ? selectedProperty.trim() : "",
        property_id:
          propertyMode === "existing" && selectedProperty.trim()
            ? selectedProperty.trim()
            : "",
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

      navigate(`/deploy/process/${projectId}`);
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

  const handleAepSandboxNameBlur = () => {
    const v = (aepSandboxName || "").trim();
    if (v) {
      sessionStorage.setItem("autotag_aep_sandbox_name", v);
      console.log(" AEP sandbox name saved to session:", v);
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
        gtm_deploy_type: gtmDeployType,
        gtm_account_id: gtmAccountId,
        gtm_container_id: gtmContainerId,
        gtm_container_name: gtmContainerName,
        gtm_workspace_id: gtmWorkspaceId,
        gtm_workspace_name: gtmWorkspaceName,
        gtm_client_id: gtmClientId,
        gtm_client_secret: gtmClientSecret,
        gtm_refresh_token: gtmRefreshToken,
        gtm_measurement_id: gtmMeasurementId,
        gtm_web_container_public_id:
          gtmDeployType === "server" ? gtmWebContainerPublicId.trim() : "",
        gtm_server_tagging_url:
          gtmDeployType === "server" ? gtmServerTaggingUrl.trim() : "",
      };
    } else {
      // Adobe: Include Step 2 data
      return {
        ...projectMetadata,
        property_mode: propertyMode,
        selected_existing_property:
          propertyMode === "existing" ? selectedProperty : "",
        // Step 2 data (Property configuration)
        property_name: propertyName,
        property_id:
          propertyMode === "existing" && selectedProperty.trim()
            ? selectedProperty.trim()
            : "",
        domain: domain,
        
        // Report suites (not collected in UI for Web SDK / AEP)
        report_suite_dev: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName1,
        report_suite_staging: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName2,
        report_suite_prod: isWebSdk(selectedAnalyticsTool) ? "" : reportSuiteName3,
        launch_embed_environment: isWebSdk(selectedAnalyticsTool) ? "" : launchEmbedEnvironment,
        
        // Adobe credentials
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
        scope: scope.trim(),
        scopes: scope.trim(),
        ims: ADOBE_IMS_ORIGIN,
        access_token: token?.trim() ?? "",
        organization_id: organizationId.trim(),
        company_id: companyId.trim(),
        // AEP Web SDK deploy uses x-sandbox-name for Platform APIs (tenant/schema/dataset).
        x_sandbox_name: isWebSdk(selectedAnalyticsTool) ? aepSandboxName.trim() : "",

        // AEP connect options (auto-fetched dropdowns; consumed by the AEP heal deploy).
        // The schema binding is REQUIRED live — Adobe rejects data elements without it;
        // publish_environment_id pins the exact environment the site's snippet loads.
        aep_schema_id: isWebSdk(selectedAnalyticsTool) ? selectedAepSchemaId.trim() : "",
        aep_schema_title: isWebSdk(selectedAnalyticsTool)
          ? aepSchemas.find((s) => s.id === selectedAepSchemaId)?.title ?? ""
          : "",
        aep_tenant: isWebSdk(selectedAnalyticsTool) ? aepTenantId.trim() : "",
        publish_environment_id: isWebSdk(selectedAnalyticsTool)
          ? selectedAepEnvironmentId.trim()
          : "",
        datastream_id: isWebSdk(selectedAnalyticsTool) ? selectedAepDatastreamId.trim() : "",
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
    clearGtmOAuthResumeStep2();
    setConfigSaved(true);
    onConfigurationSaved?.();
  };

  // Helper function to build credentials object
  const buildCredentials = (schemaDetails: any) => {
    return buildDeployCredentials(schemaDetails);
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
    if (isDeployLockedForUser) {
      toast({
        title: "Payment Required",
        description:
          "Saving deploy configuration is locked. Please complete payment to unlock.",
        variant: "default",
      });
      return;
    }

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
    if (isDeployLockedForUser) {
      toast({
        title: "Payment Required",
        description:
          "Deploy implementation is locked. Please complete payment to unlock.",
        variant: "default",
      });
      return;
    }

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
          headers: getAuthRequestHeaders(),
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
          title: `${gtmDeployType === "server" ? "Server Side" : "Client Side"} GTM Implementation Started`,
          description: `${gtmDeployType === "server" ? "Server Side" : "Client Side"} GTM deploy has started. You can monitor logs in the process page.`,
          variant: "default",
        });
        navigate(`/deploy/process/${projectId}?implementationId=${triggerData.implementation_id}`);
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
        xdr_config: {
          ...xdrConfig,
          project_details: null,
          // Ensure backend AEP deploy uses correct sandbox header
          x_sandbox_name:
            (schemaDetails?.x_sandbox_name ||
              schemaDetails?.sandbox_name ||
              aepSandboxName ||
              "").trim(),
        },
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
      navigate(`/deploy/process/${projectId}?implementationId=${dynamicResult.implementation_id}`);
      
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
    <div ref={formScrollRootRef} className="relative">
      <div className="w-full max-w-5xl mx-auto">
        {loading ? (
          <div className="flex items-center justify-center h-64">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-gray-900"></div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-6">
          {isDeployLockedForUser && (
            <Card className="border-amber-300 bg-amber-50">
              <CardContent className="pt-6">
                <div className="text-sm text-amber-900 font-medium text-center leading-relaxed break-words space-y-1">
                  <p className="m-0">
                    Auto heal is available only for product pack Conqure.
                  </p>
                  <p className="m-0">
                    Please contact truemeasure.support@xerago.com to activate.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {project && !connectOnly && (
            <Card className="w-full max-w-md border-t-2 border-t-primary/40 shadow-sm">
              <CardHeader className="space-y-0.5 px-4 py-3 pb-2">
                <CardTitle className="text-base font-semibold">Integration:</CardTitle>
                <CardDescription className="text-xs leading-snug">

                </CardDescription>
              </CardHeader>
              <CardContent className="px-4 pb-3 pt-0">
                <div className="space-y-1.5">
                  <Label
                    htmlFor="analytical-platform-select"
                    className="text-xs text-muted-foreground"
                  >
                    Analytical Platform
                  </Label>
                  <Select
                    value={deployOption}
                    onValueChange={(value) => {
                      setDeployOptionTouched(true);
                      const v = value as "adobe" | "websdk" | "tealium" | "gtm";
                      const prev = deployOption;
                      if (prev === "gtm" && v !== "gtm") {
                        setGtmWebContainerPublicId("");
                        setGtmServerTaggingUrl("");
                      }
                      if (v === "gtm" && prev !== "gtm") {
                        setGtmDeploySide("client");
                      }
                      setDeployOption(v);
                    }}
                    disabled={step !== 1}
                  >
                    <SelectTrigger id="analytical-platform-select" className="h-9 w-full text-sm">
                      <SelectValue placeholder="Select platform" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="adobe">Adobe Analytics</SelectItem>
                      <SelectItem value="websdk">AEP</SelectItem>
                      <SelectItem value="tealium">Tealium</SelectItem>
                      <SelectItem value="gtm">Google Tag Manager (GTM)</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Step 1: Credentials */}
          {step === 1 && (
            <Card>
              <CardHeader>
                <CardTitle>
                  {isTealium(selectedAnalyticsTool)
                    ? "Tealium iQ Credentials"
                    : isGtm(selectedAnalyticsTool)
                    ? `${gtmDeployType === "server" ? "Server Side" : "Client Side"} GTM Credentials`
                    : isWebSdk(selectedAnalyticsTool)
                    ? "AEP Credentials"
                    : "Adobe Analytics Credentials"}
                </CardTitle>
                <CardDescription>
                  {isTealium(selectedAnalyticsTool)
                    ? "Enter your Tealium iQ API credentials."
                    : isGtm(selectedAnalyticsTool)
                    ? `Enter your Google Tag Manager credentials and configuration details for ${gtmDeployType === "server" ? "server-side" : "client-side"} GTM.`
                    : isWebSdk(selectedAnalyticsTool)
                    ? "Enter your AEP API credentials to authenticate with Adobe IMS."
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
                    <p className="text-xs text-muted-foreground">
                      Fields marked with <span className="text-red-500">*</span> are required.
                    </p>
                    <div className="flex justify-end">
                      <div className="rounded-lg border bg-muted/30 px-3 py-2">
                        <div className="flex items-center gap-3">
                          <span
                            className={cn(
                              "text-sm",
                              gtmDeploySide === "client" ? "font-semibold text-foreground" : "text-muted-foreground"
                            )}
                          >
                            Client-side
                          </span>
                          <Switch
                            id="gtm-deploy-side"
                            checked={gtmDeploySide === "server"}
                            onCheckedChange={(checked) => {
                              setGtmDeploySide(checked ? "server" : "client");
                              if (!checked) {
                                setGtmWebContainerPublicId("");
                                setGtmServerTaggingUrl("");
                              }
                            }}
                            disabled={step !== 1}
                          />
                          <span
                            className={cn(
                              "text-sm",
                              gtmDeploySide === "server" ? "font-semibold text-foreground" : "text-muted-foreground"
                            )}
                          >
                            Server-side
                          </span>
                        </div>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <FormFieldLabel htmlFor="gtmClientId" required>
                          Client ID
                        </FormFieldLabel>
                        <Input
                          id="gtmClientId"
                          name="gtm_client_id"
                          autoComplete="off"
                          autoCorrect="off"
                          autoCapitalize="none"
                          spellCheck={false}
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
                        <FormFieldLabel htmlFor="gtmClientSecret" required>
                          Client Secret
                        </FormFieldLabel>
                        <Input
                          id="gtmClientSecret"
                          name="gtm_client_secret"
                          type="password"
                          autoComplete="new-password"
                          autoCorrect="off"
                          autoCapitalize="none"
                          spellCheck={false}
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
                      <FormFieldLabel required>Google OAuth Consent</FormFieldLabel>
                      <div className="flex flex-col md:flex-row md:items-center gap-3">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={handleStartGtmOAuth}
                          disabled={isDeployLockedForUser || isGtmOAuthLoading || !gtmClientId.trim() || !gtmClientSecret.trim()}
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
                        name="adobe_client_id"
                        autoComplete="off"
                        autoCorrect="off"
                        autoCapitalize="none"
                        spellCheck={false}
                        placeholder="Enter your Adobe Client ID"
                        value={clientId}
                        onChange={(e) => setClientId(e.target.value)}
                        required
                        onBlur={handleClientIdBlur}
                      />
                    </div>
                    
                    <div className="space-y-2">
                      <Label htmlFor="clientSecret">Client Secret</Label>
                      {/* Shown in plain text by user decision (2026-07-05): customers type
                          this by hand and a masked field hides one-character typos. */}
                      <Input
                        id="clientSecret"
                        name="adobe_client_secret"
                        type="text"
                        autoComplete="off"
                        autoCorrect="off"
                        autoCapitalize="none"
                        spellCheck={false}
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
                <CardTitle>
                  {isGtm(selectedAnalyticsTool)
                    ? "Tag Configuration"
                    : isWebSdk(selectedAnalyticsTool)
                    ? "AEP Web SDK Configuration"
                    : "Adobe Launch Configuration"}
                </CardTitle>
                <CardDescription>
                  {isGtm(selectedAnalyticsTool)
                    ? `Together with OAuth from the previous step (client ID, secret, refresh token), these common fields are everything the ${gtmDeployType === "server" ? "Server Side" : "Client Side"} GTM deploy needs: GTM account and container IDs, a workspace (existing ID or name to create/reuse), and your GA4 measurement ID.`
                    : isTealium(selectedAnalyticsTool)
                    ? "Configure the Tealium iQ tag properties."
                    : isWebSdk(selectedAnalyticsTool)
                    ? "Configure the Adobe Launch property and AEP sandbox for Web SDK deploy."
                    : "Property, environments, extensions, data elements, rules, and Adobe Analytics report suites for Launch Auto-Heal."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isGtm(selectedAnalyticsTool) && (
                  <>
                    <p className="text-xs text-muted-foreground">
                      Fields marked with <span className="text-red-500">*</span> are required. Optional fields are labeled accordingly; provide workspace ID or workspace name (at least one).
                    </p>
                    {gtmListError && (
                      <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
                        {gtmListError}
                      </p>
                    )}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <FormFieldLabel htmlFor="gtmAccountSelect" required>
                          GTM account
                        </FormFieldLabel>
                        <Select
                          value={gtmAccountId || undefined}
                          onValueChange={(v) => {
                            setGtmAccountId(v);
                            setGtmContainerId("");
                            setGtmContainerName("");
                            setGtmWorkspaceId("");
                            setGtmWorkspaceName("");
                            setGtmWebContainerPublicId("");
                            setGtmServerTaggingUrl("");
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
                          <SelectContent className="max-h-[min(400px,70vh)]">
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
                        <FormFieldLabel htmlFor="gtmContainerSelect" required>
                          GTM container
                        </FormFieldLabel>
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
                          <SelectContent className="max-h-[min(400px,70vh)]">
                            {gtmContainerOptions.map((c) => (
                              <SelectItem key={c.container_id} value={c.container_id}>
                                {c.label}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <p className="text-xs text-muted-foreground">
                          Required unless you provide a container name below. Container numeric ID is set when you choose a row (name and public ID shown).
                        </p>
                      </div>
                      <div className="space-y-2">
                        <FormFieldLabel htmlFor="gtmContainerName" optional>
                          {gtmDeployType === "server"
                            ? "Create server GTM container (by name)"
                            : "Or create web container by name"}
                        </FormFieldLabel>
                        <Input
                          id="gtmContainerName"
                          placeholder={
                            gtmDeployType === "server"
                              ? "Server container name (create or reuse)"
                              : "Enter web container name"
                          }
                          value={gtmContainerName}
                          onChange={(e) => setGtmContainerName(e.target.value)}
                        />
                        <p className="text-xs text-muted-foreground">
                          {gtmDeployType === "server"
                            ? "If you do not pick a server container above, this name is used to find or create the server-side GTM container."
                            : "If container is not selected above, this name will be used to reuse or create a web GTM container."}
                        </p>
                      </div>
                      <div className="space-y-2">
                        <FormFieldLabel htmlFor="gtmWorkspaceId" optional>
                          Workspace ID (Use Existing)
                        </FormFieldLabel>
                        <Input id="gtmWorkspaceId" placeholder="Enter Existing GTM Workspace ID" value={gtmWorkspaceId} onChange={(e) => setGtmWorkspaceId(e.target.value)} />
                        <p className="text-xs text-muted-foreground">Required if workspace name is not provided. If provided, this workspace ID will be used directly.</p>
                      </div>
                      <div className="space-y-2">
                        <FormFieldLabel htmlFor="gtmWorkspaceName" optional>
                          Workspace Name
                        </FormFieldLabel>
                        <Input id="gtmWorkspaceName" placeholder="Enter GTM Workspace Name (for create/reuse)" value={gtmWorkspaceName} onChange={(e) => setGtmWorkspaceName(e.target.value)} />
                        <p className="text-xs text-muted-foreground">Required if workspace ID is not provided. Used to create or reuse a workspace.</p>
                      </div>
                    </div>
                    {gtmDeployType === "server" && (
                      <div className="space-y-4">
                        <div className="space-y-2">
                          <FormFieldLabel htmlFor="gtmWebContainerSelect" required>
                            Client-side (web) container for server client
                          </FormFieldLabel>
                          <Select
                            value={gtmWebContainerPublicId || undefined}
                            onValueChange={(v) => setGtmWebContainerPublicId(v)}
                            disabled={
                              !gtmAccountId.trim() ||
                              gtmWebContainersLoading ||
                              gtmWebContainerOptions.filter((c) => c.public_id).length === 0 ||
                              !gtmRefreshToken.trim()
                            }
                            required
                          >
                            <SelectTrigger id="gtmWebContainerSelect" className="w-full">
                              <SelectValue
                                placeholder={
                                  !gtmAccountId.trim()
                                    ? "Select a GTM account first"
                                    : gtmWebContainersLoading
                                      ? "Loading web containers…"
                                      : gtmWebContainerOptions.filter((c) => c.public_id).length === 0
                                        ? "No web containers with a public ID in this account"
                                        : "Select web container (GTM-XXXXX)"
                                }
                              />
                            </SelectTrigger>
                            <SelectContent className="max-h-[min(400px,70vh)]">
                              {gtmWebContainerOptions
                                .filter((c) => c.public_id)
                                .map((c) => (
                                  <SelectItem key={c.container_id} value={c.public_id as string}>
                                    {c.label}
                                  </SelectItem>
                                ))}
                            </SelectContent>
                          </Select>
                          <p className="text-xs text-muted-foreground">
                            Public ID is sent as allowedContainerIds on the server &quot;Google Tag Manager: Web Container&quot; client (gtm_client) created at deploy.
                          </p>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          Server GTM client is created or updated at save/deploy using the Tag Manager clients API with your selected web container allowed to load scripts from the tagging server.
                        </p>
                        <div className="space-y-2">
                          <FormFieldLabel htmlFor="gtmServerTaggingUrl" optional>
                            Server container URL (tagging server)
                          </FormFieldLabel>
                          <Input
                            id="gtmServerTaggingUrl"
                            type="url"
                            placeholder="https://your-tagging-server.example.com"
                            value={gtmServerTaggingUrl}
                            onChange={(e) => setGtmServerTaggingUrl(e.target.value)}
                          />
                          <p className="text-xs text-muted-foreground">
                            Sent to GTM as taggingServerUrls on this server container (same as Container settings in the GTM UI). Use your sGTM endpoint; must include https:// or http:// and a host.
                          </p>
                        </div>
                      </div>
                    )}
                    <div className="space-y-2">
                      <FormFieldLabel htmlFor="gtmMeasurementId" required>
                        Measurement ID
                      </FormFieldLabel>
                      <Input id="gtmMeasurementId" placeholder="G-XXXXXXXXXX" value={gtmMeasurementId} onChange={(e) => setGtmMeasurementId(e.target.value)} required />
                      <p className="text-xs text-muted-foreground">
                        GA4 measurement ID in the form G- followed by letters and digits. Required for GA4 event tags created in this workspace.
                      </p>
                    </div>
                  </>
                )}
                {!isTealium(selectedAnalyticsTool) &&
                  !isGtm(selectedAnalyticsTool) &&
                  !isWebSdk(selectedAnalyticsTool) && (
                  <AdobeLaunchConfigureSection
                    projectId={projectId}
                    accessToken={token ?? ""}
                    apiKey={clientId}
                    organizationId={organizationId}
                    companyId={companyId}
                    propertyMode={propertyMode}
                    selectedProperty={selectedProperty}
                    propertyName={propertyName}
                    domain={domain}
                    reportSuiteDev={reportSuiteName1}
                    reportSuiteStaging={reportSuiteName2}
                    reportSuiteProd={reportSuiteName3}
                    embedEnvironment={launchEmbedEnvironment}
                    existingProperties={existingProperties}
                    loadingProperties={loadingProperties}
                    propertiesFetchError={propertiesFetchError}
                    onOrganizationIdChange={setOrganizationId}
                    onCompanyIdChange={setCompanyId}
                    onPropertyModeChange={(mode) => {
                      setPropertyMode(mode);
                      if (mode === "existing") {
                        setSelectedProperty("");
                        setPropertyName("");
                        setDomain("");
                        setExistingProperties([]);
                        setPropertiesFetchError(null);
                      } else if (project) {
                        setPropertiesFetchError(null);
                        const d = project.domain || "";
                        setDomain(d);
                        if (d && project.platform) {
                          setPropertyName(generatePropertyName(d, project.platform));
                        }
                      }
                    }}
                    onSelectedPropertyChange={(id, row) => {
                      setSelectedProperty(id);
                      const name = row?.name ?? "";
                      setPropertyName(name);
                      const d =
                        row?.domains?.[0]?.trim() ||
                        extractDomainFromPropertyString(name);
                      setDomain(d);
                    }}
                    onPropertyNameChange={setPropertyName}
                    onDomainChange={setDomain}
                    onReportSuiteDevChange={setReportSuiteName1}
                    onReportSuiteStagingChange={setReportSuiteName2}
                    onReportSuiteProdChange={setReportSuiteName3}
                    onEmbedEnvironmentChange={setLaunchEmbedEnvironment}
                    onOrganizationIdBlur={handleOrganizationIdBlur}
                    onCompanyIdBlur={handleCompanyIdBlur}
                    onPropertyNameBlur={handlePropertyNameBlur}
                    onReportSuiteDevBlur={handleReportSuiteDevBlur}
                    onReportSuiteStagingBlur={handleReportSuiteStagingBlur}
                    onReportSuiteProdBlur={handleReportSuiteProdBlur}
                    onFetchProperties={() => void fetchExistingProperties()}
                    projectDomainHint={project?.domain}
                  />
                )}

                {!isGtm(selectedAnalyticsTool) && isWebSdk(selectedAnalyticsTool) && (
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
                    <div className="space-y-3 pt-1">
                      <Label className="text-sm font-medium">Property type</Label>
                      <RadioGroup
                        value={propertyMode}
                        onValueChange={(v) => {
                          const mode = v as "existing" | "new";
                          setPropertyMode(mode);
                          if (mode === "existing") {
                            setSelectedProperty("");
                            setPropertyName("");
                            setDomain("");
                            setExistingProperties([]);
                            setPropertiesFetchError(null);
                          } else if (project) {
                            setPropertiesFetchError(null);
                            const d = project.domain || "";
                            setDomain(d);
                            if (d && project.platform) {
                              setPropertyName(generatePropertyName(d, project.platform));
                            }
                          }
                        }}
                        className="flex flex-col sm:flex-row sm:flex-wrap gap-3 sm:gap-6"
                      >
                        <div className="flex items-center space-x-2">
                          <RadioGroupItem value="existing" id="property-mode-existing" />
                          <Label htmlFor="property-mode-existing" className="font-normal cursor-pointer">
                            Use existing property
                          </Label>
                        </div>
                        <div className="flex items-center space-x-2">
                          <RadioGroupItem value="new" id="property-mode-new" />
                          <Label htmlFor="property-mode-new" className="font-normal cursor-pointer">
                            Create new property
                          </Label>
                        </div>
                      </RadioGroup>
                    </div>
                    {propertyMode === "existing" && (
                      <div className="space-y-2 w-full min-w-0">
                        <Label htmlFor="selectExistingProperty">Select property</Label>
                        <Select
                          value={selectedProperty || undefined}
                          onValueChange={(id) => {
                            setSelectedProperty(id);
                            const row = existingProperties.find((p) => p.id === id);
                            const name = row?.name ?? "";
                            setPropertyName(name);
                            const d =
                              row?.domains?.[0]?.trim() ||
                              extractDomainFromPropertyString(name);
                            setDomain(d);
                          }}
                          onOpenChange={(open) => {
                            if (open) void fetchExistingProperties();
                          }}
                          disabled={loadingProperties}
                        >
                          <SelectTrigger id="selectExistingProperty" className="w-full">
                            <SelectValue placeholder="Select a property" />
                          </SelectTrigger>
                          <SelectContent className="max-h-[min(400px,70vh)]">
                            {existingProperties.map((prop) => (
                              <SelectItem key={prop.id} value={prop.id}>
                                {prop.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    )}
                    {propertyMode === "new" && (
                      <>
                        <div className="space-y-2">
                          <Label htmlFor="propertyName">Property name</Label>
                          <Input
                            id="propertyName"
                            value={propertyName}
                            onChange={(e) => setPropertyName(e.target.value)}
                            onBlur={handlePropertyNameBlur}
                            required
                            className="bg-muted/40"
                          />
                        </div>
                        <div className="space-y-2">
                          <Label htmlFor="domain">Website domain</Label>
                          <Input
                            id="domain"
                            value={domain}
                            disabled
                            className="bg-muted/40"
                          />
                        </div>
                      </>
                    )}
                  </>
                )}

                {/* AEP Web SDK (Platform APIs) needs sandbox name for x-sandbox-name header */}
                {!isGtm(selectedAnalyticsTool) && isWebSdk(selectedAnalyticsTool) && (
                  <div className="space-y-2">
                    <Label htmlFor="aepSandboxName">AEP Sandbox Name</Label>
                    <Input
                      id="aepSandboxName"
                      name="aepSandboxName"
                      placeholder="e.g., xerago3"
                      value={aepSandboxName}
                      onChange={(e) => setAepSandboxName(e.target.value)}
                      onBlur={handleAepSandboxNameBlur}
                    />
                    <p className="text-sm text-muted-foreground">
                      Used as the <code className="text-xs">x-sandbox-name</code> header for AEP Schema Registry and Catalog APIs (matches your Postman collection). If blank, the backend will use <code className="text-xs">AEP_SANDBOX_NAME</code> from server env (or fall back to <code className="text-xs">prod</code>).
                    </p>
                  </div>
                )}

                {/* AEP auto-fetched connect options: schema (+tenant), publish environment, datastream */}
                {!isGtm(selectedAnalyticsTool) && isWebSdk(selectedAnalyticsTool) && (
                  <>
                    <div className="space-y-2 w-full min-w-0">
                      <FormFieldLabel htmlFor="aepSchema" required>
                        XDM Schema
                      </FormFieldLabel>
                      <Select
                        value={selectedAepSchemaId || undefined}
                        onValueChange={setSelectedAepSchemaId}
                        onOpenChange={(open) => {
                          if (open) void fetchAepSchemas();
                        }}
                      >
                        <SelectTrigger id="aepSchema" className="w-full">
                          <SelectValue
                            placeholder={
                              aepSchemasLoading
                                ? "Loading schemas from your sandbox…"
                                : "Select the XDM schema (auto-fetched)"
                            }
                          />
                        </SelectTrigger>
                        <SelectContent className="max-h-[min(400px,70vh)]">
                          {selectedAepSchemaId &&
                            !aepSchemas.some((s) => s.id === selectedAepSchemaId) && (
                              <SelectItem value={selectedAepSchemaId}>
                                {selectedAepSchemaId} (saved)
                              </SelectItem>
                            )}
                          {aepSchemas.map((s) => (
                            <SelectItem key={s.id} value={s.id}>
                              {s.title}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      {aepSchemasError ? (
                        <p className="text-sm text-destructive">{aepSchemasError}</p>
                      ) : (
                        <p className="text-sm text-muted-foreground">
                          Required for live deploys — Adobe rejects tracking data elements
                          without a schema binding.
                          {aepTenantId ? (
                            <>
                              {" "}Tenant auto-detected:{" "}
                              <code className="text-xs">
                                _{aepTenantId.replace(/^_/, "")}
                              </code>
                            </>
                          ) : null}
                        </p>
                      )}
                    </div>

                    {propertyMode === "existing" && selectedProperty.trim() && (
                      <>
                        <div className="space-y-2 w-full min-w-0">
                          <FormFieldLabel htmlFor="aepEnvironment" required>
                            Publish environment
                          </FormFieldLabel>
                          <Select
                            value={selectedAepEnvironmentId || undefined}
                            onValueChange={setSelectedAepEnvironmentId}
                            onOpenChange={(open) => {
                              if (open) void fetchAepPropertySetup(selectedProperty);
                            }}
                          >
                            <SelectTrigger id="aepEnvironment" className="w-full">
                              <SelectValue
                                placeholder={
                                  aepSetupLoading
                                    ? "Loading environments…"
                                    : "Select the environment your site loads"
                                }
                              />
                            </SelectTrigger>
                            <SelectContent className="max-h-[min(400px,70vh)]">
                              {selectedAepEnvironmentId &&
                                !aepEnvironments.some(
                                  (e) => e.id === selectedAepEnvironmentId
                                ) && (
                                  <SelectItem value={selectedAepEnvironmentId}>
                                    {selectedAepEnvironmentId} (saved)
                                  </SelectItem>
                                )}
                              {aepEnvironments.map((env) => (
                                <SelectItem key={env.id} value={env.id}>
                                  {environmentOptionLabel(env)}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                          <p className="text-sm text-muted-foreground">
                            Match the <code className="text-xs">launch-….min.js</code> file in
                            your site&apos;s embed snippet. A property can have several
                            same-stage environments — the deploy publishes only to the one
                            selected here.
                          </p>
                        </div>

                        <div className="space-y-2 w-full min-w-0">
                          <FormFieldLabel htmlFor="aepDatastream" optional>
                            Datastream
                          </FormFieldLabel>
                          {aepDatastreams.length > 0 ? (
                            <Select
                              value={selectedAepDatastreamId || undefined}
                              onValueChange={setSelectedAepDatastreamId}
                              onOpenChange={(open) => {
                                if (open) void fetchAepPropertySetup(selectedProperty);
                              }}
                            >
                              <SelectTrigger id="aepDatastream" className="w-full">
                                <SelectValue placeholder="Select a datastream (auto-fetched)" />
                              </SelectTrigger>
                              <SelectContent className="max-h-[min(400px,70vh)]">
                                {selectedAepDatastreamId &&
                                  !aepDatastreams.some(
                                    (d) => d.id === selectedAepDatastreamId
                                  ) && (
                                    <SelectItem value={selectedAepDatastreamId}>
                                      {selectedAepDatastreamId} (saved)
                                    </SelectItem>
                                  )}
                                {aepDatastreams.map((d) => (
                                  <SelectItem key={d.id} value={d.id}>
                                    {datastreamOptionLabel(d)}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          ) : (
                            <p className="text-sm text-muted-foreground">
                              {aepSetupError
                                ? aepSetupError
                                : aepWebsdkInstalled === false
                                  ? "No Web SDK extension found on this property — the heal deploy attaches one and binds the datastream automatically."
                                  : aepSetupLoading
                                    ? "Loading datastreams…"
                                    : "Select a property to load its datastreams."}
                            </p>
                          )}
                          <p className="text-sm text-muted-foreground">
                            Read from the property&apos;s installed Web SDK extension — the
                            pipe your tracking events flow into.
                          </p>
                        </div>
                      </>
                    )}
                  </>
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
                    {connectOnly
                      ? `${deployPlatformLabel(
                          deployOption === "gtm"
                            ? "gtm"
                            : deployOption === "websdk"
                              ? "aep_websdk"
                              : "adobe_launch"
                        )} configuration saved. Auto Heal is now enabled.`
                      : "Configuration saved successfully! You can now implement Deploy."}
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
                          isDeployLockedForUser ||
                          isSavingConfig ||
                          !username.trim() ||
                          !key.trim()
                        }
                      >
                        {isSavingConfig ? "Saving..." : "Save Configuration"}
                        <Database className="w-4 h-4 ml-2" />
                      </Button>
                    )}
                    {configSaved && !connectOnly && (
                      <Button 
                        type="button"
                        onClick={handleProcessConfiguration}
                        disabled={isDeployLockedForUser || isProcessing}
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
                      isDeployLockedForUser ||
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
                  {(!configSaved || connectOnly) && (() => {
                    // AEP heal REQUIRES these (2026-07-05: an empty Schema reached Adobe and
                    // failed the live deploy) — keep Save disabled + say what's missing.
                    const aepMissing: string[] = isWebSdk(selectedAnalyticsTool)
                      ? [
                          !aepSandboxName.trim() && "AEP Sandbox Name",
                          !selectedAepSchemaId.trim() && "Schema",
                          !selectedAepEnvironmentId.trim() && "Publish environment",
                          !selectedAepDatastreamId.trim() && "Datastream",
                        ].filter((x): x is string => Boolean(x))
                      : []
                    return (
                    <div className="flex flex-col items-end gap-1">
                    {aepMissing.length > 0 && (
                      <p className="text-xs font-medium text-red-600">
                        Required before saving: {aepMissing.join(", ")}
                      </p>
                    )}
                    <Button
                      type="button"
                      variant="outline"
                      onClick={handleSaveConfiguration}
                      disabled={
                        isDeployLockedForUser ||
                        isSavingConfig ||
                        aepMissing.length > 0 ||
                        (isGtm(selectedAnalyticsTool)
                          ? (!gtmAccountId.trim() ||
                             (!gtmContainerId.trim() && !gtmContainerName.trim()) ||
                             (!gtmWorkspaceId.trim() && !gtmWorkspaceName.trim()) ||
                             (gtmDeployType === "server" && !gtmWebContainerPublicId.trim()) ||
                             !gtmMeasurementId.trim())
                          : ((propertyMode === "existing" && !selectedProperty.trim()) ||
                             (propertyMode === "new" &&
                               (!propertyName.trim() || !domain.trim())) ||
                             (!isWebSdk(selectedAnalyticsTool) &&
                               (!reportSuiteName1.trim() ||
                                 !reportSuiteName2.trim() ||
                                 !reportSuiteName3.trim())) ||
                             !organizationId.trim() ||
                             !companyId.trim()))
                      }
                    >
                      {isSavingConfig ? "Saving..." : "Save Configuration"}
                      <Database className="w-4 h-4 ml-2" />
                    </Button>
                    </div>
                    )
                  })()}
                  {configSaved && !connectOnly && (
                    <Button 
                      type="button"
                      onClick={handleProcessConfiguration}
                      disabled={isDeployLockedForUser || isProcessing}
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
                  <span className={step >= 2 ? 'text-blue-600 font-medium' : ''}>
                    {isGtm(selectedAnalyticsTool) ? "Configuration" : "Launch setup"}
                  </span>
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
          Connect your analytics platform and configure tag properties for this website. You'll only need to do this once, as this setup is a one-time task. The setup happens once, but you're free to make updates later from the Settings menu.
        </TipCard>
      )}
    </div>
  );
}
