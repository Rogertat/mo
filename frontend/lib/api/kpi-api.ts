import { ApiClient } from '../api-config';

export interface Goal {
  id: number;
  name: string;
  goal_name: string;
  is_active: boolean;
}

export interface KpiCategory {
  kpi_category_id: number;
  kpi_category_name: string;
  unique_id: string;
  mapping_id: number;
  associated_goal_id: number;
  display_name: string;
}

export interface Kpi {
  id: number;
  name: string;
  is_active: boolean;
  kpi_id: number;
  kpi_name: string;
  kpi_category_id: number;
  kpi_goal_id: number;
  is_mapping_active: boolean;
}

export interface Event {
  id: number;
  name: string;
  is_active: boolean;
  context: string;
  adobe_analytics_name: string;
  status: string;
  platforms: string;
  description: string;
  where_when_to_set: string;
  set_example: string;
  key_notes: string;
  type: string;
  visibility: string;
  tech_spec_trigger: string;
  tech_spec_metric: string;
  tech_spec_dimension: string;
  datalayer_trigger: string;
  datalayer_event_name: string;
  /** Optional XDM path for AEP Web SDK; UI falls back to datalayer_event_name when empty. */
  aep_xdm_path?: string | null;
  datalayer_path: string[];
  unique_event_recording: string;
  event_scope: string;
  event_trigger_type: string;
}

export interface EVar {
  id: number;
  name: string;
  is_active: boolean;
  context: string;
  adobe_analytics_name: string;
  status: string;
  expiration: string;
  description: string;
  where_when_to_set: string;
  set_example: string;
  key_notes: string;
  allocation: string;
  type: string;
  platforms?: string;
  datalayer_path?: string[];
}

export interface Property {
  id: number;
  name: string;
  is_active: boolean;
  context: string;
  adobe_analytics_name: string;
  status: string;
  platforms: string;
  description: string;
  where_when_to_set: string;
  set_example: string;
  path: string;
}

export interface Metric {
  metric_id: number;
  metric_name: string;
  is_active: boolean;
  kpi_id: number;
  events: Event[];
}

export interface Dimension {
  dimension_id: number;
  dimension_name: string;
  is_active: boolean;
  kpi_id: number;
  evars: EVar[];
  properties: Property[];
}

export class KpiApi {
  // Fetch all goals (fallback when industry mapping is missing)
  static async getAllGoals(): Promise<Goal[]> {
    try {
      // ApiClient BASE_URL already includes `/api`, so use `/goals` here
      const response = await ApiClient.get<any>(`/goals`);
      const data = response?.data;
      if (Array.isArray(data)) {
        return data.map((g: any) => ({
          id: g.id,
          name: g.name,
          goal_name: g.goal_name ?? g.name,
          is_active: g.is_active ?? true,
        }));
      }
      return [];
    } catch (error) {
      console.error("Error fetching all goals:", error);
      return [];
    }
  }

  // Fetch goals by industry
  static async getGoals(industryId: number): Promise<Goal[]> {
    try {
      const response = await ApiClient.get<Goal[]>(`/industries/${industryId}/goals`);
      return response || [];
    } catch (error) {
      console.error("Error fetching goals:", error);
      return [];
    }
  }

