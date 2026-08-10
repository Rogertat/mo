const fs = require("fs")
const path = require("path")

const root = "frontend/components"
let filesChanged = 0
let sitesFixed = 0
const skips = []
const changedFiles = []

function update(rel, transform) {
  const full = path.join(root, rel)
  const before = fs.readFileSync(full, "utf8")
  const after = transform(before)
  if (after === before) {
    skips.push(`${rel}: transform produced no change`)
    return
  }
  fs.writeFileSync(full, after)
  filesChanged++
  changedFiles.push(rel)
}

function wrapTypeAlias(src, typeName) {
  if (new RegExp(`type\\s+${typeName}\\s*=\\s*Readonly<`).test(src)) return src
  const re = new RegExp(`(type\\s+${typeName}\\s*=\\s*)\\{`)
  const m = src.match(re)
  if (!m) return null
  const start = m.index + m[1].length
  let depth = 0
  let i = start
  for (; i < src.length; i++) {
    const c = src[i]
    if (c === "{") depth++
    else if (c === "}") {
      depth--
      if (depth === 0) break
    }
  }
  if (depth !== 0) return null
  return (
    src.slice(0, start) +
    "Readonly<{" +
    src.slice(start + 1, i) +
    "}>" +
    src.slice(i + 1)
  )
}

function wrapAtBrace(src, bracePos) {
  if (src.slice(Math.max(0, bracePos - 10), bracePos).includes("Readonly<")) return src
  let depth = 0
  let i = bracePos
  for (; i < src.length; i++) {
    if (src[i] === "{") depth++
    else if (src[i] === "}") {
      depth--
      if (depth === 0) break
    }
  }
  if (depth !== 0) return null
  return (
    src.slice(0, bracePos) +
    "Readonly<{" +
    src.slice(bracePos + 1, i) +
    "}>" +
    src.slice(i + 1)
  )
}

function wrapInlinePropsAt(src, marker) {
  const idx = src.indexOf(marker)
  if (idx < 0) return null
  const bracePos = idx + marker.length - 1
  if (src[bracePos] !== "{") {
    const braceIdx = src.indexOf("{", idx)
    if (braceIdx < 0) return null
    return wrapAtBrace(src, braceIdx)
  }
  return wrapAtBrace(src, bracePos)
}

function addReadonlyToSignature(src, typeName) {
  const re = new RegExp(`(:\\s*)(?!Readonly<)${typeName}(\\s*\\))`, "g")
  const next = src.replace(re, `$1Readonly<${typeName}>$2`)
  return next === src ? null : next
}

function convertInterfaceToReadonlyType(src, ifaceName, exportKeyword = false) {
  const prefix = exportKeyword ? "export " : ""
  const from = new RegExp(
    `${exportKeyword ? "export\\s+" : ""}interface\\s+${ifaceName}\\s*\\{`
  )
  if (!from.test(src)) return null
  let s = src.replace(
    from,
    `${prefix}type ${ifaceName} = Readonly<{`
  )
  const m = s.match(
    new RegExp(`type ${ifaceName} = Readonly<\\{[\\s\\S]*?\\n\\}`)
  )
  if (!m) return null
  const end = m.index + m[0].length
  return s.slice(0, end - 1) + "}>" + s.slice(end)
}

function wrapReadonlyPick(src, typeName) {
  const needle = `type ${typeName} = Pick<`
  const already = `type ${typeName} = Readonly<Pick<`
  if (src.includes(already)) return src
  if (!src.includes(needle)) return null
  let s = src.replace(needle, already)
  // Find end of Pick<...> — matching angle brackets from Pick
  const start = s.indexOf(already) + already.length - 1 // at '<' of Pick? wait Readonly<Pick<
  // Find "type Name = Readonly<Pick<" then match Pick's <>
  const pickStart = s.indexOf(already) + `type ${typeName} = Readonly<`.length // at Pick<
  // Actually: after Readonly< we have Pick<...>. Need one more > after Pick closes.
  const pickAngle = s.indexOf("Pick<", s.indexOf(already)) + 4 // at '<' of Pick
  let depth = 0
  let i = pickAngle
  for (; i < s.length; i++) {
    if (s[i] === "<") depth++
    else if (s[i] === ">") {
      depth--
      if (depth === 0) break
    }
  }
  if (depth !== 0) return null
  // i is closing > of Pick; need > for Readonly if not present
  if (s[i + 1] !== ">") {
    s = s.slice(0, i + 1) + ">" + s.slice(i + 1)
  }
  return s
}

