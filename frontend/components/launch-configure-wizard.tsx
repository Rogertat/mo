"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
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
  LaunchConfigureWizardStepper,
  type LaunchWizardStep,
} from "@/components/ui/launch-configure-wizard-stepper";
import {
  ADOBE_LAUNCH_EMBED_ENVIRONMENTS,
  type AdobeLaunchEmbedEnvironment,
} from "@/lib/adobe-launch-setup";
import {
  generateLaunchPropertyName,
  isLaunchConfigurationComplete,
  parseReactorPropertiesResponse,
  propertyOptionLabel,
  type LaunchPropertyOption,
} from "@/lib/launch-connect-options";
import {
  getAdobeAuthToken,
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
    scope: pick("scope", "scopes", "oauthScope"),
    access_token: pick("access_token", "accessToken"),
    organization_id: pick("organization_id", "organizationId"),
    company_id: pick("company_id", "companyId"),
    property_mode: pick("property_mode", "propertyMode"),
    property_id: pick("property_id", "propertyId"),
    selected_existing_property: pick("selected_existing_property", "propertyId"),
    property_name: pick("property_name", "propertyName"),
    domain: pick("domain"),
    report_suite_dev: pick("report_suite_dev", "reportSuiteDev"),
    report_suite_staging: pick("report_suite_staging", "reportSuiteStaging"),
    report_suite_prod: pick("report_suite_prod", "reportSuiteProd"),
    launch_embed_environment: pick(
      "launch_embed_environment",
      "launchEmbedEnvironment",
      "environment"
    ),
  };
}

function resolveInitialStep(restored: ReturnType<typeof normalizeInitialSchema>): LaunchWizardStep {
  if (isLaunchConfigurationComplete(restored as Record<string, unknown>)) return 4;
  if (
    restored.report_suite_dev ||
    restored.report_suite_staging ||
    restored.report_suite_prod
  ) {
    return 3;
  }
  if (
    restored.organization_id &&
    (restored.property_id || restored.selected_existing_property || restored.property_name)
  ) {
    return 2;
  }
  if (restored.client_id && (restored.organization_id || restored.access_token)) return 2;
  return 1;
}

async function saveLaunchIntegrationConfig(input: {
  onIntegrationConnect?: (credentials: Record<string, string>) => Promise<void>;
  clientId: string;
  clientSecret: string;
  organizationId: string;
  companyId: string;
  propertyMode: "existing" | "new";
  selectedPropertyId: string;
  propertyName: string;
  domain: string;
  reportSuiteDev: string;
  reportSuiteStaging: string;
  reportSuiteProd: string;
  embedEnvironment: AdobeLaunchEmbedEnvironment;
  scope: string;
  setConfigSaved: (saved: boolean) => void;
}): Promise<void> {
  if (!input.onIntegrationConnect) {
    throw new Error("Integration connect handler is not configured.");
  }
  await input.onIntegrationConnect({
    clientId: input.clientId.trim(),
    clientSecret: input.clientSecret.trim(),
    organizationId: input.organizationId.trim(),
    companyId: input.companyId.trim(),
    propertyId: input.propertyMode === "existing" ? input.selectedPropertyId.trim() : "",
    propertyName: input.propertyName.trim(),
    propertyMode: input.propertyMode,
    domain: input.domain.trim(),
    reportSuiteDev: input.reportSuiteDev.trim(),
    reportSuiteStaging: input.reportSuiteStaging.trim(),
    reportSuiteProd: input.reportSuiteProd.trim(),
    launchEmbedEnvironment: input.embedEnvironment,
    scope: input.scope.trim(),
  });
  input.setConfigSaved(true);
  toast({
    title: "Adobe Launch connected",
    description:
      "Launch configuration saved to App Integrations. Auto Heal will reuse this connection.",
  });
}

