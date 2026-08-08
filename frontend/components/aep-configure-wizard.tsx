"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Project } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { asString, firstString } from "@/lib/as-string"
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
  AepConfigureWizardStepper,
  type AepWizardStep,
} from "@/components/ui/aep-configure-wizard-stepper";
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
  createReactorProperty,
  fetchPropertyAepSetup,
  getAdobeAuthToken,
  listAepDatastreams,
  listReactorCompanies,
  listReactorProperties,
  type ReactorCompanyOption,
} from "@/lib/api/adobe-auth-api";

const ADOBE_IMS_ORIGIN = "https://ims-na1.adobelogin.com";
const DEFAULT_SCOPE =
  "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles";

const FIELD_LABEL_CLASS = "text-[11px] uppercase text-muted-foreground";
const FIELD_INPUT_CLASS = "h-9 bg-muted/40 text-xs";
const FIELD_SELECT_CLASS = "h-9 bg-muted/40 text-xs";

type AdobeReactorPropertyRow = { id: string; name: string; domains?: string[] };

function FormSection({
  title,
  description,
}: {
  readonly title: string;
  readonly description?: string;
}) {
  return (
    <div className="col-span-2 pt-2 first:pt-0">
      <div className="text-xs font-medium text-foreground">{title}</div>
      {description ? (
        <div className="mt-1 text-[11px] leading-relaxed text-muted-foreground">{description}</div>
      ) : null}
    </div>
  );
}

function parseReactorPropertiesData(rawData: unknown): AdobeReactorPropertyRow[] {
  const items: unknown[] = Array.isArray(rawData)
    ? rawData
    : rawData && typeof rawData === "object" && rawData !== null && "id" in rawData
      ? [rawData]
      : [];
  const rows: AdobeReactorPropertyRow[] = [];
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const o = item as {
      id?: unknown;
      attributes?: { name?: unknown; domains?: unknown };
    };
    const id = asString(o.id);
    const name = asString(o.attributes?.name);
    const domRaw = o.attributes?.domains;
    const domains = Array.isArray(domRaw)
      ? domRaw.map((d) => asString(d)).filter(Boolean)
      : undefined;
    if (!id || !name) continue;
    rows.push(domains?.length ? { id, name, domains } : { id, name });
  }
  rows.sort((a, b) => a.name.localeCompare(b.name));
  return rows;
}

function generatePropertyName(domain: string, platform: string): string {
  const cleanDomain = domain.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
  return `01|${cleanDomain}|${platform}`;
}

function isFullyConfigured(restored: ReturnType<typeof normalizeInitialSchema>) {
  return Boolean(
    restored.client_id &&
      restored.organization_id &&
      restored.property_id &&
      restored.x_sandbox_name &&
      restored.publish_environment_id &&
      restored.datastream_id
  );
}

export type AepConfigureWizardProps = {
  readonly projectId?: number;
  readonly project?: Project | null;
  readonly connectOnly?: boolean;
  readonly saveMode?: "project" | "integration";
  readonly initialSchema?: Record<string, unknown> | null;
  readonly isConnected?: boolean;
  readonly onConfigurationSaved?: () => void;
  readonly onIntegrationConnect?: (credentials: Record<string, string>) => Promise<void>;
  readonly onDisconnect?: () => Promise<void>;
  readonly onSetupPhaseChange?: (phase: "credentials" | "configuration" | "saved") => void;
};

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
    client_id: pick("client_id", "clientId"),
    client_secret: pick("client_secret", "clientSecret"),
    scope: pick("scope", "scopes"),
    access_token: pick("access_token", "accessToken"),
    organization_id: pick("organization_id", "organizationId"),
    company_id: pick("company_id", "companyId"),
    property_mode: pick("property_mode", "propertyMode"),
    property_id: pick("property_id", "propertyId"),
    selected_existing_property: pick("selected_existing_property", "propertyId"),
    property_name: pick("property_name", "propertyName"),
    domain: pick("domain"),
    x_sandbox_name: pick("x_sandbox_name", "xSandboxName", "sandboxName"),
    publish_environment_id: pick("publish_environment_id", "publishEnvironmentId"),
    datastream_id: pick("datastream_id", "datastreamId"),
  };
}

