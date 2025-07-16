import { ApiClient, ApiResponse } from '../api-config';

export interface AnalyticsEvent {
  id: number;
  name: string;
  event_name: string;
  is_active: boolean;
}

export interface AnalyticsEVar {
  id: number;
  name: string;
  evar_name: string;
  is_active: boolean;
}

export interface AnalyticsProp {
  id: number;
  name: string;
  property_name: string;
  is_active: boolean;
}

export interface AnalyticsTestRequest {
  base_url: string;
  entry_url: string;
  headless: boolean;
}

export interface AnalyticsTestResponse {
  job_id: string;
  status: string;
  headless_mode: boolean;
  validation_fix_enabled: boolean;
  gui_mode: boolean;
  environment: string;
  message: string;
  check_status_url: string;
  get_results_url: string;
}

export interface AnalyticsJobStatus {
  status: string;
  message: string;
  started_at: string;
  completed_at: string;
}

export interface AnalyticsResults {
  job_id: string;
  raw_data: {
    [url: string]: {
      event_name_tracking: string[];
      formtype: Array<{
        Form: string;
      }>;
      internal_campaign_clicks: Array<{
        name: string;
        category: string;
        title: string;
        slot: string;
        href: string;
      }>;
      console_data: Array<{
        event: string;
        pageInfo?: {
          name: string;
          url: string;
          applicationStatus: string;
        };
        form?: {
          name: string;
          category: string;
          applicationStatus: string;
        };
      }>;
    };
  };
  validation_errors: {
    [url: string]: Array<{
      issue: string;
    }>;
  };
  summary: {
    total_pages_tested: number;
    pages_with_errors: number;
    total_errors: number;
    pages_tested: string[];
    gui_mode_used: boolean;
    platform: string;
    config_path_used: string;
  };
}

export interface AnalyticsLogs {
  job_id: string;
  logs: string[];
  total_logs: number;
  last_updated: string;
}

export class AnalyticsApi {
  // Fetch events
  static async getEvents(): Promise<AnalyticsEvent[]> {
    try {
      const response = await ApiClient.get<ApiResponse<AnalyticsEvent[]>>('/events?skip=0');
      const data = response.data || response;
      
      // Ensure data is an array before filtering
      const eventsArray = Array.isArray(data) ? data : [];
      
      // Filter for active events and return in the expected format
      const activeEvents = eventsArray
        .filter((event: any) => event.is_active === true)
        .map((event: any) => ({
          id: event.id,
          name: event.name,
          event_name: event.name,
          is_active: event.is_active,
        }));
      return activeEvents;
    } catch (error) {
      console.error("Error fetching events:", error);
      return [];
    }
  }

  // Fetch eVars
  static async getEVars(): Promise<AnalyticsEVar[]> {
    try {
      const response = await ApiClient.get<ApiResponse<AnalyticsEVar[]>>('/evars?skip=0');
      const data = response.data || response;
      
      // Ensure data is an array before filtering
      const evarsArray = Array.isArray(data) ? data : [];
      
      // Filter for active eVars and return in the expected format
      const activeEVars = evarsArray
        .filter((evar: any) => evar.is_active === true)
        .map((evar: any) => ({
          id: evar.id,
          name: evar.name,
          evar_name: evar.name,
          is_active: evar.is_active,
        }));
      return activeEVars;
    } catch (error) {
      console.error("Error fetching eVars:", error);
      return [];
    }
  }

  // Fetch props
  static async getProps(): Promise<AnalyticsProp[]> {
    try {
      const response = await ApiClient.get<ApiResponse<AnalyticsProp[]>>('/props?skip=0');
      const data = response.data || response;
      
      // Ensure data is an array before filtering
      const propsArray = Array.isArray(data) ? data : [];
      
      // Filter for active props and return in the expected format
      const activeProps = propsArray
        .filter((prop: any) => prop.is_active === true)
        .map((prop: any) => ({
          id: prop.id,
          name: prop.name,
          property_name: prop.name,
          is_active: prop.is_active,
        }));
      return activeProps;
    } catch (error) {
      console.error("Error fetching props:", error);
      return [];
    }
  }

  // Start analytics test
  static async startAnalyticsTest(payload: AnalyticsTestRequest): Promise<AnalyticsTestResponse> {
    const response = await ApiClient.post<AnalyticsTestResponse>('/api/v1/analytics/test', payload);
    return response;
  }

  // Get job status
  static async getJobStatus(jobId: string): Promise<AnalyticsJobStatus> {
    const response = await ApiClient.get<AnalyticsJobStatus>(`/api/v1/analytics/status/${jobId}`);
    return response;
  }

  // Get job results
  static async getJobResults(jobId: string): Promise<AnalyticsResults> {
    const response = await ApiClient.get<AnalyticsResults>(`/api/v1/analytics/results/${jobId}`);
    return response;
  }

  // Get job logs
  static async getJobLogs(jobId: string, limit?: number): Promise<AnalyticsLogs> {
    const baseUrl = `/api/v1/analytics/logs/${jobId}`;
    const url = limit ? `${baseUrl}?limit=${limit}` : baseUrl;
    const response = await ApiClient.get<AnalyticsLogs>(url);
    return response;
  }
} 