// ---- fixes ----

update("adobe-launch-configure-section.tsx", (src) => {
  let s = src
  let n = wrapTypeAlias(s, "AdobeLaunchConfigureSectionProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  n = wrapReadonlyPick(s, "PropertyConfigFieldsProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  for (const marker of [
    "function StatusBadge({ installed }: {",
    "function ExtensionsPanel(props: {",
    "function EnvironmentsPanel(props: {",
    "function DeployCatalogPanel({\n  setupSummary,\n}: {",
    "function AnalyticsIntegrationPanel(props: {",
    "function AccordionCountHint({ text }: {",
  ]) {
    const before = s
    const n2 = wrapInlinePropsAt(s, marker)
    if (n2 && n2 !== before) {
      s = n2
      sitesFixed++
    } else if (!n2) skips.push("adobe: failed " + marker.slice(0, 50))
  }
  return s
})

update("new-login.tsx", (src) => {
  let s = src
  for (const marker of [
    "function SsoProviderButtons(props: {",
    "function OtpLoginModal(props: {",
    "function LoginLeftBrandPanel(props: {",
  ]) {
    const before = s
    const n = wrapInlinePropsAt(s, marker)
    if (n && n !== before) {
      s = n
      sitesFixed++
    } else skips.push("new-login: " + marker)
  }
  return s
})

update("audit-heal-status-cell.tsx", (src) => {
  let s = src
  let n = wrapTypeAlias(s, "AuditHealStatusCellProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  for (const marker of [
    "function HealHistoryEntry({ event }: {",
    "export function AuditHealHistoryProvider({ children }: {",
  ]) {
    const before = s
    const n2 = wrapInlinePropsAt(s, marker)
    if (n2 && n2 !== before) {
      s = n2
      sitesFixed++
    }
  }
  return s
})

update("interaction-management/interaction-form-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "InteractionFormDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("interaction-form-dialog")
  return src
})

update("interaction-management/interaction-management-page.tsx", (src) => {
  let s = src
  for (const marker of [
    "function ScanTypeMarks({ entry }: {",
    "function SortableHeader({\n  label,\n  column,\n  sortColumn,\n  sortDirection,\n  onSort,\n  className,\n}: {",
  ]) {
    const before = s
    const n = wrapInlinePropsAt(s, marker)
    if (n && n !== before) {
      s = n
      sitesFixed++
    } else skips.push("imp: " + marker.slice(0, 40))
  }
  return s
})

update("audit-coverage-summary.tsx", (src) => {
  const n = wrapInlinePropsAt(src, "export function AuditCoverageSummary({ audit }: {")
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  skips.push("audit-coverage-summary")
  return src
})

