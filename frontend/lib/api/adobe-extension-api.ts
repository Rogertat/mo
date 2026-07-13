import { API_CONFIG, getAuthRequestHeaders } from '../api-config';

// Types for extension responses
export interface ExtensionResponse {
  data: {
    id: string;
    type: string;
    attributes: {
      name: string;
      settings: string;
      [key: string]: any;
    };
  };
}

// New comprehensive types
export interface ExtensionResult {
  extension_type: string;
  extension_id?: string;
  success: boolean;
  error_message?: string;
  response_data?: any;
}

export interface ComprehensiveExtensionResponse {
  property_id: string;
  autotag_id?: number;
  total_extensions: number;
  successful_extensions: number;
  failed_extensions: number;
  results: ExtensionResult[];
  session_data_stored: boolean;
  database_updated: boolean;
}

export interface ComprehensiveExtensionRequest {
  property_id: string;
  access_token: string;
  client_id: string;
  organization_id: string;
  company_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
  autotag_id?: number;
}

// New types for background processing
export interface BackgroundExtensionRequest {
  property_id: string;
  access_token: string;
  client_id: string;
  organization_id: string;
  company_id: string;
  report_suite_dev: string;
  report_suite_staging: string;
  report_suite_prod: string;
  autotag_id?: number;
}

export interface BackgroundExtensionResponse {
  task_id: string;
  message: string;
  autotag_id?: number;
}

export interface ExtensionProgressUpdate {
  task_id: string;
  current_step: number;
  total_steps: number;
  current_extension: string;
  status: string;
  analytics_extension_id?: string;
  plugins_extension_id?: string;
  datalayer_extension_id?: string;
  error_message?: string;
}

// Function to create Adobe Analytics Extension
export async function createAnalyticsExtension(propertyId: string, reportSuites: {
  production: string;
  development: string;
  staging: string;
}): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') ?? '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') ?? ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "adobe-analytics::extensionConfiguration::config",
          settings: JSON.stringify({
            libraryCode: {
              type: "managed",
              accounts: {
                production: [reportSuites.production],
                development: [reportSuites.development],
                staging: [reportSuites.staging]
              },
              useActivityMap: true,
              scopeTrackerGlobally: false
            },
            trackerProperties: {
              currencyCode: "USD",
              trackInlineStats: true,
              trackDownloadLinks: true,
              trackExternalLinks: true,
              linkDownloadFileTypes: ["doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"]
            },
            orgId: sessionStorage.getItem('autotag_org_id')?.split('@')[0]
          })
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP31dbb9c60e404ba1aa6e746d49be6f29",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Analytics extension');
  }

  return await response.json();
}

// Function to create Common Analytics Plugins Extension
export async function createAnalyticsPluginsExtension(propertyId: string): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') ?? '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') ?? ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "common-analytics-plugins::extensionConfiguration::config",
          revision: false,
          settings: "{\"ns\":{\"id\":\"ns\",\"obj\":\"window\",\"desc\":\"The Numbers Suite is a series of plugins that allow for...<ol><li>zeroPad - a number of zeroes to the beginning of a number</li><li>randomNumber - generate a random number with a specific number of digits</li><li>twoDecimals - round a number to the closest hundreth (for currency)</li></ol><p>This plugin suite is depricated.</p>\",\"name\":\"Numbers Suite\",\"display\":true,\"doclink\":\"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/numberssuite.html\",\"version\":\"1.0\",\"depricated\":true},\"pt\":{\"id\":\"pt\",\"obj\":\"tracker\",\"desc\":\"Executes a function on a list of Adobe Analytics variables.\",\"name\":\"pt\",\"display\":true,\"doclink\":\"//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/pt-plugin.html\",\"version\":\"3.0\",\"depricated\":false}}"
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP88bc9a95368c457498f7139d263446ba",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Analytics Plugins extension');
  }

  return await response.json();
}

