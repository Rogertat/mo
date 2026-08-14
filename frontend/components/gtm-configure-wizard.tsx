"use client";

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Project } from "@/app/actions";
import { asString, firstString } from "@/lib/as-string"

function listHasContainerId(
  list: ReadonlyArray<{ container_id: string }>,
  id: string
): boolean {
  return list.some((c) => c.container_id === id)
}

function listHasPublicId(
  list: ReadonlyArray<{ public_id?: string | null }>,
  id: string
): boolean {
  return list.some((c) => c.public_id === id)
}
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
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ArrowRight, Database } from "lucide-react";
import { toast } from "@/components/ui/use-toast";
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config";
import {
  GtmConfigureWizardStepper,
  type GtmWizardStep,
} from "@/components/ui/gtm-configure-wizard-stepper";
import {
  autoSelectAccountId,
  autoSelectContainerId,
  autoSelectWorkspaceId,
  containerOptionLabel,
  parseGtmAccountsResponse,
  parseGtmContainersResponse,
  parseGtmWorkspacesResponse,
  workspaceOptionLabel,
  type GtmAccountOption,
  type GtmContainerOption,
  type GtmWorkspaceOption,
} from "@/lib/gtm-connect-options";
import {
  clearGtmOAuthResumeStep2,
  peekGtmOAuthResumeStep2,
  saveGtmOAuthResumeStep2,
  storeGtmOAuthAuditReturnUrl,
} from "@/lib/audit-gtm-connection";

const GTM_OAUTH_DRAFT_CREDS_KEY = "gtm_oauth_draft_creds";
const GTM_OAUTH_RETURN_INTEGRATION_KEY = "gtm_oauth_return_integration";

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

function normalizeInitialSchema(raw: Record<string, unknown> | null | undefined) {
  if (!raw) return {};
  const pick = (...keys: string[]) => {
    for (const key of keys) {
      const value = raw[key];
      if (value != null && asString(value)) return asString(value);
    }
    return "";
  };
  return {
    client_id: pick("gtm_client_id", "clientId", "client_id"),
    client_secret: pick("gtm_client_secret", "clientSecret", "client_secret"),
    refresh_token: pick("gtm_refresh_token", "refreshToken", "refresh_token"),
    account_id: pick("gtm_account_id", "accountId", "account_id"),
    container_id: pick("gtm_container_id", "containerId", "container_id"),
    container_name: pick("gtm_container_name", "containerName", "container_name"),
    workspace_id: pick("gtm_workspace_id", "workspaceId", "workspace_id"),
    workspace_name: pick("gtm_workspace_name", "workspaceName", "workspace_name"),
    measurement_id: pick("gtm_measurement_id", "measurementId", "measurement_id"),
    deploy_type: pick("gtm_deploy_type", "deployType", "deploy_type") ?? "client",
    web_container_public_id: pick(
      "gtm_web_container_public_id",
      "webContainerPublicId",
      "web_container_public_id"
    ),
    server_tagging_url: pick(
      "gtm_server_tagging_url",
      "serverTaggingUrl",
      "server_tagging_url"
    ),
  };
}

function resolveInitialStep(restored: ReturnType<typeof normalizeInitialSchema>): GtmWizardStep {
  if (
    restored.client_id &&
    restored.refresh_token &&
    restored.account_id &&
    restored.measurement_id &&
    (restored.container_id || restored.container_name) &&
    (restored.workspace_id || restored.workspace_name)
  ) {
    return 6;
  }
  if (restored.refresh_token) return 2;
  return 1;
}

function readOAuthPendingRefreshToken(projectId?: number, integrationMode = false): string {
  if (typeof window === "undefined") return "";
  try {
    if (projectId) {
      const resume = peekGtmOAuthResumeStep2(projectId);
      if (resume?.refresh_token) return resume.refresh_token;
    }
    return readPendingResultRefreshToken(projectId, integrationMode);
  } catch {
    /* ignore */
  }
  return "";
}

function readPendingResultRefreshToken(
  projectId: number | undefined,
  integrationMode: boolean
): string {
  const raw = sessionStorage.getItem("gtm_oauth_pending_result");
  if (!raw) return "";
  const parsed = JSON.parse(raw) as {
    project_id?: number;
    integration?: boolean;
    refresh_token?: string;
  };
  if (integrationMode && parsed.integration && parsed.refresh_token) {
    return parsed.refresh_token;
  }
  if (projectId && Number(parsed.project_id) === projectId && parsed.refresh_token) {
    return parsed.refresh_token;
  }
  return "";
}

function toastRequired(title: string, description: string): void {
  toast({ title, description, variant: "destructive" });
}

function apiErrorMessage(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" ? detail : fallback;
}

type GtmCredsBody = {
  client_id: string;
  client_secret: string;
  refresh_token: string;
};

