import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config";

/**
 * Interface for autotag process status
 */
export interface AutotagProcessStatus {
  autotag_id: number;
  project_id: number;
  status: "in_progress" | "completed" | "failed";
  progress: number;
  steps: {
    property_created: boolean;
    extension_created: boolean;
    data_element_created: boolean;
    rules_created: boolean;
  };
  logs: Array<{
    timestamp: string;
    level: string;
    message: string;
  }>;
  property_id: string;
  company_id: string;
  extension_id?: string;
}

/**
 * Interface for creating an autotag configuration
 */
export interface AutotagCreateRequest {
  project_id: number;
  ims: string;
  client_id: string;
  client_secret: string;
  scopes: string;
  company_id: string;
  property_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
  is_active?: boolean;
}

/**
 * Interface for creating an extension
 */
export interface ExtensionCreateRequest {
  property_id: string;
  access_token: string;
  client_id: string;
  organization_id: string;
  company_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
}

/**
 * Interface for implementation status
 */
export interface Log {
  timestamp: string;
  level: string;
  message: string;
}

export interface ImplementationStep {
  id: string;
  name: string;
  description: string;
  status: "pending" | "running" | "completed" | "error";
  started_at: string | null;
  completed_at: string | null;
  result?: {
    count?: number;
    extension_ids?: Record<string, string>;
    property_id?: string;
    environments_created?: number;
    environment_details?: any;
    /** Set by the backend when this step ran against MockAEPClient (WBS 1.4). */
    mock?: boolean;
    simulated?: boolean;
  };
  error?: string | null;
}

/** In-flight deploy job for a project (resume process UI). */
export interface ActiveImplementation {
  project_id: number;
  implementation_id: string;
  config_id: number | null;
}

/**
 * List deploy processes still running on the server (auto_tag_status = implementing).
 */
export async function fetchActiveImplementations(): Promise<
  ActiveImplementation[]
> {
  const response = await fetch(
    `${API_CONFIG.AUTOTAG_API_BASE}/active-implementations`,
    {
      method: "GET",
      headers: getAuthRequestHeaders({
        "Cache-Control": "no-cache",
        Pragma: "no-cache",
      }),
    }
  );
  if (!response.ok) {
    throw new Error(
      `Failed to fetch active implementations: ${response.statusText}`
    );
  }
  return response.json();
}

export interface ImplementationStatus {
  implementation_id: string;
  status: "pending" | "running" | "cancelled" | "completed" | "error" | "failed";
  progress: number;
  current_step: number;
  total_steps: number;
  steps: ImplementationStep[];
  implementation_finalized?: boolean;
  cancel_requested?: boolean;
  cancellable?: boolean;
  publish_started?: boolean;
  started_at: string | null;
  completed_at: string | null;
  error?: string | null;
  results?: {
    property_name?: string;
    property_id?: string;
    extensions_count?: number;
    data_elements_count?: number;
    rules_count?: number;
    environments_count?: number;
    environment_list?: Array<{
      stage: string;
      report_suite: string;
    }>;
    library_url?: string;
    head_tag_scripts?: {
      development?: string;
      staging?: string;
      production?: string;
    };
  };
  logs: Log[];
}

/**
 * Interface for autotag completion response
 */
export interface AutotagCompletionResponse {
  id: number;
  status: string;
  environment_id?: string;
  environment_name?: string;
  environment_stage?: string;
  library_url?: string;
  head_tag_script?: string;
  data_elements_count: number;
  rules_count: number;
  script_async: boolean;
  implementation_completed_at?: string;
  script_extracted: boolean;
}

/**
 * Interface for polling implementation status response
 */
export interface PollImplementationResponse {
  implementation_id: string;
  status: string;
  current_step: number;
  total_steps: number;
  data_elements_count: number;
  rules_count: number;
  extensions_count: number;
  script_extracted: boolean;
  environment_details?: Record<string, any>;
  head_tag_scripts?: Record<string, string>;
  completion_details?: Record<string, any>;
  steps?: ImplementationStep[];
  meta?: {
    script_sources?: Array<{
      minified: string;
      license_path: string;
      debug: string;
    }>;
  };
}

/**
 * Get session data for autotag configuration
 * @returns Session data object or null if not found
 */
export function getAutotagSessionData(): any {
  try {
    const sessionDataStr = sessionStorage.getItem(
      "autotag_complete_session_data"
    );
    return sessionDataStr ? JSON.parse(sessionDataStr) : null;
  } catch (error) {
    console.error("Error parsing session data:", error);
    return null;
  }
}

/**
 * Clear ALL autotag-related session data
 */
