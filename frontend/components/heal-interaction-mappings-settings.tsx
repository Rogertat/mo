"use client"

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import { GitBranch, Loader2, Plus, RefreshCw, Save, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Separator } from "@/components/ui/separator"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { toast } from "@/components/ui/use-toast"
import {
  fetchHealInteractionMappingsPayload,
  saveHealInteractionMappingsPayload,
  type HealInteractionMappingsApiPayload,
} from "@/lib/heal-interaction-config"

type MappingSection =
  | "interaction_triggers"
  | "issue_types"
  | "form_phases"
  | "path_roots"
  | "scenarios"
  | "flags"

const SECTION_LABELS: Record<MappingSection, string> = {
  interaction_triggers: "Interaction → Triggers",
  issue_types: "Issue Type → Interaction",
  form_phases: "Form Phase → Triggers",
  path_roots: "Path Root → Interaction",
  scenarios: "Scenario → Issue Types",
  flags: "Infrastructure & Flags",
}

function splitCsv(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean)
}

function joinCsv(values: readonly string[] | undefined): string {
  return (values || []).join(", ")
}

function normalizeScenarioIdLines(value: string): string[] {
  return value
    .split("\n")
    .map((line) => line.trim().toLowerCase())
    .filter(Boolean)
}

function renameStringMapKey(
  map: Record<string, string> | undefined,
  oldKey: string,
  newKey: string,
  value: string
): Record<string, string> {
  const next = { ...(map || {}) }
  delete next[oldKey]
  if (newKey.trim()) next[newKey.trim()] = value
  return next
}

function setStringMapValue(
  map: Record<string, string> | undefined,
  key: string,
  value: string
): Record<string, string> {
  return { ...(map || {}), [key]: value }
}

function deleteStringMapKey(
  map: Record<string, string> | undefined,
  key: string
): Record<string, string> {
  const next = { ...(map || {}) }
  delete next[key]
  return next
}

function renameStringListMapKey(
  map: Record<string, readonly string[]> | undefined,
  oldKey: string,
  newKey: string,
  value: readonly string[],
  normalizeKey: (key: string) => string = (key) => key.trim()
): Record<string, string[]> {
  const next: Record<string, string[]> = { ...(map || {}) } as Record<string, string[]>
  delete next[oldKey]
  const normalized = normalizeKey(newKey)
  if (normalized) next[normalized] = [...value]
  return next
}

function setStringListMapValue(
  map: Record<string, readonly string[]> | undefined,
  key: string,
  value: readonly string[]
): Record<string, string[]> {
  return { ...((map || {}) as Record<string, string[]>), [key]: [...value] }
}

function deleteStringListMapKey(
  map: Record<string, readonly string[]> | undefined,
  key: string
): Record<string, string[]> {
  const next: Record<string, string[]> = { ...(map || {}) } as Record<string, string[]>
  delete next[key]
  return next
}

function emptyPayload(): HealInteractionMappingsApiPayload {
  return {
    interaction_trigger_types: {},
    issue_type_to_interaction: {},
    form_phase_trigger_types: {},
    path_roots_by_interaction: {},
    scenario_issue_types: {},
    launch_infrastructure_scenario_ids: [],
    interaction_types_requiring_rules: [],
    interaction_types_requiring_data_layer: [],
  }
}

