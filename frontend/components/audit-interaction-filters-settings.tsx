"use client"

import { useCallback, useEffect, useState } from "react"
import { Filter, Loader2, RefreshCw, Save } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Separator } from "@/components/ui/separator"
import { toast } from "@/components/ui/use-toast"
import {
  auditInteractionFiltersStateToApiPayload,
  fetchAuditInteractionFiltersPayload,
  saveAuditInteractionFiltersPayload,
  type AuditInteractionFiltersApiPayload,
  type AuditInteractionFiltersState,
} from "@/lib/audit-interaction-filter-config"

function emptyState(): AuditInteractionFiltersState {
  return {
    filterKeys: [],
    scenarioFilterKey: {},
    scenarioFilterKeyPrefix: {},
    linkKindFilterKey: {},
    placementFilterKey: {},
    interactionKindFilterKey: {},
    logoHomeRule: {},
    defaultClickFilterKey: null,
    filterKeyToIssueTypes: {},
  }
}

function payloadToState(payload: AuditInteractionFiltersApiPayload): AuditInteractionFiltersState {
  return {
    filterKeys: (payload.filter_keys || []).map((item) => ({
      key: String(item.key || ""),
      label: String(item.label || item.key || ""),
      description: item.description ?? null,
      engine_gate: item.engine_gate ?? null,
      taxonomy_category_key: item.taxonomy_category_key ?? null,
      taxonomy_category_label: item.taxonomy_category_label ?? null,
      taxonomy_category_sort_order: Number(item.taxonomy_category_sort_order || 0),
      execution_profile: item.execution_profile ?? null,
      is_active: item.is_active !== false,
      sort_order: Number(item.sort_order || 0),
      heal_issue_types: item.heal_issue_types || [],
    })),
    scenarioFilterKey: { ...(payload.scenario_filter_key || {}) },
    scenarioFilterKeyPrefix: { ...(payload.scenario_filter_key_prefix || {}) },
    linkKindFilterKey: { ...(payload.link_kind_filter_key || {}) },
    placementFilterKey: { ...(payload.placement_filter_key || {}) },
    interactionKindFilterKey: { ...(payload.interaction_kind_filter_key || {}) },
    logoHomeRule: { ...(payload.logo_home_rule || {}) },
    defaultClickFilterKey: payload.default_click_filter_key ?? null,
    filterKeyToIssueTypes: { ...(payload.filter_key_to_issue_types || {}) },
  }
}

export function AuditInteractionFiltersSettings() {
  const [state, setState] = useState<AuditInteractionFiltersState>(emptyState())
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)

  const loadFilters = useCallback(async () => {
    setIsLoading(true)
    try {
      const payload = await fetchAuditInteractionFiltersPayload()
      setState(payloadToState(payload))
    } catch (error) {
      toast({
        title: "Failed to load interaction filters",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadFilters()
  }, [loadFilters])

  const handleSave = async () => {
    setIsSaving(true)
    try {
      await saveAuditInteractionFiltersPayload(auditInteractionFiltersStateToApiPayload(state))
      toast({ title: "Interaction filters saved" })
      await loadFilters()
    } catch (error) {
      toast({
        title: "Failed to save interaction filters",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsSaving(false)
    }
  }

  const updateKey = (index: number, patch: Partial<(typeof state.filterKeys)[number]>) => {
    setState((prev) => ({
      ...prev,
      filterKeys: prev.filterKeys.map((item, idx) =>
        idx === index ? { ...item, ...patch } : item
      ),
    }))
  }

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-gray-200 bg-white p-6 text-sm text-gray-600">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading interaction filter registry...
      </div>
    )
  }

  return (
    <div className="space-y-4 rounded-lg border border-gray-200 bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Filter className="h-5 w-5 text-gray-700" />
          <div>
            <h2 className="text-lg font-semibold text-gray-900">Interaction filter registry</h2>
            <p className="text-sm text-gray-600">
              Manage interaction filter keys with taxonomy categories for scope and heal routing.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => void loadFilters()}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Reload
          </Button>
          <Button type="button" size="sm" disabled={isSaving} onClick={() => void handleSave()}>
            {isSaving ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Save className="mr-2 h-4 w-4" />}
            Save
          </Button>
        </div>
      </div>

      <Separator />

      <div className="space-y-4">
        {state.filterKeys.map((item, index) => (
          <div key={item.key} className="grid gap-3 rounded-md border border-gray-100 p-4 md:grid-cols-2">
            <div>
              <Label className="text-xs text-gray-600">Key</Label>
              <Input value={item.key} disabled className="mt-1 bg-gray-50" />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Label</Label>
              <Input
                value={item.label}
                className="mt-1"
                onChange={(e) => updateKey(index, { label: e.target.value })}
              />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Engine gate</Label>
              <Input
                value={item.engine_gate || ""}
                className="mt-1"
                onChange={(e) => updateKey(index, { engine_gate: e.target.value })}
              />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Category key</Label>
              <Input
                value={item.taxonomy_category_key || ""}
                className="mt-1"
                onChange={(e) => updateKey(index, { taxonomy_category_key: e.target.value })}
              />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Category label</Label>
              <Input
                value={item.taxonomy_category_label || ""}
                className="mt-1"
                onChange={(e) => updateKey(index, { taxonomy_category_label: e.target.value })}
              />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Category sort order</Label>
              <Input
                type="number"
                value={item.taxonomy_category_sort_order ?? 0}
                className="mt-1"
                onChange={(e) =>
                  updateKey(index, {
                    taxonomy_category_sort_order: Number(e.target.value || 0),
                  })
                }
              />
            </div>
            <div>
              <Label className="text-xs text-gray-600">Execution profile</Label>
              <Input
                value={item.execution_profile || ""}
                placeholder="light | medium | heavy"
                className="mt-1"
                onChange={(e) => updateKey(index, { execution_profile: e.target.value })}
              />
            </div>
            <div className="md:col-span-2">
              <Label className="text-xs text-gray-600">Description</Label>
              <Textarea
                value={item.description || ""}
                className="mt-1"
                rows={2}
                onChange={(e) => updateKey(index, { description: e.target.value })}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