// Function to create Client Data Layer Extension
export async function createClientDataLayerExtension(propertyId: string): Promise<ExtensionResponse> {
  const response = await fetch(`https://reactor.adobe.io/properties/${propertyId}/extensions`, {
    method: 'POST',
    headers: {
      'Accept': 'application/vnd.api+json;revision=1',
      'Content-Type': 'application/vnd.api+json',
      'Authorization': `Bearer ${sessionStorage.getItem('autotag_bearer_token')}`,
      'X-Api-Key': sessionStorage.getItem('autotag_client_id') ?? '',
      'X-Gw-Ims-Org-Id': sessionStorage.getItem('autotag_org_id') ?? ''
    },
    body: JSON.stringify({
      data: {
        type: "extensions",
        attributes: {
          delegate_descriptor_id: "gcoe-adobe-client-data-layer::extensionConfiguration::config",
          settings: JSON.stringify({
            dataLayerName: "adobeDataLayer",
            injectLibrary: true
          })
        },
        relationships: {
          extension_package: {
            data: {
              id: "EP6e4c031a8b7640d7ac3fab013fa28b17",
              type: "extension_packages"
            }
          }
        }
      }
    })
  });

  if (!response.ok) {
    throw new Error('Failed to create Client Data Layer extension');
  }

  return await response.json();
}

// Function to create all extensions in parallel
export async function createAllExtensions(propertyId: string, reportSuites: {
  production: string;
  development: string;
  staging: string;
}): Promise<{
  analytics: ExtensionResponse;
  plugins: ExtensionResponse;
  dataLayer: ExtensionResponse;
}> {
  try {
    const [analytics, plugins, dataLayer] = await Promise.all([
      createAnalyticsExtension(propertyId, reportSuites),
      createAnalyticsPluginsExtension(propertyId),
      createClientDataLayerExtension(propertyId)
    ]);

    return {
      analytics,
      plugins,
      dataLayer
    };
  } catch (error) {
    console.error('Error creating extensions:', error);
    throw error;
  }
}

/**
 * Create all three Adobe Launch extensions with comprehensive logging
 * This function mirrors your cURL examples and provides detailed console output
 */
export async function createAllExtensionsComprehensive(
  requestData: ComprehensiveExtensionRequest
): Promise<ComprehensiveExtensionResponse> {
  console.log("🚀 STARTING COMPREHENSIVE EXTENSION CREATION");
  console.log("=".repeat(80));
  console.log("📋 Request Data:", requestData);
  
  try {
    // Store credentials in session storage for individual extension calls
    sessionStorage.setItem('autotag_bearer_token', requestData.access_token);
    sessionStorage.setItem('autotag_client_id', requestData.client_id);
    sessionStorage.setItem('autotag_org_id', requestData.organization_id);
    sessionStorage.setItem('autotag_company_id', requestData.company_id);
    sessionStorage.setItem('autotag_property_id', requestData.property_id);
    sessionStorage.setItem('autotag_report_suite_dev', requestData.report_suite_dev);
    sessionStorage.setItem('autotag_report_suite_staging', requestData.report_suite_staging);
    sessionStorage.setItem('autotag_report_suite_prod', requestData.report_suite_prod);
    
    console.log("💾 Session storage updated with credentials");

    const response = await fetch('/api/autotag/extensions/create-all', {
      method: 'POST',
      // Our backend proxy is admin-gated — the app JWT rides here; the Adobe
      // access token travels in the body.
      headers: getAuthRequestHeaders(),
      body: JSON.stringify(requestData),
    });

    console.log("📡 API Response Status:", response.status);
    console.log("📄 API Response Headers:", Object.fromEntries(response.headers.entries()));

    if (!response.ok) {
      const errorData = await response.json();
      console.error("❌ API Call Failed:", errorData);
      throw new Error(`API call failed: ${response.status} - ${errorData.detail || response.statusText}`);
    }

    const result: ComprehensiveExtensionResponse = await response.json();
    
    console.log(" API Response Successful!");
    console.log("📊 Extension Creation Summary:");
    console.log(`  - Total Extensions: ${result.total_extensions}`);
    console.log(`  - Successful: ${result.successful_extensions}`);
    console.log(`  - Failed: ${result.failed_extensions}`);
    console.log(`  - Session Data Stored: ${result.session_data_stored}`);
    console.log(`  - Database Updated: ${result.database_updated}`);
    
    console.log("\n📋 Individual Extension Results:");
    result.results.forEach((ext, index) => {
      const status = ext.success ? "✅ SUCCESS" : "❌ FAILED";
      console.log(`  ${index + 1}. ${ext.extension_type}: ${status}`);
      
      if (ext.success && ext.extension_id) {
        console.log(`     Extension ID: ${ext.extension_id}`);
        console.log(`     Response Data:`, ext.response_data);
        
        // Store individual extension IDs in session storage
        sessionStorage.setItem(`extension_${ext.extension_type}_id`, ext.extension_id);
        console.log(`     Stored in session: extension_${ext.extension_type}_id = ${ext.extension_id}`);
      }
      
      if (!ext.success && ext.error_message) {
        console.error(`     Error: ${ext.error_message}`);
      }
    });

    // Store the complete response in session storage
    sessionStorage.setItem('last_extension_creation_result', JSON.stringify(result));
    console.log("💾 Complete result stored in session storage");

    console.log("🏁 Extension creation process completed!");
    console.log("=".repeat(80));

    return result;
    
  } catch (error) {
    console.error("💥 COMPREHENSIVE EXTENSION CREATION FAILED:");
    console.error(error);
    throw error;
  }
}