async function saveLaunchProjectConfig(input: {
  projectId: number;
  projectName: string;
  schemaPayload: Record<string, unknown>;
  setConfigSaved: (saved: boolean) => void;
  onConfigurationSaved?: () => void;
}): Promise<void> {
  const projectDetailsStr = sessionStorage.getItem("project_complete_details");
  const projectDetails = projectDetailsStr ? JSON.parse(projectDetailsStr) : {};
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/configure`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: input.projectId,
      auto_tag_schema_details: {
        project_id: input.projectId,
        project_name: input.projectName,
        created_at: new Date().toISOString(),
        ...input.schemaPayload,
      },
      auto_tag_project_details: projectDetails,
    }),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = (result as { detail?: unknown })?.detail;
    throw new Error(typeof detail === "string" ? detail : "Failed to save configuration");
  }
  input.setConfigSaved(true);
  input.onConfigurationSaved?.();
  toast({
    title: "Configuration saved",
    description:
      "Adobe Launch configuration verified and stored. Auto Heal will reuse this setup.",
  });
}

export type LaunchConfigureWizardProps = {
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

export function LaunchConfigureWizard({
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
}: LaunchConfigureWizardProps) {
  const restored = normalizeInitialSchema(initialSchema);
  const [step, setStep] = useState<LaunchWizardStep>(() => resolveInitialStep(restored));
  const [isBusy, setIsBusy] = useState(false);
  const [configSaved, setConfigSaved] = useState(false);

  const [clientId, setClientId] = useState(asString(restored.client_id));
  const [clientSecret, setClientSecret] = useState(asString(restored.client_secret));
  const [scope, setScope] = useState(String(restored.scope ?? DEFAULT_SCOPE));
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
  const [properties, setProperties] = useState<LaunchPropertyOption[]>([]);
  const [propertiesLoading, setPropertiesLoading] = useState(false);

  const [reportSuiteDev, setReportSuiteDev] = useState(asString(restored.report_suite_dev));
  const [reportSuiteStaging, setReportSuiteStaging] = useState(
    asString(restored.report_suite_staging)
  );
  const [reportSuiteProd, setReportSuiteProd] = useState(asString(restored.report_suite_prod));
  const [embedEnvironment, setEmbedEnvironment] = useState<AdobeLaunchEmbedEnvironment>(
    (restored.launch_embed_environment as AdobeLaunchEmbedEnvironment) ?? "staging"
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
      setPropertyName(generateLaunchPropertyName(projectDomain, project.platform));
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
      setProperties(parseReactorPropertiesResponse(data?.data));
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

  useEffect(() => {
    if (step === 2) loadCompanies().catch(() => {});
  }, [step, loadCompanies]);

  useEffect(() => {
    if (step === 2 && propertyMode === "existing") loadProperties().catch(() => {});
  }, [step, propertyMode, loadProperties]);

  const handlePropertySelect = useCallback(
    (propertyId: string) => {
      setSelectedPropertyId(propertyId);
      const row = properties.find((item) => item.id === propertyId);
      if (row) {
        setPropertyName(row.name);
        if (row.domains?.[0]) setDomain(row.domains[0]);
      }
    },
    [properties]
  );

  const handlePropertyModeChange = useCallback(
    (mode: "existing" | "new") => {
      setPropertyMode(mode);
      setSelectedPropertyId("");
      if (mode === "new" && project?.domain && project.platform) {
        setDomain(project.domain);
        setPropertyName(generateLaunchPropertyName(project.domain, project.platform));
      }
    },
    [project]
  );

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
      toast({
        title: "Connected",
        description: "Adobe credentials verified. Select your Launch property next.",
      });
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

  const handleNextFromProperty = () => {
    if (!organizationId.trim() || !companyId.trim()) {
      toast({
        title: "Organization required",
        description: "Organization ID and Company ID are required.",
        variant: "destructive",
      });
      return;
    }
    if (propertyMode === "existing") {
      if (!selectedPropertyId.trim()) {
        toast({
          title: "Property required",
          description: "Select an existing Launch property to continue.",
          variant: "destructive",
        });
        return;
      }
      const row = properties.find((p) => p.id === selectedPropertyId);
      if (row) {
        setPropertyName(row.name);
        if (row.domains?.[0]) setDomain(row.domains[0]);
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
    }
    setStep(3);
  };

  const handleNextFromAnalytics = () => {
    if (!reportSuiteDev.trim() || !reportSuiteStaging.trim() || !reportSuiteProd.trim()) {
      toast({
        title: "Report suites required",
        description: "Development, Staging, and Production report suite IDs are required.",
        variant: "destructive",
      });
      return;
    }
    setStep(4);
  };

  const handleBack = () => {
    if (step > 1) setStep((step - 1) as LaunchWizardStep);
  };

  const buildSchemaPayload = useMemo(
    () => ({
      property_mode: propertyMode,
      selected_existing_property:
        propertyMode === "existing" ? selectedPropertyId.trim() : "",
      property_id: propertyMode === "existing" ? selectedPropertyId.trim() : "",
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
      report_suite_dev: reportSuiteDev.trim(),
      report_suite_staging: reportSuiteStaging.trim(),
      report_suite_prod: reportSuiteProd.trim(),
      launch_embed_environment: embedEnvironment,
    }),
    [
      propertyMode,
      selectedPropertyId,
      propertyName,
      domain,
      clientId,
      clientSecret,
      scope,
      token,
      organizationId,
      companyId,
      reportSuiteDev,
      reportSuiteStaging,
      reportSuiteProd,
      embedEnvironment,
    ]
  );

  const handleSave = async () => {
    setIsBusy(true);
    try {
      if (saveMode === "integration") {
        await saveLaunchIntegrationConfig({
          onIntegrationConnect,
          clientId,
          clientSecret,
          organizationId,
          companyId,
          propertyMode,
          selectedPropertyId,
          propertyName,
          domain,
          reportSuiteDev,
          reportSuiteStaging,
          reportSuiteProd,
          embedEnvironment,
          scope,
          setConfigSaved,
        });
        return;
      }

      if (!projectId) {
        throw new Error("Project ID is required to save configuration.");
      }
      await saveLaunchProjectConfig({
        projectId,
        projectName: project?.name ?? `Project ${projectId}`,
        schemaPayload: buildSchemaPayload,
        setConfigSaved,
        onConfigurationSaved,
      });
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

  return (
    <div className="space-y-5">
      <LaunchConfigureWizardStepper activeStep={step} />

      <div className="rounded-lg border border-border bg-white p-5">
        <div className="mb-4 text-xs leading-relaxed text-muted-foreground">
          {saveMode === "integration" ? (
            <>
              <b>Flow:</b> Connect credentials → Select property → Configure Analytics report
              suites → Save. Configuration validates Launch access — Auto Heal deploys later using
              the saved config.
            </>
          ) : (
            <>
              Configure Adobe Launch once for this project. Save validates Reactor access and stores
              property + report suite mappings. Auto Heal reuses this configuration later.
            </>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {step === 1 && (
            <>
              <FormSection
                title="Adobe IMS credentials"
                description="Server-to-server credentials for Adobe Reactor API access."
              />
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchClientId" className={FIELD_LABEL_CLASS}>
                  Client ID *
                </Label>
                <Input
                  id="launchClientId"
                  className={FIELD_INPUT_CLASS}
                  value={clientId}
                  onChange={(e) => setClientId(e.target.value)}
                  placeholder="Adobe I/O Client ID"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchClientSecret" className={FIELD_LABEL_CLASS}>
                  Client Secret *
                </Label>
                <Input
                  id="launchClientSecret"
                  type="password"
                  className={FIELD_INPUT_CLASS}
                  value={clientSecret}
                  onChange={(e) => setClientSecret(e.target.value)}
                  placeholder="Adobe I/O Client Secret"
                />
              </div>
              <div className="col-span-2 flex flex-col gap-1.5">
                <Label htmlFor="launchScope" className={FIELD_LABEL_CLASS}>
                  Scope *
                </Label>
                <Input
                  id="launchScope"
                  className={FIELD_INPUT_CLASS}
                  value={scope}
                  onChange={(e) => setScope(e.target.value)}
                />
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <FormSection
                title="Launch property"
                description="Choose an existing property or define a new one to create during deploy."
              />
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchOrgId" className={FIELD_LABEL_CLASS}>
                  Organization ID *
                </Label>
                <Input
                  id="launchOrgId"
                  className={FIELD_INPUT_CLASS}
                  value={organizationId}
                  onChange={(e) => setOrganizationId(e.target.value)}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchCompanyId" className={FIELD_LABEL_CLASS}>
                  Company ID *
                </Label>
                {companyOptions.length > 0 ? (
                  <Select value={companyId ?? undefined} onValueChange={setCompanyId}>
                    <SelectTrigger id="launchCompanyId" className={FIELD_SELECT_CLASS}>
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
                  <Input
                    id="launchCompanyId"
                    className={FIELD_INPUT_CLASS}
                    value={companyId}
                    onChange={(e) => setCompanyId(e.target.value)}
                  />
                )}
              </div>
              <div className="col-span-2 space-y-3">
                <Label className={FIELD_LABEL_CLASS}>Property type *</Label>
                <RadioGroup
                  value={propertyMode}
                  onValueChange={(v) => handlePropertyModeChange(v as "existing" | "new")}
                  className="flex flex-col gap-3 sm:flex-row sm:gap-6"
                >
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="existing" id="launch-property-existing" />
                    <Label htmlFor="launch-property-existing" className="cursor-pointer font-normal text-sm">
                      Use existing property
                    </Label>
                  </div>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="new" id="launch-property-new" />
                    <Label htmlFor="launch-property-new" className="cursor-pointer font-normal text-sm">
                      Create new property on deploy
                    </Label>
                  </div>
                </RadioGroup>
              </div>
              {propertyMode === "existing" ? (
                <div className="col-span-2 flex flex-col gap-1.5">
                  <Label htmlFor="launchPropertySelect" className={FIELD_LABEL_CLASS}>
                    Launch property *
                  </Label>
                  <Select
                    value={selectedPropertyId ?? undefined}
                    onValueChange={handlePropertySelect}
                    onOpenChange={(open) => {
                      if (open) loadProperties().catch(() => {});
                    }}
                    disabled={propertiesLoading}
                  >
                    <SelectTrigger id="launchPropertySelect" className={FIELD_SELECT_CLASS}>
                      <SelectValue
                        placeholder={
                          propertiesLoading ? "Loading properties…" : "Select a property"
                        }
                      />
                    </SelectTrigger>
                    <SelectContent>
                      {properties.map((prop) => (
                        <SelectItem key={prop.id} value={prop.id}>
                          {propertyOptionLabel(prop)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              ) : (
                <>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="launchPropertyName" className={FIELD_LABEL_CLASS}>
                      Property name *
                    </Label>
                    <Input
                      id="launchPropertyName"
                      className={FIELD_INPUT_CLASS}
                      value={propertyName}
                      onChange={(e) => setPropertyName(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="launchDomain" className={FIELD_LABEL_CLASS}>
                      Website domain *
                    </Label>
                    <Input
                      id="launchDomain"
                      className={FIELD_INPUT_CLASS}
                      value={domain}
                      onChange={(e) => setDomain(e.target.value)}
                      readOnly={Boolean(project?.domain) && saveMode === "project"}
                    />
                  </div>
                </>
              )}
            </>
          )}

          {step === 3 && (
            <>
              <FormSection
                title="Adobe Analytics report suites"
                description="Map Development, Staging, and Production report suites to Launch environments."
              />
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchRsDev" className={FIELD_LABEL_CLASS}>
                  Development report suite *
                </Label>
                <Input
                  id="launchRsDev"
                  className={FIELD_INPUT_CLASS}
                  value={reportSuiteDev}
                  onChange={(e) => setReportSuiteDev(e.target.value)}
                  placeholder="Dev RSID"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchRsStaging" className={FIELD_LABEL_CLASS}>
                  Staging report suite *
                </Label>
                <Input
                  id="launchRsStaging"
                  className={FIELD_INPUT_CLASS}
                  value={reportSuiteStaging}
                  onChange={(e) => setReportSuiteStaging(e.target.value)}
                  placeholder="Staging RSID"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchRsProd" className={FIELD_LABEL_CLASS}>
                  Production report suite *
                </Label>
                <Input
                  id="launchRsProd"
                  className={FIELD_INPUT_CLASS}
                  value={reportSuiteProd}
                  onChange={(e) => setReportSuiteProd(e.target.value)}
                  placeholder="Production RSID"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="launchEmbedEnv" className={FIELD_LABEL_CLASS}>
                  Launch embed environment{" "}
                  <span className="normal-case text-muted-foreground">(optional)</span>
                </Label>
                <Select
                  value={embedEnvironment}
                  onValueChange={(v) => setEmbedEnvironment(v as AdobeLaunchEmbedEnvironment)}
                >
                  <SelectTrigger id="launchEmbedEnv" className={FIELD_SELECT_CLASS}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ADOBE_LAUNCH_EMBED_ENVIRONMENTS.map((opt) => (
                      <SelectItem key={opt.value} value={opt.value}>
                        {opt.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </>
          )}

          {step === 4 && (
            <div className="col-span-2 rounded-lg border border-border bg-muted/20 p-4 text-xs leading-relaxed">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <p>
                  <span className="font-medium text-foreground">Organization:</span> {organizationId}
                </p>
                <p>
                  <span className="font-medium text-foreground">Company:</span> {companyId}
                </p>
                <p>
                  <span className="font-medium text-foreground">Property:</span>{" "}
                  {propertyName}{" "}
                  {selectedPropertyId ? `(${selectedPropertyId})` : ""}
                </p>
                <p>
                  <span className="font-medium text-foreground">Property type:</span> {propertyMode}
                </p>
                <p>
                  <span className="font-medium text-foreground">Dev RSID:</span> {reportSuiteDev}
                </p>
                <p>
                  <span className="font-medium text-foreground">Staging RSID:</span>{" "}
                  {reportSuiteStaging}
                </p>
                <p>
                  <span className="font-medium text-foreground">Production RSID:</span>{" "}
                  {reportSuiteProd}
                </p>
                <p>
                  <span className="font-medium text-foreground">Embed environment:</span>{" "}
                  {embedEnvironment}
                </p>
              </div>
              <p className="mt-3 text-muted-foreground">
                Saving validates Launch access via the Reactor API and stores this configuration.
                No deployment occurs until Auto Heal runs.
              </p>
            </div>
          )}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4">
          {step > 1 ? (
            <Button
              type="button"
              variant="outline"
              className="text-sm"
              onClick={handleBack}
              disabled={isBusy}
            >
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
            {step === 1 && (
              <Button
                type="button"
                className="text-sm font-semibold"
                onClick={() => void handleConnect()}
                disabled={
                  isBusy || !clientId.trim() || !clientSecret.trim() || !(scope || DEFAULT_SCOPE).trim()
                }
              >
                {isBusy ? "Connecting…" : "Connect"}
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            )}
            {step === 2 && (
              <Button
                type="button"
                className="text-sm font-semibold"
                onClick={handleNextFromProperty}
                disabled={isBusy}
              >
                Next
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            )}
            {step === 3 && (
              <Button
                type="button"
                className="text-sm font-semibold"
                onClick={handleNextFromAnalytics}
                disabled={isBusy}
              >
                Next
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
            )}
            {step !== 1 && step !== 2 && step !== 3 && (
              <Button
                type="button"
                className="text-sm font-semibold"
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
                <Database className="ml-2 h-4 w-4" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