export function clearAutotagSessionData(): void {
  try {
    // Clear all autotag-related session storage keys
    const keysToRemove = [
      "autotag_complete_session_data",
      "autotag_step1_clientId",
      "autotag_step1_clientSecret",
      "autotag_step1_scope",
      "autotag_step1_organizationId",
      "autotag_step1_companyId",
      "autotag_step1_token",
      "autotag_property_id",
      "autotag_report_suite_dev",
      "autotag_report_suite_staging",
      "autotag_report_suite_prod",
      "autotag_project_id",
      "autotag_config_id",
      "autotag_access_token",
      "autotag_client_id",
      "autotag_organization_id",
      "autotag_company_id",
      "last_implementation_status",
      "extension_progress",
      "analytics_extension_id",
      "plugins_extension_id",
      "datalayer_extension_id",
    ];

    keysToRemove.forEach((key) => sessionStorage.removeItem(key));
    console.log("🧹 All autotag session data cleared");
  } catch (error) {
    console.error("❌ Error clearing session data:", error);
  }
}

/**
 * Store session data for autotag configuration
 * @param data Session data to store
 */
export function storeAutotagSessionData(data: any): void {
  try {
    sessionStorage.setItem(
      "autotag_complete_session_data",
      JSON.stringify(data)
    );
    console.log("Autotag session data stored");
  } catch (error) {
    console.error("Error storing session data:", error);
  }
}

/**
 * Get implementation status from the backend with improved error handling and retries
 * @param implementationId The implementation ID to check
 * @returns Promise<ImplementationStatus>
 */
export async function getImplementationStatus(
  implementationId: string
): Promise<ImplementationStatus> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/implementation-status/${implementationId}`,
      {
        method: "GET",
        headers: getAuthRequestHeaders({
          "Cache-Control": "no-cache",
          Pragma: "no-cache",
        }),
      }
    );

    if (!response.ok) {
      if (response.status === 404) {
        const notFound = new Error("Implementation not found")
        ;(notFound as Error & { status?: number }).status = 404
        throw notFound
      }
      throw new Error(
        `Failed to get implementation status: ${response.statusText}`
      );
    }

    const data = await response.json();
    return data as ImplementationStatus;
  } catch (error) {
    console.error("Error fetching implementation status:", error);
    throw error;
  }
}

export interface CancelImplementationResponse {
  implementation_id: string;
  status: "cancel_requested" | "cancelled";
  message: string;
}

/** Request a cooperative stop before the deployment reaches its publish gate. */
export async function cancelImplementation(
  implementationId: string
): Promise<CancelImplementationResponse> {
  const response = await fetch(
    `${API_CONFIG.AUTOTAG_API_BASE}/implementation-status/${implementationId}/cancel`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
    }
  );
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail =
      typeof payload?.detail === "string"
        ? payload.detail
        : "Failed to cancel Auto Heal.";
    throw new Error(detail);
  }
  return payload as CancelImplementationResponse;
}

/**
 * Trigger dynamic autotag implementation
 * @param request The implementation request
 * @returns Promise<any>
 */
export async function triggerDynamicImplementation(request: {
  xdr_config: any;
  credentials: any;
  config_structure?: string;
  credentials_structure?: string;
  report_suite_dev?: string;
  report_suite_staging?: string;
  report_suite_prod?: string;
}): Promise<any> {
  // Ensure this only runs on the client side
  if (typeof window === "undefined") {
    throw new Error(
      "Dynamic implementation can only be triggered on the client side"
    );
  }

  try {
    console.log("🚀 Triggering dynamic implementation...");
    console.log(`🌐 API Base URL: ${API_CONFIG.BASE_URL}`);
    console.log("📊 Report Suites:", {
      development: request.report_suite_dev,
      staging: request.report_suite_staging,
      production: request.report_suite_prod
    });

    const url = `${API_CONFIG.AUTOTAG_API_BASE}/dynamic-implementations`;
    console.log(`📡 Making request to: ${url}`);

    const response = await fetch(url, {
      method: "POST",
      headers: getAuthRequestHeaders({
        "Content-Type": "application/json",
      }),
      body: JSON.stringify(request),
    });

    console.log(`📡 Response: ${response.status} ${response.statusText}`);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ||
          `Failed to trigger dynamic implementation: ${response.status}`
      );
    }

    const result = await response.json();
    console.log(" Dynamic implementation triggered successfully:", result);

    return result;
  } catch (error) {
    console.error("❌ Error triggering dynamic implementation:", error);
    throw error;
  }
}

/**
 * Get autotag configuration by project ID
 * @param projectId The project ID
 * @returns Promise<any>
 */
/**
 * Disconnect GTM configuration for a project (removes saved GTM credentials).
 */
export async function disconnectGtmByProject(projectId: number): Promise<{
  message: string
  removed_configurations?: number
}> {
  const response = await fetch(
    `${API_CONFIG.AUTOTAG_API_BASE}/gtm/disconnect/${projectId}`,
    {
      method: "DELETE",
      headers: getAuthRequestHeaders({
        "Content-Type": "application/json",
      }),
    }
  )

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(
      (errorData as { detail?: string }).detail ??
        `Failed to disconnect GTM: ${response.status} ${response.statusText}`
    )
  }

  return await response.json()
}

export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/by-project/${projectId}`,
      {
        method: "GET",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
      }
    );

    if (!response.ok) {
      // 404 is expected when a project doesn't have autotag configuration yet
      if (response.status === 404) {
        return null;
      }
      
      // For other errors, throw as usual
      throw new Error(
        `Failed to get autotag configuration: ${response.status} ${response.statusText}`
      );
    }

    return await response.json();
  } catch (error) {
    // Only log unexpected errors (not 404s which are handled above)
    if (error instanceof Error && !error.message.includes('404')) {
      console.error("Error getting autotag configuration:", error);
    }
    throw error;
  }
}