/**
 * Test individual extension creation with cURL-like logging
 * This function allows you to test each extension individually
 */
export async function testIndividualExtensions(
  propertyId: string,
  reportSuites: {
    production: string;
    development: string;
    staging: string;
  }
): Promise<void> {
  console.log("🧪 TESTING INDIVIDUAL EXTENSION CREATION");
  console.log("=".repeat(60));
  
  const accessToken = sessionStorage.getItem('autotag_bearer_token');
  const clientId = sessionStorage.getItem('autotag_client_id');
  const orgId = sessionStorage.getItem('autotag_org_id');
  
  if (!accessToken || !clientId || !orgId) {
    console.error("❌ Missing credentials in session storage");
    return;
  }

  // Extension 1: Adobe Analytics
  console.log("\n🔧 TESTING EXTENSION 1: Adobe Analytics");
  try {
    const analyticsResult = await createAnalyticsExtension(propertyId, reportSuites);
    console.log(" Adobe Analytics Extension Created:", analyticsResult);
  } catch (error) {
    console.error("❌ Adobe Analytics Extension Failed:", error);
  }

  // Extension 2: Common Analytics Plugins  
  console.log("\n🔧 TESTING EXTENSION 2: Common Analytics Plugins");
  try {
    const pluginsResult = await createAnalyticsPluginsExtension(propertyId);
    console.log(" Common Analytics Plugins Extension Created:", pluginsResult);
  } catch (error) {
    console.error("❌ Common Analytics Plugins Extension Failed:", error);
  }

  // Extension 3: Adobe Client Data Layer
  console.log("\n🔧 TESTING EXTENSION 3: Adobe Client Data Layer");
  try {
    const dataLayerResult = await createClientDataLayerExtension(propertyId);
    console.log(" Adobe Client Data Layer Extension Created:", dataLayerResult);
  } catch (error) {
    console.error("❌ Adobe Client Data Layer Extension Failed:", error);
  }

  console.log("\n🏁 Individual extension testing completed!");
}

/**
 * Debug session storage contents
 */
