"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import {
  ADOBE_LAUNCH_EMBED_ENVIRONMENTS,
  type AdobeLaunchEmbedEnvironment,
  type AdobeLaunchSetupSummary,
  fetchLaunchSetupSummary,
} from "@/lib/adobe-launch-setup"
import { cn } from "@/lib/utils"
import { CheckCircle2, Circle, Loader2, RefreshCw, XCircle } from "lucide-react"

export type AdobeReactorPropertyRow = {
  id: string
  name: string
  domains?: string[]
}

type AdobeLaunchConfigureSectionProps = {
  projectId: number
  accessToken: string
  apiKey: string
  organizationId: string
  companyId: string
  propertyMode: "existing" | "new"
  selectedProperty: string
  propertyName: string
  domain: string
  reportSuiteDev: string
  reportSuiteStaging: string
  reportSuiteProd: string
  embedEnvironment: AdobeLaunchEmbedEnvironment
  existingProperties: AdobeReactorPropertyRow[]
  loadingProperties: boolean
  propertiesFetchError: string | null
  onOrganizationIdChange: (value: string) => void
  onCompanyIdChange: (value: string) => void
  onPropertyModeChange: (mode: "existing" | "new") => void
  onSelectedPropertyChange: (id: string, row?: AdobeReactorPropertyRow) => void
  onPropertyNameChange: (value: string) => void
  onDomainChange: (value: string) => void
  onReportSuiteDevChange: (value: string) => void
  onReportSuiteStagingChange: (value: string) => void
  onReportSuiteProdChange: (value: string) => void
  onEmbedEnvironmentChange: (value: AdobeLaunchEmbedEnvironment) => void
  onOrganizationIdBlur?: () => void
  onCompanyIdBlur?: () => void
  onPropertyNameBlur?: () => void
  onReportSuiteDevBlur?: () => void
  onReportSuiteStagingBlur?: () => void
  onReportSuiteProdBlur?: () => void
  onFetchProperties: () => void
  projectDomainHint?: string
}

function StatusBadge({ installed }: { installed: boolean }) {
  if (installed) {
    return (
      <Badge variant="outline" className="border-green-300 bg-green-50 text-green-800 gap-1">
        <CheckCircle2 className="h-3 w-3" />
        Installed
      </Badge>
    )
  }
  return (
    <Badge variant="outline" className="border-amber-300 bg-amber-50 text-amber-900 gap-1">
      <Circle className="h-3 w-3" />
      Will install on deploy
    </Badge>
  )
}

