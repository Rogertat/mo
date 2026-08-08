"use client"

import { useEffect, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { toast } from "@/components/ui/use-toast"
import { useWhiteLabel } from "@/components/white-label/provider"
import {
  clearWhiteLabelAsset,
  DEFAULT_WHITE_LABEL_CONFIG,
  fetchWhiteLabelConfig,
  FONT_OPTIONS,
  resetWhiteLabelConfig,
  resolveWhiteLabelAssetUrl,
  updateWhiteLabelConfig,
  uploadWhiteLabelAsset,
  type WhiteLabelAssetKey,
  type WhiteLabelConfig,
} from "@/lib/white-label"
import trueMeasureLockupSvgUrl from "@/src/assets/xerago-truemeasure-lockup.svg"
import trueMeasureMarkIconSvgUrl from "@/src/assets/xerago-truemeasure-mark.svg"

function ColorField({
  id,
  label,
  value,
  onChange,
}: Readonly<{
  id: string
  label: string
  value: string
  onChange: (v: string) => void
}>) {
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      <div className="flex items-center gap-2">
        <input
          id={id}
          type="color"
          value={/^#[0-9A-Fa-f]{6}$/.test(value) ? value : "#198754"}
          onChange={(e) => onChange(e.target.value.toUpperCase())}
          className="h-9 w-9 shrink-0 cursor-pointer rounded-md border border-border bg-transparent p-0.5"
        />
        <Input
          className="h-9 min-w-0 flex-1 font-mono text-xs uppercase"
          value={value}
          onChange={(e) => {
            const next = e.target.value.trim()
            if (/^#[0-9A-Fa-f]{6}$/.test(next)) onChange(next.toUpperCase())
            else if (/^#[0-9A-Fa-f]{0,6}$/.test(next)) onChange(next)
          }}
        />
      </div>
    </div>
  )
}

function BrandUploadTile({
  title,
  hint,
  previewUrl,
  fallbackSrc,
  accept,
  onReplace,
  onUseDefault,
  busy,
}: Readonly<{
  title: string
  hint: string
  previewUrl: string | null
  fallbackSrc: string
  accept: string
  onReplace: (file: File) => void
  onUseDefault: () => void
  busy?: boolean
}>) {
  const inputRef = useRef<HTMLInputElement>(null)
  return (
    <div className="rounded-xl border border-dashed border-border bg-background p-4">
      <div className="mb-3 text-sm font-medium text-foreground">{title}</div>
      <div className="mb-3 flex h-20 items-center justify-center overflow-hidden rounded-lg border border-border bg-muted/40">
        <img
          src={previewUrl ?? fallbackSrc}
          alt={title}
          className="max-h-16 max-w-full object-contain"
        />
      </div>
      <div className="mb-2 text-[11px] text-muted-foreground">{hint}</div>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          size="sm"
          disabled={busy}
          onClick={() => inputRef.current?.click()}
        >
          Replace
        </Button>
        <button
          type="button"
          className="text-xs font-medium text-muted-foreground underline-offset-2 hover:text-foreground hover:underline disabled:opacity-40"
          onClick={onUseDefault}
          disabled={!previewUrl || busy}
        >
          Use default
        </button>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) onReplace(f)
          e.target.value = ""
        }}
      />
    </div>
  )
}