/**
 * Update config file directly
 * @param request The config update request
 * @returns Promise<any>
 */
export async function updateConfigDirect(request: {
  credentials: any;
  xdr_config: any;
}): Promise<any> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/update-config-direct`,
      {
        method: "POST",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
        body: JSON.stringify(request),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ?? `Failed to update config: ${response.status}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error updating config:", error);
    throw error;
  }
}

/**
 * Save autotag configuration
 * @param request The configuration request
 * @returns Promise<any>
 */
export async function saveAutotagConfiguration(request: {
  project_id: number;
  auto_tag_schema_details: any;
  auto_tag_project_details: any;
}): Promise<any> {
  try {
    const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/configure`, {
      method: "POST",
      headers: getAuthRequestHeaders({
        "Content-Type": "application/json",
      }),
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ?? `Failed to save configuration: ${response.status}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error saving autotag configuration:", error);
    throw error;
  }
}

/**
 * Get autotag process status
 * @param autotagId The autotag ID
 * @returns Promise<AutotagProcessStatus>
 */
export async function getAutotagProcessStatus(
  autotagId: number
): Promise<AutotagProcessStatus> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/autotag/${autotagId}/status`,
      {
        method: "GET",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
      }
    );

    if (!response.ok) {
      throw new Error(
        `Failed to get process status: ${response.status} ${response.statusText}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error getting process status:", error);
    throw error;
  }
}

/**
 * Start autotag process
 * @param autotagId The autotag ID
 * @param processData The process data
 * @returns Promise<any>
 */
export async function startAutotagProcess(
  autotagId: number,
  processData: {
    property_id: string;
    report_suites: {
      development: string;
      staging: string;
      production: string;
    };
    analytics_extension_id?: string;
    plugins_extension_id?: string;
    datalayer_extension_id?: string;
  }
): Promise<any> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/${autotagId}/process`,
      {
        method: "POST",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
        body: JSON.stringify(processData),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ?? `Failed to start process: ${response.status}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error starting autotag process:", error);
    throw error;
  }
}

/**
 * Prepare for new autotag project by cleaning up previous data
 * @param projectId The new project ID
 */
export async function prepareNewAutotagProject(
  projectId: number
): Promise<void> {
  try {
    console.log(`🔄 Preparing for new autotag project: ${projectId}`);

    // 1. Clear all session storage data
    clearAutotagSessionData();

    // 2. Verify and clean up any existing configurations
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/verify/${projectId}`,
      {
        method: "GET",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ?? `Failed to verify project: ${response.status}`
      );
    }

    const result = await response.json();
    console.log(" Project verification result:", result);

    // Store clean project ID
    sessionStorage.setItem("autotag_project_id", projectId.toString());

    return result;
  } catch (error) {
    console.error("❌ Error preparing new autotag project:", error);
    throw error;
  }
}

/**
 * Get autotag completion status with script data
 * @param autotagId The autotag ID
 * @returns Promise<AutotagCompletionResponse>
 */
export async function getAutotagCompletionStatus(
  autotagId: number
): Promise<AutotagCompletionResponse> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/completion-status/${autotagId}`,
      {
        method: "GET",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
      }
    );

    if (!response.ok) {
      throw new Error(
        `Failed to get completion status: ${response.status} ${response.statusText}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error getting completion status:", error);
    throw error;
  }
}

/**
 * Poll implementation status with script extraction
 * @param implementationId The implementation ID
 * @returns Promise<PollImplementationResponse>
 */
export async function pollImplementationStatus(
  implementationId: string
): Promise<PollImplementationResponse> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/poll-implementation-status/${implementationId}`,
      {
        method: "POST",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
      }
    );

    if (!response.ok) {
      throw new Error(
        `Failed to poll implementation status: ${response.status} ${response.statusText}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error polling implementation status:", error);
    throw error;
  }
}

/**
 * Extract and store script data from Adobe environment response
 * @param autotagId The autotag ID
 * @param environmentData The environment data from Adobe
 * @returns Promise<any>
 */
export async function extractScriptData(
  autotagId: number,
  environmentData: any
): Promise<any> {
  try {
    const response = await fetch(
      `${API_CONFIG.AUTOTAG_API_BASE}/extract-script-data/${autotagId}`,
      {
        method: "POST",
        headers: getAuthRequestHeaders({
          "Content-Type": "application/json",
        }),
        body: JSON.stringify(environmentData),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail ?? `Failed to extract script data: ${response.status}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error extracting script data:", error);
    throw error;
  }
}
