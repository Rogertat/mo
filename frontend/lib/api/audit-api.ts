import { ApiClient, ApiResponse } from '../api-config';

// Audit API Types following existing patterns
export interface AuditSummary {
  project_id: number;
  project_name: string;
  summary: {
    total_audits: number;
    completed_audits: number;
    running_audits: number;
    failed_audits: number;
    total_pages_analyzed: number;
    average_score: number;
    scanning_time?: string;
    last_audit?: string;
  };
  latest_audit?: {
    id: number;
    status: string;
    audit_type: string;
    tag_health?: string;
    pages_crawled: number;
    analytics_tool?: string;
    platform?: string;
    created_date: string;
    audit_date?: string;
  };
  dashboard_metrics?: {
    overall_health_score: number;
    issues_by_category: Record<string, number>;
    performance_metrics: {
      data_quality: number;
      tag_load_speed: number;
      error_rate: number;
    };
    tag_integration_status: {
      total: number;
      active: number;
      failed: number;
    };
    analytics_configuration: {
      analytics_tool: string;
      tracking_id: string;
      data_layer: string;
      custom_events: number;
    };
    tag_performance: Array<{
      tag: string;
      performance: string;
      success_rate: number;
    }>;
    issues_found_summary: Array<{
      tag: string;
      issue: string;
      severity: string;
      page: string;
      status: string;
    }>;
    recommendations: string[];
    page_coverage: {
      total_pages_scanned: number;
      pages_with_tags: number;
      coverage_rate: number;
    };
  };
  recent_audits: Array<{
    id: number;
    status: string;
    audit_type: string;
    tag_health?: string;
    pages_crawled: number;
    created_date: string;
  }>;
}

export interface AuditStatus {
  id: number;
  project_id: number;
  project_name: string;
  status: string;
  audit_type: string;
  progress?: number;
  pages_crawled?: number;
  total_pages?: number;
  current_url?: string;
  started_at?: string;
  estimated_completion?: string;
  updated_date?: string;
  progress_percentage?: string;
  celery_state?: string;
}

export interface AuditResults {
  audit: {
    id: number;
    project_id: number;
    project_name: string;
    status: string;
    audit_type: string;
    tag_health: string;
    pages_crawled: number;
    analytics_tool: string;
    platform: string;
    audit_date: string;
    created_date: string;
    updated_date: string;
  };
  audit_logs: Array<{
    id: number;
    url_analyzed: string;
    page_title: string;
    tag_detected: string;
    issues_found: string;
    score: number;
    analysis_duration: number;
    proxy_used: string;
    errors_encountered: string;
    full_analysis: any;
    created_date: string;
  }>;
  dashboard_metrics: any;
  summary: {
    total_pages: number;
    average_score: number;
    total_issues: number;
  };
}

export interface StartAuditRequest {
  audit_type: string;
  crawl_depth: number;
  max_pages: number;
  proxy_enabled: boolean;
  max_concurrent: number;
  urls?: string[];
}

export interface StartAuditResponse {
  success: boolean;
  audit_id: number;
  message: string;
  celery_task_id?: string;
}

// Audit API service following existing patterns
export class AuditApi {
  // Get audit summary for a project
  static async getProjectAuditSummary(projectId: number): Promise<AuditSummary> {
    try {
      const response = await ApiClient.get<AuditSummary>(`/projects/${projectId}/audits/summary`);
      return response;
    } catch (error) {
      console.error(`Error fetching audit summary for project ${projectId}:`, error);
      // Return empty summary on error
      return {
        project_id: projectId,
        project_name: '',
        summary: {
          total_audits: 0,
          completed_audits: 0,
          running_audits: 0,
          failed_audits: 0,
          total_pages_analyzed: 0,
          average_score: 0
        },
        recent_audits: []
      };
    }
  }

  // Get audit status
  static async getAuditStatus(auditId: number): Promise<AuditStatus> {
    try {
      const response = await ApiClient.get<AuditStatus>(`/audits/${auditId}/status`);
      return response;
    } catch (error) {
      console.error(`Error fetching audit status for ${auditId}:`, error);
      throw error;
    }
  }

  // Get audit results
  static async getAuditResults(auditId: number): Promise<AuditResults> {
    try {
      const response = await ApiClient.get<AuditResults>(`/audits/${auditId}/results`);
      return response;
    } catch (error) {
      console.error(`Error fetching audit results for ${auditId}:`, error);
      throw error;
    }
  }

  // Start audit for a project
  static async startProjectAudit(
    projectId: number, 
    auditOptions: StartAuditRequest
  ): Promise<StartAuditResponse> {
    try {
      const response = await ApiClient.post<StartAuditResponse>(
        `/projects/${projectId}/audit/start`, 
        auditOptions
      );
      return response;
    } catch (error) {
      console.error(`Error starting audit for project ${projectId}:`, error);
      throw error;
    }
  }

  // Cancel audit
  static async cancelAudit(auditId: number): Promise<{ success: boolean; message: string }> {
    try {
      const response = await ApiClient.post<{ success: boolean; message: string }>(
        `/audits/${auditId}/cancel`
      );
      return response;
    } catch (error) {
      console.error(`Error cancelling audit ${auditId}:`, error);
      throw error;
    }
  }

  // Get all audits for a project
  static async getProjectAudits(projectId: number): Promise<any[]> {
    try {
      const response = await ApiClient.get<any[]>(`/projects/${projectId}/audits`);
      return response;
    } catch (error) {
      console.error(`Error fetching audits for project ${projectId}:`, error);
      return [];
    }
  }

  // Get all audit logs for a project
  static async getProjectAuditLogs(projectId: number): Promise<any[]> {
    try {
      const response = await ApiClient.get<any[]>(`/projects/${projectId}/audit-logs`);
      return response;
    } catch (error) {
      console.error(`Error fetching audit logs for project ${projectId}:`, error);
      return [];
    }
  }
}

// Helper function to get audit summary with error handling
export async function getProjectAuditSummary(projectId: number): Promise<AuditSummary> {
  try {
    return await AuditApi.getProjectAuditSummary(projectId);
  } catch (error) {
    console.error('Error fetching project audit summary:', error);
    return {
      project_id: projectId,
      project_name: '',
      summary: {
        total_audits: 0,
        completed_audits: 0,
        running_audits: 0,
        failed_audits: 0,
        total_pages_analyzed: 0,
        average_score: 0
      },
      recent_audits: []
    };
  }
}
