/** Credential field definitions for Tag Management & Analytics integrations. */

export type IntegrationFieldDef = {
  key?: string
  label?: string
  title?: string
  description?: string
  type?: string
  required?: boolean
  placeholder?: string
  savedPlaceholder?: string
  help?: string
  options?: string[]
  allowCustom?: boolean
  colSpan?: number
  defaultValue?: string | boolean
}

export type IntegrationFormConfig = {
  title: string
  description?: string
  flow?: string
  note?: string
  submitLabel?: string
  fields: IntegrationFieldDef[]
}

export const INTEGRATION_NAME_TO_ID: Record<string, string> = {
  "Adobe Launch": "adobe_launch",
  "Tealium iQ": "tealium",
  "Google Tag Manager": "gtm",
  "Google Analytics": "ga",
  "Adobe Experience Platform": "adobe_experience_platform",
}

export const INTEGRATION_FORMS: Record<string, IntegrationFormConfig> = {
  adobe_launch: {
    title: "Adobe Launch Configuration",
    description:
      "Connect Adobe Launch once. All projects reuse these credentials for Auto Heal, Deploy, Validation, and Rollback.",
    flow: "Enter IMS credentials + property name → Connect & Save",
    note: "Property name must match an existing Adobe Launch property in the company below.",
    submitLabel: "Connect & Save",
    fields: [
      {
        type: "section",
        title: "IMS credentials",
        description: "Adobe I/O Server-to-Server credentials used for Reactor API access.",
      },
      {
        key: "clientId",
        label: "Client ID",
        required: true,
        placeholder: "Enter Adobe I/O Client ID",
      },
      {
        key: "clientSecret",
        label: "Client Secret",
        required: true,
        type: "password",
        placeholder: "Enter Client Secret",
        savedPlaceholder: "Saved — enter only to change",
      },
      {
        key: "organizationId",
        label: "Organization ID",
        required: true,
        placeholder: "Enter Adobe Organization ID (IMS Org)",
      },
      {
        key: "companyId",
        label: "Company ID",
        required: true,
        placeholder: "Reactor company ID",
        help: "Required to look up the Launch property by name.",
      },
      {
        key: "oauthScope",
        label: "OAuth Scope (optional)",
        type: "textarea",
        placeholder: "AdobeID,openid,read_organizations,...",
        help: "Leave empty to use default scopes.",
      },
      {
        type: "section",
        title: "Launch property",
        description: "Shared Launch property used by Auto Heal across projects. Looked up by name in Reactor.",
      },
      {
        key: "propertyName",
        label: "Property Name",
        required: true,
        placeholder: "Exact Launch property name",
        help: "Must match the property name in Adobe Experience Platform Data Collection.",
        colSpan: 2,
      },
      {
        key: "environment",
        label: "Publish environment",
        type: "select",
        options: ["development", "staging", "production"],
        defaultValue: "development",
      },
      {
        key: "reportSuiteDev",
        label: "Report Suite (Dev)",
        placeholder: "Optional for Analytics heals",
      },
      {
        key: "reportSuiteStaging",
        label: "Report Suite (Staging)",
        placeholder: "Optional",
      },
      {
        key: "reportSuiteProd",
        label: "Report Suite (Prod)",
        placeholder: "Optional",
      },
    ],
  },
  adobe_experience_platform: {
    title: "Adobe Experience Platform Configuration",
    description:
      "Connect AEP / Web SDK once. Uses IMS credentials plus sandbox and datastream for all projects.",
    flow: "Connect credentials → Configure Launch & AEP settings → Save",
    submitLabel: "Connect & Save",
    fields: [
      {
        type: "section",
        title: "IMS credentials",
        description: "Same Adobe I/O credentials used for Launch / Reactor.",
      },
      {
        key: "clientId",
        label: "Client ID",
        required: true,
        placeholder: "Enter Adobe I/O Client ID",
      },
      {
        key: "clientSecret",
        label: "Client Secret",
        required: true,
        type: "password",
        placeholder: "Enter Client Secret",
        savedPlaceholder: "Saved — enter only to change",
      },
      {
        key: "organizationId",
        label: "Organization ID",
        required: true,
        placeholder: "Enter Adobe Organization ID (IMS Org)",
      },
      {
        key: "companyId",
        label: "Company ID (optional)",
        placeholder: "Reactor company ID",
      },
      {
        type: "section",
        title: "Launch property & AEP",
        description: "Web SDK heals publish through this Launch property and datastream.",
      },
      {
        key: "propertyId",
        label: "Property ID",
        required: true,
        placeholder: "PR…",
      },
      {
        key: "xSandboxName",
        label: "Sandbox Name",
        required: true,
        placeholder: "prod",
      },
      {
        key: "datastreamId",
        label: "Datastream ID",
        required: true,
        placeholder: "Edge config / datastream ID",
      },
      {
        key: "publishEnvironmentId",
        label: "Publish Environment ID (optional)",
        placeholder: "Launch environment ID",
      },
    ],
  },
  tealium: {
    title: "Tealium iQ Configuration",
    description: "Enter your Tealium iQ credentials.",
    fields: [
      {
        key: "username",
        label: "Username",
        required: true,
        placeholder: "Enter Tealium username",
      },
      {
        key: "key",
        label: "Key",
        required: true,
        type: "password",
        placeholder: "Enter Tealium API key",
      },
    ],
  },
  gtm: {
    title: "Google Tag Manager Configuration",
    description:
      "Connect GTM once. All projects reuse these OAuth credentials and container settings for Auto Heal and Deploy.",
    flow: "Enter OAuth credentials + container → Connect & Save",
    note: "Enable Tag Manager API in Google Cloud. Paste a refresh token from the OAuth consent flow.",
    submitLabel: "Connect & Save",
    fields: [
      {
        type: "section",
        title: "Google OAuth",
        description: "OAuth client used to refresh access tokens for the Tag Manager API.",
      },
      {
        key: "clientId",
        label: "OAuth Client ID",
        required: true,
        placeholder: "Enter Google OAuth Client ID",
      },
      {
        key: "clientSecret",
        label: "OAuth Client Secret",
        required: true,
        type: "password",
        placeholder: "Enter Client Secret",
        savedPlaceholder: "Saved — enter only to change",
      },
      {
        key: "refreshToken",
        label: "Refresh Token",
        required: true,
        type: "password",
        placeholder: "Paste Google OAuth refresh token",
        savedPlaceholder: "Saved — enter only to change",
      },
      {
        type: "section",
        title: "Container",
        description: "Shared GTM account / container / workspace used across projects.",
      },
      {
        key: "accountId",
        label: "Account ID",
        required: true,
        placeholder: "GTM account numeric ID",
      },
      {
        key: "containerId",
        label: "Container ID",
        required: true,
        placeholder: "GTM container numeric ID",
      },
      {
        key: "containerName",
        label: "Container Name (optional)",
        placeholder: "GTM-XXXXXXX or display name",
      },
      {
        key: "workspaceId",
        label: "Workspace ID",
        required: true,
        placeholder: "Workspace numeric ID",
        defaultValue: "1",
      },
      {
        key: "workspaceName",
        label: "Workspace Name (optional)",
        placeholder: "Default Workspace",
      },
      {
        key: "measurementId",
        label: "GA4 Measurement ID",
        required: true,
        placeholder: "G-XXXXXXX",
      },
      {
        key: "deployType",
        label: "Deploy type",
        type: "select",
        options: ["client", "server"],
        defaultValue: "client",
      },
      {
        key: "webContainerPublicId",
        label: "Web container public ID (server GTM)",
        placeholder: "GTM-XXXXXXX",
      },
      {
        key: "serverTaggingUrl",
        label: "Server tagging URL (server GTM)",
        placeholder: "https://…",
      },
    ],
  },
  ga: {
    title: "Google Analytics Configuration",
    description: "Configure your Google Analytics API credentials for tracking integration.",
    flow: "Enter Google Analytics API credentials → Save configuration",
    fields: [
      {
        key: "clientId",
        label: "Google Analytics Client ID",
        required: true,
        placeholder: "From Google Cloud Console",
      },
      {
        key: "clientSecret",
        label: "Google Analytics Client Secret",
        required: true,
        type: "password",
        placeholder: "From Google Cloud Console",
      },
      {
        key: "accessToken",
        label: "Google Analytics Access Token",
        required: true,
        type: "password",
        placeholder: "OAuth 2.0 access token",
      },
      {
        key: "measurementId",
        label: "Measurement ID (optional GA4 validation)",
        placeholder: "G-XXXXXXX",
      },
      {
        key: "apiSecret",
        label: "API Secret (optional GA4 validation)",
        type: "password",
        placeholder: "Measurement Protocol API secret",
      },
    ],
  },
}

export const MARKETING_INTEGRATION_DEFS: Record<
  string,
  { name: string; category: string; auth: string }
> = {
  adobe_launch: { name: "Adobe Launch", category: "Tag Management", auth: "API key auth" },
  adobe_experience_platform: {
    name: "Adobe Experience Platform",
    category: "Analytics",
    auth: "API key auth",
  },
  tealium: { name: "Tealium iQ", category: "Tag Management", auth: "OAuth 2.0" },
  gtm: { name: "Google Tag Manager", category: "Tag Management", auth: "Google OAuth" },
  ga: { name: "Google Analytics", category: "Analytics", auth: "Google OAuth" },
}

export function buildDefaultValues(
  formConfig?: IntegrationFormConfig | null,
): Record<string, string | boolean> {
  const values: Record<string, string | boolean> = {}
  for (const field of formConfig?.fields ?? []) {
    if (field.type === "section" || !field.key) continue
    if (field.defaultValue !== undefined) values[field.key] = field.defaultValue
    else if (field.type === "switch") values[field.key] = false
    else values[field.key] = ""
  }
  return values
}
