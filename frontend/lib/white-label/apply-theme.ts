import {
  normalizePythonApiRoot,
  resolveApiBaseUrl,
} from "@/lib/api-config"
import type { WhiteLabelConfig } from "./defaults"

/** Resolve a white-label asset path to an absolute URL against the API host. */
export function resolveWhiteLabelAssetUrl(
  path: string | null | undefined,
): string | null {
  if (!path) return null
  if (/^https?:\/\//i.test(path) || path.startsWith("blob:") || path.startsWith("data:")) {
    return path
  }
  const root = normalizePythonApiRoot(resolveApiBaseUrl())
  return `${root}${path.startsWith("/") ? path : `/${path}`}`
}

function setVar(el: HTMLElement, name: string, value: string | number | undefined | null) {
  if (value === undefined || value === null || value === "") return
  el.style.setProperty(name, String(value))
}

/** Apply white-label theme / typography / layout CSS variables on :root. */
export function applyWhiteLabelTheme(config: WhiteLabelConfig) {
  if (typeof document === "undefined") return
  const root = document.documentElement
  const theme = config.theme
  const typography = config.typography
  const layout = config.layout
  const brand = config.brand

  setVar(root, "--primary", theme.primaryColor)
  setVar(root, "--primary-600", theme.primaryColor)
  setVar(root, "--primary-700", theme.primaryColor)
  setVar(root, "--secondary", theme.secondaryColor)
  setVar(root, "--page-bg", theme.backgroundColor)
  setVar(root, "--white", theme.surfaceColor)
  setVar(root, "--text-heading", theme.textColor)
  setVar(root, "--success", theme.successColor)
  setVar(root, "--warning", theme.warningColor)
  setVar(root, "--danger", theme.errorColor)
  setVar(root, "--border", theme.borderColor)
  setVar(root, "--info", theme.linkColor)
  // AppShell sidebar uses bg-sidebar → --sidebar (not --white / Surface alone).
  setVar(root, "--sidebar", theme.surfaceColor)
  setVar(root, "--sidebar-foreground", theme.textColor)
  setVar(root, "--sidebar-primary", theme.primaryColor)
  setVar(root, "--sidebar-primary-foreground", "#FFFFFF")
  setVar(root, "--sidebar-accent", theme.backgroundColor)
  setVar(root, "--sidebar-accent-foreground", theme.textColor)
  setVar(root, "--sidebar-border", theme.borderColor)
  setVar(root, "--sidebar-ring", theme.primaryColor)
  setVar(root, "--font-sans", typography.bodyFont)
  setVar(root, "--font-heading", typography.headingFont)
  setVar(root, "--wl-sidebar-width", `${layout.sidebarWidthPx}px`)
  setVar(root, "--sidebar-width", `${layout.sidebarWidthPx}px`)
  setVar(root, "--wl-chat-width", `${layout.chatWidthPx}px`)
  setVar(root, "--wl-header-height", `${layout.headerHeightPx}px`)

  if (theme.linearGradient) {
    setVar(
      root,
      "--gradient-primary",
      `linear-gradient(135deg, ${theme.primaryColor} 0%, ${theme.secondaryColor} 100%)`,
    )
    document.body.style.backgroundImage = `linear-gradient(160deg, ${theme.backgroundColor} 0%, ${theme.primaryColor}18 55%, ${theme.secondaryColor}22 100%)`
    document.body.style.backgroundAttachment = "fixed"
  } else {
    document.body.style.backgroundImage = ""
    document.body.style.backgroundAttachment = ""
  }

  document.body.style.fontFamily = typography.bodyFont

  if (brand.browserTitle) {
    document.title = brand.browserTitle
  }

  const faviconPath = resolveWhiteLabelAssetUrl(config.assetUrls?.favicon ?? null)
  applyFavicon(faviconPath)
}

function applyFavicon(href: string | null) {
  if (typeof document === "undefined") return
  const selectors = ['link[rel="icon"]', 'link[rel="shortcut icon"]']
  let link = document.querySelector(selectors.join(",")) as HTMLLinkElement | null
  if (!href) {
    // Leave the bundled default favicon alone when no custom asset.
    return
  }
  if (!link) {
    link = document.createElement("link")
    link.rel = "icon"
    document.head.appendChild(link)
  }
  // Cache-bust so Replace updates immediately
  const sep = href.includes("?") ? "&" : "?"
  link.href = `${href}${sep}v=${Date.now()}`
}