  // Fetch KPI categories by goal
  static async getKpiCategoriesByGoal(goalIds: number | number[]): Promise<{
    categories: KpiCategory[];
    categoryGoalMap: Record<string, number>;
  }> {
    try {
      const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds];
      const validGoalIds = goalIdsArray.filter((id) => id != null);
      
      if (validGoalIds.length === 0) {
        return { categories: [], categoryGoalMap: {} };
      }
      
      const response = await ApiClient.post<any>('/goals/kpi-categories', {
        goalIds: validGoalIds,
      });
      
      // Transform the response format
      const allCategories: KpiCategory[] = [];
      const categoryToGoalMapping: Record<string, number> = {};
      const processedCategories = new Set();
      
      if (response?.goals) {
        Object.entries(response.goals).forEach(([goalIdStr, goalData]: [string, any]) => {
          const goalId = Number.parseInt(goalIdStr);
          if (goalData?.kpi_categories && Array.isArray(goalData.kpi_categories)) {
            goalData.kpi_categories.forEach((category: any) => {
              // Create unique key using mapping_id
              const categoryKey = `${category.mapping_id}_${category.kpi_category_id}`;
              
              if (!processedCategories.has(categoryKey)) {
                processedCategories.add(categoryKey);
                const uniqueCategory: KpiCategory = {
                  kpi_category_id: category.kpi_category_id,
                  kpi_category_name: category.kpi_category_name,
                  unique_id: categoryKey,
                  mapping_id: category.mapping_id,
                  associated_goal_id: goalId,
                  display_name: category.kpi_category_name,
                };
                allCategories.push(uniqueCategory);
              }
              
              // Map the unique key to the goal
              categoryToGoalMapping[categoryKey] = goalId;
              categoryToGoalMapping[category.kpi_category_id] = goalId;
            });
          }
        });
      }
      
      return {
        categories: allCategories,
        categoryGoalMap: categoryToGoalMapping,
      };
    } catch (error) {
      console.error(`Error fetching KPI categories for goals:`, error);
      return { categories: [], categoryGoalMap: {} };
    }
  }

  // Fetch KPIs by category
  static async getKpisByCategory(categoryIds: number | number[], goalIds: number | number[]): Promise<Kpi[]> {
    try {
      const categoryIdsArray = Array.isArray(categoryIds) ? categoryIds : [categoryIds];
      const goalIdsArray = Array.isArray(goalIds) ? goalIds : [goalIds];
      
      const response = await ApiClient.post<any>('/kpi-categories/kpis', {
        kpi_category_ids: categoryIdsArray,
        kpi_goal_id: goalIdsArray,
        is_active: true,
      });
      
      return response.data || [];
    } catch (error) {
      console.error(
        `Error fetching KPIs for categories ${categoryIds} and goals ${goalIds}:`,
        error
      );
      return [];
    }
  }

  // Fetch KPI relationships
  static async getKpiRelationships(kpiIds: number | number[]): Promise<{
    kpis: Kpi[];
    metrics: Metric[];
    dimensions: Dimension[];
  }> {
    try {
      const kpiIdsArray = Array.isArray(kpiIds) ? kpiIds : [kpiIds];
      const validKpiIds = kpiIdsArray.filter((id) => id != null);
      
      if (validKpiIds.length === 0) {
        return { kpis: [], metrics: [], dimensions: [] };
      }
      
      console.log('=== KPI RELATIONSHIPS API CALL ===');
      console.log('Calling API with KPI IDs:', validKpiIds);
      
      const response = await ApiClient.post<any>('/kpis/relationships', {
        kpi_ids: validKpiIds,
        is_active: true,
      });
      
      console.log('=== KPI RELATIONSHIPS API RESPONSE ===');
      console.log('Raw response:', JSON.stringify(response, null, 2));
      
      // Initialize arrays
      let kpiList: Kpi[] = [];
      let metricsList: Metric[] = [];
      let dimensionsList: Dimension[] = [];
      
      // Check if response has the expected structure
      if (response?.success && response?.data) {
        console.log('Response has success and data');
        
        // Process each KPI in the data
        Object.entries(response.data).forEach(([kpiIdStr, kpiData]: [string, any]) => {
          const kpiId = Number.parseInt(kpiIdStr);
          console.log(`Processing KPI ${kpiId}:`, kpiData);
          
          // Extract KPI info
          if (kpiData.kpi) {
            const kpiItem: Kpi = {
              id: kpiData.kpi.id || kpiId,
              name: kpiData.kpi.name || "",
              is_active: kpiData.kpi.is_active || true,
              kpi_id: kpiData.kpi.id || kpiId,
              kpi_name: kpiData.kpi.name || "",
              kpi_category_id: kpiData.kpi.kpi_category_id || 0,
              kpi_goal_id: kpiData.kpi.kpi_goal_id || 0,
              is_mapping_active: kpiData.kpi.is_mapping_active || true,
            };
            kpiList.push(kpiItem);
            console.log(`Added KPI:`, kpiItem);
          }
          
          // Extract metrics with their events
          if (kpiData.metrics && Array.isArray(kpiData.metrics)) {
            kpiData.metrics.forEach((metric: any) => {
              console.log(`Processing metric:`, metric);
              const metricItem: Metric = {
                metric_id: metric.id,
                metric_name: metric.name || "Unknown Metric",
                is_active: metric.is_active || true,
                kpi_id: kpiId,
                events: metric.events || [],
              };
              metricsList.push(metricItem);
              console.log(`Added metric ${metric.id} with name: ${metricItem.metric_name}`);
            });
          }
          
          // Extract dimensions with their evars and properties
          if (kpiData.dimensions && Array.isArray(kpiData.dimensions)) {
            kpiData.dimensions.forEach((dimension: any) => {
              console.log(`Processing dimension:`, dimension);
              const dimensionItem: Dimension = {
                dimension_id: dimension.id,
                dimension_name: dimension.name || "Unknown Dimension",
                is_active: dimension.is_active || true,
                kpi_id: kpiId,
                evars: dimension.evars || [],
                properties: dimension.properties || [],
              };
              dimensionsList.push(dimensionItem);
              console.log(`Added dimension ${dimension.id} with name: ${dimensionItem.dimension_name}`);
            });
          }
        });
      } else if (response?.kpis) {
        // Handle the case where response has direct arrays (as shown in your logs)
        console.log('Response has direct arrays');
        kpiList = response.kpis.map((kpi: any) => ({
          id: kpi.id,
          name: kpi.name || "",
          is_active: kpi.is_active || true,
          kpi_id: kpi.kpi_id || kpi.id,
          kpi_name: kpi.kpi_name || kpi.name || "",
          kpi_category_id: kpi.kpi_category_id || 0,
          kpi_goal_id: kpi.kpi_goal_id || 0,
          is_mapping_active: kpi.is_mapping_active || true,
        }));
        
        metricsList = response.metrics?.map((metric: any) => ({
          metric_id: metric.metric_id,
          metric_name: metric.metric_name || metric.name || "Unknown Metric",
          is_active: metric.is_active || true,
          kpi_id: metric.kpi_id,
          events: metric.events || [],
        })) || [];
        
        dimensionsList = response.dimensions?.map((dimension: any) => ({
          dimension_id: dimension.dimension_id,
          dimension_name: dimension.dimension_name || dimension.name || "Unknown Dimension",
          is_active: dimension.is_active || true,
          kpi_id: dimension.kpi_id,
          evars: dimension.evars || [],
          properties: dimension.properties || [],
        })) || [];
      } else {
        console.log('Response structure not recognized:', response);
      }
      
      console.log('Final processed data:');
      console.log('KPIs:', kpiList);
      console.log('Metrics with names:', metricsList.map(m => ({ id: m.metric_id, name: m.metric_name })));
      console.log('Dimensions with names:', dimensionsList.map(d => ({ id: d.dimension_id, name: d.dimension_name })));
      console.log('=== END KPI RELATIONSHIPS ===');
      
      return {
        kpis: kpiList,
        metrics: metricsList,
        dimensions: dimensionsList,
      };
    } catch (error) {
      console.error(`Error fetching KPI relationships for IDs ${kpiIds}:`, error);
      return { kpis: [], metrics: [], dimensions: [] };
    }
  }
} 