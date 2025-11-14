"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Eye, ExternalLink } from "lucide-react";
import { useState, useEffect } from "react";
import { AuditApiService, type AnalyticsPresenceAudit, getHealthScoreColor, getHealthScoreBadge, getStatusColor, formatAuditDate } from "@/lib/audit-api";
import Link from "next/link";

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
        // Fetch recent audits (limit to most recent)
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

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold">Recent Audit Results</h3>
            <p className="text-sm text-muted-foreground">Loading audit results...</p>
          </div>
        </div>
        <div className="text-center py-8">
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-green-600 border-t-transparent"></div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold">Recent Audit Results</h3>
            <p className="text-sm text-muted-foreground text-red-600">{error}</p>
          </div>
        </div>
      </div>
    );
  }

  if (audits.length === 0) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold">Recent Audit Results</h3>
            <p className="text-sm text-muted-foreground">No audit results found</p>
          </div>
        </div>
        <div className="text-center py-8">
          <p className="text-muted-foreground">No audits have been run yet</p>
          <p className="text-sm text-muted-foreground mt-2">
            <Link href="/audit" className="text-primary hover:underline">
              Start your first audit
            </Link>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-lg font-semibold">Recent Audit Results</h3>
          <p className="text-sm text-muted-foreground">
            Showing {audits.length} recent audit{audits.length !== 1 ? 's' : ''}
          </p>
        </div>
        <Link href="/audit">
          <Button variant="outline" size="sm">
            View All
            <ExternalLink className="ml-2 h-4 w-4" />
          </Button>
        </Link>
      </div>

      <div className="rounded-md border border-gray-200">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Project / URL</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Health Score</TableHead>
              <TableHead>Date</TableHead>
              <TableHead>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {audits.map((audit) => (
              <TableRow key={audit.id}>
                <TableCell className="font-medium">
                  <div className="truncate max-w-[200px]" title={audit.url}>
                    {audit.url}
                  </div>
                </TableCell>
                <TableCell>
                  <Badge className={getStatusColor(audit.overall_status)}>
                    {audit.overall_status}
                  </Badge>
                </TableCell>
                <TableCell>
                  <span className={`font-semibold ${getHealthScoreColor(audit.health_score)}`}>
                    {getHealthScoreBadge(audit.health_score)} ({audit.health_score}%)
                  </span>
                </TableCell>
                <TableCell>
                  <div className="text-sm text-muted-foreground">
                    {formatAuditDate(audit.created_date)}
                  </div>
                </TableCell>
                <TableCell>
                  {(() => {
                    const projectIdParam = audit.project_id ? `&projectId=${audit.project_id}` : '';
                    const href = `/audit?auditId=${audit.id}&auditSessionId=${audit.audit_session_id}${projectIdParam}`;
                    return (
                      <Link href={href}>
                        <Button variant="ghost" size="sm" className="text-primary">
                          <Eye className="mr-2 h-4 w-4" />
                          View Details
                        </Button>
                      </Link>
                    );
                  })()}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

