/** Shared dashboard presentation helpers (health badges, depth labels, domain parsing). */

export function extractDomain(url: string): string {
  try {
    const normalized = url.startsWith("http") ? url : `https://${url}`;
    return new URL(normalized).hostname.replace(/^www\./, "");
  } catch {
    return url.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0] || url;
  }
}

export function getSiteInitial(domain: string): string {
  const clean = domain.replace(/^www\./, "");
  return (clean.charAt(0) || "?").toUpperCase();
}

export type HealthLabel = "Healthy" | "Needs work" | "Critical";

export function getHealthLabel(score: number): HealthLabel {
  if (score >= 80) return "Healthy";
  if (score >= 60) return "Needs work";
  return "Critical";
}

export function getHealthLabelClasses(label: HealthLabel): string {
  switch (label) {
    case "Healthy":
      return "bg-[#E9F8EF] text-[#198754]";
    case "Needs work":
      return "bg-[#FFF4E5] text-[#F59E0B]";
    case "Critical":
      return "bg-[#FEECEC] text-[#DC3545]";
  }
}

export function getHealthScoreTextClass(score: number): string {
  if (score >= 80) return "text-[#198754]";
  if (score >= 60) return "text-[#F59E0B]";
  return "text-[#DC3545]";
}

export function formatAuditDepthLabel(depth?: string | null): string {
  const value = String(depth ?? "single").trim().toLowerCase();
  if (value === "single" || value === "1") return "Quick Audit";
  if (value === "10") return "Standard Audit";
  if (value === "25" || value === "50") return "Standard Audit";
  if (value === "100" || value === "all" || value === "entire") return "Deep Audit";
  return "Standard Audit";
}

export function getHealthStatusDotClass(label: HealthLabel): string {
  switch (label) {
    case "Healthy":
      return "bg-[#198754]";
    case "Needs work":
      return "bg-[#F59E0B]";
    case "Critical":
      return "bg-[#DC3545]";
  }
}

export function getToolDotClass(auditType?: string | null): string {
  const type = String(auditType ?? "").trim().toLowerCase();
  if (type === "launch" || type === "adobe_launch") return "bg-[#DC3545]";
  if (type === "gtm") return "bg-[#4F7FFF]";
  if (type === "aep_websdk" || type === "websdk") return "bg-[#4F7FFF]";
  return "bg-[#F59E0B]";
}

export function formatAnalyticsToolLabel(auditType?: string | null): string {
  const type = String(auditType ?? "").trim().toLowerCase();
  if (type === "gtm") return "Google Analytics 4";
  if (type === "aep_websdk" || type === "websdk") return "AEP Web SDK";
  if (type === "launch" || type === "adobe_launch") return "Adobe Analytics";
  return "Analytics";
}

export function getStatusBadgeClasses(status: string): string {
  switch (status) {
    case "In Progress":
      return "bg-[#EEF3FF] text-[#4F7FFF]";
    case "Completed":
    case "Validated":
      return "bg-[#E9F8EF] text-[#198754]";
    default:
      return "bg-gray-100 text-gray-600";
  }
}

export function getStageBadgeClasses(stage: string): string {
  switch (stage) {
    case "Design":
      return "bg-[#FFF4E5] text-[#D97706]";
    case "Complete":
      return "bg-[#E9F8EF] text-[#198754]";
    case "Deploy":
      return "bg-[#EEF3FF] text-[#4F7FFF]";
    case "Validate":
      return "bg-[#EEF3FF] text-[#4F7FFF]";
    default:
      return "bg-gray-100 text-gray-600";
  }
}

export function getStoredUserFirstName(): string {
  try {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user");
    if (!raw) return "there";
    const parsed = JSON.parse(raw) as { name?: string };
    const name = String(parsed?.name ?? "").trim();
    if (!name) return "there";
    return name.split(/\s+/)[0] || name;
  } catch {
    return "there";
  }
}
