"use client"

import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { asString } from "@/lib/as-string"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  buildDefaultValues,
  type IntegrationFieldDef,
  type IntegrationFormConfig,
} from "@/lib/configuration/integration-forms"

function validateRequiredFields(
  formConfig: IntegrationFormConfig | undefined,
  values: Record<string, string | boolean>,
) {
  const missing: string[] = []
  for (const field of formConfig?.fields ?? []) {
    if (!field.key || !field.required || field.type === "section") continue
    const val = values[field.key]
    if (typeof val === "boolean") continue
    if (!asString(val)) missing.push(field.label ? field.label : field.key)
  }
  return missing
}

function IntegrationField({
  field,
  value,
  onChange,
  isSecretSaved,
}: Readonly<{
  field: IntegrationFieldDef
  value: string | boolean | undefined
  onChange: (key: string, next: string | boolean) => void
  isSecretSaved?: boolean
}>) {
  if (field.type === "section") {
    return (
      <div className="col-span-2 pt-2 first:pt-0">
        <div className="text-xs font-medium text-foreground">{field.title}</div>
        {field.description ? (
          <div className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
            {field.description}
          </div>
        ) : null}
      </div>
    )
  }

  if (!field.key) return null
  const id = `integration-field-${field.key}`
  const spanClass = field.colSpan === 2 ? "col-span-2" : ""
  const passwordPlaceholder = isSecretSaved
    ? field.savedPlaceholder ?? "Saved — enter only to change"
    : field.placeholder

  if (field.type === "switch") {
    return (
      <div
        className={`flex items-center justify-between gap-3 rounded-lg border border-border px-3 py-2.5 ${spanClass}`}
      >
        <div>
          <Label htmlFor={id} className="text-xs font-medium text-foreground">
            {field.label}
          </Label>
          {field.help ? (
            <div className="mt-0.5 text-[11px] text-muted-foreground">{field.help}</div>
          ) : null}
        </div>
        <Switch
          id={id}
          checked={Boolean(value)}
          onCheckedChange={(checked) => onChange(field.key!, checked)}
        />
      </div>
    )
  }

  if (field.type === "select") {
    const options = field.options ?? []
    const stringValue = value ? asString(value) : ""
    return (
      <div className={`flex flex-col gap-1.5 ${spanClass}`}>
        <Label htmlFor={id} className="text-[11px] uppercase text-muted-foreground">
          {field.label}
          {field.required ? " *" : ""}
        </Label>
        {field.allowCustom ? (
          <Input
            id={id}
            className="h-9 bg-muted/40 text-xs"
            value={stringValue}
            onChange={(e) => onChange(field.key!, e.target.value)}
            placeholder={field.placeholder}
          />
        ) : (
          <Select
            value={stringValue ?? undefined}
            onValueChange={(next) => onChange(field.key!, next)}
          >
            <SelectTrigger id={id} className="h-9 bg-muted/40 text-xs">
              <SelectValue placeholder={field.placeholder ?? "Select…"} />
            </SelectTrigger>
            <SelectContent>
              {options.map((opt) => (
                <SelectItem key={opt} value={opt}>
                  {opt}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {field.help ? (
          <div className="text-[11px] text-muted-foreground">{field.help}</div>
        ) : null}
      </div>
    )
  }

  if (field.type === "textarea") {
    return (
      <div className="col-span-2 flex flex-col gap-1.5">
        <Label htmlFor={id} className="text-[11px] uppercase text-muted-foreground">
          {field.label}
          {field.required ? " *" : ""}
        </Label>
        <textarea
          id={id}
          className="min-h-[72px] w-full rounded-md border border-border bg-muted/40 px-3 py-2 text-xs"
          value={typeof value === "string" ? value : ""}
          onChange={(e) => onChange(field.key!, e.target.value)}
          placeholder={field.placeholder}
        />
        {field.help ? (
          <div className="text-[11px] text-muted-foreground">{field.help}</div>
        ) : null}
      </div>
    )
  }

  return (
    <div className={`flex flex-col gap-1.5 ${spanClass}`}>
      <Label htmlFor={id} className="text-[11px] uppercase text-muted-foreground">
        {field.label}
        {field.required ? " *" : ""}
      </Label>
      <Input
        id={id}
        className="h-9 bg-muted/40 text-xs"
        type={field.type === "password" ? "password" : "text"}
        value={typeof value === "string" ? value : ""}
        onChange={(e) => onChange(field.key!, e.target.value)}
        placeholder={passwordPlaceholder}
      />
      {isSecretSaved ? (
        <div className="text-[11px] text-emerald-600">
          Credential saved on server (hidden for security).
        </div>
      ) : null}
      {field.help ? (
        <div className="text-[11px] text-muted-foreground">{field.help}</div>
      ) : null}
    </div>
  )
}

export function IntegrationConnectDialog({
  open,
  onOpenChange,
  formConfig,
  isConnected,
  isSubmitting,
  initialValues,
  onConnect,
  onDisconnect,
  onValidationError,
}: Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  formConfig?: IntegrationFormConfig
  isConnected?: boolean
  isSubmitting?: boolean
  initialValues?: Record<string, unknown>
  onConnect: (payload: Record<string, string | boolean>) => void | Promise<void>
  onDisconnect: () => void | Promise<void>
  onValidationError?: (msg: string) => void
}>) {
  const defaults = useMemo(() => buildDefaultValues(formConfig), [formConfig])
  const [values, setValues] = useState<Record<string, string | boolean>>(defaults)
  const savedSecrets = useMemo(
    () =>
      new Set(
        Array.isArray(initialValues?.savedSecrets)
          ? (initialValues.savedSecrets as string[])
          : [],
      ),
    [initialValues?.savedSecrets],
  )

  useEffect(() => {
    if (!open) return
    const { savedSecrets: _saved, ...rest } = initialValues ?? {}
    const next: Record<string, string | boolean> = { ...defaults }
    for (const [k, v] of Object.entries(rest)) {
      if (typeof v === "boolean" || typeof v === "string") next[k] = v
      else if (v != null) next[k] = asString(v)
    }
    setValues(next)
  }, [open, defaults, initialValues])

  function setField(key: string, next: string | boolean) {
    setValues((prev) => ({ ...prev, [key]: next }))
  }

  async function handleConnect() {
    const missing = validateRequiredFields(formConfig, values)
    if (missing.length) {
      onValidationError?.(`Missing required fields: ${missing.join(", ")}`)
      return
    }
    const payload: Record<string, string | boolean> = {}
    for (const [key, val] of Object.entries(values)) {
      if (typeof val === "boolean") payload[key] = val
      else {
        const trimmed = asString(val)
        if (trimmed) payload[key] = trimmed
      }
    }
    try {
      await onConnect(payload)
    } catch {
      // Parent handler already toasts; keep dialog open for retry.
    }
  }

  if (!formConfig) return null

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-[820px] overflow-y-auto p-0">
        <DialogHeader className="flex flex-row items-center justify-between border-b border-border px-5 py-4">
          <DialogTitle className="text-sm font-medium">{formConfig.title}</DialogTitle>
        </DialogHeader>
        <div className="p-5">
          {formConfig.description ? (
            <div className="mb-2 text-xs leading-relaxed text-muted-foreground">
              {formConfig.description}
            </div>
          ) : null}
          {formConfig.flow ? (
            <div className="mb-2 text-xs text-muted-foreground">
              <b>Flow:</b> {formConfig.flow}
            </div>
          ) : null}
          {formConfig.note ? (
            <div className="mb-4 text-[11px] leading-relaxed text-muted-foreground">
              <b>Note:</b> {formConfig.note}
            </div>
          ) : null}

          <div className="mb-4 grid grid-cols-1 gap-3.5 md:grid-cols-2">
            {(formConfig.fields ?? []).map((field) => (
              <IntegrationField
                key={field.key ? field.key : field.title}
                field={field}
                value={field.key ? values[field.key] : undefined}
                onChange={setField}
                isSecretSaved={field.key ? savedSecrets.has(field.key) : false}
              />
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button
              className="text-sm font-semibold"
              onClick={handleConnect}
              disabled={isSubmitting}
              type="button"
            >
              {isSubmitting ? "Working…" : formConfig.submitLabel ?? "Connect & Save"}
            </Button>
            {isConnected ? (
              <Button
                variant="destructive"
                className="text-sm font-semibold"
                onClick={() => {
                  void (async () => {
                    try {
                      await onDisconnect()
                    } catch {
                      // Parent handler already toasts; keep dialog open.
                    }
                  })()
                }}
                disabled={isSubmitting}
                type="button"
              >
                Disconnect
              </Button>
            ) : null}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