async function resolveGtmContainerStep(input: {
  credsBody: GtmCredsBody;
  accountId: string;
  containerName: string;
  deployType: "client" | "server";
  serverTaggingUrl: string;
  setContainerId: (id: string) => void;
  setContainerName: (name: string) => void;
  setContainerMode: (mode: "existing" | "new") => void;
  setStep: (step: GtmWizardStep) => void;
  setIsBusy: (busy: boolean) => void;
}): Promise<void> {
  const {
    credsBody,
    accountId,
    containerName,
    deployType,
    serverTaggingUrl,
    setContainerId,
    setContainerName,
    setContainerMode,
    setStep,
    setIsBusy,
  } = input;
  if (!containerName.trim()) {
    toastRequired("Container name required", "Enter a container name to create or reuse.");
    return;
  }
  setIsBusy(true);
  try {
    const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/resolve-container`, {
      method: "POST",
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        ...credsBody,
        account_id: accountId.trim(),
        container_name: containerName.trim(),
        deploy_type: deployType,
        tagging_server_url: deployType === "server" ? serverTaggingUrl.trim() : "",
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(apiErrorMessage(data, "Failed to create or reuse container"));
    }
    const resolvedId = asString(data.container_id);
    if (!resolvedId) throw new Error("Container resolved but container_id is missing");
    setContainerId(resolvedId);
    if (data.name) setContainerName(asString(data.name));
    setContainerMode("existing");
    toast({
      title: data.created ? "Container created" : "Container ready",
      description: data.created
        ? `Created container "${data.name || containerName}" (${resolvedId}).`
        : `Using existing container "${data.name || containerName}" (${resolvedId}).`,
    });
    setStep(4);
  } catch (error) {
    toast({
      title: "Container setup failed",
      description: error instanceof Error ? error.message : "Could not create container",
      variant: "destructive",
    });
  } finally {
    setIsBusy(false);
  }
}

async function resolveGtmWorkspaceStep(input: {
  credsBody: GtmCredsBody;
  accountId: string;
  containerId: string;
  workspaceName: string;
  setWorkspaceId: (id: string) => void;
  setWorkspaceName: (name: string) => void;
  setWorkspaceMode: (mode: "existing" | "new") => void;
  setStep: (step: GtmWizardStep) => void;
  setIsBusy: (busy: boolean) => void;
}): Promise<void> {
  const {
    credsBody,
    accountId,
    containerId,
    workspaceName,
    setWorkspaceId,
    setWorkspaceName,
    setWorkspaceMode,
    setStep,
    setIsBusy,
  } = input;
  if (!workspaceName.trim()) {
    toastRequired("Workspace name required", "Enter a workspace name to create or reuse.");
    return;
  }
  if (!containerId.trim()) {
    toastRequired(
      "Container required",
      "Select or create a GTM container before creating a workspace."
    );
    return;
  }
  setIsBusy(true);
  try {
    const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/resolve-workspace`, {
      method: "POST",
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        ...credsBody,
        account_id: accountId.trim(),
        container_id: containerId.trim(),
        workspace_name: workspaceName.trim(),
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(apiErrorMessage(data, "Failed to create or reuse workspace"));
    }
    const resolvedId = asString(data.workspace_id);
    if (!resolvedId) throw new Error("Workspace resolved but workspace_id is missing");
    setWorkspaceId(resolvedId);
    if (data.name) setWorkspaceName(asString(data.name));
    setWorkspaceMode("existing");
    toast({
      title: data.created ? "Workspace created" : "Workspace ready",
      description: data.created
        ? `Created workspace "${data.name || workspaceName}" (${resolvedId}).`
        : `Using existing workspace "${data.name || workspaceName}" (${resolvedId}).`,
    });
    setStep(5);
  } catch (error) {
    toast({
      title: "Workspace setup failed",
      description: error instanceof Error ? error.message : "Could not create workspace",
      variant: "destructive",
    });
  } finally {
    setIsBusy(false);
  }
}

async function saveGtmIntegrationConfig(input: {
  onIntegrationConnect?: (credentials: Record<string, string>) => Promise<void>;
  clientId: string;
  clientSecret: string;
  refreshToken: string;
  accountId: string;
  containerId: string;
  containerName: string;
  workspaceId: string;
  workspaceName: string;
  measurementId: string;
  deployType: "client" | "server";
  webContainerPublicId: string;
  serverTaggingUrl: string;
  setConfigSaved: (saved: boolean) => void;
}): Promise<void> {
  if (!input.onIntegrationConnect) {
    throw new Error("Integration connect handler is not configured.");
  }
  await input.onIntegrationConnect({
    clientId: input.clientId.trim(),
    clientSecret: input.clientSecret.trim(),
    refreshToken: input.refreshToken.trim(),
    accountId: input.accountId.trim(),
    containerId: input.containerId.trim(),
    containerName: input.containerName.trim(),
    workspaceId: input.workspaceId.trim(),
    workspaceName: input.workspaceName.trim(),
    measurementId: input.measurementId.trim(),
    deployType: input.deployType,
    webContainerPublicId:
      input.deployType === "server" ? input.webContainerPublicId.trim() : "",
    serverTaggingUrl: input.deployType === "server" ? input.serverTaggingUrl.trim() : "",
  });
  input.setConfigSaved(true);
  clearGtmOAuthResumeStep2();
  toast({
    title: "GTM connected",
    description: "Google Tag Manager configuration saved to App Integrations.",
  });
}