export function AdobeLaunchConfigureSection({
  projectId,
  accessToken,
  apiKey,
  organizationId,
  companyId,
  propertyMode,
  selectedProperty,
  propertyName,
  domain,
  reportSuiteDev,
  reportSuiteStaging,
  reportSuiteProd,
  embedEnvironment,
  existingProperties,
  loadingProperties,
  propertiesFetchError,
  onOrganizationIdChange,
  onCompanyIdChange,
  onPropertyModeChange,
  onSelectedPropertyChange,
  onPropertyNameChange,
  onDomainChange,
  onReportSuiteDevChange,
  onReportSuiteStagingChange,
  onReportSuiteProdChange,
  onEmbedEnvironmentChange,
  onOrganizationIdBlur,
  onCompanyIdBlur,
  onPropertyNameBlur,
  onReportSuiteDevBlur,
  onReportSuiteStagingBlur,
  onReportSuiteProdBlur,
  onFetchProperties,
  projectDomainHint,
}: AdobeLaunchConfigureSectionProps) {
  const [setupSummary, setSetupSummary] = useState<AdobeLaunchSetupSummary | null>(null)
  const [setupLoading, setSetupLoading] = useState(false)
  const [setupError, setSetupError] = useState<string | null>(null)

  const resolvedPropertyId =
    propertyMode === "existing" ? selectedProperty.trim() : ""

  const canLoadSetup =
    Boolean(resolvedPropertyId) &&
    Boolean(accessToken.trim()) &&
    Boolean(apiKey.trim()) &&
    Boolean(organizationId.trim())

  const loadSetupSummary = useCallback(async () => {
    if (!canLoadSetup || !resolvedPropertyId) return
    setSetupLoading(true)
    setSetupError(null)
    try {
      const summary = await fetchLaunchSetupSummary({
        propertyId: resolvedPropertyId,
        accessToken: accessToken.trim(),
        apiKey: apiKey.trim(),
        imsOrg: organizationId.trim(),
        projectId,
        reportSuiteDev,
        reportSuiteStaging,
        reportSuiteProd,
      })
      setSetupSummary(summary)
    } catch (error) {
      setSetupSummary(null)
      setSetupError(error instanceof Error ? error.message : "Failed to load Launch setup")
    } finally {
      setSetupLoading(false)
    }
  }, [
    accessToken,
    apiKey,
    canLoadSetup,
    organizationId,
    projectId,
    reportSuiteDev,
    reportSuiteStaging,
    reportSuiteProd,
    resolvedPropertyId,
  ])

  useEffect(() => {
    if (!canLoadSetup) {
      setSetupSummary(null)
      return
    }
    loadSetupSummary().catch(() => {})
  }, [canLoadSetup, loadSetupSummary])

  const selectedEmbed = useMemo(() => {
    const env = setupSummary?.environments.find(
      (row) => row.stage === embedEnvironment
    )
    return env ?? null
  }, [embedEnvironment, setupSummary?.environments])

  return (
    <div className="space-y-4">
      <Accordion
        type="multiple"
        defaultValue={["property", "analytics", "extensions", "environments", "catalog"]}
        className="w-full"
      >
        <AccordionItem value="property">
          <AccordionTrigger className="text-base font-semibold">
            Property configuration
          </AccordionTrigger>
          <AccordionContent className="space-y-4 pt-2">
            <div className="space-y-2">
              <Label htmlFor="organizationId">Organization ID</Label>
              <Input
                id="organizationId"
                placeholder="Enter your Adobe Organization ID"
                value={organizationId}
                onChange={(e) => onOrganizationIdChange(e.target.value)}
                onBlur={onOrganizationIdBlur}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="companyId">Company ID</Label>
              <Input
                id="companyId"
                placeholder="Enter your Adobe Company ID"
                value={companyId}
                onChange={(e) => onCompanyIdChange(e.target.value)}
                onBlur={onCompanyIdBlur}
                required
              />
            </div>
            <div className="space-y-3">
              <Label className="text-sm font-medium">Property type</Label>
              <RadioGroup
                value={propertyMode}
                onValueChange={(v) => onPropertyModeChange(v as "existing" | "new")}
                className="flex flex-col sm:flex-row sm:flex-wrap gap-3 sm:gap-6"
              >
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="existing" id="property-mode-existing" />
                  <Label htmlFor="property-mode-existing" className="font-normal cursor-pointer">
                    Use existing Launch property
                  </Label>
                </div>
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="new" id="property-mode-new" />
                  <Label htmlFor="property-mode-new" className="font-normal cursor-pointer">
                    Create new property on deploy
                  </Label>
                </div>
              </RadioGroup>
            </div>
            {propertyMode === "existing" && (
              <div className="space-y-2 w-full min-w-0">
                <Label htmlFor="selectExistingProperty">Launch property</Label>
                <p className="text-xs text-muted-foreground">
                  Loads from Adobe Reactor using credentials from Step 1.
                </p>
                <Select
                  value={selectedProperty || undefined}
                  onValueChange={(id) => {
                    const row = existingProperties.find((p) => p.id === id)
                    onSelectedPropertyChange(id, row)
                  }}
                  onOpenChange={(open) => {
                    if (open) onFetchProperties()
                  }}
                  disabled={loadingProperties}
                >
                  <SelectTrigger id="selectExistingProperty" className="w-full">
                    <SelectValue
                      placeholder={
                        loadingProperties
                          ? "Loading properties…"
                          : existingProperties.length === 0
                            ? "Open to load properties"
                            : "Select a property"
                      }
                    />
                  </SelectTrigger>
                  <SelectContent className="max-h-[min(400px,70vh)]">
                    {existingProperties.length === 0 ? (
                      <SelectItem value="__reactor_properties_empty__" disabled>
                        {loadingProperties ? "Loading…" : "No properties — check Step 1 and IDs"}
                      </SelectItem>
                    ) : (
                      existingProperties.map((prop) => (
                        <SelectItem key={prop.id} value={prop.id}>
                          {prop.name}
                        </SelectItem>
                      ))
                    )}
                  </SelectContent>
                </Select>
                {propertiesFetchError ? (
                  <p className="text-sm text-destructive">{propertiesFetchError}</p>
                ) : null}
              </div>
            )}
            {propertyMode === "new" && (
              <>
                <div className="space-y-2">
                  <Label htmlFor="propertyName">Property name</Label>
                  <Input
                    id="propertyName"
                    placeholder="Auto-generated property name"
                    value={propertyName}
                    onChange={(e) => onPropertyNameChange(e.target.value)}
                    onBlur={onPropertyNameBlur}
                    required
                    className="bg-muted/40"
                  />
                  <p className="text-xs text-muted-foreground">
                    Format: prefix|domain|platform from project metadata.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="domain">Website domain</Label>
                  <Input
                    id="domain"
                    value={domain}
                    onChange={(e) => onDomainChange(e.target.value)}
                    required
                    disabled
                    className="bg-muted/40"
                  />
                  {projectDomainHint ? (
                    <p className="text-xs text-muted-foreground">
                      From project: {projectDomainHint}
                    </p>
                  ) : null}
                </div>
              </>
            )}
          </AccordionContent>
        </AccordionItem>

        <AccordionItem value="analytics">
          <AccordionTrigger className="text-base font-semibold">
            Adobe Analytics integration
          </AccordionTrigger>
          <AccordionContent className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Report suite IDs map to Launch environments. The Analytics extension uses these
              when rules fire AppMeasurement beacons to <code className="text-xs">/b/ss/</code>.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="space-y-2">
                <Label htmlFor="reportSuiteDev">Development report suite</Label>
                <Input
                  id="reportSuiteDev"
                  placeholder="Dev RSID"
                  value={reportSuiteDev}
                  onChange={(e) => onReportSuiteDevChange(e.target.value)}
                  onBlur={onReportSuiteDevBlur}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="reportSuiteStaging">Staging report suite</Label>
                <Input
                  id="reportSuiteStaging"
                  placeholder="Staging RSID"
                  value={reportSuiteStaging}
                  onChange={(e) => onReportSuiteStagingChange(e.target.value)}
                  onBlur={onReportSuiteStagingBlur}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="reportSuiteProd">Production report suite</Label>
                <Input
                  id="reportSuiteProd"
                  placeholder="Production RSID"
                  value={reportSuiteProd}
                  onChange={(e) => onReportSuiteProdChange(e.target.value)}
                  onBlur={onReportSuiteProdBlur}
                  required
                />
              </div>
            </div>
            {setupSummary?.analytics_integration.environment_mapping.length ? (
              <div className="rounded-md border overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="text-left px-3 py-2 font-medium">Launch environment</th>
                      <th className="text-left px-3 py-2 font-medium">Report suite (RSID)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {setupSummary.analytics_integration.environment_mapping.map((row) => (
                      <tr key={row.stage} className="border-t">
                        <td className="px-3 py-2 capitalize">{row.stage}</td>
                        <td className="px-3 py-2 font-mono text-xs">{row.report_suite || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </AccordionContent>
        </AccordionItem>

        <AccordionItem value="extensions">
          <AccordionTrigger className="text-base font-semibold">
            Extensions
            {setupSummary ? (
              <span className="ml-2 text-xs font-normal text-muted-foreground">
                ({setupSummary.extensions_installed_count}/{setupSummary.extensions_required_count} on property)
              </span>
            ) : null}
          </AccordionTrigger>
          <AccordionContent className="space-y-3 pt-2">
            <p className="text-sm text-muted-foreground">
              Required Launch extensions for Auto-Heal deploy. Missing extensions are installed
              during implementation.
            </p>
            {propertyMode === "new" ? (
              <p className="text-sm text-muted-foreground rounded-md border border-dashed px-3 py-2">
                Select an existing property to inspect installed extensions, or save configuration
                and run deploy to install on a new property.
              </p>
            ) : null}
            {setupLoading ? (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading extension status…
              </div>
            ) : null}
            {setupError ? (
              <div className="flex items-start gap-2 text-sm text-destructive">
                <XCircle className="h-4 w-4 mt-0.5 shrink-0" />
                <span>{setupError}</span>
              </div>
            ) : null}
            <ul className="space-y-2">
              {(setupSummary?.extensions ?? [
                { id: "adobe-analytics", label: "Adobe Analytics", purpose: "AppMeasurement beacons", installed: false },
                { id: "client-data-layer", label: "Adobe Client Data Layer", purpose: "Data layer data elements", installed: false },
                { id: "common-analytics-plugins", label: "Common Analytics Plugins", purpose: "Scroll and plugin actions", installed: false },
                { id: "core", label: "Core", purpose: "Built-in Launch core", installed: false },
              ]).map((ext) => (
                <li
                  key={ext.id}
                  className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 rounded-md border px-3 py-2"
                >
                  <div>
                    <p className="font-medium text-sm">{ext.label}</p>
                    <p className="text-xs text-muted-foreground">{ext.purpose}</p>
                  </div>
                  <StatusBadge installed={ext.installed} />
                </li>
              ))}
            </ul>
            {canLoadSetup ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => loadSetupSummary().catch(() => {})}
                disabled={setupLoading}
              >
                <RefreshCw className={cn("h-4 w-4 mr-2", setupLoading && "animate-spin")} />
                Refresh property status
              </Button>
            ) : null}
          </AccordionContent>
        </AccordionItem>

        <AccordionItem value="environments">
          <AccordionTrigger className="text-base font-semibold">
            Environments &amp; embed script
          </AccordionTrigger>
          <AccordionContent className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Each Launch environment publishes a library URL. Add the embed script to your website
              template so <code className="text-xs">window._satellite</code> loads on audited pages.
            </p>
            <div className="space-y-2 max-w-xs">
              <Label htmlFor="embedEnvironment">Preferred embed environment</Label>
              <Select
                value={embedEnvironment}
                onValueChange={(v) =>
                  onEmbedEnvironmentChange(v as AdobeLaunchEmbedEnvironment)
                }
              >
                <SelectTrigger id="embedEnvironment">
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
            {selectedEmbed?.embed_script ? (
              <div className="space-y-1">
                <Label className="text-xs text-muted-foreground">Embed script ({embedEnvironment})</Label>
                <pre className="text-xs bg-muted rounded-md p-3 overflow-x-auto whitespace-pre-wrap break-all">
                  {selectedEmbed.embed_script}
                </pre>
              </div>
            ) : propertyMode === "existing" && canLoadSetup && !setupLoading ? (
              <p className="text-sm text-muted-foreground">
                No published library URL found for this environment yet. Run deploy to create
                environments and publish a library.
              </p>
            ) : null}
            {setupSummary?.environments.length ? (
              <div className="rounded-md border overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="text-left px-3 py-2 font-medium">Stage</th>
                      <th className="text-left px-3 py-2 font-medium">Name</th>
                      <th className="text-left px-3 py-2 font-medium">Library URL</th>
                    </tr>
                  </thead>
                  <tbody>
                    {setupSummary.environments.map((env) => (
                      <tr key={env.environment_id || env.stage} className="border-t">
                        <td className="px-3 py-2 capitalize">{env.stage}</td>
                        <td className="px-3 py-2">{env.name}</td>
                        <td className="px-3 py-2 font-mono text-xs break-all">
                          {env.library_url || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </AccordionContent>
        </AccordionItem>

        <AccordionItem value="catalog">
          <AccordionTrigger className="text-base font-semibold">
            Data elements &amp; rules (from Define Goals)
            {setupSummary?.deploy_catalog ? (
              <span className="ml-2 text-xs font-normal text-muted-foreground">
                ({setupSummary.deploy_catalog.data_element_count} elements,{" "}
                {setupSummary.deploy_catalog.rule_count} rules)
              </span>
            ) : null}
          </AccordionTrigger>
          <AccordionContent className="space-y-4 pt-2">
            <p className="text-sm text-muted-foreground">
              Preview of Launch artifacts generated from this project&apos;s Define Goals. Deploy
              and Auto-Heal create these data elements and rules in the connected property.
            </p>
            {setupSummary?.deploy_catalog.source === "none" ? (
              <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
                No Define Goals found for this project. Complete Define Goals with metrics,
                <code className="text-xs"> datalayer_event_name</code>, and eVar{" "}
                <code className="text-xs">data_layer_path</code> values before deploy.
              </p>
            ) : null}
            {setupSummary?.deploy_catalog.data_elements.length ? (
              <div className="space-y-2">
                <Label className="text-sm font-medium">Data elements</Label>
                <div className="rounded-md border overflow-hidden max-h-48 overflow-y-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/50 sticky top-0">
                      <tr>
                        <th className="text-left px-3 py-2 font-medium">Name</th>
                        <th className="text-left px-3 py-2 font-medium">Data layer path</th>
                        <th className="text-left px-3 py-2 font-medium">eVar</th>
                      </tr>
                    </thead>
                    <tbody>
                      {setupSummary.deploy_catalog.data_elements.map((row, idx) => (
                        <tr key={`${row.name}-${idx}`} className="border-t">
                          <td className="px-3 py-2 font-mono text-xs">{row.name}</td>
                          <td className="px-3 py-2 font-mono text-xs">{row.path}</td>
                          <td className="px-3 py-2 text-xs">{row.evar_name}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
            {setupSummary?.deploy_catalog.rules.length ? (
              <div className="space-y-2">
                <Label className="text-sm font-medium">Rules</Label>
                <div className="rounded-md border overflow-hidden max-h-48 overflow-y-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/50 sticky top-0">
                      <tr>
                        <th className="text-left px-3 py-2 font-medium">Name</th>
                        <th className="text-left px-3 py-2 font-medium">Metric</th>
                        <th className="text-left px-3 py-2 font-medium">Event key</th>
                        <th className="text-left px-3 py-2 font-medium">Trigger</th>
                      </tr>
                    </thead>
                    <tbody>
                      {setupSummary.deploy_catalog.rules.map((row, idx) => (
                        <tr key={`${row.name}-${idx}`} className="border-t">
                          <td className="px-3 py-2 font-mono text-xs">{row.name}</td>
                          <td className="px-3 py-2 text-xs">{row.metric_name}</td>
                          <td className="px-3 py-2 font-mono text-xs">{row.event_key}</td>
                          <td className="px-3 py-2 text-xs capitalize">{row.trigger_type}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
          </AccordionContent>
        </AccordionItem>
      </Accordion>
    </div>
  )
}