function LivePreview({ draft }: Readonly<{ draft: WhiteLabelConfig }>) {
  const theme = draft.theme
  const typography = draft.typography
  const layout = draft.layout
  const brand = draft.brand
  const logoUrl =
    resolveWhiteLabelAssetUrl(draft.assetUrls?.sidebar_logo ?? draft.assetUrls?.logo) ??
    trueMeasureLockupSvgUrl
  const faviconUrl =
    resolveWhiteLabelAssetUrl(draft.assetUrls?.favicon) ?? trueMeasureMarkIconSvgUrl
  const poweredByUrl = resolveWhiteLabelAssetUrl(draft.assetUrls?.powered_by)

  const shellBg = theme.linearGradient
    ? {
        backgroundImage: `linear-gradient(160deg, ${theme.backgroundColor} 0%, ${theme.primaryColor}18 55%, ${theme.secondaryColor}22 100%)`,
        backgroundColor: theme.backgroundColor,
      }
    : { backgroundColor: theme.backgroundColor }

  const sidebarPreviewW = Math.round(58 + ((layout.sidebarWidthPx - 200) / 120) * 42)
  const chatPreviewW = Math.round(36 + ((layout.chatWidthPx - 280) / 200) * 36)
  const navItems = [
    "Dashboard",
    "Audit",
    "Approvals",
    "Configuration",
    "Settings",
  ]

  return (
    <Card className="overflow-hidden rounded-xl border border-border p-0 shadow-sm lg:sticky lg:top-4">
      <CardHeader className="border-b border-border px-4 py-3">
        <CardTitle className="text-base">Preview</CardTitle>
        <div className="text-[11px] text-muted-foreground">
          Live preview using your current branding &amp; layout settings.
        </div>
      </CardHeader>
      <CardContent className="p-4">
        <div
          className="overflow-hidden rounded-xl border border-border shadow-md"
          style={{ ...shellBg, color: theme.textColor, fontFamily: typography.bodyFont }}
        >
          <div className="flex min-h-[320px]">
            <aside
              className="flex shrink-0 flex-col border-r"
              style={{
                width: Math.max(64, Math.min(110, sidebarPreviewW)),
                backgroundColor: theme.surfaceColor,
                borderColor: theme.borderColor,
                color: theme.textColor,
              }}
            >
              <div className="flex h-9 items-center justify-center border-b border-border px-2">
                <img
                  src={logoUrl}
                  alt={brand.brandName ?? "Logo"}
                  className="max-h-6 max-w-full object-contain"
                />
              </div>
              <div className="flex-1 overflow-hidden px-1.5 py-1.5">
                {navItems.map((label) => (
                  <div
                    key={label}
                    className="mb-0.5 flex items-center gap-1.5 rounded-[6px] px-1.5 py-1 text-[8px] leading-none"
                    style={
                      label === "Settings"
                        ? { background: theme.primaryColor, color: "#fff", fontWeight: 600 }
                        : { color: theme.textColor, opacity: 0.85 }
                    }
                  >
                    <span
                      className="h-1.5 w-1.5 shrink-0 rounded-[2px]"
                      style={{
                        background:
                          label === "Settings" ? "rgba(255,255,255,.85)" : "currentColor",
                        opacity: label === "Settings" ? 1 : 0.35,
                      }}
                    />
                    <span className="truncate">{label}</span>
                  </div>
                ))}
              </div>
            </aside>

            <div className="flex min-w-0 flex-1 flex-col bg-white">
              <div className="flex h-9 shrink-0 items-center gap-2 border-b border-border bg-white px-2">
                <div className="hidden min-w-0 flex-1 truncate text-[7px] text-muted-foreground sm:block">
                  Settings /{" "}
                  <span style={{ fontFamily: typography.headingFont, color: theme.textColor }}>
                    White Labeling
                  </span>
                </div>
                <img src={faviconUrl} alt="" className="ml-auto h-3.5 w-3.5 object-contain" />
              </div>
              <div className="flex min-h-0 flex-1">
                <div className="min-w-0 flex-1 overflow-hidden p-2.5" style={shellBg}>
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div>
                      <div
                        className="text-[10px] font-semibold tracking-tight"
                        style={{ fontFamily: typography.headingFont, color: theme.textColor }}
                      >
                        Brand Customisation
                      </div>
                      <div className="mt-0.5 text-[7px] text-muted-foreground">
                        Personalise how {brand.brandName ?? "your brand"} looks
                      </div>
                    </div>
                    <div
                      className="rounded px-1.5 py-0.5 text-[6px] font-semibold text-white"
                      style={{ background: theme.primaryColor }}
                    >
                      Save
                    </div>
                  </div>
                  <div className="mb-1.5 rounded-lg border border-border bg-white p-2 shadow-sm">
                    <div
                      className="mb-1.5 text-[8px] font-semibold"
                      style={{ fontFamily: typography.headingFont }}
                    >
                      Colors
                    </div>
                    <div className="flex gap-1.5">
                      {[
                        { label: "Primary", color: theme.primaryColor },
                        { label: "Secondary", color: theme.secondaryColor },
                        { label: "Background", color: theme.backgroundColor },
                        { label: "Text", color: theme.textColor },
                      ].map((c) => (
                        <div key={c.label} className="min-w-0 flex-1">
                          <div
                            className="mb-0.5 h-4 w-full rounded border border-border"
                            style={{ background: c.color }}
                          />
                          <div className="truncate text-[6px] text-muted-foreground">{c.label}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-white p-2 shadow-sm">
                    <div
                      className="mb-1 text-[8px] font-semibold"
                      style={{ fontFamily: typography.headingFont }}
                    >
                      Branding
                    </div>
                    <div className="flex items-center gap-2">
                      <img src={logoUrl} alt="" className="h-7 w-10 object-contain" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[8px] font-medium" style={{ color: theme.textColor }}>
                          {brand.brandName}
                        </div>
                        <div className="text-[6px] text-muted-foreground">
                          Sidebar {layout.sidebarWidthPx}px · Chat {layout.chatWidthPx}px
                        </div>
                      </div>
                      {poweredByUrl ? (
                        <img
                          src={poweredByUrl}
                          alt=""
                          className="h-3 w-auto max-w-[40px] object-contain opacity-80"
                        />
                      ) : null}
                    </div>
                  </div>
                </div>
                <div
                  className="hidden shrink-0 flex-col border-l border-border bg-muted/40 sm:flex"
                  style={{ width: Math.max(32, Math.min(72, chatPreviewW)) }}
                >
                  <div className="border-b border-border px-1 py-1.5 text-center text-[6px] font-medium text-muted-foreground">
                    Chat
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function cloneConfig(c: WhiteLabelConfig): WhiteLabelConfig {
  return JSON.parse(JSON.stringify(c)) as WhiteLabelConfig
}

export function WhiteLabelingSettings({ embedded: _embedded = false }: Readonly<{ embedded?: boolean }> = {}) {
  const queryClient = useQueryClient()
  const { setConfig: applyGlobal, refresh: refreshGlobal } = useWhiteLabel()
  const [tab, setTab] = useState("theme")
  const [draft, setDraft] = useState<WhiteLabelConfig>(cloneConfig(DEFAULT_WHITE_LABEL_CONFIG))
  const savedRef = useRef<WhiteLabelConfig | null>(null)
  const [assetBusy, setAssetBusy] = useState<string | null>(null)

  const { data, isLoading, isError } = useQuery({
    queryKey: ["whiteLabelConfig"],
    queryFn: fetchWhiteLabelConfig,
  })

  useEffect(() => {
    if (!data) return
    const next = cloneConfig(data)
    setDraft(next)
    savedRef.current = cloneConfig(data)
  }, [data])

  const saveMutation = useMutation({
    mutationFn: () =>
      updateWhiteLabelConfig({
        brand: draft.brand,
        theme: draft.theme,
        typography: draft.typography,
        layout: draft.layout,
        locale: draft.locale,
        notifications: draft.notifications,
      }),
    onSuccess: async (config) => {
      savedRef.current = cloneConfig(config)
      setDraft(cloneConfig(config))
      applyGlobal(config)
      await queryClient.invalidateQueries({ queryKey: ["whiteLabelConfig"] })
      toast({ title: "White-label settings saved" })
    },
    onError: (err: Error) => {
      toast({ title: "Could not save", description: err.message, variant: "destructive" })
    },
  })

  const resetMutation = useMutation({
    mutationFn: resetWhiteLabelConfig,
    onSuccess: async (config) => {
      savedRef.current = cloneConfig(config)
      setDraft(cloneConfig(config))
      applyGlobal(config)
      await queryClient.invalidateQueries({ queryKey: ["whiteLabelConfig"] })
      toast({ title: "Reset to defaults" })
    },
    onError: (err: Error) => {
      toast({ title: "Reset failed", description: err.message, variant: "destructive" })
    },
  })

  function patchDraft(path: keyof WhiteLabelConfig, patch: Record<string, unknown>) {
    setDraft((prev) => ({
      ...prev,
      [path]: { ...(prev[path] as object), ...patch },
    }))
  }

  function handleDiscard() {
    if (!savedRef.current) {
      toast({ title: "Nothing to discard" })
      return
    }
    setDraft(cloneConfig(savedRef.current))
    toast({ title: "Changes discarded" })
  }

  async function handleAssetReplace(key: WhiteLabelAssetKey, file: File) {
    setAssetBusy(key)
    try {
      const config = await uploadWhiteLabelAsset(key, file)
      savedRef.current = cloneConfig(config)
      setDraft(cloneConfig(config))
      applyGlobal(config)
      await queryClient.invalidateQueries({ queryKey: ["whiteLabelConfig"] })
      toast({ title: `${key.replace(/_/g, " ")} updated` })
    } catch (err) {
      toast({
        title: "Upload failed",
        description: err instanceof Error ? err.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setAssetBusy(null)
    }
  }

  async function handleAssetClear(key: WhiteLabelAssetKey) {
    setAssetBusy(key)
    try {
      const config = await clearWhiteLabelAsset(key)
      savedRef.current = cloneConfig(config)
      setDraft(cloneConfig(config))
      applyGlobal(config)
      await refreshGlobal()
      toast({ title: "Asset reset to default" })
    } catch (err) {
      toast({
        title: "Could not reset asset",
        description: err instanceof Error ? err.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setAssetBusy(null)
    }
  }

  if (isLoading) {
    return <div className="text-sm text-muted-foreground">Loading white-label settings…</div>
  }
  if (isError) {
    return (
      <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">
        Failed to load white-label configuration. Ensure you are signed in as an admin.
      </div>
    )
  }

  const asset = (key: WhiteLabelAssetKey) => resolveWhiteLabelAssetUrl(draft.assetUrls?.[key] ?? null)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="mb-1 text-2xl font-semibold tracking-tight">White Labeling</div>
          <div className="text-sm text-muted-foreground">
            Make your workspace truly yours with custom branding and appearance.
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <Button
            type="button"
            variant="outline"
            onClick={() => resetMutation.mutate()}
            disabled={resetMutation.isPending}
          >
            Reset defaults
          </Button>
          <Button type="button" variant="outline" onClick={handleDiscard}>
            Discard
          </Button>
          <Button
            type="button"
            onClick={() => saveMutation.mutate()}
            disabled={saveMutation.isPending}
          >
            {saveMutation.isPending ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="mb-5 w-full justify-start gap-0.5">
          <TabsTrigger value="theme">Brand Customisation</TabsTrigger>
          <TabsTrigger value="locale">Language &amp; locale</TabsTrigger>
          <TabsTrigger value="notifications">Notifications</TabsTrigger>
        </TabsList>

        <TabsContent value="theme" className="mt-0">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3 lg:gap-5">
            <Card className="rounded-xl border border-border bg-background p-5 shadow-sm">
              <CardHeader className="mb-4 p-0">
                <CardTitle className="text-base">Colors</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-4 p-0">
                <div className="grid grid-cols-2 gap-3">
                  <ColorField
                    id="wl-primary"
                    label="Primary"
                    value={draft.theme.primaryColor}
                    onChange={(v) => patchDraft("theme", { primaryColor: v })}
                  />
                  <ColorField
                    id="wl-secondary"
                    label="Secondary"
                    value={draft.theme.secondaryColor}
                    onChange={(v) => patchDraft("theme", { secondaryColor: v })}
                  />
                  <ColorField
                    id="wl-bg"
                    label="Background"
                    value={draft.theme.backgroundColor}
                    onChange={(v) => patchDraft("theme", { backgroundColor: v })}
                  />
                  <ColorField
                    id="wl-surface"
                    label="Surface"
                    value={draft.theme.surfaceColor}
                    onChange={(v) => patchDraft("theme", { surfaceColor: v })}
                  />
                  <ColorField
                    id="wl-text"
                    label="Text"
                    value={draft.theme.textColor}
                    onChange={(v) => patchDraft("theme", { textColor: v })}
                  />
                  <ColorField
                    id="wl-success"
                    label="Success"
                    value={draft.theme.successColor}
                    onChange={(v) => patchDraft("theme", { successColor: v })}
                  />
                  <ColorField
                    id="wl-warning"
                    label="Warning"
                    value={draft.theme.warningColor}
                    onChange={(v) => patchDraft("theme", { warningColor: v })}
                  />
                  <ColorField
                    id="wl-error"
                    label="Error"
                    value={draft.theme.errorColor}
                    onChange={(v) => patchDraft("theme", { errorColor: v })}
                  />
                  <ColorField
                    id="wl-border"
                    label="Border"
                    value={draft.theme.borderColor}
                    onChange={(v) => patchDraft("theme", { borderColor: v })}
                  />
                  <ColorField
                    id="wl-link"
                    label="Link"
                    value={draft.theme.linkColor}
                    onChange={(v) => patchDraft("theme", { linkColor: v })}
                  />
                </div>
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <Checkbox
                    checked={draft.theme.linearGradient}
                    onCheckedChange={(checked) =>
                      patchDraft("theme", { linearGradient: checked === true })
                    }
                  />
                  Linear gradient background
                </label>
              </CardContent>
            </Card>

            <Card className="rounded-xl border border-border bg-background p-5 shadow-sm">
              <CardHeader className="mb-4 p-0">
                <CardTitle className="text-base">Typography</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-4 p-0">
                <div className="grid gap-2">
                  <Label className="text-xs text-muted-foreground">Body font</Label>
                  <Select
                    value={draft.typography.bodyFont}
                    onValueChange={(v) => patchDraft("typography", { bodyFont: v })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {FONT_OPTIONS.map((o) => (
                        <SelectItem key={`body-${o.value}`} value={o.value}>
                          {o.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid gap-2">
                  <Label className="text-xs text-muted-foreground">Heading font</Label>
                  <Select
                    value={draft.typography.headingFont}
                    onValueChange={(v) => patchDraft("typography", { headingFont: v })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {FONT_OPTIONS.map((o) => (
                        <SelectItem key={`head-${o.value}`} value={o.value}>
                          {o.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-xl border border-border bg-background p-5 shadow-sm">
              <CardHeader className="mb-4 p-0">
                <CardTitle className="text-base">Panel widths</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-5 p-0">
                <div className="grid gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label className="text-xs text-muted-foreground">Sidebar width</Label>
                    <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-xs font-semibold text-primary">
                      {draft.layout.sidebarWidthPx}px
                    </span>
                  </div>
                  <Slider
                    min={200}
                    max={320}
                    step={1}
                    value={[draft.layout.sidebarWidthPx]}
                    onValueChange={([v]) => patchDraft("layout", { sidebarWidthPx: v })}
                  />
                </div>
                <div className="grid gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label className="text-xs text-muted-foreground">Chat width</Label>
                    <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-xs font-semibold text-primary">
                      {draft.layout.chatWidthPx}px
                    </span>
                  </div>
                  <Slider
                    min={280}
                    max={480}
                    step={1}
                    value={[draft.layout.chatWidthPx]}
                    onValueChange={([v]) => patchDraft("layout", { chatWidthPx: v })}
                  />
                </div>
                <div className="grid gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label className="text-xs text-muted-foreground">Header height</Label>
                    <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-xs font-semibold text-primary">
                      {draft.layout.headerHeightPx}px
                    </span>
                  </div>
                  <Slider
                    min={40}
                    max={80}
                    step={1}
                    value={[draft.layout.headerHeightPx]}
                    onValueChange={([v]) => patchDraft("layout", { headerHeightPx: v })}
                  />
                </div>
              </CardContent>
            </Card>

            <Card className="rounded-xl border border-border bg-background p-5 shadow-sm lg:col-span-1">
              <CardHeader className="mb-4 p-0">
                <CardTitle className="text-base">Branding</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 p-0">
                <div className="grid gap-2">
                  <Label htmlFor="wl-brand-name" className="text-xs text-muted-foreground">
                    Brand name
                  </Label>
                  <Input
                    id="wl-brand-name"
                    className="h-9"
                    value={draft.brand.brandName}
                    onChange={(e) => patchDraft("brand", { brandName: e.target.value })}
                    placeholder="Your brand"
                  />
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="wl-product-name" className="text-xs text-muted-foreground">
                    Product name
                  </Label>
                  <Input
                    id="wl-product-name"
                    className="h-9"
                    value={draft.brand.productName}
                    onChange={(e) => patchDraft("brand", { productName: e.target.value })}
                  />
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="wl-company-name" className="text-xs text-muted-foreground">
                    Company name
                  </Label>
                  <Input
                    id="wl-company-name"
                    className="h-9"
                    value={draft.brand.companyName}
                    onChange={(e) => patchDraft("brand", { companyName: e.target.value })}
                  />
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="wl-browser-title" className="text-xs text-muted-foreground">
                    Browser title
                  </Label>
                  <Input
                    id="wl-browser-title"
                    className="h-9"
                    value={draft.brand.browserTitle}
                    onChange={(e) => patchDraft("brand", { browserTitle: e.target.value })}
                  />
                </div>

                {(
                  [
                    {
                      key: "favicon" as const,
                      title: "Favicon",
                      hint: "ICO, PNG, or SVG · max 512 KB",
                      accept: "image/png,image/x-icon,image/vnd.microsoft.icon,image/svg+xml",
                      fallback: trueMeasureMarkIconSvgUrl,
                    },
                    {
                      key: "logo" as const,
                      title: "Application logo",
                      hint: "PNG, SVG, or JPG · max 2 MB",
                      accept: "image/png,image/svg+xml,image/jpeg",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                    {
                      key: "sidebar_logo" as const,
                      title: "Sidebar logo",
                      hint: "PNG, SVG, or JPG · max 2 MB",
                      accept: "image/png,image/svg+xml,image/jpeg",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                    {
                      key: "login_logo" as const,
                      title: "Login logo",
                      hint: "PNG, SVG, or JPG · max 2 MB",
                      accept: "image/png,image/svg+xml,image/jpeg",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                    {
                      key: "powered_by" as const,
                      title: "Powered by logo",
                      hint: "PNG, SVG, or JPG · max 2 MB",
                      accept: "image/png,image/svg+xml,image/jpeg",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                    {
                      key: "email_logo" as const,
                      title: "Email logo",
                      hint: "PNG, SVG, or JPG · max 2 MB",
                      accept: "image/png,image/svg+xml,image/jpeg",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                    {
                      key: "login_background" as const,
                      title: "Login background",
                      hint: "PNG, JPG, or WebP · max 5 MB",
                      accept: "image/png,image/jpeg,image/webp",
                      fallback: trueMeasureLockupSvgUrl,
                    },
                  ] as const
                ).map((item) => (
                  <BrandUploadTile
                    key={item.key}
                    title={item.title}
                    hint={item.hint}
                    previewUrl={asset(item.key)}
                    fallbackSrc={item.fallback}
                    accept={item.accept}
                    busy={assetBusy === item.key}
                    onReplace={(f) => void handleAssetReplace(item.key, f)}
                    onUseDefault={() => void handleAssetClear(item.key)}
                  />
                ))}
              </CardContent>
            </Card>

            <div className="min-w-0 lg:col-span-2">
              <LivePreview draft={draft} />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="locale" className="mt-0">
          <div className="mb-1 text-sm font-semibold">Language &amp; locale</div>
          <div className="mb-4 text-xs text-muted-foreground">
            Regional and formatting preferences across the platform.
          </div>
          <Card className="mb-4 p-6">
            <CardHeader className="mb-4 p-0">
              <CardTitle>Regional settings</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-4 p-0">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="grid gap-2">
                  <Label>Language</Label>
                  <Select
                    value={draft.locale.language}
                    onValueChange={(v) => patchDraft("locale", { language: v })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {["English (US)", "English (UK)", "French", "German", "Spanish"].map((v) => (
                        <SelectItem key={v} value={v}>
                          {v}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid gap-2">
                  <Label>Timezone</Label>
                  <Select
                    value={draft.locale.timezone}
                    onValueChange={(v) => patchDraft("locale", { timezone: v })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {[
                        "UTC+05:30 Chennai",
                        "UTC+00:00 London",
                        "UTC-05:00 New York",
                        "UTC+08:00 Singapore",
                      ].map((v) => (
                        <SelectItem key={v} value={v}>
                          {v}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
                {(
                  [
                    {
                      key: "dateFormat",
                      label: "Date format",
                      options: ["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"],
                    },
                    {
                      key: "timeFormat",
                      label: "Time format",
                      options: ["12-hour", "24-hour"],
                    },
                    {
                      key: "currency",
                      label: "Currency",
                      options: ["USD ($)", "INR (₹)", "EUR (€)", "GBP (£)"],
                    },
                    {
                      key: "weekStarts",
                      label: "Week starts",
                      options: ["Sunday", "Monday", "Saturday"],
                    },
                  ] as const
                ).map((field) => (
                  <div key={field.key} className="grid gap-2">
                    <Label>{field.label}</Label>
                    <Select
                      value={String(draft.locale[field.key])}
                      onValueChange={(v) => patchDraft("locale", { [field.key]: v })}
                    >
                      <SelectTrigger className="h-9">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {field.options.map((v) => (
                          <SelectItem key={v} value={v}>
                            {v}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="notifications" className="mt-0">
          <div className="mb-1 text-sm font-semibold">Notifications</div>
          <div className="mb-4 text-xs text-muted-foreground">
            Choose how you receive platform alerts and activity updates.
          </div>
          <Card className="mb-4 p-6">
            <CardHeader className="mb-4 p-0">
              <CardTitle>Channels</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-0 p-0">
              {(
                [
                  {
                    key: "inApp" as const,
                    title: "In-app",
                    desc: "Show notifications in the top bar inbox",
                  },
                  {
                    key: "email" as const,
                    title: "Email",
                    desc: "Receive email for important platform events",
                  },
                  {
                    key: "push" as const,
                    title: "Push",
                    desc: "Browser push notifications (when enabled)",
                  },
                  {
                    key: "sound" as const,
                    title: "Sound",
                    desc: "Play a sound when notifications arrive",
                  },
                ] as const
              ).map((row, idx, arr) => (
                <div
                  key={row.key}
                  className={`flex items-center justify-between gap-3 py-2.5 ${
                    idx < arr.length - 1 ? "border-b border-border" : ""
                  }`}
                >
                  <div>
                    <div className="text-sm font-medium">{row.title}</div>
                    <div className="mt-1 text-[11px] text-muted-foreground">{row.desc}</div>
                  </div>
                  <Switch
                    checked={Boolean(draft.notifications[row.key])}
                    onCheckedChange={(checked) =>
                      patchDraft("notifications", { [row.key]: checked })
                    }
                  />
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}
