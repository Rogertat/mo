"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { getProjectById, type Project, updateProjectStatus } from "@/app/actions";
import { asString, firstString } from "@/lib/as-string"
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
import { ArrowRight, Database } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "@/components/ui/use-toast";
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config";
import { TipCard } from '@/components/ui/tip-card'
import { 
  getAutotagByProject, 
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
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles";
import { IntegrationRequiredGate } from "@/components/configuration/integration-required-gate";
import {
  fetchPlatformIntegrationStatus,
  platformStatusKeyForDeployOption,
} from "@/lib/api/configuration-api";

/** Role-accurate copy when a non-admin lands on the connect/deploy form
 * (approval gate: connections are admin work; editors go through requests). */
function deployLockedToastContent() {
  if (isViewerRole(getStoredUserRole())) {
    return {
      title: "Read-only account",
      description:
        "Viewers have read-only access. Platform connections and deploys are managed by admins.",
      variant: "default" as const,
    };
  }
  return {
    title: "Admins manage connections",
    description:
      "Platform connections are managed by admins. Use Request Auto Heal on the audit page — an admin connects, approves and runs it.",
    variant: "default" as const,
  };
}
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogOverlay,
  AlertDialogPortal,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import * as AlertDialogPrimitive from "@radix-ui/react-alert-dialog";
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
import {
  autoSelectEnvironmentId,
  datastreamOptionLabel,
  environmentOptionLabel,
  parseAepDatastreamsResponse,
  parseAepSetupResponse,
  resolveDatastreamForProperty,
  resolvePropertyDatastreamForEnvironment,
  type AepDatastreamOption,
  type AepEnvironmentOption,
  type AepPropertyDatastream,
} from "@/lib/aep-connect-options";
import {
  getAdobeAuthToken,
  listAepDatastreams,
  listReactorCompanies,
  type ReactorCompanyOption,
} from "@/lib/api/adobe-auth-api";
import { AepConfigureWizard } from "@/components/aep-configure-wizard";
import { GtmConfigureWizard } from "@/components/gtm-configure-wizard";
import { LaunchConfigureWizard } from "@/components/launch-configure-wizard";

function FormFieldLabel({
  htmlFor,
  children,
  required,
  optional,
}: Readonly<{
  htmlFor?: string;
  children: ReactNode;
  required?: boolean;
  optional?: boolean;
}>) {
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

function reactorPropertyRowFromItem(item: unknown): AdobeReactorPropertyRow | null {
  if (!item || typeof item !== "object") return null;
  const o = item as {
    id?: unknown;
    attributes?: { name?: unknown; domains?: unknown };
  };
  const id = asString(o.id);
  const name = asString(o.attributes?.name);
  if (!id || !name) return null;
  const domRaw = o.attributes?.domains;
  const domains = Array.isArray(domRaw)
    ? domRaw.map((d) => asString(d)).filter(Boolean)
    : undefined;
  return domains?.length ? { id, name, domains } : { id, name };
}

/** Normalize Reactor JSON:API `data` into selectable rows; drop invalid entries and sort by name. */
function parseReactorPropertiesData(rawData: unknown): AdobeReactorPropertyRow[] {
  let items: unknown[] = [];
  if (Array.isArray(rawData)) {
    items = rawData;
  } else if (rawData && typeof rawData === "object" && "id" in rawData) {
    items = [rawData];
  }
  const rows: AdobeReactorPropertyRow[] = [];
  for (const item of items) {
    const row = reactorPropertyRowFromItem(item);
    if (row) rows.push(row);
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

function selectLoadingPlaceholder(opts: {
  blocked?: boolean
  blockedLabel?: string
  loading: boolean
  loadingLabel: string
  empty: boolean
  emptyLabel: string
  readyLabel: string
}): string {
  if (opts.blocked) return opts.blockedLabel ?? ""
  if (opts.loading) return opts.loadingLabel
  if (opts.empty) return opts.emptyLabel
  return opts.readyLabel
}

function saveConfigButtonLabel(
  isSaving: boolean,
  saved: boolean,
  savedLabel = "Saved"
): string {
  if (isSaving) return "Saving..."
  if (saved) return savedLabel
  return "Save Configuration"
}

function credentialsCardCopy(tool: string, platformGateLabel: string): {
  title: string
  description: string
} {
  if (isTealium(tool)) {
    return {
      title: "Tealium iQ Credentials",
      description: "Enter your Tealium iQ API credentials.",
    }
  }
  if (isWebSdk(tool)) {
    return {
      title: "AEP Credentials",
      description: "Enter your AEP API credentials to authenticate with Adobe IMS.",
    }
  }
  return {
    title: `${platformGateLabel} Connection`,
    description:
      "Platform credentials are managed once under Configuration → App Integrations and reused by every project.",
  }
}

function tagConfigCardCopy(
  tool: string,
  gtmDeployType: "client" | "server"
): { title: string; description: string } {
  if (isGtm(tool)) {
    const side = gtmDeployType === "server" ? "Server Side" : "Client Side"
    return {
      title: "Tag Configuration",
      description: `Together with OAuth from the previous step (client ID, secret, refresh token), these common fields are everything the ${side} GTM deploy needs: GTM account and container IDs, a workspace (existing ID or name to create/reuse), and your GA4 measurement ID.`,
    }
  }
  if (isTealium(tool)) {
    return {
      title: "Adobe Launch Configuration",
      description: "Configure the Tealium iQ tag properties.",
    }
  }
  if (isWebSdk(tool)) {
    return {
      title: "AEP Web SDK Configuration",
      description:
        "Configure the Adobe Launch property and AEP sandbox for Web SDK deploy.",
    }
  }
  return {
    title: "Adobe Launch Configuration",
    description:
      "Property, environments, extensions, data elements, rules, and Adobe Analytics report suites for Launch Auto-Heal.",
  }
}

function buildAepDatastreamLinkPrompt(input: {
  deployOption: "adobe" | "websdk" | "tealium" | "gtm";
  result: any;
  savedSchemaDetails: Record<string, unknown>;
  selectedDatastreamId: string;
  projectName: string;
}): { datastreamId: string; datasetName: string; autoBound: boolean } | null {
  if (input.deployOption !== "websdk") return null;

  const datastreamId = firstString(input.result?.aep_provisioning?.datastream_id, input.savedSchemaDetails.datastream_id, input.selectedDatastreamId);
  if (!datastreamId) return null;

  const datasetName =
    firstString(input.result?.aep_provisioning?.dataset_name, input.savedSchemaDetails.aep_dataset_name) || `${input.projectName ?? "Project"} Web Event Dataset`;

  const binding = input.result?.aep_provisioning?.datastream_binding;
  // Save Configuration binds the Event Dataset in Adobe and verifies it with a
  // read-back; only ask for the manual step when that did not verifiably happen.
  const autoBound = Boolean(binding?.bound && !binding?.mock);

  return {
    datastreamId,
    datasetName,
    autoBound,
  };
}

// Default scope for Adobe API
const defaultScope = "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles";

/** Survives full page redirect to Google OAuth; restored with refresh token on return. */
const GTM_OAUTH_DRAFT_CREDS_KEY = "gtm_oauth_draft_creds";

type GtmOAuthDraftCreds = {
  clientId: string;
  clientSecret: string;
  gtmDeploySide: "client" | "server";
};

function isValidGtmOAuthDraft(
  draft: {
    project_id?: number
    client_id?: string
    client_secret?: string
  },
  projectId: number
): draft is {
  project_id: number
  client_id: string
  client_secret: string
  deploy_option?: string
  gtm_deploy_side?: "client" | "server"
} {
  return (
    draft.project_id === projectId &&
    typeof draft.client_id === "string" &&
    typeof draft.client_secret === "string"
  )
}

function gtmDeploySideFromDraft(draft: {
  deploy_option?: string
  gtm_deploy_side?: "client" | "server"
}): "client" | "server" {
  if (draft.gtm_deploy_side === "server" || draft.deploy_option === "gtm_server") {
    return "server"
  }
  return "client"
}

function readGtmOAuthDraftCreds(projectId: number): GtmOAuthDraftCreds | null {
  const draftRaw = sessionStorage.getItem(GTM_OAUTH_DRAFT_CREDS_KEY);
  if (!draftRaw) return null;
  try {
    const draft = JSON.parse(draftRaw) as {
      project_id?: number;
      client_id?: string;
      client_secret?: string;
      deploy_option?: string;
      gtm_deploy_side?: "client" | "server";
    };
    if (!isValidGtmOAuthDraft(draft, projectId)) return null;
    return {
      clientId: draft.client_id,
      clientSecret: draft.client_secret,
      gtmDeploySide: gtmDeploySideFromDraft(draft),
    };
  } catch {
    return null;
  }
}

function gtmConnectStateFromResume(projectId: number) {
  const resume = peekGtmOAuthResumeStep2(projectId);
  if (!resume?.refresh_token) return null;
  return {
    step: 2 as const,
    gtmRefreshToken: resume.refresh_token,
    isGtmOAuthComplete: true,
    gtmClientId: resume.client_id ?? "",
    gtmClientSecret: resume.client_secret ?? "",
    gtmDeploySide:
      resume.gtm_deploy_side === "server" ? ("server" as const) : ("client" as const),
  };
}

function gtmConnectStateFromPendingResult(projectId: number) {
  try {
    const raw = sessionStorage.getItem("gtm_oauth_pending_result");
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { project_id?: number; refresh_token?: string };
    if (parsed.project_id !== projectId || !parsed.refresh_token) return null;
    const draft = readGtmOAuthDraftCreds(projectId);
    return {
      step: 2 as const,
      gtmRefreshToken: parsed.refresh_token,
      isGtmOAuthComplete: true,
      gtmClientId: draft?.clientId ?? "",
      gtmClientSecret: draft?.clientSecret ?? "",
      gtmDeploySide: draft?.gtmDeploySide ?? ("client" as const),
    };
  } catch {
    return null;
  }
}

function readInitialGtmConnectFormState(projectId: number) {
  return (
    gtmConnectStateFromResume(projectId) ?? gtmConnectStateFromPendingResult(projectId)
  );
}

function resolveReactorOrgAndCompany(input: {
  organizationId: string;
  companyId: string;
  companies: ReactorCompanyOption[];
}): { organizationId: string; companyId: string } {
  let resolvedOrgId = input.organizationId.trim();
  let resolvedCompanyId = input.companyId.trim();
  if (!resolvedCompanyId && input.companies.length === 1) {
    resolvedCompanyId = input.companies[0].id;
    resolvedOrgId = resolvedOrgId || (input.companies[0].org_id ?? "");
  }
  if (!resolvedOrgId && resolvedCompanyId) {
    const match = input.companies.find((c) => c.id === resolvedCompanyId);
    resolvedOrgId = match?.org_id ?? "";
  }
  if (!resolvedOrgId || !resolvedCompanyId) {
    throw new Error(
      input.companies.length
        ? "Could not determine a unique Organization ID and Company ID. Check your Adobe credentials."
        : "No Adobe Launch companies were found for these credentials."
    );
  }
  return { organizationId: resolvedOrgId, companyId: resolvedCompanyId };
}

function aepMissingRequiredFields(input: {
  sandboxName: string;
  usingExistingProperty: boolean;
  environmentId: string;
  datastreamId: string;
}): string[] {
  return [
    !input.sandboxName.trim() && "AEP Sandbox Name",
    input.usingExistingProperty &&
      !input.environmentId.trim() &&
      "Publish environment",
    !input.datastreamId.trim() && "Datastream",
  ].filter((x): x is string => Boolean(x));
}

function mergeAepProvisioningIntoSchema(
  autoTagSchemaDetails: Record<string, unknown>,
  result: { aep_provisioning?: Record<string, unknown> }
): Record<string, unknown> {
  const provisioning = result?.aep_provisioning;
  if (!provisioning) return { ...autoTagSchemaDetails };
  const merged: Record<string, unknown> = { ...autoTagSchemaDetails };
  if (provisioning.schema_id) {
    merged.aep_schema_id = asString(provisioning.schema_id);
    merged.aep_schema_version = String(provisioning.schema_version ?? "1.0");
  }
  if (provisioning.dataset_id) {
    merged.aep_dataset_id = asString(provisioning.dataset_id);
    if (provisioning.dataset_name) {
      merged.aep_dataset_name = asString(provisioning.dataset_name);
    }
  }
  return merged;
}

function isGtmStep2SaveDisabled(input: {
  accountId: string;
  containerId: string;
  containerName: string;
  workspaceId: string;
  workspaceName: string;
  deployType: "client" | "server";
  webContainerPublicId: string;
  measurementId: string;
}): boolean {
  return (
    !input.accountId.trim() ||
    (!input.containerId.trim() && !input.containerName.trim()) ||
    (!input.workspaceId.trim() && !input.workspaceName.trim()) ||
    (input.deployType === "server" && !input.webContainerPublicId.trim()) ||
    !input.measurementId.trim()
  );
}

function isAdobeStep2SaveDisabled(input: {
  propertyMode: "existing" | "new";
  selectedProperty: string;
  propertyName: string;
  domain: string;
  isWebSdk: boolean;
  reportSuiteDev: string;
  reportSuiteStaging: string;
  reportSuiteProd: string;
  organizationId: string;
  companyId: string;
}): boolean {
  if (input.propertyMode === "existing" && !input.selectedProperty.trim()) return true;
  if (
    input.propertyMode === "new" &&
    (!input.propertyName.trim() || !input.domain.trim())
  ) {
    return true;
  }
  if (
    !input.isWebSdk &&
    (!input.reportSuiteDev.trim() ||
      !input.reportSuiteStaging.trim() ||
      !input.reportSuiteProd.trim())
  ) {
    return true;
  }
  return !input.organizationId.trim() || !input.companyId.trim();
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
    return sessionStorage.getItem("autotag_aep_sandbox_name") ?? "";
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

  let selectedAnalyticsTool = "Adobe Analytics";
  if (deployOption === "tealium") {
    selectedAnalyticsTool = "Tealium iQ";
  } else if (isGtmDeployOption) {
    selectedAnalyticsTool = "Google Tag Manager";
  } else if (deployOption === "websdk") {
    selectedAnalyticsTool = "AEP";
  }

  const platformStatusKey = platformStatusKeyForDeployOption(deployOption);
  const { data: platformStatus, isLoading: platformStatusLoading } = useQuery({
    queryKey: ["platformIntegrationStatus"],
    queryFn: fetchPlatformIntegrationStatus,
    staleTime: 15_000,
    enabled: deployOption !== "tealium",
  });
  const integrationConnected = Boolean(
    platformStatusKey && platformStatus?.platforms?.[platformStatusKey]?.connected
  );
  let platformGateLabel = "Adobe Launch";
  if (deployOption === "gtm") {
    platformGateLabel = "Google Tag Manager";
  } else if (deployOption === "websdk") {
    platformGateLabel = "Adobe Experience Platform";
  }

  // Form states for credentials (Step 1)
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [scope, setScope] = useState(defaultScope);
  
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

  // AEP connect options — publish environment + datastream; schema is created on Save.
  const [storedAepSchemaId, setStoredAepSchemaId] = useState("");
  const [storedAepDatasetId, setStoredAepDatasetId] = useState("");
  const [storedAepSchemaVersion, setStoredAepSchemaVersion] = useState("");
  const [aepTenantId, setAepTenantId] = useState("");
  const [aepEnvironments, setAepEnvironments] = useState<AepEnvironmentOption[]>([]);
  const [selectedAepEnvironmentId, setSelectedAepEnvironmentId] = useState("");
  const [aepPropertyDatastreams, setAepPropertyDatastreams] = useState<AepPropertyDatastream[]>([]);
  const [aepWebsdkInstalled, setAepWebsdkInstalled] = useState(false);
  const [selectedAepDatastreamId, setSelectedAepDatastreamId] = useState("");
  const [aepDatastreamOptions, setAepDatastreamOptions] = useState<AepDatastreamOption[]>([]);
  const [aepDatastreamsLoading, setAepDatastreamsLoading] = useState(false);
  const [aepDatastreamsError, setAepDatastreamsError] = useState<string | null>(null);
  const [aepCompanyOptions, setAepCompanyOptions] = useState<ReactorCompanyOption[]>([]);
  const [aepCredentialsReady, setAepCredentialsReady] = useState(false);
  const [aepSetupLoading, setAepSetupLoading] = useState(false);
  const [aepSetupError, setAepSetupError] = useState<string | null>(null);
  const [loadedAepSchema, setLoadedAepSchema] = useState<Record<string, unknown> | null>(
    null
  );

  // Add new state for the toggle buttons
  const [isSavingConfig, setIsSavingConfig] = useState<boolean>(false);
  const [configSaved, setConfigSaved] = useState<boolean>(false);
  const [isDeployLockedForUser, setIsDeployLockedForUser] = useState<boolean>(false);
  const [aepDatastreamLinkPrompt, setAepDatastreamLinkPrompt] = useState<{
    datastreamId: string;
    datasetName: string;
    autoBound: boolean;
  } | null>(null);

  // Tips are now managed by the TipsProvider

  // Helper function to parse schema details safely
  const parseSchemaDetails = (schemaDetailsString: string) => {
    try {
      return JSON.parse(schemaDetailsString ?? '{}');
    } catch (error) {
      console.warn('Failed to parse schema details:', error);
      return {};
    }
  };

  const applyTealiumSchemaToForm = (schemaDetails: Record<string, any>) => {
    if (!schemaDetails.username && !schemaDetails.key) return;
    setUsername(schemaDetails.username ?? "");
    setKey(schemaDetails.key ?? "");
  };

  const applyGtmSchemaToForm = (schemaDetails: Record<string, any>) => {
    if (!schemaDetails.gtm_client_id) return;
    setGtmAccountId(schemaDetails.gtm_account_id ?? "");
    setGtmContainerId(schemaDetails.gtm_container_id ?? "");
    setGtmContainerName(schemaDetails.gtm_container_name ?? "");
    setGtmWorkspaceId(schemaDetails.gtm_workspace_id ?? "");
    setGtmWorkspaceName(schemaDetails.gtm_workspace_name ?? "");
    setGtmClientId(schemaDetails.gtm_client_id ?? "");
    setGtmClientSecret(schemaDetails.gtm_client_secret ?? "");
    setGtmRefreshToken(schemaDetails.gtm_refresh_token ?? "");
    setGtmMeasurementId(schemaDetails.gtm_measurement_id ?? "");
    setGtmWebContainerPublicId(schemaDetails.gtm_web_container_public_id ?? "");
    setGtmServerTaggingUrl(schemaDetails.gtm_server_tagging_url ?? "");
    setIsGtmOAuthComplete(Boolean(schemaDetails.gtm_refresh_token));
    const storedDeployType = asString(schemaDetails.gtm_deploy_type).toLowerCase();
    if (storedDeployType !== "server" && storedDeployType !== "client") return;
    setDeployOption("gtm");
    setGtmDeploySide(storedDeployType);
    setDeployOptionTouched(true);
  };

  const applyAdobePropertyModeToForm = (schemaDetails: Record<string, any>) => {
    if (schemaDetails.property_mode === "existing") {
      setPropertyMode("existing");
      const resolvedPropertyId = resolveConfiguredLaunchPropertyId(schemaDetails);
      const displayName = schemaDetails.property_name ?? "";
      setSelectedProperty(
        isUsableLaunchPropertyId(resolvedPropertyId) ? resolvedPropertyId : ""
      );
      setPropertyName(displayName);
      setDomain(
        schemaDetails.domain || extractDomainFromPropertyString(displayName) || ""
      );
      return;
    }
    setPropertyMode("new");
    setSelectedProperty("");
    if (schemaDetails.property_name) setPropertyName(schemaDetails.property_name);
    if (schemaDetails.domain != null && schemaDetails.domain !== "") {
      setDomain(schemaDetails.domain);
    }
  };

  const applyAdobeAepFieldsToForm = (schemaDetails: Record<string, any>) => {
    if (schemaDetails.x_sandbox_name) {
      setAepSandboxName(asString(schemaDetails.x_sandbox_name));
    }
    if (schemaDetails.aep_schema_id) {
      setStoredAepSchemaId(asString(schemaDetails.aep_schema_id));
    }
    if (schemaDetails.aep_dataset_id) {
      setStoredAepDatasetId(asString(schemaDetails.aep_dataset_id));
    }
    if (schemaDetails.aep_schema_version) {
      setStoredAepSchemaVersion(asString(schemaDetails.aep_schema_version));
    }
    if (schemaDetails.aep_tenant) setAepTenantId(asString(schemaDetails.aep_tenant));
    if (schemaDetails.publish_environment_id) {
      setSelectedAepEnvironmentId(asString(schemaDetails.publish_environment_id));
    }
    if (schemaDetails.datastream_id) {
      setSelectedAepDatastreamId(asString(schemaDetails.datastream_id));
    }
  };

  const applyAdobeSchemaToForm = (schemaDetails: Record<string, any>) => {
    if (!schemaDetails.client_id && !schemaDetails.client_secret) return;
    setClientId(schemaDetails.client_id ?? "");
    setClientSecret(schemaDetails.client_secret ?? "");
    setScope(schemaDetails.scope || defaultScope);
    setOrganizationId(schemaDetails.organization_id ?? "");
    setCompanyId(schemaDetails.company_id ?? "");
    applyAdobePropertyModeToForm(schemaDetails);
    if (schemaDetails.report_suite_dev) {
      setReportSuiteName1(asString(schemaDetails.report_suite_dev));
    }
    if (schemaDetails.report_suite_staging) {
      setReportSuiteName2(asString(schemaDetails.report_suite_staging));
    }
    if (schemaDetails.report_suite_prod) {
      setReportSuiteName3(asString(schemaDetails.report_suite_prod));
    }
    const storedEmbed = asString(schemaDetails.launch_embed_environment).toLowerCase();
    if (
      storedEmbed === "development" ||
      storedEmbed === "staging" ||
      storedEmbed === "production"
    ) {
      setLaunchEmbedEnvironment(storedEmbed);
    }
    applyAdobeAepFieldsToForm(schemaDetails);
  };

  const setFormStateFromSchema = (schemaDetails: any) => {
    applyTealiumSchemaToForm(schemaDetails);
    applyGtmSchemaToForm(schemaDetails);
    applyAdobeSchemaToForm(schemaDetails);
  };

  const storeSchemaInSession = (schemaDetails: any) => {
    if (schemaDetails.username || schemaDetails.key) {
      sessionStorage.setItem("autotag_step1_username", schemaDetails.username ?? "");
      sessionStorage.setItem("autotag_step1_key", schemaDetails.key ?? "");
    }
    if (schemaDetails.gtm_client_id) {
      const gtmKeys: Array<[string, unknown]> = [
        ["autotag_gtm_account_id", schemaDetails.gtm_account_id],
        ["autotag_gtm_container_id", schemaDetails.gtm_container_id],
        ["autotag_gtm_container_name", schemaDetails.gtm_container_name],
        ["autotag_gtm_workspace_id", schemaDetails.gtm_workspace_id],
        ["autotag_gtm_workspace_name", schemaDetails.gtm_workspace_name],
        ["autotag_gtm_client_id", schemaDetails.gtm_client_id],
        ["autotag_gtm_client_secret", schemaDetails.gtm_client_secret],
        ["autotag_gtm_refresh_token", schemaDetails.gtm_refresh_token],
        ["autotag_gtm_measurement_id", schemaDetails.gtm_measurement_id],
        ["autotag_gtm_web_container_public_id", schemaDetails.gtm_web_container_public_id],
        ["autotag_gtm_server_tagging_url", schemaDetails.gtm_server_tagging_url],
      ];
      for (const [key, value] of gtmKeys) {
        sessionStorage.setItem(key, asString(value));
      }
    }
    if (schemaDetails.client_id || schemaDetails.client_secret) {
      sessionStorage.setItem("autotag_step1_clientId", schemaDetails.client_id ?? "");
      sessionStorage.setItem(
        "autotag_step1_clientSecret",
        schemaDetails.client_secret ?? ""
      );
      sessionStorage.setItem(
        "autotag_step1_scope",
        schemaDetails.scope || defaultScope
      );
      sessionStorage.setItem(
        "autotag_step1_organizationId",
        schemaDetails.organization_id ?? ""
      );
      sessionStorage.setItem(
        "autotag_step1_companyId",
        schemaDetails.company_id ?? ""
      );
    }
  };

  const hydrateSavedAepStep2 = (schemaDetails: Record<string, any>) => {
    const isSavedAepConfig =
      defaultDeployOption === "websdk" ||
      Boolean(
        schemaDetails.x_sandbox_name ||
          schemaDetails.datastream_id ||
          schemaDetails.aep_schema_id
      );
    if (
      !isSavedAepConfig ||
      !schemaDetails.client_id ||
      !(schemaDetails.organization_id || schemaDetails.access_token)
    ) {
      return;
    }
    setAepCredentialsReady(true);
    setStep(2);
    onSetupPhaseChange?.("configuration");
  };

  const resolveDeployAuditType = (): "gtm" | "aep_websdk" | "adobe_launch" => {
    if (defaultDeployOption === "gtm") return "gtm";
    if (defaultDeployOption === "websdk") return "aep_websdk";
    return "adobe_launch";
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
      setLoadedAepSchema(schemaDetails);
      
      setFormStateFromSchema(schemaDetails);
      if (schemaDetails.client_id || schemaDetails.client_secret) {
        setAdobeStep2Hydrated(true);
      }
      if (schemaDetails.access_token) {
        setToken(asString(schemaDetails.access_token));
      }
      hydrateSavedAepStep2(schemaDetails);
      storeSchemaInSession(schemaDetails);
      if (isDeployConfigurationSaved(existingConfig, resolveDeployAuditType())) {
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

    const draft = readGtmOAuthDraftCreds(projectId);
    if (draft) {
      setGtmClientId(draft.clientId);
      setGtmClientSecret(draft.clientSecret);
      sessionStorage.removeItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    }

    sessionStorage.removeItem("gtm_oauth_pending_result");
    const resumePayload = {
      project_id: projectId,
      refresh_token: parsed.refresh_token,
      client_id: draft?.clientId || gtmClientId.trim() || undefined,
      client_secret: draft?.clientSecret || gtmClientSecret.trim() || undefined,
      gtm_deploy_side: draft?.gtmDeploySide ?? ("client" as const),
    };
    saveGtmOAuthResumeStep2(resumePayload);
    applyGtmOAuthResumeStep2(resumePayload);
    toast({
      title: "Google Consent Completed",
      description:
        "Choose your GTM account, container, and workspace — then save configuration.",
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
    if (step >= 2 && isWebSdk(selectedAnalyticsTool) && aepCredentialsReady) {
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
    aepCredentialsReady,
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
    const rawUser = sessionStorage.getItem("user") ?? localStorage.getItem("user");
    if (!rawUser) {
      setIsDeployLockedForUser(false);
      return;
    }
    try {
      const parsed = JSON.parse(rawUser);
      const role = asString(parsed?.role).toLowerCase();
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
    let next: typeof deployOption = "adobe";
    if (isGtm(tool)) next = "gtm";
    else if (isTealium(tool)) next = "tealium";
    else if (isWebSdk(tool)) next = "websdk";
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
    const projectDomain = project.domain ?? "";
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
        headers: getAuthRequestHeaders(),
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
        let detail = `HTTP ${response.status}`;
        if (typeof data?.detail === "string") {
          detail = data.detail;
        } else if (typeof data?.errors?.[0]?.detail === "string") {
          detail = data.errors[0].detail;
        }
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
    fetchExistingProperties().catch(() => {});
  }, [
    propertyMode,
    step,
    fetchExistingProperties,
    selectedAnalyticsTool,
  ]);

  /** AEP: auto-fetch the selected property's publish environments + Web SDK status. */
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
            headers: getAuthRequestHeaders(),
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
        setAepPropertyDatastreams(parsed.propertyDatastreams);
        setAepWebsdkInstalled(parsed.websdkInstalled);
        setSelectedAepEnvironmentId((prev) =>
          prev && parsed.environments.some((e) => e.id === prev)
            ? prev
            : autoSelectEnvironmentId(parsed.environments)
        );
      } catch (error) {
        console.error("Failed to fetch property AEP setup:", error);
        setAepEnvironments([]);
        setAepPropertyDatastreams([]);
        setAepWebsdkInstalled(false);
        setSelectedAepDatastreamId("");
        setAepSetupError(
          error instanceof Error ? error.message : "Failed to load property setup"
        );
      } finally {
        setAepSetupLoading(false);
      }
    },
    [clientId, organizationId, token]
  );

  /** AEP: list sandbox datastreams for the connect-form dropdown. */
  const fetchAepDatastreams = useCallback(async () => {
    const apiKey = clientId.trim();
    const org = organizationId.trim();
    const accessToken = token?.trim() ?? "";
    const sandbox = aepSandboxName.trim();
    if (!apiKey || !org || !accessToken || !sandbox) {
      setAepDatastreamOptions([]);
      setAepDatastreamsError(null);
      return;
    }
    try {
      setAepDatastreamsLoading(true);
      setAepDatastreamsError(null);
      const data = await listAepDatastreams({
        access_token: accessToken,
        api_key: apiKey,
        ims_org: org,
        sandbox_name: sandbox,
      });
      const parsed = parseAepDatastreamsResponse(data);
      setAepDatastreamOptions(parsed.datastreams);
      const env = aepEnvironments.find((item) => item.id === selectedAepEnvironmentId);
      const propertyBoundId = resolvePropertyDatastreamForEnvironment(
        env,
        aepPropertyDatastreams
      );
      setSelectedAepDatastreamId((prev) =>
        resolveDatastreamForProperty({
          propertyName,
          datastreams: parsed.datastreams,
          propertyBoundId,
          currentSelection:
            prev && parsed.datastreams.some((stream) => stream.id === prev) ? prev : "",
        })
      );
    } catch (error) {
      console.error("Failed to fetch AEP datastreams:", error);
      setAepDatastreamOptions([]);
      setSelectedAepDatastreamId("");
      setAepDatastreamsError(
        error instanceof Error ? error.message : "Failed to load datastreams"
      );
    } finally {
      setAepDatastreamsLoading(false);
    }
  }, [aepSandboxName, clientId, organizationId, token]);

  // AEP: load publish environments when an existing property is picked.
  useEffect(() => {
    if (step !== 2 || !isWebSdk(selectedAnalyticsTool)) return;
    if (propertyMode !== "existing" || !selectedProperty.trim()) return;
    fetchAepPropertySetup(selectedProperty).catch(() => {});
  }, [step, selectedAnalyticsTool, propertyMode, selectedProperty, fetchAepPropertySetup]);

  // AEP: load sandbox datastreams when sandbox name is set.
  useEffect(() => {
    if (step !== 2 || !isWebSdk(selectedAnalyticsTool)) return;
    if (!aepSandboxName.trim()) return;
    fetchAepDatastreams().catch(() => {});
  }, [step, selectedAnalyticsTool, aepSandboxName, fetchAepDatastreams]);

  // Pre-select datastream from property Web SDK config or property name match.
  useEffect(() => {
    if (step !== 2 || !isWebSdk(selectedAnalyticsTool)) return;
    if (!selectedProperty.trim() && propertyMode === "existing") return;
    if (!propertyName.trim()) return;
    if (!aepDatastreamOptions.length) return;
    const env = aepEnvironments.find((e) => e.id === selectedAepEnvironmentId);
    const propertyBoundId = resolvePropertyDatastreamForEnvironment(
      env,
      aepPropertyDatastreams
    );
    setSelectedAepDatastreamId((prev) => {
      const matched = resolveDatastreamForProperty({
        propertyName,
        datastreams: aepDatastreamOptions,
        propertyBoundId,
        currentSelection: prev,
      });
      return matched || prev;
    });
  }, [
    step,
    selectedAnalyticsTool,
    propertyMode,
    selectedProperty,
    propertyName,
    selectedAepEnvironmentId,
    aepEnvironments,
    aepPropertyDatastreams,
    aepDatastreamOptions,
  ]);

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
          headers: getAuthRequestHeaders(),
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
        const list = (data.accounts ?? []) as GtmAccountOption[];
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
          headers: getAuthRequestHeaders(),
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
        const list = (data.containers ?? []) as GtmContainerOption[];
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
          headers: getAuthRequestHeaders(),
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
        const list = (data.containers ?? []) as GtmContainerOption[];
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
      toast(deployLockedToastContent());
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
      sessionStorage.setItem("gtm_oauth_return_project_id", asString(projectId));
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
        headers: getAuthRequestHeaders(),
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
        throw new Error(data.detail ?? "Failed to start Google OAuth consent.");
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

  const advanceTealiumStep1 = async () => {
    const sessionToken = `mock_access_token_${Date.now()}`;
    setToken(sessionToken);
    toast({
      title: "Credentials Entered",
      description: "Tealium iQ credentials entered successfully.",
      variant: "default",
    });
    await handleSaveConfiguration();
  };

  const advanceWebSdkStep1 = async () => {
    const apiKey = clientId.trim();
    const secret = clientSecret.trim();
    const scopes = (scope || defaultScope).trim();
    if (!apiKey || !secret || !scopes) {
      throw new Error("Client ID, Client Secret, and Scope are required.");
    }

    const authResponse = await getAdobeAuthToken({
      ims: ADOBE_IMS_ORIGIN,
      api_key: apiKey,
      client_secret: secret,
      scopes,
    });
    const accessToken = authResponse.access_token?.trim();
    if (!accessToken) {
      throw new Error("Adobe IMS did not return an access token.");
    }
    setToken(accessToken);

    const companiesResponse = await listReactorCompanies({
      access_token: accessToken,
      api_key: apiKey,
    });
    const companies = companiesResponse.companies ?? [];
    setAepCompanyOptions(companies);

    const resolved = resolveReactorOrgAndCompany({
      organizationId: companiesResponse.organization_id ?? "",
      companyId: companiesResponse.company_id ?? "",
      companies,
    });
    setOrganizationId(resolved.organizationId);
    setCompanyId(resolved.companyId);
    setAepCredentialsReady(true);
    setStep(2);
    onSetupPhaseChange?.("configuration");
    toast({
      title: "Credentials verified",
      description: "Adobe access token generated. Continue with Launch setup.",
      variant: "default",
    });
  };

  const advanceAppIntegrationsStep1 = async () => {
    if (!integrationConnected) {
      throw new Error(
        `${platformGateLabel} is not connected. Open Configuration → App Integrations first.`
      );
    }
    const sessionToken = `app_integrations_${Date.now()}`;
    setToken(sessionToken);
    toast({
      title: "Using App Integrations",
      description: `${platformGateLabel} credentials will be loaded from Configuration.`,
      variant: "default",
    });
    await handleSaveConfiguration();
    onSetupPhaseChange?.("saved");
  };

  const handleNextStep = async () => {
    if (isDeployLockedForUser) {
      toast(deployLockedToastContent());
      return;
    }

    if (step !== 1) return;

    setIsSubmitting(true);
    try {
      if (isTealium(selectedAnalyticsTool)) {
        await advanceTealiumStep1();
        return;
      }
      if (isWebSdk(selectedAnalyticsTool)) {
        await advanceWebSdkStep1();
        return;
      }
      await advanceAppIntegrationsStep1();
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
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      // Store all form data in session storage without making API calls
      const autotagSessionData = {
        // Project data
        project_id: projectId,
        project_name: project?.name ?? `Project ${projectId}`,
        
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
      sessionStorage.setItem('autotag_access_token', token ?? '');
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
    const v = (aepSandboxName ?? "").trim();
    if (v) {
      sessionStorage.setItem("autotag_aep_sandbox_name", v);
      console.log(" AEP sandbox name saved to session:", v);
    }
  };

  // Helper function to build auto tag schema details
  const buildTealiumSchemaDetails = (projectMetadata: Record<string, unknown>) => ({
    ...projectMetadata,
    username,
    key,
    access_token: token,
  });

  const buildGtmSchemaDetails = (projectMetadata: Record<string, unknown>) => ({
    ...projectMetadata,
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
  });

  const buildAdobeSchemaDetails = (projectMetadata: Record<string, unknown>) => {
    const websdk = isWebSdk(selectedAnalyticsTool);
    return {
      ...projectMetadata,
      property_mode: propertyMode,
      selected_existing_property:
        propertyMode === "existing" ? selectedProperty : "",
      property_name: propertyName,
      property_id:
        propertyMode === "existing" && selectedProperty.trim()
          ? selectedProperty.trim()
          : "",
      domain,
      report_suite_dev: websdk ? "" : reportSuiteName1,
      report_suite_staging: websdk ? "" : reportSuiteName2,
      report_suite_prod: websdk ? "" : reportSuiteName3,
      launch_embed_environment: websdk ? "" : launchEmbedEnvironment,
      client_id: clientId.trim(),
      client_secret: clientSecret.trim(),
      scope: scope.trim(),
      scopes: scope.trim(),
      ims: ADOBE_IMS_ORIGIN,
      access_token: token?.trim() ?? "",
      organization_id: organizationId.trim(),
      company_id: companyId.trim(),
      x_sandbox_name: websdk ? aepSandboxName.trim() : "",
      aep_schema_id: websdk ? storedAepSchemaId.trim() : "",
      aep_schema_version: websdk ? storedAepSchemaVersion.trim() : "",
      aep_schema_title: "",
      aep_dataset_id: websdk ? storedAepDatasetId.trim() : "",
      aep_tenant: websdk ? aepTenantId.trim() : "",
      publish_environment_id: websdk ? selectedAepEnvironmentId.trim() : "",
      datastream_id: websdk ? selectedAepDatastreamId.trim() : "",
    };
  };

  const buildAutoTagSchemaDetails = () => {
    const projectMetadata = {
      project_id: projectId,
      project_name: project?.name ?? `Project ${projectId}`,
      created_at: new Date().toISOString(),
    };
    if (isTealium(selectedAnalyticsTool)) {
      return buildTealiumSchemaDetails(projectMetadata);
    }
    if (isGtm(selectedAnalyticsTool)) {
      return buildGtmSchemaDetails(projectMetadata);
    }
    return buildAdobeSchemaDetails(projectMetadata);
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
      throw new Error(errorData.detail ?? errorData.message ?? `HTTP ${response.status}: ${response.statusText}`);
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
        // /configure and /gtm/configure are admin-only under the approval
        // gate — the app JWT must ride along.
        headers: getAuthRequestHeaders(),
        body: JSON.stringify(payload),
      });
      
      const result = await processApiResponse(response);
      console.log(' Configuration saved:', result);
      
      // Merge AEP cloud ids returned by Save Configuration (schema + dataset provisioning).
      const savedSchemaDetails = mergeAepProvisioningIntoSchema(
        autoTagSchemaDetails,
        result
      );
      
      // Store session data and update state
      storeSuccessSessionData(savedSchemaDetails, result.id);
      if (result?.aep_provisioning?.schema_id) {
        setStoredAepSchemaId(asString(result.aep_provisioning.schema_id));
        setStoredAepSchemaVersion(String(result.aep_provisioning.schema_version ?? "1.0"));
      }
      if (result?.aep_provisioning?.dataset_id) {
        setStoredAepDatasetId(asString(result.aep_provisioning.dataset_id));
      }
      
      const gtmConnectivityMessage = isGtm(selectedAnalyticsTool) && result?.connectivity
        ? ` ${result.connectivity.credentials_details || result.connectivity.details}`
        : "";

      toast({
        title: "Configuration Saved",
        description: `Configuration has been saved to the database successfully.${gtmConnectivityMessage}`,
        variant: "default",
      });

      const linkPrompt = buildAepDatastreamLinkPrompt({
        deployOption,
        result,
        savedSchemaDetails,
        selectedDatastreamId: selectedAepDatastreamId,
        projectName: String(project?.name ?? "Project"),
      });
      if (linkPrompt?.autoBound) {
        toast({
          title: "Credentials saved successfully",
        });
      } else if (linkPrompt) {
        window.setTimeout(() => {
          setAepDatastreamLinkPrompt(linkPrompt);
        }, 150);
        toast({
          title: "Link datastream in Adobe",
          description: `Set Event Dataset to “${linkPrompt.datasetName}”.`,
          duration: 15000,
        });
      }
      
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

  const step1ContinueDisabled = (() => {
    if (isWebSdk(selectedAnalyticsTool)) {
      return (
        !clientId.trim() ||
        !clientSecret.trim() ||
        !(scope || defaultScope).trim()
      );
    }
    return !integrationConnected || platformStatusLoading;
  })();

  const step1ContinueLabel = (() => {
    if (isSubmitting) return "Verifying…";
    if (isWebSdk(selectedAnalyticsTool)) return "Next";
    return "Save with App Integrations";
  })();

  const usingExistingProperty =
    propertyMode === "existing" && Boolean(selectedProperty.trim());
  const aepMissing = isWebSdk(selectedAnalyticsTool)
    ? aepMissingRequiredFields({
        sandboxName: aepSandboxName,
        usingExistingProperty,
        environmentId: selectedAepEnvironmentId,
        datastreamId: selectedAepDatastreamId,
      })
    : [];
  const step2SaveDisabled =
    isDeployLockedForUser ||
    isSavingConfig ||
    aepMissing.length > 0 ||
    (isGtm(selectedAnalyticsTool)
      ? isGtmStep2SaveDisabled({
          accountId: gtmAccountId,
          containerId: gtmContainerId,
          containerName: gtmContainerName,
          workspaceId: gtmWorkspaceId,
          workspaceName: gtmWorkspaceName,
          deployType: gtmDeployType,
          webContainerPublicId: gtmWebContainerPublicId,
          measurementId: gtmMeasurementId,
        })
      : isAdobeStep2SaveDisabled({
          propertyMode,
          selectedProperty,
          propertyName,
          domain,
          isWebSdk: isWebSdk(selectedAnalyticsTool),
          reportSuiteDev: reportSuiteName1,
          reportSuiteStaging: reportSuiteName2,
          reportSuiteProd: reportSuiteName3,
          organizationId,
          companyId,
        }));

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
                  {isViewerRole(getStoredUserRole()) ? (
                    <p className="m-0">
                      Viewers have read-only access — platform connections and deploys
                      are managed by admins.
                    </p>
                  ) : (
                    <>
                      <p className="m-0">
                        Platform connections are managed by admins.
                      </p>
                      <p className="m-0">
                        Use Request Auto Heal on the audit page — an admin connects,
                        approves and runs it.
                      </p>
                    </>
                  )}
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

          {isWebSdk(selectedAnalyticsTool) && (
            <AepConfigureWizard
              projectId={projectId}
              project={project}
              connectOnly={connectOnly}
              initialSchema={loadedAepSchema}
              onConfigurationSaved={() => {
                setConfigSaved(true);
                onConfigurationSaved?.();
              }}
              onSetupPhaseChange={onSetupPhaseChange}
            />
          )}
          {!isWebSdk(selectedAnalyticsTool) && isGtmDeployOption && (
            <GtmConfigureWizard
              projectId={projectId}
              project={project}
              connectOnly={connectOnly}
              initialSchema={loadedAepSchema}
              oauthAuditReturnUrl={oauthAuditReturnUrl}
              onConfigurationSaved={() => {
                setConfigSaved(true);
                onConfigurationSaved?.();
              }}
              onSetupPhaseChange={onSetupPhaseChange}
            />
          )}
          {!isWebSdk(selectedAnalyticsTool) &&
            !isGtmDeployOption &&
            deployOption === "adobe" && (
            <LaunchConfigureWizard
              projectId={projectId}
              project={project}
              connectOnly={connectOnly}
              initialSchema={loadedAepSchema}
              onConfigurationSaved={() => {
                setConfigSaved(true);
                onConfigurationSaved?.();
              }}
              onSetupPhaseChange={onSetupPhaseChange}
            />
          )}
          {!isWebSdk(selectedAnalyticsTool) &&
            !isGtmDeployOption &&
            deployOption !== "adobe" && (
            <>
          {/* Step 1: Credentials */}
          {step === 1 && (
            <Card>
              <CardHeader>
                <CardTitle>
                  {credentialsCardCopy(selectedAnalyticsTool, platformGateLabel).title}
                </CardTitle>
                <CardDescription>
                  {credentialsCardCopy(selectedAnalyticsTool, platformGateLabel).description}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isWebSdk(selectedAnalyticsTool) ? (
                  <>
                    <div className="space-y-2">
                      <Label htmlFor="clientId">Client ID</Label>
                      <Input
                        id="clientId"
                        name="clientId"
                        placeholder="Enter your Adobe Client ID"
                        value={clientId}
                        onChange={(e) => setClientId(e.target.value)}
                        onBlur={handleClientIdBlur}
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
                        onBlur={handleClientSecretBlur}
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
                        onBlur={handleScopeBlur}
                        required
                      />
                    </div>
                  </>
                ) : null}
                {!isWebSdk(selectedAnalyticsTool) && !isTealium(selectedAnalyticsTool) ? (
                  <>
                    <IntegrationRequiredGate
                      platformLabel={platformGateLabel}
                      connected={integrationConnected}
                      loading={platformStatusLoading}
                    />
                    <div className="rounded-lg border border-dashed border-border bg-muted/20 px-4 py-5 text-sm text-muted-foreground">
                      {integrationConnected
                        ? `Credential entry has moved to Configuration → App Integrations. Click Save to link this project to the shared ${platformGateLabel} connection.`
                        : `Connect ${platformGateLabel} under Configuration → App Integrations first. OAuth and credential forms are no longer collected in this wizard.`}
                    </div>
                  </>
                ) : null}
                {!isWebSdk(selectedAnalyticsTool) && isTealium(selectedAnalyticsTool) ? (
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
                ) : null}
              </CardContent>
            </Card>
          )}

          {/* Step 2: Tag Configuration - Hidden only for Tealium */}
          {step === 2 && !isTealium(selectedAnalyticsTool) && (
            <Card>
              <CardHeader>
                <CardTitle>
                  {tagConfigCardCopy(selectedAnalyticsTool, gtmDeployType).title}
                </CardTitle>
                <CardDescription>
                  {tagConfigCardCopy(selectedAnalyticsTool, gtmDeployType).description}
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
                          value={gtmAccountId ?? undefined}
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
                              placeholder={selectLoadingPlaceholder({
                                loading: gtmAccountsLoading,
                                loadingLabel: "Loading accounts…",
                                empty: gtmAccountOptions.length === 0,
                                emptyLabel: "No accounts (check OAuth)",
                                readyLabel: "Select account name",
                              })}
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
                          value={gtmContainerId ?? undefined}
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
                              placeholder={selectLoadingPlaceholder({
                                blocked: !gtmAccountId.trim(),
                                blockedLabel: "Select an account first",
                                loading: gtmContainersLoading,
                                loadingLabel: "Loading containers…",
                                empty: gtmContainerOptions.length === 0,
                                emptyLabel: "No containers in this account",
                                readyLabel: "Select container",
                              })}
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
                            value={gtmWebContainerPublicId ?? undefined}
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
                                placeholder={selectLoadingPlaceholder({
                                  blocked: !gtmAccountId.trim(),
                                  blockedLabel: "Select a GTM account first",
                                  loading: gtmWebContainersLoading,
                                  loadingLabel: "Loading web containers…",
                                  empty:
                                    gtmWebContainerOptions.filter((c) => c.public_id)
                                      .length === 0,
                                  emptyLabel:
                                    "No web containers with a public ID in this account",
                                  readyLabel: "Select web container (GTM-XXXXX)",
                                })}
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
                        const d = project.domain ?? "";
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
                      const trimmedDomain = row?.domains?.[0]?.trim()
                      const d = trimmedDomain
                        ? trimmedDomain
                        : extractDomainFromPropertyString(name);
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
                    onFetchProperties={() => fetchExistingProperties().catch(() => {})}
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
                        readOnly={aepCredentialsReady}
                        className={aepCredentialsReady ? "bg-muted/40" : undefined}
                        required
                        onBlur={handleOrganizationIdBlur}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="companyId">Company ID</Label>
                      {aepCompanyOptions.length > 1 ? (
                        <Select
                          value={companyId ?? undefined}
                          onValueChange={(id) => {
                            setCompanyId(id);
                            const match = aepCompanyOptions.find((c) => c.id === id);
                            if (match?.org_id) setOrganizationId(match.org_id);
                          }}
                        >
                          <SelectTrigger id="companyId" className="w-full">
                            <SelectValue placeholder="Select company" />
                          </SelectTrigger>
                          <SelectContent>
                            {aepCompanyOptions.map((company) => (
                              <SelectItem key={company.id} value={company.id}>
                                {company.name} ({company.id})
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      ) : (
                        <Input
                          id="companyId"
                          name="companyId"
                          placeholder="Enter your Adobe Company ID"
                          value={companyId}
                          onChange={(e) => setCompanyId(e.target.value)}
                          readOnly={aepCredentialsReady}
                          className={aepCredentialsReady ? "bg-muted/40" : undefined}
                          required
                          onBlur={handleCompanyIdBlur}
                        />
                      )}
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
                            const d = project.domain ?? "";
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
                          value={selectedProperty ?? undefined}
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
                            if (open) fetchExistingProperties().catch(() => {});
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
                      {" "}The Web Events XDM schema is created automatically when you save configuration.
                    </p>
                  </div>
                )}

                {!isGtm(selectedAnalyticsTool) &&
                  isWebSdk(selectedAnalyticsTool) &&
                  propertyMode === "existing" &&
                  selectedProperty.trim() && (
                    <>
                      <div className="space-y-2 w-full min-w-0">
                        <FormFieldLabel htmlFor="aepEnvironment" required>
                          Publish environment
                        </FormFieldLabel>
                        <Select
                          value={selectedAepEnvironmentId ?? undefined}
                          onValueChange={setSelectedAepEnvironmentId}
                          onOpenChange={(open) => {
                            if (open) fetchAepPropertySetup(selectedProperty).catch(() => {});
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
                    </>
                  )}

                {!isGtm(selectedAnalyticsTool) && isWebSdk(selectedAnalyticsTool) && (
                  <div className="space-y-2">
                    <FormFieldLabel htmlFor="aepDatastream" required>
                      Datastream
                    </FormFieldLabel>
                    <Select
                      value={selectedAepDatastreamId ?? undefined}
                      onValueChange={setSelectedAepDatastreamId}
                      onOpenChange={(open) => {
                        if (open) fetchAepDatastreams().catch(() => {});
                      }}
                      disabled={
                        aepDatastreamsLoading ||
                        !aepSandboxName.trim() ||
                        !organizationId.trim()
                      }
                    >
                      <SelectTrigger id="aepDatastream" className="w-full">
                        <SelectValue
                          placeholder={selectLoadingPlaceholder({
                            blocked: !aepSandboxName.trim(),
                            blockedLabel: "Enter AEP Sandbox Name first",
                            loading: aepDatastreamsLoading,
                            loadingLabel: "Loading datastreams…",
                            empty: aepDatastreamOptions.length === 0,
                            emptyLabel: "No datastreams in this sandbox",
                            readyLabel: "Select datastream",
                          })}
                        />
                      </SelectTrigger>
                      <SelectContent className="max-h-[min(400px,70vh)]">
                        {selectedAepDatastreamId &&
                          !aepDatastreamOptions.some(
                            (d) => d.id === selectedAepDatastreamId
                          ) && (
                            <SelectItem value={selectedAepDatastreamId}>
                              {selectedAepDatastreamId} (saved)
                            </SelectItem>
                          )}
                        {aepDatastreamOptions.map((ds) => (
                          <SelectItem key={ds.id} value={ds.id}>
                            {datastreamOptionLabel(ds)}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    {aepDatastreamsError ? (
                      <p className="text-sm text-red-600">{aepDatastreamsError}</p>
                    ) : null}
                    <p className="text-sm text-muted-foreground">
                      Loaded from your AEP sandbox. Select the datastream that matches
                      your site&apos;s Web SDK configuration for the publish environment above.
                    </p>
                  </div>
                )}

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
              {step === 1 && isTealium(selectedAnalyticsTool) && (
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
                    {saveConfigButtonLabel(isSavingConfig, configSaved)}
                    <Database className="w-4 h-4 ml-2" />
                  </Button>
              )}
              {step === 1 && !isTealium(selectedAnalyticsTool) && (
                  <Button 
                    type="button" 
                    onClick={handleNextStep}
                    disabled={
                      isDeployLockedForUser ||
                      isSubmitting ||
                      step1ContinueDisabled
                    }
                  >
                    {step1ContinueLabel}
                    <ArrowRight className="w-4 h-4 ml-2" />
                  </Button>
              )}
              {step !== 1 && (
                // Step 2: Shown for Adobe/GTM (Tealium skips this)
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
                      disabled={step2SaveDisabled}
                    >
                      {saveConfigButtonLabel(
                        isSavingConfig,
                        configSaved && !connectOnly
                      )}
                      <Database className="w-4 h-4 ml-2" />
                    </Button>
                </div>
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

            </>
          )}

        </form>
      )}
      </div>
      
      {/* Floating Step 2 Tip Card - Hidden for Tealium, AEP, and GTM wizards */}
      {!isTealium(selectedAnalyticsTool) && !isWebSdk(selectedAnalyticsTool) && !isGtmDeployOption && (
        <TipCard
          id="autotag-step-2-integration"
          title="Step 2: Set up integration & tagging"
          position="floating"
          showDontShowAgain={true}
        >
          Connect your analytics platform and configure tag properties for this website. You'll only need to do this once, as this setup is a one-time task. The setup happens once, but you're free to make updates later from the Settings menu.
        </TipCard>
      )}

      <AlertDialog
        open={Boolean(aepDatastreamLinkPrompt)}
        onOpenChange={(open) => {
          if (!open) setAepDatastreamLinkPrompt(null);
        }}
      >
        <AlertDialogPortal>
          <AlertDialogOverlay className="z-[200]" />
          <AlertDialogPrimitive.Content
            className={cn(
              "fixed left-[50%] top-[50%] z-[200] grid w-full max-w-md translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%] sm:rounded-lg"
            )}
          >
            <AlertDialogHeader>
              <AlertDialogTitle>Link this datastream with your dataset</AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="space-y-3 text-sm text-muted-foreground">
                  <p>
                    In Adobe Experience Platform, open your datastream and under{" "}
                    <span className="font-medium text-foreground">Adobe Experience Platform</span>,
                    set <span className="font-medium text-foreground">Event Dataset</span> to:
                  </p>
                  <div className="rounded-md border bg-muted/40 px-3 py-2 text-foreground">
                    <p className="font-semibold">{aepDatastreamLinkPrompt?.datasetName}</p>
                    <p className="mt-1 text-xs text-muted-foreground break-all">
                      Datastream: {aepDatastreamLinkPrompt?.datastreamId}
                    </p>
                  </div>
                  <p>
                    Turn on <span className="font-medium text-foreground">Primary</span> for that
                    dataset, then click <span className="font-medium text-foreground">Save</span> in
                    Adobe.
                  </p>
                  <p className="text-xs">
                    Automatic linking did not complete for this datastream, so this one-time
                    manual step is needed. Saving the configuration again will retry it.
                  </p>
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogAction onClick={() => setAepDatastreamLinkPrompt(null)}>
                Got it
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogPrimitive.Content>
        </AlertDialogPortal>
      </AlertDialog>
    </div>
  );
}