export function debugSessionStorage(): void {
  console.log("🔍 SESSION STORAGE DEBUG:");
  console.log("=".repeat(40));
  
  const keys = [
    'autotag_bearer_token',
    'autotag_client_id', 
    'autotag_org_id',
    'autotag_company_id',
    'autotag_property_id',
    'autotag_report_suite_dev',
    'autotag_report_suite_staging', 
    'autotag_report_suite_prod',
    'extension_adobe_analytics_id',
    'extension_common_analytics_plugins_id',
    'extension_adobe_client_data_layer_id',
    'last_extension_creation_result'
  ];
  
  keys.forEach(key => {
    const value = sessionStorage.getItem(key);
    if (value) {
      if (key.includes('token')) {
        console.log(`${key}: ${value.substring(0, 20)}...`);
      } else if (key === 'last_extension_creation_result') {
        console.log(`${key}: [Object stored]`);
      } else {
        console.log(`${key}: ${value}`);
      }
    } else {
      console.log(`${key}: [NOT SET]`);
    }
  });
  
  console.log("=".repeat(40));
}

/**
 * Start background extension creation process
 * Returns immediately with a task ID for progress tracking
 */
export async function startBackgroundExtensionCreation(
  requestData: BackgroundExtensionRequest
): Promise<BackgroundExtensionResponse> {
  console.log("🚀 STARTING BACKGROUND EXTENSION CREATION");
  console.log("📋 Request Data:", {
    property_id: requestData.property_id,
    client_id: requestData.client_id,
    organization_id: requestData.organization_id,
    company_id: requestData.company_id,
    report_suites: `${requestData.report_suite_dev}, ${requestData.report_suite_staging}, ${requestData.report_suite_prod}`,
    autotag_id: requestData.autotag_id ?? 'Not provided'
  });

  try {
    console.log("🌐 Making API call to:", `${API_CONFIG.BASE_URL}/api/autotag/extensions/create-background`);
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/extensions/create-background`, {
      method: 'POST',
      // Our backend proxy is admin-gated — the app JWT rides here; the Adobe
      // access token travels in the body.
      headers: getAuthRequestHeaders(),
      body: JSON.stringify(requestData),
      signal: AbortSignal.timeout(30000) // 30 second timeout
    });

    console.log("📡 Response received:", {
      status: response.status,
      statusText: response.statusText,
      ok: response.ok
    });

    if (!response.ok) {
      let errorMessage = `HTTP ${response.status}`;
      try {
        const errorData = await response.json();
        errorMessage = errorData.detail || errorData.message || errorMessage;
      } catch {
        errorMessage = await response.text() || errorMessage;
      }
      
      console.error("❌ API Call Failed:", errorMessage);
      throw new Error(`API call failed: ${errorMessage}`);
    }

    const result: BackgroundExtensionResponse = await response.json();
    
    console.log(" BACKGROUND TASK STARTED!");
    console.log("📊 Task Info:", {
      task_id: result.task_id,
      message: result.message,
      autotag_id: result.autotag_id
    });

    // Store task info in session storage for tracking
    sessionStorage.setItem('current_extension_task_id', result.task_id);
    sessionStorage.setItem('extension_task_start_time', new Date().toISOString());
    
    return result;
    
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') {
      console.error("⏰ Request timed out after 30 seconds");
      throw new Error("Request timed out. Please check your network connection and try again.");
    }
    
    console.error("💥 Background extension creation failed:", error);
    throw error;
  }
}

/**
 * Get progress of background extension creation
 */
export async function getExtensionProgress(taskId: string): Promise<ExtensionProgressUpdate> {
  try {
    console.log("🔍 Checking progress for task:", taskId);
    
    const response = await fetch(`${API_CONFIG.BASE_URL}/api/autotag/extensions/progress/${taskId}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
      signal: AbortSignal.timeout(10000) // 10 second timeout
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `HTTP ${response.status}: ${response.statusText}`);
    }

    const progress: ExtensionProgressUpdate = await response.json();
    
    console.log("📊 Progress Update:", {
      step: `${progress.current_step}/${progress.total_steps}`,
      current_extension: progress.current_extension,
      status: progress.status,
      analytics_id: progress.analytics_extension_id,
      plugins_id: progress.plugins_extension_id,
      datalayer_id: progress.datalayer_extension_id
    });

    // Update session storage with extension IDs as they become available
    if (progress.analytics_extension_id) {
      sessionStorage.setItem('analytics_extension_id', progress.analytics_extension_id);
    }
    if (progress.plugins_extension_id) {
      sessionStorage.setItem('plugins_extension_id', progress.plugins_extension_id);
    }
    if (progress.datalayer_extension_id) {
      sessionStorage.setItem('datalayer_extension_id', progress.datalayer_extension_id);
    }

    // Store complete progress info
    sessionStorage.setItem('extension_progress', JSON.stringify(progress));
    
    return progress;
    
  } catch (error) {
    console.error("💥 Error getting extension progress:", error);
    throw error;
  }
}

