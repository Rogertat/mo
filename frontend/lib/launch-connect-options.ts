/** Parse + label helpers for the Adobe Launch connect-form property dropdowns. */

export type LaunchPropertyOption = {
  id: string;
  name: string;
  domains?: string[];
};

function asString(value: unknown): string {
  return value == null ? "" : String(value).trim();
}

export function parseReactorPropertiesResponse(rawData: unknown): LaunchPropertyOption[] {
  const items: unknown[] = Array.isArray(rawData)
    ? rawData
    : rawData && typeof rawData === "object" && rawData !== null && "id" in (rawData as object)
      ? [rawData]
      : [];
  const rows: LaunchPropertyOption[] = [];
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const o = item as {
      id?: unknown;
      attributes?: { name?: unknown; domains?: unknown };
    };
    const id = asString(o.id);
    const name = asString(o.attributes?.name);
    const domRaw = o.attributes?.domains;
    const domains = Array.isArray(domRaw)
      ? domRaw.map((d) => asString(d)).filter(Boolean)
      : undefined;
    if (!id || !name) continue;
    rows.push(domains?.length ? { id, name, domains } : { id, name });
  }
  rows.sort((a, b) => a.name.localeCompare(b.name));
  return rows;
}

export function propertyOptionLabel(property: LaunchPropertyOption): string {
  const domain = property.domains?.[0];
  return domain ? `${property.name} (${domain})` : property.name;
}

export function autoSelectPropertyId(properties: LaunchPropertyOption[]): string {
  return properties.length === 1 ? properties[0].id : "";
}

export function generateLaunchPropertyName(domain: string, platform: string): string {
  const cleanDomain = domain
    .replace(/^https?:\/\//, "")
    .replace(/^www\./, "")
    .split("/")[0];
  return `01|${cleanDomain}|${platform}`;
}

export function isLaunchConfigurationComplete(schema: Record<string, unknown>): boolean {
  const pick = (...keys: string[]) => {
    for (const key of keys) {
      const value = schema[key];
      if (value != null && String(value).trim()) return String(value).trim();
    }
    return "";
  };
  const hasCredentials =
    pick("client_id", "clientId") &&
    pick("organization_id", "organizationId") &&
    pick("company_id", "companyId");
  const propertyMode = pick("property_mode", "propertyMode") || "existing";
  const hasProperty =
    propertyMode === "new"
      ? pick("property_name", "propertyName") && pick("domain")
      : pick("property_id", "propertyId", "selected_existing_property");
  const hasReportSuites =
    pick("report_suite_dev", "reportSuiteDev") &&
    pick("report_suite_staging", "reportSuiteStaging") &&
    pick("report_suite_prod", "reportSuiteProd");
  return Boolean(hasCredentials && hasProperty && hasReportSuites);
}