export function HealInteractionMappingsSettings() {
  const [activeSection, setActiveSection] = useState<MappingSection>("interaction_triggers")
  const [payload, setPayload] = useState<HealInteractionMappingsApiPayload>(emptyPayload())
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)

  const loadMappings = useCallback(async () => {
    setIsLoading(true)
    try {
      const data = await fetchHealInteractionMappingsPayload()
      setPayload({
        ...emptyPayload(),
        ...data,
        interaction_trigger_types: data.interaction_trigger_types || {},
        issue_type_to_interaction: data.issue_type_to_interaction || {},
        form_phase_trigger_types: data.form_phase_trigger_types || {},
        path_roots_by_interaction: data.path_roots_by_interaction || {},
        scenario_issue_types: data.scenario_issue_types || {},
        launch_infrastructure_scenario_ids: data.launch_infrastructure_scenario_ids || [],
        interaction_types_requiring_rules: data.interaction_types_requiring_rules || [],
        interaction_types_requiring_data_layer: data.interaction_types_requiring_data_layer || [],
      })
    } catch (error) {
      toast({
        title: "Failed to load mappings",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadMappings().catch(() => {})
  }, [loadMappings])

  const interactionOptions = useMemo(() => {
    const keys = new Set<string>([
      ...Object.keys(payload.interaction_trigger_types || {}),
      ...Object.values(payload.issue_type_to_interaction || {}),
      ...Object.keys(payload.path_roots_by_interaction || {}),
      "Page Load",
    ])
    return [...keys].sort((a, b) => a.localeCompare(b))
  }, [payload])

  const handleSave = async () => {
    setIsSaving(true)
    try {
      await saveHealInteractionMappingsPayload(payload)
      toast({
        title: "Mappings saved",
        description: "Heal interaction configuration updated for all instances.",
      })
    } catch (error) {
      toast({
        title: "Save failed",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsSaving(false)
    }
  }

  const updateInteractionTriggers = (interaction: string, triggersCsv: string, previousKey?: string) => {
    setPayload((current) => {
      const next = { ...(current.interaction_trigger_types || {}) }
      if (previousKey && previousKey !== interaction) {
        delete next[previousKey]
      }
      const triggers = splitCsv(triggersCsv)
      if (interaction.trim() && triggers.length > 0) {
        next[interaction.trim()] = triggers
      } else if (interaction.trim()) {
        delete next[interaction.trim()]
      }
      return { ...current, interaction_trigger_types: next }
    })
  }

  const removeInteractionTriggerRow = (interaction: string) => {
    setPayload((current) => {
      const next = { ...(current.interaction_trigger_types || {}) }
      delete next[interaction]
      return { ...current, interaction_trigger_types: next }
    })
  }

  const renameIssueTypeKey = (issueType: string, newKey: string, interaction: string) => {
    setPayload((current) => ({
      ...current,
      issue_type_to_interaction: renameStringMapKey(
        current.issue_type_to_interaction,
        issueType,
        newKey,
        interaction
      ),
    }))
  }

  const setIssueTypeInteraction = (issueType: string, interaction: string) => {
    setPayload((current) => ({
      ...current,
      issue_type_to_interaction: setStringMapValue(
        current.issue_type_to_interaction,
        issueType,
        interaction
      ),
    }))
  }

  const removeIssueTypeRow = (issueType: string) => {
    setPayload((current) => ({
      ...current,
      issue_type_to_interaction: deleteStringMapKey(
        current.issue_type_to_interaction,
        issueType
      ),
    }))
  }

  const renameFormPhaseKey = (phase: string, newKey: string, triggers: readonly string[]) => {
    setPayload((current) => ({
      ...current,
      form_phase_trigger_types: renameStringListMapKey(
        current.form_phase_trigger_types,
        phase,
        newKey,
        triggers
      ),
    }))
  }

  const setFormPhaseTriggers = (phase: string, triggersCsv: string) => {
    setPayload((current) => ({
      ...current,
      form_phase_trigger_types: setStringListMapValue(
        current.form_phase_trigger_types,
        phase,
        splitCsv(triggersCsv)
      ),
    }))
  }

  const removeFormPhaseRow = (phase: string) => {
    setPayload((current) => ({
      ...current,
      form_phase_trigger_types: deleteStringListMapKey(
        current.form_phase_trigger_types,
        phase
      ),
    }))
  }

  const renamePathRootKey = (interaction: string, newKey: string, roots: readonly string[]) => {
    setPayload((current) => ({
      ...current,
      path_roots_by_interaction: renameStringListMapKey(
        current.path_roots_by_interaction,
        interaction,
        newKey,
        roots
      ),
    }))
  }

  const setPathRootValues = (interaction: string, rootsCsv: string) => {
    setPayload((current) => ({
      ...current,
      path_roots_by_interaction: setStringListMapValue(
        current.path_roots_by_interaction,
        interaction,
        splitCsv(rootsCsv)
      ),
    }))
  }

  const removePathRootRow = (interaction: string) => {
    setPayload((current) => ({
      ...current,
      path_roots_by_interaction: deleteStringListMapKey(
        current.path_roots_by_interaction,
        interaction
      ),
    }))
  }

  const renameScenarioKey = (scenarioId: string, newKey: string, issueTypes: readonly string[]) => {
    setPayload((current) => ({
      ...current,
      scenario_issue_types: renameStringListMapKey(
        current.scenario_issue_types,
        scenarioId,
        newKey,
        issueTypes,
        (key) => key.trim().toLowerCase()
      ),
    }))
  }

  const setScenarioIssueTypes = (scenarioId: string, issueTypesCsv: string) => {
    setPayload((current) => ({
      ...current,
      scenario_issue_types: setStringListMapValue(
        current.scenario_issue_types,
        scenarioId,
        splitCsv(issueTypesCsv)
      ),
    }))
  }

  const removeScenarioRow = (scenarioId: string) => {
    setPayload((current) => ({
      ...current,
      scenario_issue_types: deleteStringListMapKey(
        current.scenario_issue_types,
        scenarioId
      ),
    }))
  }

  const setLaunchInfrastructureScenarioIds = (value: string) => {
    setPayload((current) => ({
      ...current,
      launch_infrastructure_scenario_ids: normalizeScenarioIdLines(value),
    }))
  }

  const renderInteractionTriggers = () => {
    const rows = Object.entries(payload.interaction_trigger_types || {})
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Map each interaction bucket to canonical Define Goals trigger tokens used during Auto-Heal
          matching (e.g. Click → click, interaction).
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Interaction</TableHead>
              <TableHead>Canonical triggers (comma-separated)</TableHead>
              <TableHead className="w-[80px]" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([interaction, triggers]) => (
              <TableRow key={interaction}>
                <TableCell>
                  <Input
                    value={interaction}
                    onChange={(e) =>
                      updateInteractionTriggers(e.target.value, joinCsv(triggers), interaction)
                    }
                  />
                </TableCell>
                <TableCell>
                  <Input
                    value={joinCsv(triggers)}
                    onChange={(e) => updateInteractionTriggers(interaction, e.target.value)}
                    placeholder="click, interaction"
                  />
                </TableCell>
                <TableCell>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removeInteractionTriggerRow(interaction)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => updateInteractionTriggers("New Interaction", "click")}
        >
          <Plus className="h-4 w-4 mr-2" />
          Add interaction
        </Button>
      </div>
    )
  }

  const renderIssueTypes = () => {
    const rows = Object.entries(payload.issue_type_to_interaction || {})
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Connect audit issue type labels to interaction buckets for heal row classification.
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Issue type</TableHead>
              <TableHead>Interaction</TableHead>
              <TableHead className="w-[80px]" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([issueType, interaction]) => (
              <TableRow key={issueType}>
                <TableCell>
                  <Input
                    value={issueType}
                    onChange={(e) => renameIssueTypeKey(issueType, e.target.value, interaction)}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    list="heal-interaction-options"
                    value={interaction}
                    onChange={(e) => setIssueTypeInteraction(issueType, e.target.value)}
                  />
                </TableCell>
                <TableCell>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removeIssueTypeRow(issueType)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <datalist id="heal-interaction-options">
          {interactionOptions.map((option) => (
            <option key={option} value={option} />
          ))}
        </datalist>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setPayload((current) => ({
              ...current,
              issue_type_to_interaction: {
                ...(current.issue_type_to_interaction || {}),
                "New Issue Type": "Click",
              },
            }))
          }
        >
          <Plus className="h-4 w-4 mr-2" />
          Add issue type
        </Button>
      </div>
    )
  }

  const renderFormPhases = () => {
    const rows = Object.entries(payload.form_phase_trigger_types || {})
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Map form_tracking scenario phases (formstart, formsubmit, …) to allowed canonical triggers.
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Phase key</TableHead>
              <TableHead>Triggers</TableHead>
              <TableHead className="w-[80px]" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([phase, triggers]) => (
              <TableRow key={phase}>
                <TableCell>
                  <Input
                    value={phase}
                    onChange={(e) => renameFormPhaseKey(phase, e.target.value, triggers)}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    value={joinCsv(triggers)}
                    onChange={(e) => setFormPhaseTriggers(phase, e.target.value)}
                  />
                </TableCell>
                <TableCell>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removeFormPhaseRow(phase)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setPayload((current) => ({
              ...current,
              form_phase_trigger_types: {
                ...(current.form_phase_trigger_types || {}),
                formstart: ["focus"],
              },
            }))
          }
        >
          <Plus className="h-4 w-4 mr-2" />
          Add phase
        </Button>
      </div>
    )
  }

  const renderPathRoots = () => {
    const rows = Object.entries(payload.path_roots_by_interaction || {})
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Map first-segment data layer path roots to interaction buckets (e.g. form → Form).
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Interaction</TableHead>
              <TableHead>Path roots</TableHead>
              <TableHead className="w-[80px]" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([interaction, roots]) => (
              <TableRow key={interaction}>
                <TableCell>
                  <Input
                    value={interaction}
                    onChange={(e) => renamePathRootKey(interaction, e.target.value, roots)}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    value={joinCsv(roots)}
                    onChange={(e) => setPathRootValues(interaction, e.target.value)}
                    placeholder="form, formfield"
                  />
                </TableCell>
                <TableCell>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removePathRootRow(interaction)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setPayload((current) => ({
              ...current,
              path_roots_by_interaction: {
                ...(current.path_roots_by_interaction || {}),
                Click: ["internalcampaign"],
              },
            }))
          }
        >
          <Plus className="h-4 w-4 mr-2" />
          Add path root group
        </Button>
      </div>
    )
  }

  const renderScenarios = () => {
    const rows = Object.entries(payload.scenario_issue_types || {})
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Map audit scenario_id values to issue type labels used for heal classification.
        </p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Scenario ID</TableHead>
              <TableHead>Issue types</TableHead>
              <TableHead className="w-[80px]" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([scenarioId, issueTypes]) => (
              <TableRow key={scenarioId}>
                <TableCell>
                  <Input
                    value={scenarioId}
                    onChange={(e) => renameScenarioKey(scenarioId, e.target.value, issueTypes)}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    value={joinCsv(issueTypes)}
                    onChange={(e) => setScenarioIssueTypes(scenarioId, e.target.value)}
                    placeholder="Button / CTA"
                  />
                </TableCell>
                <TableCell>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removeScenarioRow(scenarioId)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setPayload((current) => ({
              ...current,
              scenario_issue_types: {
                ...(current.scenario_issue_types || {}),
                new_scenario_id: ["Tag presence"],
              },
            }))
          }
        >
          <Plus className="h-4 w-4 mr-2" />
          Add scenario
        </Button>
      </div>
    )
  }

  const renderFlags = () => (
    <div className="space-y-6">
      <div className="space-y-2">
        <Label htmlFor="infra-scenarios">Launch infrastructure scenario IDs</Label>
        <p className="text-sm text-muted-foreground">
          One scenario_id per line. These heals configure Launch/library only — no site data layer push.
        </p>
        <Textarea
          id="infra-scenarios"
          rows={8}
          value={(payload.launch_infrastructure_scenario_ids || []).join("\n")}
          onChange={(e) => setLaunchInfrastructureScenarioIds(e.target.value)}
        />
      </div>
      <Separator />
      <div className="grid gap-6 md:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="requires-rules">Interactions requiring Launch rules</Label>
          <Input
            id="requires-rules"
            value={joinCsv(payload.interaction_types_requiring_rules)}
            onChange={(e) =>
              setPayload((current) => ({
                ...current,
                interaction_types_requiring_rules: splitCsv(e.target.value),
              }))
            }
            placeholder="Form, Click, Scroll"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="requires-datalayer">Interactions requiring site data layer push</Label>
          <Input
            id="requires-datalayer"
            value={joinCsv(payload.interaction_types_requiring_data_layer)}
            onChange={(e) =>
              setPayload((current) => ({
                ...current,
                interaction_types_requiring_data_layer: splitCsv(e.target.value),
              }))
            }
            placeholder="Form, Click, Scroll"
          />
        </div>
      </div>
    </div>
  )

  const sectionContent: Record<MappingSection, () => ReactNode> = {
    interaction_triggers: renderInteractionTriggers,
    issue_types: renderIssueTypes,
    form_phases: renderFormPhases,
    path_roots: renderPathRoots,
    scenarios: renderScenarios,
    flags: renderFlags,
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
            <GitBranch className="h-5 w-5" />
            Heal Interaction Mappings
          </h3>
          <p className="text-sm text-muted-foreground max-w-3xl">
            Configure how audit scenarios, issue types, and Define Goals trigger tokens map to
            Adobe Auto-Heal interactions. Changes apply instance-wide after save.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" disabled={isLoading} onClick={() => loadMappings().catch(() => {})}>
            {isLoading ? (
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            ) : (
              <RefreshCw className="h-4 w-4 mr-2" />
            )}
            Reload
          </Button>
          <Button
            type="button"
            className="bg-[#198754] text-white hover:bg-[#16784A]"
            disabled={isLoading || isSaving}
            onClick={() => void handleSave()}
          >
            {isSaving ? (
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            ) : (
              <Save className="h-4 w-4 mr-2" />
            )}
            Save mappings
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {(Object.keys(SECTION_LABELS) as MappingSection[]).map((section) => (
          <button
            key={section}
            type="button"
            onClick={() => setActiveSection(section)}
            className={[
              "rounded-md border px-3 py-1.5 text-sm transition-colors",
              activeSection === section
                ? "border-[#198754] bg-[#198754] text-white"
                : "border-[#E5E7EB] bg-white text-[#5F6368] hover:text-[#202124]",
            ].join(" ")}
          >
            {SECTION_LABELS[section]}
          </button>
        ))}
      </div>

      <div className="rounded-xl border bg-card p-6 shadow-sm">
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading mappings from database…
          </div>
        ) : (
          sectionContent[activeSection]()
        )}
      </div>
    </div>
  )
}
