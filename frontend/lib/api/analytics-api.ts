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
} 