update("deep-scan-summary.tsx", (src) => {
  let s = src
  let n = wrapTypeAlias(s, "DeepScanSummaryProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  const n2 = wrapInlinePropsAt(s, "function StatusBadge({\n  label,\n  variant,\n}: {")
  if (n2 && n2 !== s) {
    s = n2
    sitesFixed++
  }
  return s
})

update("onboarding/onboarding-stepper.tsx", (src) => {
  const s = wrapTypeAlias(src, "OnboardingStepperProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("onboarding-stepper")
  return src
})

update("onboarding/steps/account-step.tsx", (src) => {
  const s = wrapTypeAlias(src, "OnboardingAccountStepProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("account-step")
  return src
})

update("onboarding/steps/platform-step.tsx", (src) => {
  let s = src
  const n = wrapInlinePropsAt(s, "function IntegrationLogo({ item }: {")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  const n2 = wrapTypeAlias(s, "OnboardingPlatformStepProps")
  if (n2 && n2 !== s) {
    s = n2
    sitesFixed++
  }
  return s
})

update("page-scan-summary.tsx", (src) => {
  let s = src
  let n = wrapTypeAlias(s, "PageScanSummaryProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  const n2 = wrapInlinePropsAt(s, "function StatusBadge({\n  label,\n  variant,\n}: {")
  if (n2 && n2 !== s) {
    s = n2
    sitesFixed++
  }
  return s
})

update("tag-scan-summary.tsx", (src) => {
  let s = src
  let n = wrapTypeAlias(s, "TagScanSummaryProps")
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  const n2 = wrapInlinePropsAt(s, "function StatusBadge({\n  label,\n  variant,\n}: {")
  if (n2 && n2 !== s) {
    s = n2
    sitesFixed++
  }
  return s
})

for (const [rel, typeName] of [
  ["configuration/aep-integration-connect-dialog.tsx", "AepIntegrationConnectDialogProps"],
  ["configuration/gtm-integration-connect-dialog.tsx", "GtmIntegrationConnectDialogProps"],
  ["configuration/launch-integration-connect-dialog.tsx", "LaunchIntegrationConnectDialogProps"],
]) {
  update(rel, (src) => {
    const s = wrapTypeAlias(src, typeName)
    if (s && s !== src) {
      sitesFixed++
      return s
    }
    skips.push(rel)
    return src
  })
}

update("configuration/integration-required-gate.tsx", (src) => {
  const marker =
    "export function IntegrationRequiredGate({\n  platformLabel,\n  connected,\n  loading,\n}: {"
  const n = wrapInlinePropsAt(src, marker)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  skips.push("integration-required-gate")
  return src
})

update("aep-rollback-progress-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "AepRollbackProgressDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("aep-rollback")
  return src
})

update("add-interaction-filter-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "AddInteractionFilterDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("add-interaction-filter")
  return src
})

update("gtm-rollback-progress-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "GtmRollbackProgressDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("gtm-rollback")
  return src
})

update("audit-results-filters-panel.tsx", (src) => {
  const s = wrapTypeAlias(src, "AuditResultsFiltersPanelProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("audit-results-filters")
  return src
})

update("gtm-deploy-progress-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "GtmDeployProgressDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("gtm-deploy")
  return src
})

update("audit-cms-connect-dialog.tsx", (src) => {
  const s = wrapTypeAlias(src, "AuditCmsConnectDialogProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("audit-cms")
  return src
})

update("identity-namespace-selector.tsx", (src) => {
  const s = wrapTypeAlias(src, "IdentityNamespaceSelectorProps")
  if (s && s !== src) {
    sitesFixed++
    return s
  }
  skips.push("identity-namespace")
  return src
})

update("settings-activity-log.tsx", (src) => {
  const n = wrapInlinePropsAt(src, "function CategoryIcon({ category }: {")
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  skips.push("settings-activity-log")
  return src
})

update("audit-loading.tsx", (src) => {
  const marker =
    "function AuditPageProgressGrid({\n  totalPlannedPages,\n  plannedTotalResolved,\n  completedPages,\n  inProgressPages,\n  pagesCrawled,\n  isCancelled,\n}: {"
  const n = wrapInlinePropsAt(src, marker)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  skips.push("audit-loading")
  return src
})

update("auto-tag-configure-form.tsx", (src) => {
  let s = src
  const n = wrapInlinePropsAt(
    s,
    "function FormFieldLabel({\n  htmlFor,\n  children,\n  required,\n  optional,\n}: {"
  )
  if (n && n !== s) {
    s = n
    sitesFixed++
  }
  return s
})

update("true-measure-brand-lockup.tsx", (src) => {
  const n = convertInterfaceToReadonlyType(src, "TrueMeasureBrandLockupProps", true)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  const n2 = addReadonlyToSignature(src, "TrueMeasureBrandLockupProps")
  if (n2) {
    sitesFixed++
    return n2
  }
  skips.push("true-measure")
  return src
})

update("project-selection-dialog.tsx", (src) => {
  const n = convertInterfaceToReadonlyType(src, "ProjectSelectionDialogProps", false)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  const n2 = addReadonlyToSignature(src, "ProjectSelectionDialogProps")
  if (n2) {
    sitesFixed++
    return n2
  }
  skips.push("project-selection")
  return src
})

update("analytics-presence-audit.tsx", (src) => {
  const n = convertInterfaceToReadonlyType(src, "AnalyticsPresenceAuditProps", false)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  const n2 = addReadonlyToSignature(src, "AnalyticsPresenceAuditProps")
  if (n2) {
    sitesFixed++
    return n2
  }
  skips.push("analytics-presence")
  return src
})

update("audit-results.tsx", (src) => {
  const marker = "function DetailsRenderer({\n  title,\n  renderContent,\n}: {"
  const n = wrapInlinePropsAt(src, marker)
  if (n && n !== src) {
    sitesFixed++
    return n
  }
  skips.push("audit-results DetailsRenderer")
  return src
})

console.log(
  JSON.stringify({ filesChanged, sitesFixed, skips, changedFiles }, null, 2)
)
