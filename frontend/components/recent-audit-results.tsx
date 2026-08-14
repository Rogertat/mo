"use client";

import { ArrowRight } from "lucide-react";
import { useState, useEffect } from "react";
import { AuditApiService, type AnalyticsPresenceAudit } from "@/lib/audit-api";
import { Link } from "react-router-dom";
import {
  extractDomain,
  formatAnalyticsToolLabel,
  formatAuditDepthLabel,
  getHealthLabel,
  getHealthLabelClasses,
  getHealthScoreTextClass,
  getHealthStatusDotClass,
  getSiteInitial,
  getToolDotClass,
} from "@/lib/dashboard-ui";

interface RecentAuditResultsProps {
  readonly limit?: number;
}

export function RecentAuditResults({ limit = 5 }: RecentAuditResultsProps) {
  const [audits, setAudits] = useState<AnalyticsPresenceAudit[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchRecentAudits = async () => {
      try {
        setLoading(true);
        setError(null);
        const recentAudits = await AuditApiService.getAudits({ limit });
        setAudits(recentAudits || []);
      } catch (err) {
        console.error("Error fetching recent audits:", err);
        setError("Failed to load audit results");
      } finally {
        setLoading(false);
      }
    };

    fetchRecentAudits();
  }, [limit]);

  const panelHeader = (
    <div className="mb-5 flex items-center justify-between gap-4">
      <h3 className="text-base font-semibold text-[#202124]">Recent audits</h3>
      <Link
        to="/audit"
        className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-primary hover:text-primary-600"
      >
        Run new
        <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
      </Link>
    </div>
  );

  if (loading) {
    return (
      <div className="website-list-panel">
        {panelHeader}
        <div className="flex min-h-[180px] items-center justify-center rounded-lg border border-[#D1D5DB] bg-white">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="website-list-panel">
        {panelHeader}
        <div className="rounded-lg border border-[#D1D5DB] bg-white p-6 text-sm text-[#DC3545]">{error}</div>
      </div>
    );
  }

  if (audits.length === 0) {
    return (
      <div className="website-list-panel">
        {panelHeader}
        <div className="rounded-lg border border-[#D1D5DB] bg-white px-6 py-10 text-center">
          <p className="text-sm text-[#5F6368]">No audits have been run yet</p>
          <Link to="/audit" className="mt-2 inline-block text-sm font-medium text-primary hover:underline">
            Start your first audit
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="website-list-panel">
      {panelHeader}

      <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
        <table className="w-full min-w-[860px] border-collapse">
          <thead>
            <tr className="border-b border-[#D1D5DB] bg-white">
              <th className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Website</th>
              <th className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Tool</th>
              <th className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Depth</th>
              <th className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Health</th>
              <th className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Status</th>
              <th className="dashboard-table-head w-[88px] px-5 py-3.5 text-right font-semibold">
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {audits.map((audit) => {
              const domain = extractDomain(audit.url);
              const healthLabel = getHealthLabel(audit.health_score);
              const auditType =
                (audit.technical_details as { audit_type?: string } | undefined)?.audit_type ??
                audit.technical_details?.audit_type;
              const auditDepth =
                (audit as AnalyticsPresenceAudit & { audit_depth?: string }).audit_depth;
              const projectIdParam = audit.project_id ? `&projectId=${audit.project_id}` : "";
              const href = `/audit?auditId=${audit.id}&auditSessionId=${audit.audit_session_id}${projectIdParam}`;
              const toolLabel = formatAnalyticsToolLabel(auditType);

              return (
                <tr
                  key={audit.id}
                  className="border-b border-[#D1D5DB] bg-white last:border-b-0 hover:bg-[#FAFBFB]"
                >
                  <td className="px-5 py-4 align-middle">
                    <div className="flex items-center gap-3">
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[#E9F8EF] text-xs font-semibold text-[#198754]">
                        {getSiteInitial(domain)}
                      </div>
                      <span className="truncate text-[13px] font-medium text-[#202124]">{domain}</span>
                    </div>
                  </td>
                  <td className="px-5 py-4 align-middle">
                    <span className="inline-flex items-center gap-2 rounded-full bg-[#F3F4F4] px-3 py-1 text-[12px] font-medium text-[#202124]">
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${getToolDotClass(auditType)}`}
                      />
                      {toolLabel}
                    </span>
                  </td>
                  <td className="px-5 py-4 align-middle text-[13px] text-[#5F6368]">
                    {formatAuditDepthLabel(auditDepth)}
                  </td>
                  <td className="px-5 py-4 align-middle">
                    <span
                      className={`text-[13px] font-bold ${getHealthScoreTextClass(audit.health_score)}`}
                    >
                      {audit.health_score}
                    </span>
                  </td>
                  <td className="px-5 py-4 align-middle">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium ${getHealthLabelClasses(healthLabel)}`}
                    >
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${getHealthStatusDotClass(healthLabel)}`}
                      />
                      {healthLabel}
                    </span>
                  </td>
                  <td className="px-5 py-4 text-right align-middle">
                    <Link to={href}>
                      <button
                        type="button"
                        className="inline-flex h-8 items-center justify-center rounded-lg border border-[#D1D5DB] bg-white px-4 text-[13px] font-medium text-[#202124] transition-colors hover:bg-[#FAFBFB]"
                      >
                        View
                      </button>
                    </Link>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