export function AepConfigureWizard({
  projectId,
  project = null,
  connectOnly = false,
  saveMode = "project",
  initialSchema,
  isConnected = false,
  onConfigurationSaved,
  onIntegrationConnect,
  onDisconnect,
  onSetupPhaseChange,
}: AepConfigureWizardProps) {
  const restored = normalizeInitialSchema(initialSchema);
  const [step, setStep] = useState<AepWizardStep>(() => {
    if (isFullyConfigured(restored)) return 3;
    if (restored.client_id && (restored.organization_id || restored.access_token)) return 2;
    return 1;
  });
  const [isBusy, setIsBusy] = useState(false);
  const [configSaved, setConfigSaved] = useState(false);

  const [clientId, setClientId] = useState(asString(restored.client_id));
  const [clientSecret, setClientSecret] = useState(asString(restored.client_secret));
  const [scope, setScope] = useState(String(restored.scope || DEFAULT_SCOPE));
  const [token, setToken] = useState<string | null>(
    restored.access_token ? asString(restored.access_token) : null
  );

  const [organizationId, setOrganizationId] = useState(asString(restored.organization_id));
  const [companyId, setCompanyId] = useState(asString(restored.company_id));
  const [companyOptions, setCompanyOptions] = useState<ReactorCompanyOption[]>([]);

  const [propertyMode, setPropertyMode] = useState<"existing" | "new">(
    restored.property_mode === "new" ? "new" : "existing"
  );
  const [selectedPropertyId, setSelectedPropertyId] = useState(
    firstString(restored.property_id, restored.selected_existing_property)
  );
  const [propertyName, setPropertyName] = useState(asString(restored.property_name));
  const [domain, setDomain] = useState(firstString(restored.domain, project?.domain));
  const [properties, setProperties] = useState<AdobeReactorPropertyRow[]>([]);
  const [propertiesLoading, setPropertiesLoading] = useState(false);

  const [selectedSandbox, setSelectedSandbox] = useState(asString(restored.x_sandbox_name));

  const [environments, setEnvironments] = useState<AepEnvironmentOption[]>([]);
  const [propertyDatastreams, setPropertyDatastreams] = useState<AepPropertyDatastream[]>([]);
  const [selectedEnvironmentId, setSelectedEnvironmentId] = useState(
    asString(restored.publish_environment_id)
  );
  const [environmentsLoading, setEnvironmentsLoading] = useState(false);

  const [datastreamOptions, setDatastreamOptions] = useState<AepDatastreamOption[]>([]);
  const [selectedDatastreamId, setSelectedDatastreamId] = useState(
    asString(restored.datastream_id)
  );
  const [datastreamsLoading, setDatastreamsLoading] = useState(false);
  const datastreamManualRef = useRef(false);
  const lastAutoSelectKeyRef = useRef("");

  const authBody = useMemo(
    () => ({
      access_token: token?.trim() ?? "",
      api_key: clientId.trim(),
      ims_org: organizationId.trim(),
    }),
    [token, clientId, organizationId]
  );

  useEffect(() => {
    if (step === 1) onSetupPhaseChange?.("credentials");
    else if (configSaved) onSetupPhaseChange?.("saved");
    else onSetupPhaseChange?.("configuration");
  }, [step, configSaved, onSetupPhaseChange]);

  useEffect(() => {
    if (propertyMode !== "new" || !project) return;
    const projectDomain = project.domain ?? "";
    setDomain(projectDomain);
    if (projectDomain && project.platform) {
      setPropertyName(generatePropertyName(projectDomain, project.platform));
    }
  }, [propertyMode, project]);

  const loadCompanies = useCallback(async () => {
    if (!token || !clientId.trim()) return;
    const data = await listReactorCompanies({
      access_token: token,
      api_key: clientId.trim(),
    });
    setCompanyOptions(data.companies ?? []);
    if (!organizationId && data.organization_id) setOrganizationId(data.organization_id);
    if (!companyId && data.company_id) setCompanyId(data.company_id);
  }, [token, clientId, organizationId, companyId]);

  const loadProperties = useCallback(async () => {
    if (!token || !clientId.trim() || !organizationId.trim() || !companyId.trim()) return;
    setPropertiesLoading(true);
    try {
      const data = await listReactorProperties({
        company_id: companyId.trim(),
        access_token: token,
        api_key: clientId.trim(),
        ims_org: organizationId.trim(),
      });
      setProperties(parseReactorPropertiesData(data?.data));
    } catch (error) {
      toast({
        title: "Failed to load properties",
        description: error instanceof Error ? error.message : "Request failed",
        variant: "destructive",
      });
      setProperties([]);
    } finally {
      setPropertiesLoading(false);
    }
  }, [token, clientId, organizationId, companyId]);

  const loadEnvironments = useCallback(async () => {
    if (!selectedPropertyId.trim() || !authBody.access_token) return;
    setEnvironmentsLoading(true);
    try {
      const data = await fetchPropertyAepSetup({
        property_id: selectedPropertyId.trim(),
        ...authBody,
      });
      const parsed = parseAepSetupResponse(data);
      setEnvironments(parsed.environments);
      setPropertyDatastreams(parsed.propertyDatastreams);
      setSelectedEnvironmentId((prev) =>
        prev && parsed.environments.some((e) => e.id === prev)
          ? prev
          : autoSelectEnvironmentId(parsed.environments)
      );
    } catch (error) {
      toast({
        title: "Failed to load environments",
        description: error instanceof Error ? error.message : "Request failed",
        variant: "destructive",
      });
      setEnvironments([]);
      setPropertyDatastreams([]);
    } finally {
      setEnvironmentsLoading(false);
    }
  }, [selectedPropertyId, authBody]);

  const pickDatastreamForProperty = useCallback(
    (
      streams: AepDatastreamOption[],
      options?: { force?: boolean; currentSelection?: string }
    ) => {
      const env = environments.find((item) => item.id === selectedEnvironmentId);
      const propertyBoundId = resolvePropertyDatastreamForEnvironment(
        env,
        propertyDatastreams
      );
      const autoKey = `${selectedPropertyId}|${propertyName}|${selectedSandbox}|${selectedEnvironmentId}|${streams.map((s) => s.id).join(",")}`;
      const selectionChanged = autoKey !== lastAutoSelectKeyRef.current;
      if (selectionChanged) {
        lastAutoSelectKeyRef.current = autoKey;
        datastreamManualRef.current = false;
      }

      if (!options?.force && datastreamManualRef.current) {
        const current = options?.currentSelection ?? "";
        return current && streams.some((stream) => stream.id === current) ? current : "";
      }

      return resolveDatastreamForProperty({
        propertyName,
        datastreams: streams,
        propertyBoundId,
        currentSelection: options?.force ? "" : options?.currentSelection,
      });
    },
    [
      environments,
      propertyDatastreams,
      propertyName,
      selectedEnvironmentId,
      selectedPropertyId,
      selectedSandbox,
    ]
  );

  const refreshPropertyAepSelections = useCallback(
    async (
      propertyId: string,
      options?: { forceDatastream?: boolean }
    ): Promise<{ environmentId: string; datastreamId: string }> => {
      const setupData = await fetchPropertyAepSetup({
        property_id: propertyId,
        ...authBody,
      });
      const parsedSetup = parseAepSetupResponse(setupData);
      setEnvironments(parsedSetup.environments);
      setPropertyDatastreams(parsedSetup.propertyDatastreams);

      const environmentId =
        (selectedEnvironmentId &&
        parsedSetup.environments.some((env) => env.id === selectedEnvironmentId)
          ? selectedEnvironmentId
          : autoSelectEnvironmentId(parsedSetup.environments)) ?? "";
      if (environmentId) setSelectedEnvironmentId(environmentId);

      let datastreamId = selectedDatastreamId;
      if (selectedSandbox.trim()) {
        const dsData = await listAepDatastreams({
          ...authBody,
          sandbox_name: selectedSandbox.trim(),
        });
        const parsedDs = parseAepDatastreamsResponse(dsData);
        setDatastreamOptions(parsedDs.datastreams);
        const env = parsedSetup.environments.find((item) => item.id === environmentId);
        const propertyBoundId = resolvePropertyDatastreamForEnvironment(
          env,
          parsedSetup.propertyDatastreams
        );
        datastreamId = resolveDatastreamForProperty({
          propertyName,
          datastreams: parsedDs.datastreams,
          propertyBoundId,
          currentSelection: options?.forceDatastream ? "" : selectedDatastreamId,
        });
        if (datastreamId) setSelectedDatastreamId(datastreamId);
      }

      return { environmentId, datastreamId };
    },
    [authBody, propertyName, selectedEnvironmentId, selectedDatastreamId, selectedSandbox]
  );

  const loadDatastreams = useCallback(async () => {
    if (!authBody.access_token || !selectedSandbox.trim()) return;
    setDatastreamsLoading(true);
    try {
      const data = await listAepDatastreams({
        ...authBody,
        sandbox_name: selectedSandbox.trim(),
      });
      const parsed = parseAepDatastreamsResponse(data);
      setDatastreamOptions(parsed.datastreams);
      setSelectedDatastreamId((prev) => {
        const matched = pickDatastreamForProperty(parsed.datastreams, {
          currentSelection: prev,
        });
        return matched || (prev && parsed.datastreams.some((d) => d.id === prev) ? prev : "");
      });
    } catch (error) {
      toast({
        title: "Failed to load datastreams",
        description: error instanceof Error ? error.message : "Request failed",
        variant: "destructive",
      });
      setDatastreamOptions([]);
    } finally {
      setDatastreamsLoading(false);
    }
  }, [authBody, selectedSandbox, pickDatastreamForProperty]);

  const handlePropertySelect = useCallback(
    (propertyId: string) => {
      datastreamManualRef.current = false;
      lastAutoSelectKeyRef.current = "";
      setSelectedPropertyId(propertyId);
      setSelectedDatastreamId("");
      const row = properties.find((item) => item.id === propertyId);
      if (row) {
        setPropertyName(row.name);
        if (row.domains?.[0]) setDomain(row.domains[0]);
      }
    },
    [properties]
  );

  const handlePropertyModeChange = useCallback((mode: "existing" | "new") => {
    datastreamManualRef.current = false;
    lastAutoSelectKeyRef.current = "";
    setPropertyMode(mode);
    setSelectedPropertyId("");
    setSelectedDatastreamId("");
    setPropertyDatastreams([]);
    setEnvironments([]);
    setSelectedEnvironmentId("");
    if (mode === "new" && project?.domain && project.platform) {
      setDomain(project.domain);
      setPropertyName(generatePropertyName(project.domain, project.platform));
    }
  }, [project]);

  const handleSandboxChange = useCallback((value: string) => {
    datastreamManualRef.current = false;
    lastAutoSelectKeyRef.current = "";
    setSelectedSandbox(value);
    setSelectedDatastreamId("");
  }, []);

  const handleEnvironmentChange = useCallback((value: string) => {
    datastreamManualRef.current = false;
    setSelectedEnvironmentId(value);
  }, []);

  const handleDatastreamChange = useCallback((value: string) => {
    datastreamManualRef.current = true;
    setSelectedDatastreamId(value);
  }, []);

  useEffect(() => {
    if (step === 2) loadCompanies().catch(() => {});
  }, [step, loadCompanies]);

  useEffect(() => {
    if (step === 2 && propertyMode === "existing") loadProperties().catch(() => {});
  }, [step, propertyMode, loadProperties]);

  useEffect(() => {
    if (step === 2 && selectedPropertyId.trim()) loadEnvironments().catch(() => {});
  }, [step, selectedPropertyId, loadEnvironments]);

  useEffect(() => {
    if (step !== 2 || !selectedSandbox.trim()) return;
    if (propertyMode === "existing" && !selectedPropertyId.trim()) return;
    if (propertyMode === "new" && !propertyName.trim()) return;
    loadDatastreams().catch(() => {});
  }, [
    step,
    selectedSandbox,
    propertyMode,
    selectedPropertyId,
    propertyName,
    loadDatastreams,
  ]);

  useEffect(() => {
    if (step !== 2 || !datastreamOptions.length || !propertyName.trim()) return;
    if (!selectedPropertyId.trim() || !selectedSandbox.trim()) return;
    setSelectedDatastreamId((prev) => {
      const matched = pickDatastreamForProperty(datastreamOptions, { currentSelection: prev });
      return matched || prev;
    });
  }, [
    step,
    datastreamOptions,
    propertyName,
    selectedPropertyId,
    selectedSandbox,
    selectedEnvironmentId,
    propertyDatastreams,
    pickDatastreamForProperty,
  ]);

  const handleConnect = async () => {
    setIsBusy(true);
    try {
      const apiKey = clientId.trim();
      const secret = clientSecret.trim();
      const scopes = (scope || DEFAULT_SCOPE).trim();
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
      if (!accessToken) throw new Error("Adobe IMS did not return an access token.");
      setToken(accessToken);
      const companiesResponse = await listReactorCompanies({
        access_token: accessToken,
        api_key: apiKey,
      });
      const companies = companiesResponse.companies ?? [];
      setCompanyOptions(companies);
      let resolvedOrgId = (companiesResponse.organization_id ?? "").trim();
      let resolvedCompanyId = (companiesResponse.company_id ?? "").trim();
      if (!resolvedCompanyId && companies.length === 1) {
        resolvedCompanyId = companies[0].id;
        resolvedOrgId = resolvedOrgId ?? companies[0].org_id ?? "";
      }
      if (!resolvedOrgId && resolvedCompanyId) {
        const match = companies.find((c) => c.id === resolvedCompanyId);
        resolvedOrgId = match?.org_id ?? "";
      }
      if (resolvedOrgId) setOrganizationId(resolvedOrgId);
      if (resolvedCompanyId) setCompanyId(resolvedCompanyId);
      setStep(2);
      toast({ title: "Connected", description: "Adobe credentials verified successfully." });
    } catch (error) {
      toast({
        title: "Authentication failed",
        description: error instanceof Error ? error.message : "Could not connect to Adobe",
        variant: "destructive",
      });
    } finally {
      setIsBusy(false);
    }
  };

  const handleNext = async () => {
    if (step !== 2) return;

    if (!organizationId.trim() || !companyId.trim()) {
      toast({
        title: "Organization required",
        description: "Select a company to continue.",
        variant: "destructive",
      });
      return;
    }

    let environmentId = selectedEnvironmentId;
    let datastreamId = selectedDatastreamId;

    if (propertyMode === "existing") {
      if (!selectedPropertyId.trim()) {
        toast({
          title: "Property required",
          description: "Select a Launch property to continue.",
          variant: "destructive",
        });
        return;
      }
      const row = properties.find((p) => p.id === selectedPropertyId);
      if (row) {
        setPropertyName(row.name);
        setDomain(row.domains?.[0] || domain);
      }
    } else {
      if (!propertyName.trim() || !domain.trim()) {
        toast({
          title: "Property details required",
          description: "Enter property name and domain.",
          variant: "destructive",
        });
        return;
      }
      setIsBusy(true);
      try {
        const created = await createReactorProperty({
          company_id: companyId.trim(),
          access_token: token ?? "",
          api_key: clientId.trim(),
          ims_org: organizationId.trim(),
          name: propertyName.trim(),
          domains: [domain.trim()],
          platform: "web",
        });
        if (!created.property_id) throw new Error("Adobe did not return a property id.");
        setSelectedPropertyId(created.property_id);
        datastreamManualRef.current = false;
        lastAutoSelectKeyRef.current = "";
        const refreshed = await refreshPropertyAepSelections(created.property_id, {
          forceDatastream: true,
        });
        environmentId = refreshed.environmentId;
        datastreamId = refreshed.datastreamId;
        toast({ title: "Property created", description: "Launch property is ready." });
      } catch (error) {
        toast({
          title: "Property creation failed",
          description: error instanceof Error ? error.message : "Request failed",
          variant: "destructive",
        });
        return;
      } finally {
        setIsBusy(false);
      }
    }

    if (!selectedSandbox.trim()) {
      toast({
        title: "Sandbox required",
        description: "Enter your AEP sandbox name to continue.",
        variant: "destructive",
      });
      return;
    }

    if (!environmentId.trim()) {
      toast({
        title: "Environment required",
        description: "Select a publish environment to continue.",
        variant: "destructive",
      });
      return;
    }

    if (!datastreamId.trim()) {
      toast({
        title: "Datastream required",
        description: "Select a datastream to continue.",
        variant: "destructive",
      });
      return;
    }

    setStep(3);
  };

  const handleBack = () => {
    if (step > 1) setStep((step - 1) as AepWizardStep);
  };

  const handleSave = async () => {
    setIsBusy(true);
    try {
      if (saveMode === "integration") {
        if (!onIntegrationConnect) {
          throw new Error("Integration connect handler is not configured.");
        }
        await onIntegrationConnect({
          clientId: clientId.trim(),
          clientSecret: clientSecret.trim(),
          organizationId: organizationId.trim(),
          companyId: companyId.trim(),
          propertyId: selectedPropertyId.trim(),
          propertyName: propertyName.trim(),
          propertyMode,
          domain: domain.trim(),
          xSandboxName: selectedSandbox.trim(),
          publishEnvironmentId: selectedEnvironmentId.trim(),
          datastreamId: selectedDatastreamId.trim(),
          scope: scope.trim(),
        });
        setConfigSaved(true);
        toast({
          title: "AEP connected",
          description:
            "Credentials saved and AEP cloud setup completed (schema, dataset, datastream).",
        });
        return;
      }

      if (!projectId) {
        throw new Error("Project ID is required to save configuration.");
      }
      const projectDetailsStr = sessionStorage.getItem("project_complete_details");
      const projectDetails = projectDetailsStr ? JSON.parse(projectDetailsStr) : {};
      const payload = {
        project_id: projectId,
        auto_tag_schema_details: {
          project_id: projectId,
          project_name: project?.name ?? `Project ${projectId}`,
          created_at: new Date().toISOString(),
          property_mode: propertyMode,
          selected_existing_property: selectedPropertyId.trim(),
          property_id: selectedPropertyId.trim(),
          property_name: propertyName.trim(),
          domain: domain.trim(),
          client_id: clientId.trim(),
          client_secret: clientSecret.trim(),
          scope: scope.trim(),
          scopes: scope.trim(),
          ims: ADOBE_IMS_ORIGIN,
          access_token: token?.trim() ?? "",
          organization_id: organizationId.trim(),
          company_id: companyId.trim(),
          x_sandbox_name: selectedSandbox.trim(),
          publish_environment_id: selectedEnvironmentId.trim(),
          datastream_id: selectedDatastreamId.trim(),
        },
        auto_tag_project_details: projectDetails,
      };

      const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/configure`, {
        method: "POST",
        headers: getAuthRequestHeaders(),
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          typeof result?.detail === "string" ? result.detail : "Failed to save configuration"
        );
      }

      setConfigSaved(true);
      onConfigurationSaved?.();
      toast({
        title: "Configuration saved",
        description: "AEP Web SDK configuration is ready for Auto Heal.",
      });
      if (result?.aep_provisioning?.schema_id) {
        toast({
          title: "AEP resources provisioned",
          description: "Schema and dataset are ready in your sandbox.",
        });
      }
    } catch (error) {
      // Parent integrations/onboarding handler already toasts on connect failure.
      if (saveMode !== "integration") {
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

  const selectedEnvironment = environments.find((e) => e.id === selectedEnvironmentId);
  const selectedDatastream = datastreamOptions.find((d) => d.id === selectedDatastreamId);

  const stepTitle =
    step === 1
      ? "IMS credentials"
      : step === 2
        ? "Launch property & AEP"
        : "Review & save";

  const stepDescription =
    step === 1
      ? "Enter your Adobe I/O credentials to authenticate with IMS."
      : step === 2
        ? saveMode === "integration"
          ? "Choose organization, Launch property, sandbox, publish environment, and datastream."
          : "Choose organization, Launch property, sandbox, publish environment, and datastream for this project."
        : saveMode === "integration"
          ? "Confirm your selections. Saving stores credentials and runs AEP cloud setup (schema, dataset, datastream) for all projects."
          : "Confirm your selections. Saving will provision schema and dataset in AEP.";

  return (
    <div className="space-y-5">
      <AepConfigureWizardStepper activeStep={step} />

      <div>
        <div className="mb-1 text-sm font-medium text-foreground">{stepTitle}</div>
        <div className="text-xs leading-relaxed text-muted-foreground">{stepDescription}</div>
      </div>

      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
        {step === 1 && (
          <>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepClientId" className={FIELD_LABEL_CLASS}>
                Client ID *
              </Label>
              <Input
                id="aepClientId"
                className={FIELD_INPUT_CLASS}
                placeholder="Enter Adobe I/O Client ID"
                value={clientId}
                onChange={(e) => setClientId(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepClientSecret" className={FIELD_LABEL_CLASS}>
                Client Secret *
              </Label>
              <Input
                id="aepClientSecret"
                className={FIELD_INPUT_CLASS}
                type="password"
                placeholder="Enter Client Secret"
                value={clientSecret}
                onChange={(e) => setClientSecret(e.target.value)}
              />
            </div>
            <div className="col-span-2 flex flex-col gap-1.5">
              <Label htmlFor="aepScope" className={FIELD_LABEL_CLASS}>
                Scope *
              </Label>
              <Input
                id="aepScope"
                className={FIELD_INPUT_CLASS}
                placeholder="Enter API scope"
                value={scope}
                onChange={(e) => setScope(e.target.value)}
              />
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <FormSection
              title="Organization"
              description="Retrieved from Adobe using your access token."
            />
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepOrgId" className={FIELD_LABEL_CLASS}>
                Organization ID
              </Label>
              <Input
                id="aepOrgId"
                className={FIELD_INPUT_CLASS}
                value={organizationId}
                readOnly
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepCompany" className={FIELD_LABEL_CLASS}>
                Company *
              </Label>
              {companyOptions.length > 1 ? (
                <Select
                  value={companyId ?? undefined}
                  onValueChange={(id) => {
                    setCompanyId(id);
                    const match = companyOptions.find((c) => c.id === id);
                    if (match?.org_id) setOrganizationId(match.org_id);
                  }}
                >
                  <SelectTrigger id="aepCompany" className={FIELD_SELECT_CLASS}>
                    <SelectValue placeholder="Select company" />
                  </SelectTrigger>
                  <SelectContent>
                    {companyOptions.map((company) => (
                      <SelectItem key={company.id} value={company.id}>
                        {company.name} ({company.id})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input id="aepCompany" className={FIELD_INPUT_CLASS} value={companyId} readOnly />
              )}
            </div>

            <FormSection
              title="Launch property"
              description="Use an existing property or create a new one for Web SDK."
            />
            <div className="col-span-2">
              <RadioGroup
                value={propertyMode}
                onValueChange={(v) => handlePropertyModeChange(v as "existing" | "new")}
                className="flex flex-col gap-3 sm:flex-row sm:gap-6"
              >
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="existing" id="aep-prop-existing" />
                  <Label htmlFor="aep-prop-existing" className="cursor-pointer text-xs font-normal">
                    Use existing property
                  </Label>
                </div>
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="new" id="aep-prop-new" />
                  <Label htmlFor="aep-prop-new" className="cursor-pointer text-xs font-normal">
                    Create new property
                  </Label>
                </div>
              </RadioGroup>
            </div>

            {propertyMode === "existing" ? (
              <div className="col-span-2 flex flex-col gap-1.5">
                <Label htmlFor="aepProperty" className={FIELD_LABEL_CLASS}>
                  Property *
                </Label>
                <Select
                  value={selectedPropertyId ?? undefined}
                  onValueChange={handlePropertySelect}
                  onOpenChange={(open) => {
                    if (open) loadProperties().catch(() => {});
                  }}
                  disabled={propertiesLoading}
                >
                  <SelectTrigger id="aepProperty" className={FIELD_SELECT_CLASS}>
                    <SelectValue
                      placeholder={
                        propertiesLoading ? "Loading properties…" : "Select a property"
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {properties.map((prop) => (
                      <SelectItem key={prop.id} value={prop.id}>
                        {prop.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            ) : (
              <>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="aepPropertyName" className={FIELD_LABEL_CLASS}>
                    Property name *
                  </Label>
                  <Input
                    id="aepPropertyName"
                    className={FIELD_INPUT_CLASS}
                    value={propertyName}
                    onChange={(e) => {
                      datastreamManualRef.current = false;
                      lastAutoSelectKeyRef.current = "";
                      setPropertyName(e.target.value);
                      setSelectedDatastreamId("");
                    }}
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="aepDomain" className={FIELD_LABEL_CLASS}>
                    Website domain *
                  </Label>
                  <Input
                    id="aepDomain"
                    className={FIELD_INPUT_CLASS}
                    value={domain}
                    onChange={(e) => setDomain(e.target.value)}
                    readOnly={Boolean(project?.domain) && saveMode === "project"}
                  />
                </div>
              </>
            )}

            <FormSection
              title="AEP settings"
              description="Sandbox name, publish environment, and datastream for Web SDK."
            />
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepSandboxName" className={FIELD_LABEL_CLASS}>
                Sandbox name *
              </Label>
              <Input
                id="aepSandboxName"
                className={FIELD_INPUT_CLASS}
                placeholder="e.g. prod, xerago3"
                value={selectedSandbox}
                onChange={(e) => handleSandboxChange(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="aepEnvironment" className={FIELD_LABEL_CLASS}>
                Publish environment *
              </Label>
              <Select
                value={selectedEnvironmentId ?? undefined}
                onValueChange={handleEnvironmentChange}
                onOpenChange={(open) => {
                  if (open) loadEnvironments().catch(() => {});
                }}
                disabled={environmentsLoading || !selectedPropertyId.trim()}
              >
                <SelectTrigger id="aepEnvironment" className={FIELD_SELECT_CLASS}>
                  <SelectValue
                    placeholder={
                      !selectedPropertyId.trim()
                        ? "Select a property first"
                        : environmentsLoading
                          ? "Loading environments…"
                          : "Select environment"
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {environments.map((env) => (
                    <SelectItem key={env.id} value={env.id}>
                      {environmentOptionLabel(env)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="col-span-2 flex flex-col gap-1.5">
              <Label htmlFor="aepDatastream" className={FIELD_LABEL_CLASS}>
                Datastream *
              </Label>
              <Select
                value={selectedDatastreamId ?? undefined}
                onValueChange={handleDatastreamChange}
                onOpenChange={(open) => {
                  if (open) loadDatastreams().catch(() => {});
                }}
                disabled={
                  datastreamsLoading ||
                  !selectedSandbox.trim() ||
                  (propertyMode === "existing" && !selectedPropertyId.trim()) ||
                  (propertyMode === "new" && !propertyName.trim())
                }
              >
                <SelectTrigger id="aepDatastream" className={FIELD_SELECT_CLASS}>
                  <SelectValue
                    placeholder={
                      propertyMode === "existing" && !selectedPropertyId.trim()
                        ? "Select a property first"
                        : propertyMode === "new" && !propertyName.trim()
                          ? "Enter property name first"
                          : !selectedSandbox.trim()
                            ? "Enter sandbox name first"
                            : datastreamsLoading
                              ? "Loading datastreams…"
                              : selectedDatastreamId
                                ? "Datastream selected"
                                : "Select datastream"
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {datastreamOptions.map((ds) => (
                    <SelectItem key={ds.id} value={ds.id}>
                      {datastreamOptionLabel(ds)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </>
        )}

        {step === 3 && (
          <div className="col-span-2 rounded-lg border border-border bg-muted/20 p-4 text-xs leading-relaxed">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <p>
                <span className="font-medium text-foreground">Organization:</span> {organizationId}
              </p>
              <p>
                <span className="font-medium text-foreground">Company:</span> {companyId}
              </p>
              <p>
                <span className="font-medium text-foreground">Property:</span> {propertyName}{" "}
                {selectedPropertyId ? `(${selectedPropertyId})` : ""}
              </p>
              <p>
                <span className="font-medium text-foreground">Property type:</span> {propertyMode}
              </p>
              <p>
                <span className="font-medium text-foreground">Sandbox:</span> {selectedSandbox}
              </p>
              <p>
                <span className="font-medium text-foreground">Publish environment:</span>{" "}
                {selectedEnvironment
                  ? environmentOptionLabel(selectedEnvironment)
                  : selectedEnvironmentId}
              </p>
              <p className="sm:col-span-2">
                <span className="font-medium text-foreground">Datastream:</span>{" "}
                {selectedDatastream ? datastreamOptionLabel(selectedDatastream) : selectedDatastreamId}
              </p>
            </div>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4">
        {step > 1 ? (
          <Button type="button" variant="outline" className="text-sm" onClick={handleBack} disabled={isBusy}>
            Back
          </Button>
        ) : (
          <div />
        )}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          {saveMode === "integration" && isConnected && onDisconnect ? (
            <Button
              type="button"
              variant="destructive"
              className="text-sm font-semibold"
              onClick={() => void onDisconnect()}
              disabled={isBusy}
            >
              Disconnect
            </Button>
          ) : null}
          {step === 1 ? (
            <Button
              type="button"
              className="text-sm font-semibold"
              onClick={() => void handleConnect()}
              disabled={
                isBusy ||
                !clientId.trim() ||
                !clientSecret.trim() ||
                !(scope || DEFAULT_SCOPE).trim()
              }
            >
              {isBusy ? "Working…" : "Next"}
              <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
          ) : step === 2 ? (
            <Button
              type="button"
              className="text-sm font-semibold"
              onClick={() => void handleNext()}
              disabled={isBusy}
            >
              {isBusy ? "Working…" : "Next"}
              <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
          ) : (
            <Button
              type="button"
              className="text-sm font-semibold"
              onClick={() => void handleSave()}
              disabled={isBusy || (configSaved && !connectOnly)}
            >
              {isBusy
                ? "Saving…"
                : saveMode === "integration"
                  ? configSaved
                    ? "Connected"
                    : "Connect & Save"
                  : configSaved
                    ? "Saved"
                    : "Save Configuration"}
              <Database className="ml-2 h-4 w-4" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
