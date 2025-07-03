import { API_CONFIG } from "@/lib/api-config";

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
export interface ImplementationStatus {
  implementation_id: string;
  status:
    | "pending"
    | "running"
    | "completed"
    | "error"
    | "building"
    | "validating";
  progress_details: ImplementationProgressDetails;
  error_details?: any; // Error details when status is "error"
}

/**
 * Interface for the nested progress details
 */
export interface ImplementationProgressDetails {
  current_step: number;
  total_steps: number;
  steps: ImplementationStep[];
  started_at: string;
  completed_at?: string;
  results?: any;
}

/**
 * Interface for implementation step
 */
export interface ImplementationStep {
  id: string;
  name: string;
  description: string;
  status:
    | "pending"
    | "running"
    | "completed"
    | "error"
    | "building"
    | "validating";
  started_at?: string;
  completed_at?: string;
  result?: any;
  error?: string;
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
  // Ensure this only runs on the client side
  if (typeof window === "undefined") {
    throw new Error(
      "Implementation status can only be checked on the client side"
    );
  }

  const maxRetries = 3;
  const baseDelay = 2000; // 2 seconds
  let retryCount = 0;

  const tryGetStatus = async (): Promise<ImplementationStatus> => {
    try {
      console.log(
        `🔍 Checking implementation status for: ${implementationId} (Attempt ${
          retryCount + 1
        }/${maxRetries + 1})`
      );
      console.log(`🌐 API Base URL: ${API_CONFIG.BASE_URL}`);

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 30000); // 30 second timeout

      const url = `${API_CONFIG.BASE_URL}/autotag/implementation-status/${implementationId}`;
      console.log(`📡 Making request to: ${url}`);

      const response = await fetch(url, {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
        },
        signal: controller.signal,
      });

      clearTimeout(timeoutId);
      console.log(
        "🔍 Implementation Status Response:",
        response.status,
        response.statusText
      );

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));

        // If implementation not found, don't retry
        if (response.status === 404) {
          throw new Error(errorData.detail || "Implementation not found");
        }

        // For other errors, throw with details
        throw new Error(
          errorData.detail ||
            `Failed to get implementation status: ${response.status} ${response.statusText}`
        );
      }

      const status: ImplementationStatus = await response.json();

      console.log("📊 Implementation Status:", {
        id: status.implementation_id,
        status: status.status,
        step: `${status.progress_details.current_step}/${status.progress_details.total_steps}`,
        completed: status.progress_details.completed_at
          ? new Date(status.progress_details.completed_at).toLocaleString()
          : "Not completed",
      });

      // Store implementation status in session storage for recovery
      if (typeof sessionStorage !== "undefined") {
        sessionStorage.setItem(
          "last_implementation_status",
          JSON.stringify({
            ...status,
            lastUpdated: new Date().toISOString(),
          })
        );
      }

      return status;
    } catch (error) {
      console.error("❌ Error getting implementation status:", error);

      // Handle timeout or network errors
      if (
        error instanceof Error &&
        (error.name === "AbortError" ||
          error.name === "TimeoutError" ||
          error.message.includes("network") ||
          error.message.includes("failed to fetch"))
      ) {
        if (retryCount < maxRetries) {
          retryCount++;
          const delay = baseDelay * retryCount; // Exponential backoff
          console.log(
            `⚠️ Request failed, retrying in ${
              delay / 1000
            } seconds... (Attempt ${retryCount + 1}/${maxRetries + 1})`
          );
          await new Promise((resolve) => setTimeout(resolve, delay));
          return tryGetStatus();
        }
      }

      // For 404 or other errors, try to recover from session storage
      if (typeof sessionStorage !== "undefined") {
        const lastStatusStr = sessionStorage.getItem(
          "last_implementation_status"
        );

        if (lastStatusStr) {
          const lastStatus = JSON.parse(lastStatusStr);
          const lastUpdated = new Date(lastStatus.lastUpdated);
          const fiveMinutesAgo = new Date(Date.now() - 5 * 60 * 1000);

          // Only use cached status if it's less than 5 minutes old
          if (lastUpdated > fiveMinutesAgo) {
            console.log(
              "📦 Recovered last known status from session storage (less than 5 minutes old)"
            );
            return lastStatus;
          }
        }
      }

      throw error;
    }
  };

  return tryGetStatus();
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

    const url = `${API_CONFIG.BASE_URL}/autotag/dynamic-implementations`;
    console.log(`📡 Making request to: ${url}`);

    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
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
    console.log("✅ Dynamic implementation triggered successfully:", result);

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
export async function getAutotagByProject(projectId: number): Promise<any> {
  try {
    const response = await fetch(
      `${API_CONFIG.BASE_URL}/autotag/by-project/${projectId}`,
      {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
        },
      }
    );

    if (!response.ok) {
      throw new Error(
        `Failed to get autotag configuration: ${response.status} ${response.statusText}`
      );
    }

    return await response.json();
  } catch (error) {
    console.error("Error getting autotag configuration:", error);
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
      `${API_CONFIG.BASE_URL}/autotag/update-config-direct`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(request),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || `Failed to update config: ${response.status}`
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
    const response = await fetch(`${API_CONFIG.BASE_URL}/autotag/configure`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || `Failed to save configuration: ${response.status}`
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
      `${API_CONFIG.BASE_URL}/autotag/autotag/${autotagId}/status`,
      {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
        },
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
      `${API_CONFIG.BASE_URL}/autotag/${autotagId}/process`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(processData),
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || `Failed to start process: ${response.status}`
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
      `${API_CONFIG.BASE_URL}/autotag/verify/${projectId}`,
      {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
        },
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || `Failed to verify project: ${response.status}`
      );
    }

    const result = await response.json();
    console.log("✅ Project verification result:", result);

    // Store clean project ID
    sessionStorage.setItem("autotag_project_id", projectId.toString());

    return result;
  } catch (error) {
    console.error("❌ Error preparing new autotag project:", error);
    throw error;
  }
}