async function saveGtmProjectConfig(input: {
  projectId: number;
  schemaDetails: Record<string, unknown>;
  refreshToken: string;
  clientId: string;
  clientSecret: string;
  deployType: "client" | "server";
  setConfigSaved: (saved: boolean) => void;
  onConfigurationSaved?: () => void;
}): Promise<void> {
  const projectDetailsStr = sessionStorage.getItem("project_complete_details");
  const projectDetails = projectDetailsStr ? JSON.parse(projectDetailsStr) : {};
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/configure`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: input.projectId,
      auto_tag_schema_details: input.schemaDetails,
      auto_tag_project_details: projectDetails,
    }),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(apiErrorMessage(result, "Failed to save configuration"));
  }
  if (input.refreshToken) {
    saveGtmOAuthResumeStep2({
      project_id: input.projectId,
      refresh_token: input.refreshToken,
      client_id: input.clientId.trim(),
      client_secret: input.clientSecret.trim(),
      gtm_deploy_side: input.deployType,
    });
  }
  input.setConfigSaved(true);
  clearGtmOAuthResumeStep2();
  input.onConfigurationSaved?.();
  const connectivityMessage =
    result?.connectivity?.credentials_details ?? result?.connectivity?.details;
  toast({
    title: "Configuration saved",
    description: connectivityMessage
      ? `GTM configuration saved. ${connectivityMessage}`
      : "GTM configuration is ready for Auto Heal. Deployment uses this saved config later.",
  });
}

const GTM_STEP_TITLES: Record<GtmWizardStep, string> = {
  1: "GTM Credentials",
  2: "GTM Account",
  3: "GTM Container",
  4: "GTM Workspace",
  5: "Deploy Configuration",
  6: "Review & Save",
};

function gtmStepDescription(
  step: GtmWizardStep,
  deployType: "client" | "server",
  integrationMode: boolean
): string {
  if (step === 1) {
    return "Enter your Google OAuth client credentials, then connect with Google. Configuration verifies access only — nothing is deployed until Auto Heal.";
  }
  if (step === 2) {
    return "Select the Tag Manager account that owns your containers. Loaded automatically after OAuth.";
  }
  if (step === 3) {
    return "Choose an existing container or provide a name to create or reuse one when you click Next.";
  }
  if (step === 4) {
    return "Choose an existing workspace or provide a name to create or reuse one when you click Next.";
  }
  if (step === 5) {
    return deployType === "server"
      ? "Server-side GTM needs a GA4 measurement ID, an allowed web container, and optionally a tagging server URL."
      : "Client-side GTM needs your GA4 measurement ID for event tags created during Auto Heal.";
  }
  return integrationMode
    ? "Confirm your selections. Saving stores credentials in App Integrations for all projects."
    : "Confirm your selections. Save validates GTM access, provisions missing resources, and stores configuration for future Auto Heal runs.";
}

function readOAuthDraftCreds(projectId?: number, integrationMode = false) {
  if (typeof window === "undefined") return { clientId: "", clientSecret: "" };
  try {
    const raw = sessionStorage.getItem(GTM_OAUTH_DRAFT_CREDS_KEY);
    if (!raw) return { clientId: "", clientSecret: "" };
    const draft = JSON.parse(raw) as {
      project_id?: number;
      integration?: boolean;
      client_id?: string;
      client_secret?: string;
    };
    const matchesProject = projectId && draft.project_id === projectId;
    const matchesIntegration = integrationMode && draft.integration;
    if (!matchesProject && !matchesIntegration) return { clientId: "", clientSecret: "" };
    return {
      clientId: asString(draft.client_id),
      clientSecret: asString(draft.client_secret),
    };
  } catch {
    return { clientId: "", clientSecret: "" };
  }
}

export type GtmConfigureWizardProps = Readonly<{
  projectId?: number;
  project?: Project | null;
  connectOnly?: boolean;
  saveMode?: "project" | "integration";
  initialSchema?: Record<string, unknown> | null;
  isConnected?: boolean;
  oauthAuditReturnUrl?: string;
  onConfigurationSaved?: () => void;
  onIntegrationConnect?: (credentials: Record<string, string>) => Promise<void>;
  onDisconnect?: () => Promise<void>;
  onSetupPhaseChange?: (phase: "credentials" | "configuration" | "saved") => void;
}>;

export function GtmConfigureWizard({
  projectId,
  project = null,
  connectOnly = false,
  saveMode = "project",
  initialSchema,
  isConnected = false,
  oauthAuditReturnUrl,
  onConfigurationSaved,
  onIntegrationConnect,
  onDisconnect,
  onSetupPhaseChange,
}: GtmConfigureWizardProps) {
  const integrationMode = saveMode === "integration";
  const restored = normalizeInitialSchema(initialSchema);
  const oauthRefresh = readOAuthPendingRefreshToken(projectId, integrationMode);
  const oauthDraft = readOAuthDraftCreds(projectId, integrationMode);

  const [step, setStep] = useState<GtmWizardStep>(() => {
    if (oauthRefresh) return 2;
    return resolveInitialStep(restored);
  });
  const [isBusy, setIsBusy] = useState(false);
  const [configSaved, setConfigSaved] = useState(false);

  const [clientId, setClientId] = useState(
    firstString(restored.client_id, oauthDraft.clientId)
  );
  const [clientSecret, setClientSecret] = useState(
    firstString(restored.client_secret, oauthDraft.clientSecret)
  );
  const [refreshToken, setRefreshToken] = useState(
    firstString(restored.refresh_token, oauthRefresh)
  );

  const [accountId, setAccountId] = useState(asString(restored.account_id));
  const [accountOptions, setAccountOptions] = useState<GtmAccountOption[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(false);
  const [accountsError, setAccountsError] = useState<string | null>(null);

  const [containerMode, setContainerMode] = useState<"existing" | "new">(
    restored.container_name && !restored.container_id ? "new" : "existing"
  );
  const [containerId, setContainerId] = useState(asString(restored.container_id));
  const [containerName, setContainerName] = useState(asString(restored.container_name));
  const [containerOptions, setContainerOptions] = useState<GtmContainerOption[]>([]);
  const [containersLoading, setContainersLoading] = useState(false);

  const [workspaceMode, setWorkspaceMode] = useState<"existing" | "new">(
    restored.workspace_name && !restored.workspace_id ? "new" : "existing"
  );
  const [workspaceId, setWorkspaceId] = useState(asString(restored.workspace_id));
  const [workspaceName, setWorkspaceName] = useState(asString(restored.workspace_name));
  const [workspaceOptions, setWorkspaceOptions] = useState<GtmWorkspaceOption[]>([]);
  const [workspacesLoading, setWorkspacesLoading] = useState(false);

  const [deployType, setDeployType] = useState<"client" | "server">(
    restored.deploy_type === "server" ? "server" : "client"
  );
  const [measurementId, setMeasurementId] = useState(asString(restored.measurement_id));
  const [webContainerPublicId, setWebContainerPublicId] = useState(
    asString(restored.web_container_public_id)
  );
  const [serverTaggingUrl, setServerTaggingUrl] = useState(
    asString(restored.server_tagging_url)
  );
  const [webContainerOptions, setWebContainerOptions] = useState<GtmContainerOption[]>([]);
  const [webContainersLoading, setWebContainersLoading] = useState(false);

  const credsBody = useMemo(
    () => ({
      client_id: clientId.trim(),
      client_secret: clientSecret.trim(),
      refresh_token: refreshToken.trim(),
    }),
    [clientId, clientSecret, refreshToken]
  );

  useEffect(() => {
    if (step === 1) onSetupPhaseChange?.("credentials");
    else if (configSaved) onSetupPhaseChange?.("saved");
    else onSetupPhaseChange?.("configuration");
  }, [step, configSaved, onSetupPhaseChange]);

  useEffect(() => {
    if (!oauthRefresh || refreshToken) return;
    setRefreshToken(oauthRefresh);
    if (oauthDraft.clientId) setClientId(oauthDraft.clientId);
    if (oauthDraft.clientSecret) setClientSecret(oauthDraft.clientSecret);
    setStep(2);
  }, [oauthRefresh, oauthDraft.clientId, oauthDraft.clientSecret, refreshToken]);

  const getGtmOAuthRedirectUri = () =>
    `${window.location.origin}/deploy/gtm-oauth-callback`;

  const handleStartOAuth = async () => {
    if (!clientId.trim() || !clientSecret.trim()) {
      toast({
        title: "Missing credentials",
        description: "Enter GTM Client ID and Client Secret before connecting with Google.",
        variant: "destructive",
      });
      return;
    }

    setIsBusy(true);
    try {
      sessionStorage.removeItem("gtm_oauth_pending_result");
      if (oauthAuditReturnUrl?.trim()) {
        storeGtmOAuthAuditReturnUrl(oauthAuditReturnUrl.trim());
      }
      if (integrationMode) {
        sessionStorage.setItem(GTM_OAUTH_RETURN_INTEGRATION_KEY, "1");
        sessionStorage.removeItem("gtm_oauth_return_project_id");
      } else if (projectId) {
        sessionStorage.setItem("gtm_oauth_return_project_id", asString(projectId));
        sessionStorage.removeItem(GTM_OAUTH_RETURN_INTEGRATION_KEY);
      }
      sessionStorage.setItem(
        GTM_OAUTH_DRAFT_CREDS_KEY,
        JSON.stringify({
          project_id: projectId,
          integration: integrationMode,
          client_id: clientId.trim(),
          client_secret: clientSecret.trim(),
          deploy_option: "gtm",
          gtm_deploy_side: deployType,
        })
      );

      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/oauth/start`, {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          client_id: clientId.trim(),
          client_secret: clientSecret.trim(),
          redirect_uri: getGtmOAuthRedirectUri(),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.auth_url) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Failed to start Google OAuth."
        );
      }
      window.location.assign(data.auth_url);
    } catch (error) {
      toast({
        title: "OAuth error",
        description: error instanceof Error ? error.message : "Failed to start Google OAuth.",
        variant: "destructive",
      });
    } finally {
      setIsBusy(false);
    }
  };

  const loadAccounts = useCallback(async () => {
    if (!credsBody.client_id || !credsBody.client_secret || !credsBody.refresh_token) return;
    setAccountsLoading(true);
    setAccountsError(null);
    try {
      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/list-accounts`, {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify(credsBody),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Failed to load GTM accounts."
        );
      }
      const parsed = parseGtmAccountsResponse(data);
      setAccountOptions(parsed);
      setAccountId((prev) =>
        prev && parsed.some((a) => a.account_id === prev)
          ? prev
          : autoSelectAccountId(parsed)
      );
    } catch (error) {
      const msg = error instanceof Error ? error.message : "Failed to load GTM accounts.";
      setAccountsError(msg);
      setAccountOptions([]);
    } finally {
      setAccountsLoading(false);
    }
  }, [credsBody]);

  const loadContainers = useCallback(
    async (usageContext?: "web") => {
      if (!accountId.trim() || !credsBody.refresh_token) return [];
      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/list-containers`, {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          ...credsBody,
          account_id: accountId.trim(),
          ...(usageContext ? { usage_context: usageContext } : {}),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Failed to load GTM containers."
        );
      }
      return parseGtmContainersResponse(data);
    },
    [accountId, credsBody]
  );

  const loadWorkspaces = useCallback(async () => {
    if (!accountId.trim() || !containerId.trim() || !credsBody.refresh_token) return;
    setWorkspacesLoading(true);
    try {
      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/list-workspaces`, {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify({
          ...credsBody,
          account_id: accountId.trim(),
          container_id: containerId.trim(),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Failed to load GTM workspaces."
        );
      }
      const parsed = parseGtmWorkspacesResponse(data);
      setWorkspaceOptions(parsed);
      setWorkspaceId((prev) =>
        prev && parsed.some((w) => w.workspace_id === prev)
          ? prev
          : autoSelectWorkspaceId(parsed)
      );
    } catch (error) {
      toast({
        title: "Failed to load workspaces",
        description: error instanceof Error ? error.message : "Request failed",
        variant: "destructive",
      });
      setWorkspaceOptions([]);
    } finally {
      setWorkspacesLoading(false);
    }
  }, [accountId, containerId, credsBody]);

  useEffect(() => {
    if (containerMode === "new" && workspaceMode === "existing") {
      setWorkspaceMode("new");
      setWorkspaceId("");
    }
  }, [containerMode, workspaceMode]);

  useEffect(() => {
    if (step === 2) loadAccounts().catch(() => {});
  }, [step, loadAccounts]);

  useEffect(() => {
    if (step !== 3 || containerMode !== "existing") return;
    let cancelled = false;
    setContainersLoading(true);
    (async () => {
      try {
        const list = await loadContainers();
        if (!cancelled) {
          setContainerOptions(list);
          setContainerId((prev) =>
            prev && listHasContainerId(list, prev)
              ? prev
              : autoSelectContainerId(list)
          );
        }
      } catch (error) {
        if (!cancelled) {
          setContainerOptions([]);
          toast({
            title: "Failed to load containers",
            description: error instanceof Error ? error.message : "Request failed",
            variant: "destructive",
          });
        }
      } finally {
        if (!cancelled) setContainersLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [step, containerMode, loadContainers]);

  useEffect(() => {
    if (step !== 4 || workspaceMode !== "existing" || !containerId.trim()) return;
    loadWorkspaces().catch(() => {});
  }, [step, workspaceMode, containerId, loadWorkspaces]);

  useEffect(() => {
    if (step !== 5 || deployType !== "server" || !accountId.trim()) return;
    let cancelled = false;
    setWebContainersLoading(true);
    (async () => {
      try {
        const list = await loadContainers("web");
        if (!cancelled) {
          setWebContainerOptions(list);
          setWebContainerPublicId((prev) =>
            prev && listHasPublicId(list, prev) ? prev : ""
          );
        }
      } catch {
        if (!cancelled) setWebContainerOptions([]);
      } finally {
        if (!cancelled) setWebContainersLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [step, deployType, accountId, loadContainers]);

  const handleNext = async () => {
    if (step === 2) {
      if (!accountId.trim()) {
        toastRequired("Account required", "Select a GTM account to continue.");
        return;
      }
      setStep(3);
      return;
    }

    if (step === 3) {
      if (containerMode === "existing") {
        if (!containerId.trim()) {
          toastRequired("Container required", "Select a GTM container to continue.");
          return;
        }
        setStep(4);
        return;
      }
      await resolveGtmContainerStep({
        credsBody,
        accountId,
        containerName,
        deployType,
        serverTaggingUrl,
        setContainerId,
        setContainerName,
        setContainerMode,
        setStep,
        setIsBusy,
      });
      return;
    }

    if (step === 4) {
      if (workspaceMode === "existing") {
        if (!workspaceId.trim()) {
          toastRequired("Workspace required", "Select a GTM workspace to continue.");
          return;
        }
        setStep(5);
        return;
      }
      await resolveGtmWorkspaceStep({
        credsBody,
        accountId,
        containerId,
        workspaceName,
        setWorkspaceId,
        setWorkspaceName,
        setWorkspaceMode,
        setStep,
        setIsBusy,
      });
      return;
    }

    if (step !== 5) return;
    if (!measurementId.trim()) {
      toastRequired("Measurement ID required", "Enter your GA4 measurement ID (G-XXXXXXXX).");
      return;
    }
    if (deployType === "server" && !webContainerPublicId.trim()) {
      toastRequired(
        "Web container required",
        "Select the client-side web container for server GTM."
      );
      return;
    }
    setStep(6);
  };

  const handleBack = () => {
    if (step > 1) setStep((step - 1) as GtmWizardStep);
  };

  const buildSchemaDetails = () => ({
    project_id: projectId,
    project_name: project?.name ?? (projectId ? `Project ${projectId}` : "GTM Integration"),
    created_at: new Date().toISOString(),
    gtm_deploy_type: deployType,
    gtm_account_id: accountId.trim(),
    gtm_container_id: containerId.trim(),
    gtm_container_name: containerName.trim(),
    gtm_workspace_id: workspaceId.trim(),
    gtm_workspace_name: workspaceName.trim(),
    gtm_client_id: clientId.trim(),
    gtm_client_secret: clientSecret.trim(),
    gtm_refresh_token: refreshToken.trim(),
    gtm_measurement_id: measurementId.trim(),
    gtm_web_container_public_id: deployType === "server" ? webContainerPublicId.trim() : "",
    gtm_server_tagging_url: deployType === "server" ? serverTaggingUrl.trim() : "",
  });

  const handleSave = async () => {
    setIsBusy(true);
    try {
      if (integrationMode) {
        await saveGtmIntegrationConfig({
          onIntegrationConnect,
          clientId,
          clientSecret,
          refreshToken,
          accountId,
          containerId,
          containerName,
          workspaceId,
          workspaceName,
          measurementId,
          deployType,
          webContainerPublicId,
          serverTaggingUrl,
          setConfigSaved,
        });
        return;
      }

      if (!projectId) throw new Error("Project ID is required to save configuration.");
      await saveGtmProjectConfig({
        projectId,
        schemaDetails: buildSchemaDetails(),
        refreshToken,
        clientId,
        clientSecret,
        deployType,
        setConfigSaved,
        onConfigurationSaved,
      });
    } catch (error) {
      // Parent integrations/onboarding handler already toasts on connect failure.
      if (!integrationMode) {
        toast({
          title: "Save failed",
          description: error instanceof Error ? error.message : "Could not save configuration",
          variant: "destructive",
        });
      }
    } finally {
      setIsBusy(false);
    }
  };

  const selectedAccount = accountOptions.find((a) => a.account_id === accountId);
  const selectedContainer = containerOptions.find((c) => c.container_id === containerId);
  const selectedWorkspace = workspaceOptions.find((w) => w.workspace_id === workspaceId);

  return (
    <div className="space-y-6">
      <GtmConfigureWizardStepper activeStep={step} />

      <Card>
        <CardHeader>
          <CardTitle>{GTM_STEP_TITLES[step]}</CardTitle>
          <CardDescription>
            {gtmStepDescription(step, deployType, integrationMode)}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {step === 1 && (
            <>
              <div className="space-y-2">
                <FormFieldLabel htmlFor="gtmClientId" required>
                  GTM Client ID
                </FormFieldLabel>
                <Input
                  id="gtmClientId"
                  placeholder="Enter Google OAuth Client ID"
                  value={clientId}
                  onChange={(e) => setClientId(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <FormFieldLabel htmlFor="gtmClientSecret" required>
                  GTM Client Secret
                </FormFieldLabel>
                <Input
                  id="gtmClientSecret"
                  type="password"
                  placeholder="Enter Google OAuth Client Secret"
                  value={clientSecret}
                  onChange={(e) => setClientSecret(e.target.value)}
                />
              </div>
              {refreshToken ? (
                <p className="text-sm text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-md px-3 py-2">
                  Google account connected. Continue to select your GTM account.
                </p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  After Google consent you will return here with a refresh token. No GTM resources
                  are created until you save configuration on the final step.
                </p>
              )}
            </>
          )}

          {step === 2 && (
            <>
              {accountsError ? (
                <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
                  {accountsError}
                </p>
              ) : null}
              <div className="space-y-2">
                <FormFieldLabel htmlFor="gtmAccount" required>
                  GTM account
                </FormFieldLabel>
                <Select
                  value={accountId ?? undefined}
                  onValueChange={(v) => {
                    setAccountId(v);
                    setContainerId("");
                    setContainerName("");
                    setWorkspaceId("");
                    setWorkspaceName("");
                    setWebContainerPublicId("");
                  }}
                  disabled={accountsLoading || accountOptions.length === 0}
                >
                  <SelectTrigger id="gtmAccount">
                    <SelectValue
                      placeholder={(() => {
                        if (accountsLoading) return "Loading accounts…"
                        if (accountOptions.length === 0) return "No accounts found"
                        return "Select account"
                      })()}
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {accountOptions.map((a) => (
                      <SelectItem key={a.account_id} value={a.account_id}>
                        {a.name} ({a.account_id})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </>
          )}

          {step === 3 && (
            <>
              <RadioGroup
                value={containerMode}
                onValueChange={(v) => setContainerMode(v as "existing" | "new")}
                className="flex flex-col sm:flex-row gap-4"
              >
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="existing" id="gtm-container-existing" />
                  <Label htmlFor="gtm-container-existing" className="font-normal cursor-pointer">
                    Use existing container
                  </Label>
                </div>
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="new" id="gtm-container-new" />
                  <Label htmlFor="gtm-container-new" className="font-normal cursor-pointer">
                    Create by name
                  </Label>
                </div>
              </RadioGroup>
              {containerMode === "existing" ? (
                <div className="space-y-2">
                  <FormFieldLabel htmlFor="gtmContainer" required>
                    GTM container
                  </FormFieldLabel>
                  <Select
                    value={containerId ?? undefined}
                    onValueChange={setContainerId}
                    disabled={containersLoading || containerOptions.length === 0}
                  >
                    <SelectTrigger id="gtmContainer">
                      <SelectValue
                        placeholder={
                          containersLoading ? "Loading containers…" : "Select container"
                        }
                      />
                    </SelectTrigger>
                    <SelectContent>
                      {containerOptions.map((c) => (
                        <SelectItem key={c.container_id} value={c.container_id}>
                          {containerOptionLabel(c)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              ) : (
                <div className="space-y-2">
                  <FormFieldLabel htmlFor="gtmContainerName" required>
                    Container name
                  </FormFieldLabel>
                  <Input
                    id="gtmContainerName"
                    placeholder={
                      deployType === "server"
                        ? "Server container name"
                        : "Web container name"
                    }
                    value={containerName}
                    onChange={(e) => setContainerName(e.target.value)}
                  />
                </div>
              )}
            </>
          )}

          {step === 4 && (
            <>
              <RadioGroup
                value={workspaceMode}
                onValueChange={(v) => setWorkspaceMode(v as "existing" | "new")}
                className="flex flex-col sm:flex-row gap-4"
              >
                <div className="flex items-center space-x-2">
                  <RadioGroupItem
                    value="existing"
                    id="gtm-workspace-existing"
                    disabled={containerMode === "new"}
                  />
                  <Label htmlFor="gtm-workspace-existing" className="font-normal cursor-pointer">
                    Use existing workspace
                  </Label>
                </div>
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="new" id="gtm-workspace-new" />
                  <Label htmlFor="gtm-workspace-new" className="font-normal cursor-pointer">
                    Create by name
                  </Label>
                </div>
              </RadioGroup>
              {containerMode === "new" ? (
                <p className="text-xs text-muted-foreground">
                  After the container is created on the previous step, enter a workspace name here
                  and click Next to create or reuse it in GTM.
                </p>
              ) : null}
              {workspaceMode === "existing" ? (
                <div className="space-y-2">
                  <FormFieldLabel htmlFor="gtmWorkspace" required>
                    GTM workspace
                  </FormFieldLabel>
                  <Select
                    value={workspaceId ?? undefined}
                    onValueChange={setWorkspaceId}
                    disabled={workspacesLoading || workspaceOptions.length === 0}
                    onOpenChange={(open) => {
                      if (open) loadWorkspaces().catch(() => {});
                    }}
                  >
                    <SelectTrigger id="gtmWorkspace">
                      <SelectValue
                        placeholder={
                          workspacesLoading ? "Loading workspaces…" : "Select workspace"
                        }
                      />
                    </SelectTrigger>
                    <SelectContent>
                      {workspaceOptions.map((w) => (
                        <SelectItem key={w.workspace_id} value={w.workspace_id}>
                          {workspaceOptionLabel(w)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              ) : (
                <div className="space-y-2">
                  <FormFieldLabel htmlFor="gtmWorkspaceName" required>
                    Workspace name
                  </FormFieldLabel>
                  <Input
                    id="gtmWorkspaceName"
                    placeholder="Default Workspace"
                    value={workspaceName}
                    onChange={(e) => setWorkspaceName(e.target.value)}
                  />
                </div>
              )}
            </>
          )}

          {step === 5 && (
            <>
              <div className="space-y-2">
                <FormFieldLabel required>Deploy type</FormFieldLabel>
                <RadioGroup
                  value={deployType}
                  onValueChange={(v) => setDeployType(v as "client" | "server")}
                  className="flex flex-col sm:flex-row gap-4"
                >
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="client" id="gtm-deploy-client" />
                    <Label htmlFor="gtm-deploy-client" className="font-normal cursor-pointer">
                      Client-side GTM
                    </Label>
                  </div>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="server" id="gtm-deploy-server" />
                    <Label htmlFor="gtm-deploy-server" className="font-normal cursor-pointer">
                      Server-side GTM
                    </Label>
                  </div>
                </RadioGroup>
              </div>
              <div className="space-y-2">
                <FormFieldLabel htmlFor="gtmMeasurementId" required>
                  GA4 Measurement ID
                </FormFieldLabel>
                <Input
                  id="gtmMeasurementId"
                  placeholder="G-XXXXXXXXXX"
                  value={measurementId}
                  onChange={(e) => setMeasurementId(e.target.value)}
                />
              </div>
              {deployType === "server" && (
                <>
                  <div className="space-y-2">
                    <FormFieldLabel htmlFor="gtmWebContainer" required>
                      Web container public ID
                    </FormFieldLabel>
                    <Select
                      value={webContainerPublicId ?? undefined}
                      onValueChange={setWebContainerPublicId}
                      disabled={
                        webContainersLoading ||
                        webContainerOptions.filter((c) => c.public_id).length === 0
                      }
                    >
                      <SelectTrigger id="gtmWebContainer">
                        <SelectValue
                          placeholder={
                            webContainersLoading
                              ? "Loading web containers…"
                              : "Select web container (GTM-XXXXX)"
                          }
                        />
                      </SelectTrigger>
                      <SelectContent>
                        {webContainerOptions
                          .filter((c) => c.public_id)
                          .map((c) => (
                            <SelectItem key={c.container_id} value={c.public_id as string}>
                              {c.label}
                            </SelectItem>
                          ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <FormFieldLabel htmlFor="gtmServerTaggingUrl" optional>
                      Tagging server URL
                    </FormFieldLabel>
                    <Input
                      id="gtmServerTaggingUrl"
                      type="url"
                      placeholder="https://tags.company.com"
                      value={serverTaggingUrl}
                      onChange={(e) => setServerTaggingUrl(e.target.value)}
                    />
                  </div>
                </>
              )}
            </>
          )}

          {step === 6 && (
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted-foreground">Account</dt>
                <dd className="font-medium">
                  {selectedAccount ? `${selectedAccount.name} (${accountId})` : accountId ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Container</dt>
                <dd className="font-medium">
                  {containerMode === "existing"
                    ? selectedContainer?.label || containerId
                    : `Create/reuse: ${containerName}`}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Workspace</dt>
                <dd className="font-medium">
                  {workspaceMode === "existing"
                    ? selectedWorkspace?.label || workspaceId
                    : `Create/reuse: ${workspaceName}`}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Deploy type</dt>
                <dd className="font-medium">
                  {deployType === "server" ? "Server-side GTM" : "Client-side GTM"}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Measurement ID</dt>
                <dd className="font-medium">{measurementId ?? "—"}</dd>
              </div>
              {deployType === "server" && (
                <>
                  <div>
                    <dt className="text-muted-foreground">Web container</dt>
                    <dd className="font-medium">{webContainerPublicId ?? "—"}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Tagging server URL</dt>
                    <dd className="font-medium">{serverTaggingUrl ?? "—"}</dd>
                  </div>
                </>
              )}
            </dl>
          )}
        </CardContent>
      </Card>

      <div className="flex justify-between">
        {step > 1 ? (
          <Button type="button" variant="outline" onClick={handleBack} disabled={isBusy}>
            Back
          </Button>
        ) : (
          <div />
        )}
        <div className="flex gap-2">
          {integrationMode && isConnected && onDisconnect ? (
            <Button
              type="button"
              variant="destructive"
              onClick={() => void onDisconnect()}
              disabled={isBusy}
            >
              Disconnect
            </Button>
          ) : null}
          {step === 1 && refreshToken ? (
              <Button type="button" onClick={() => setStep(2)} disabled={isBusy}>
                Continue
                <ArrowRight className="w-4 h-4 ml-2" />
              </Button>
          ) : null}
          {step === 1 && !refreshToken ? (
              <Button
                type="button"
                onClick={() => void handleStartOAuth()}
                disabled={isBusy || !clientId.trim() || !clientSecret.trim()}
              >
                {isBusy ? "Redirecting…" : "Connect with Google"}
                <ArrowRight className="w-4 h-4 ml-2" />
              </Button>
          ) : null}
          {step !== 1 && step < 6 ? (
            <Button type="button" onClick={() => void handleNext()} disabled={isBusy}>
              {isBusy && (step === 3 || step === 4) ? "Working…" : "Next"}
              <ArrowRight className="w-4 h-4 ml-2" />
            </Button>
          ) : null}
          {step !== 1 && step >= 6 ? (
            <Button
              type="button"
              variant="outline"
              onClick={() => void handleSave()}
              disabled={isBusy || (configSaved && !connectOnly)}
            >
              {(() => {
                if (isBusy) return "Saving…"
                if (saveMode === "integration") {
                  return configSaved ? "Connected" : "Connect & Save"
                }
                return configSaved ? "Saved" : "Save Configuration"
              })()}
              <Database className="w-4 h-4 ml-2" />
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