/**
 * Poll for extension creation progress until completion
 */
export async function pollExtensionProgress(
  taskId: string,
  onProgress?: (progress: ExtensionProgressUpdate) => void,
  pollInterval: number = 3000
): Promise<ExtensionProgressUpdate> {
  console.log("🔄 Starting progress polling for task:", taskId);
  
  return new Promise((resolve, reject) => {
    const poll = async () => {
      try {
        const progress = await getExtensionProgress(taskId);
        
        // Call progress callback if provided
        if (onProgress) {
          onProgress(progress);
        }
        
        // Check if completed
        if (progress.status === 'completed') {
          console.log(" Extension creation completed successfully!");
          
          // Store final results in session
          sessionStorage.setItem('extension_creation_completed', 'true');
          sessionStorage.setItem('extension_completion_time', new Date().toISOString());
          
          resolve(progress);
          return;
        }
        
        // Check if failed
        if (progress.status === 'failed') {
          console.error("❌ Extension creation failed:", progress.error_message);
          reject(new Error(progress.error_message ?? 'Extension creation failed'));
          return;
        }
        
        // Check if partial success
        if (progress.status === 'partial_success') {
          console.warn("⚠️ Extension creation partially completed");
          resolve(progress);
          return;
        }
        
        // Continue polling
        setTimeout(poll, pollInterval);
        
      } catch (error) {
        console.error("💥 Error during progress polling:", error);
        reject(error instanceof Error ? error : new Error(String(error)));
      }
    };
    
    // Start polling
    poll();
  });
}

/**
 * Complete extension creation workflow with progress tracking
 */
export async function createExtensionsWithProgress(
  requestData: BackgroundExtensionRequest,
  onProgress?: (progress: ExtensionProgressUpdate) => void
): Promise<ExtensionProgressUpdate> {
  console.log("🚀 STARTING COMPLETE EXTENSION WORKFLOW");
  
  try {
    // Start background creation
    const startResponse = await startBackgroundExtensionCreation(requestData);
    
    // Poll for progress until completion
    const finalProgress = await pollExtensionProgress(
      startResponse.task_id,
      onProgress,
      3000 // Poll every 3 seconds
    );
    
    console.log("🎉 Extension workflow completed!");
    return finalProgress;
    
  } catch (error) {
    console.error("💥 Extension workflow failed:", error);
    throw error instanceof Error ? error : new Error(String(error));
  }
}

/**
 * Get all stored extension IDs from session storage
 */
export function getStoredExtensionIds(): {
  analytics_extension_id?: string;
  plugins_extension_id?: string;
  datalayer_extension_id?: string;
} {
  return {
    analytics_extension_id: sessionStorage.getItem('analytics_extension_id') ?? undefined,
    plugins_extension_id: sessionStorage.getItem('plugins_extension_id') ?? undefined,
    datalayer_extension_id: sessionStorage.getItem('datalayer_extension_id') ?? undefined
  };
}

/**
 * Clear all extension-related session data
 */
export function clearExtensionSessionData(): void {
  const keysToRemove = [
    'current_extension_task_id',
    'extension_task_start_time',
    'analytics_extension_id',
    'plugins_extension_id',
    'datalayer_extension_id',
    'extension_progress',
    'extension_creation_completed',
    'extension_completion_time'
  ];
  
  keysToRemove.forEach(key => {
    sessionStorage.removeItem(key);
  });
  
  console.log("🧹 Extension session data cleared");
} 