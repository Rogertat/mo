/** Default white-label configuration (matches backend defaults). */

export type WhiteLabelAssetKey =
  | "favicon"
  | "logo"
  | "powered_by"
  | "login_logo"
  | "sidebar_logo"
  | "email_logo"
  | "login_background"

export type WhiteLabelConfig = {
  version: number
  brand: {
    brandName: string
    productName: string
    companyName: string
    browserTitle: string
  }
  theme: {
    primaryColor: string
    secondaryColor: string
    backgroundColor: string
    surfaceColor: string
    textColor: string
    successColor: string
    warningColor: string
    errorColor: string
    borderColor: string
    linkColor: string
    linearGradient: boolean
    darkMode: boolean
    lightMode: boolean
  }
  typography: {
    bodyFont: string
    headingFont: string
    fontSizeScale: number
    fontWeight: string
  }
  layout: {
    sidebarWidthPx: number
    chatWidthPx: number
    contentWidth: string
    headerHeightPx: number
    borderRadius: string
    cardStyle: string
  }
  locale: {
    language: string
    supportedLanguages: string[]
    timezone: string
    dateFormat: string
    timeFormat: string
    currency: string
    numberFormat: string
    weekStarts: string
  }
  notifications: {
    style: string
    toastPosition: string
    sound: boolean
    inApp: boolean
    email: boolean
    push: boolean
  }
  assets?: Record<string, unknown>
  assetUrls?: Partial<Record<WhiteLabelAssetKey, string | null>>
}

export const DEFAULT_WHITE_LABEL_CONFIG: WhiteLabelConfig = {
  version: 1,
  brand: {
    brandName: "TrueMeasure",
    productName: "TrueMeasure",
    companyName: "Xerago",
    browserTitle: "TrueMeasure - Analytics Tag Manager",
  },
  theme: {
    primaryColor: "#198754",
    secondaryColor: "#2a3289",
    backgroundColor: "#EDEFEF",
    surfaceColor: "#FFFFFF",
    textColor: "#202124",
    successColor: "#198754",
    warningColor: "#F59E0B",
    errorColor: "#DC3545",
    borderColor: "#E8ECEF",
    linkColor: "#198754",
    linearGradient: false,
    darkMode: false,
    lightMode: true,
  },
  typography: {
    bodyFont: "Inter, system-ui, -apple-system, BlinkMacSystemFont, sans-serif",
    headingFont: "Inter, system-ui, -apple-system, BlinkMacSystemFont, sans-serif",
    fontSizeScale: 1,
    fontWeight: "400",
  },
  layout: {
    sidebarWidthPx: 268,
    chatWidthPx: 381,
    contentWidth: "full",
    headerHeightPx: 56,
    borderRadius: "md",
    cardStyle: "elevated",
  },
  locale: {
    language: "English (US)",
    supportedLanguages: ["English (US)", "English (UK)"],
    timezone: "UTC+05:30 Chennai",
    dateFormat: "DD/MM/YYYY",
    timeFormat: "12-hour",
    currency: "USD ($)",
    numberFormat: "en-US",
    weekStarts: "Sunday",
  },
  notifications: {
    style: "default",
    toastPosition: "bottom-right",
    sound: false,
    inApp: true,
    email: true,
    push: false,
  },
  assets: {},
  assetUrls: {},
}

export const FONT_OPTIONS = [
  { label: "Inter (default)", value: "Inter, system-ui, -apple-system, BlinkMacSystemFont, sans-serif" },
  { label: "DM Sans", value: "'DM Sans', sans-serif" },
  { label: "System UI", value: "system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif" },
  { label: "Roboto", value: "Roboto, 'Segoe UI', Arial, sans-serif" },
  { label: "Open Sans", value: "'Open Sans', Arial, sans-serif" },
  { label: "Lato", value: "Lato, 'Segoe UI', Arial, sans-serif" },
  { label: "Poppins", value: "Poppins, system-ui, sans-serif" },
  { label: "Montserrat", value: "Montserrat, system-ui, sans-serif" },
  { label: "Nunito", value: "Nunito, system-ui, sans-serif" },
  { label: "Georgia", value: "Georgia, serif" },
  { label: "Times New Roman", value: "'Times New Roman', Times, serif" },
  {
    label: "Courier New",
    value: "'Courier New', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
  },
] as const
