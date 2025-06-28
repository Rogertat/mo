"use client"

import { useEffect, useState } from "react"
import { useParams } from "next/navigation"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Button } from "@/components/ui/button"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { ProjectsApi } from "@/lib/api/projects-api"

interface Log {
  timestamp: string;
  level: 'INFO' | 'DEBUG' | 'SUCCESS' | 'ERROR' | string;
  message: string;
}

interface ProcessStatus {
  status: 'pending' | 'running' | 'completed' | 'failed' | 'in_progress';
  progress: number;
  steps: {
    property_created: boolean;
    extension_created: boolean;
    data_element_created: boolean;
    rules_created: boolean;
  };
  logs: Log[];
}

export default function AutoTagProcessPage() {
  const { id } = useParams()
  const [status, setStatus] = useState<ProcessStatus>({
    status: 'pending',
    progress: 0,
    steps: {
      property_created: false,
      extension_created: false,
      data_element_created: false,
      rules_created: false
    },
    logs: []
  })
  const [logs, setLogs] = useState<Log[]>([])
  const [error, setError] = useState<string | null>(null)
  const [isStarting, setIsStarting] = useState(false)
  const [configSent, setConfigSent] = useState(false)
  const [configSentAttempted, setConfigSentAttempted] = useState(false)

  // Add log entry with timestamp
  const addLog = (level: string, message: string) => {
    const newLog: Log = {
      timestamp: new Date().toISOString(),
      level,
      message,
    };
    setLogs((prev) => [...prev, newLog]);
  };

  // Debug function to help troubleshoot goals data issues
  const debugGoalsData = () => {
    addLog('DEBUG', '🔍 Starting goals data debug...');
    
    // Check all sessionStorage keys
    const sessionKeys = [];
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i);
      if (key) {
        sessionKeys.push(key);
        try {
          const value = sessionStorage.getItem(key);
          const parsed = value ? JSON.parse(value) : null;
          if (parsed && parsed.goals && Array.isArray(parsed.goals)) {
            addLog('DEBUG', `📌 Found goals in sessionStorage key: ${key} (${parsed.goals.length} goals)`);
            console.log(`Goals data in ${key}:`, parsed.goals);
          }
        } catch (e) {
          // Ignore parsing errors
        }
      }
    }
    addLog('DEBUG', `📋 SessionStorage keys: ${sessionKeys.join(', ')}`);
    
    // Check localStorage keys
    try {
      const localKeys = Object.keys(localStorage);
      const goalKeys = localKeys.filter(key => 
        key.includes('goal') || key.includes('kpi') || key.includes('xdr') || key.includes('project')
      );
      addLog('DEBUG', `📋 localStorage goal-related keys: ${goalKeys.join(', ')}`);
      
      goalKeys.forEach(key => {
        try {
          const value = localStorage.getItem(key);
          const parsed = value ? JSON.parse(value) : null;
          if (parsed && parsed.goals && Array.isArray(parsed.goals)) {
            addLog('DEBUG', `📌 Found goals in localStorage key: ${key} (${parsed.goals.length} goals)`);
            console.log(`Goals data in ${key}:`, parsed.goals);
          }
        } catch (e) {
          // Ignore parsing errors
        }
      });
    } catch (e) {
      addLog('DEBUG', `⚠️ Error accessing localStorage: ${e instanceof Error ? e.message : String(e)}`);
    }
    
    addLog('DEBUG', '🔍 Goals data debug completed');
  };

  // Send data to backend config file
  const sendToConfigFile = async () => {
    // NEW: Prevent duplicate calls
    if (configSentAttempted) {
      addLog('WARNING', '⚠️ Config update already attempted, skipping duplicate call');
      return;
    }
    
    setConfigSentAttempted(true);
    
    try {
      addLog('INFO', '📤 Sending configuration data to backend config file...');

      // Get session data
      const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
      if (!sessionDataStr) {
        throw new Error('No autotag session data found');
      }

      const sessionData = JSON.parse(sessionDataStr);
      
      // Debug all session storage keys to find where the data might be
      addLog('INFO', '🔍 Checking all session storage keys...');
      const allKeys = [];
      for (let i = 0; i < sessionStorage.length; i++) {
        const key = sessionStorage.key(i);
        if (key) {
          allKeys.push(key);
          try {
            const value = sessionStorage.getItem(key);
            const parsed = value ? JSON.parse(value) : null;
            if (parsed && parsed.goals && Array.isArray(parsed.goals) && parsed.goals.length > 0) {
              addLog('INFO', `📌 Found goals data in key: ${key} with ${parsed.goals.length} goals`);
              console.log(`Goals data found in ${key}:`, parsed.goals);
            }
          } catch (e) {
            // Ignore parsing errors
          }
        }
      }
      addLog('INFO', `📋 All session storage keys: ${allKeys.join(', ')}`);

      // Get project complete details from multiple possible sources
      let projectDetails = null;
      let goalsFound = false;
      
      // Try the primary storage location first
      const projectDetailsStr = sessionStorage.getItem('project_complete_details');
      if (projectDetailsStr) {
        try {
          projectDetails = JSON.parse(projectDetailsStr);
          if (projectDetails?.goals?.length > 0) {
            addLog('INFO', `📊 Found project complete details with ${projectDetails.goals.length} goals`);
            console.log('Project complete details:', projectDetails);
            goalsFound = true;
            
            // Add more detailed logging about the structure
            addLog('INFO', `🎯 Goals found: ${projectDetails.goals.length}`);
            projectDetails.goals.forEach((goal: any, index: number) => {
              console.log(`Goal ${index + 1}:`, goal);
              addLog('INFO', `🎯 Goal ${index + 1}: ${goal.goal_name} with ${goal.kpi_categories?.length || 0} KPI categories`);
            });
          } else {
            addLog('WARNING', '⚠️ No goals found in project_complete_details');
          }
        } catch (e: unknown) {
          addLog('ERROR', `❌ Error parsing project complete details: ${e instanceof Error ? e.message : String(e)}`);
          console.error('Error parsing project complete details:', e);
        }
      } else {
        addLog('WARNING', '⚠️ No project_complete_details found in session storage');
      }
      
      // If no goals found in primary location, try alternative sources
      if (!goalsFound) {
        // Try xdr_goals_data
        const xdrGoalsDataStr = sessionStorage.getItem('xdr_goals_data');
        if (xdrGoalsDataStr) {
          try {
            const xdrGoalsData = JSON.parse(xdrGoalsDataStr);
            if (xdrGoalsData?.goals?.length > 0) {
              addLog('INFO', `🔄 Found goals in xdr_goals_data: ${xdrGoalsData.goals.length} goals`);
              console.log('XDR goals data:', xdrGoalsData);
              
              // Create project details from this data
              projectDetails = {
                goals: xdrGoalsData.goals,
                project_title: sessionData.project_name || "Project",
                project_domain: sessionData.domain || "example.com",
                project_platform: "web"
              };
              
              goalsFound = true;
            } else {
              addLog('WARNING', '⚠️ No goals found in xdr_goals_data');
            }
          } catch (e: unknown) {
            addLog('ERROR', `❌ Error parsing xdr_goals_data: ${e instanceof Error ? e.message : String(e)}`);
          }
        }
      }
      
      // If still no goals, try to get them from localStorage as a last resort
      if (!goalsFound) {
        try {
          const localStorageKeys = Object.keys(localStorage);
          for (const key of localStorageKeys) {
            if (key.includes('goal') || key.includes('kpi') || key.includes('xdr')) {
              try {
                const value = localStorage.getItem(key);
                const parsed = value ? JSON.parse(value) : null;
                if (parsed && parsed.goals && Array.isArray(parsed.goals) && parsed.goals.length > 0) {
                  addLog('INFO', `📌 Found goals data in localStorage key: ${key}`);
                  projectDetails = {
                    goals: parsed.goals,
                    project_title: sessionData.project_name || "Project",
                    project_domain: sessionData.domain || "example.com",
                    project_platform: "web"
                  };
                  goalsFound = true;
                  break;
                }
              } catch (e) {
                // Ignore parsing errors
              }
            }
          }
        } catch (e) {
          // Ignore localStorage access errors
        }
      }

      // NEW: Try to fetch goals data from the backend API if not found in storage
      if (!goalsFound) {
        try {
          addLog('INFO', '🔄 Attempting to fetch goals data from backend API...');
          const projectId = sessionData.project_id;
          if (projectId) {
            // Use the ProjectsApi method instead of direct fetch
            const { ProjectsApi } = await import('@/lib/api/projects-api');
            const apiProjectDetails = await ProjectsApi.getProjectCompleteDetails(projectId);
            
            if (apiProjectDetails?.goals?.length > 0) {
              addLog('INFO', `📊 Found goals data from API: ${apiProjectDetails.goals.length} goals`);
              projectDetails = {
                goals: apiProjectDetails.goals,
                project_title: apiProjectDetails.project_title || sessionData.project_name || "Project",
                project_domain: apiProjectDetails.project_domain || sessionData.domain || "example.com",
                project_platform: apiProjectDetails.project_platform || "web"
              };
              goalsFound = true;
            }
          }
        } catch (e) {
          addLog('WARNING', `⚠️ Failed to fetch goals from API: ${e instanceof Error ? e.message : String(e)}`);
        }
      }

      // Transform goals data to the expected format for autotag
      let transformedGoals: any[] = [];
      if (projectDetails?.goals?.length > 0) {
        addLog('INFO', '🔄 Transforming goals data for autotag configuration...');
        
        transformedGoals = projectDetails.goals.map((goal: any) => {
          // Transform the goal structure to match autotag expectations
          const transformedGoal = {
            goal_id: goal.goal_id || goal.id,
            goal_name: goal.goal_name || goal.name,
            kpi_categories: [] as any[]
          };

          // Transform KPI categories
          if (goal.kpi_categories && Array.isArray(goal.kpi_categories)) {
            transformedGoal.kpi_categories = goal.kpi_categories.map((category: any) => ({
              kpi_category_id: category.kpi_category_id || category.id,
              kpi_category_name: category.kpi_category_name || category.name,
              kpis: [] as any[]
            }));

            // Transform KPIs within each category
            goal.kpi_categories.forEach((category: any, catIndex: number) => {
              if (category.kpis && Array.isArray(category.kpis)) {
                transformedGoal.kpi_categories[catIndex].kpis = category.kpis.map((kpi: any) => ({
                  kpi_id: kpi.kpi_id || kpi.id,
                  kpi_name: kpi.kpi_name || kpi.name,
                  metrics: kpi.metrics || [],
                  dimensions: kpi.dimensions || []
                }));
              }
            });
          }

          return transformedGoal;
        });

        addLog('INFO', `✅ Transformed ${transformedGoals.length} goals with their relationships`);
        console.log('Transformed goals:', JSON.stringify(transformedGoals, null, 2));
      }

      // If still no goals found, create an empty structure
      if (!projectDetails) {
        addLog('WARNING', '⚠️ No goals data found in any storage, creating empty structure');
        projectDetails = {
          goals: [],
          project_title: sessionData.project_name || "Project",
          project_domain: sessionData.domain || "example.com",
          project_platform: "web"
        };
      }

      // Prepare credentials data for SAMPLE_CREDENTIALS
      const credentialsData = {
        client_secret: sessionData.client_secret || "your_client_secret_here",
        api_key: sessionData.client_id || "your_api_key_here",
        ims_org: sessionData.organization_id || "your_ims_org_here",
        technical_account_id: "your_technical_account_id_here",
        ims: sessionData.ims || "ims-na1.adobelogin.com",
        scopes: sessionData.scopes || "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
        company_id: sessionData.company_id || "your_company_id_here",
        // Add additional fields from session data
        client_id: sessionData.client_id,
        scope: sessionData.scope,
        access_token: sessionData.access_token,
        organization_id: sessionData.organization_id,
        property_name: sessionData.property_name,
        property_id: sessionData.property_id,
        domain: sessionData.domain,
        report_suite_dev: sessionData.report_suite_dev,
        report_suite_staging: sessionData.report_suite_staging,
        report_suite_prod: sessionData.report_suite_prod,
        project_id: sessionData.project_id,
        project_name: sessionData.project_name
      };

      // Prepare XDR config data for SAMPLE_XDR_CONFIG with transformed goals
      const xdrConfigData = {
        goals: transformedGoals.length > 0 ? transformedGoals : (projectDetails?.goals || []),
        project_title: projectDetails?.project_title || sessionData.project_name || "Project",
        project_details: projectDetails?.project_details || null,
        project_domain: projectDetails?.project_domain || sessionData.domain || "example.com",
        project_platform: projectDetails?.project_platform || "web"
      };

      // Log the data being sent
      addLog('INFO', `📊 Sending XDR config with ${xdrConfigData.goals?.length || 0} goals`);
      console.log('XDR config data to be sent:', JSON.stringify(xdrConfigData, null, 2));
      
      // NEW: Store the processed data before clearing session storage
      const processedData = {
        credentials: credentialsData,
        xdr_config: xdrConfigData,
        timestamp: new Date().toISOString()
      };
      
      // Store in localStorage as backup
      try {
        localStorage.setItem('autotag_processed_data', JSON.stringify(processedData));
        addLog('INFO', '💾 Processed data stored in localStorage as backup');
      } catch (e) {
        addLog('WARNING', '⚠️ Could not store processed data in localStorage');
      }
      
      // Try using the direct API route first
      try {
        addLog('INFO', '🔄 Sending configuration via API route...');
        const response = await fetch('/api/autotag/update-config', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(processedData),
        });

        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.detail || 'Failed to update config file via API route');
        }

        const result = await response.json();
        addLog('SUCCESS', '✅ Configuration data sent to backend config file via API route');
        console.log('API route response:', result);
        
        // Set success flag
        setConfigSent(true);
        
      } catch (apiError) {
        addLog('WARNING', `⚠️ API route failed: ${apiError instanceof Error ? apiError.message : String(apiError)}`);
        console.error('API route error:', apiError);
        
        // Try using direct file writing as fallback
        try {
          addLog('INFO', '🔄 Trying direct file writing as fallback...');
          const directResponse = await fetch('/api/autotag/update-config-direct', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify(processedData),
          });
          
          if (!directResponse.ok) {
            const directErrorData = await directResponse.json();
            throw new Error(directErrorData.detail || 'Failed to update config file via direct writing');
          }
          
          const directResult = await directResponse.json();
          addLog('SUCCESS', '✅ Configuration data sent to backend config file via direct writing');
          console.log('Direct writing response:', directResult);
          
          // Set success flag
          setConfigSent(true);
          
        } catch (directError) {
          addLog('ERROR', `❌ Direct file writing failed: ${directError instanceof Error ? directError.message : String(directError)}`);
          console.error('Direct writing error:', directError);
          throw new Error('All config update methods failed');
        }
      }
      
      addLog('INFO', `📝 Updated SAMPLE_CREDENTIALS with project: ${sessionData.project_name}`);
      addLog('INFO', `📝 Updated SAMPLE_XDR_CONFIG with ${xdrConfigData.goals?.length || 0} goals`);

    } catch (error) {
      addLog('ERROR', `❌ Error sending configuration data: ${error instanceof Error ? error.message : String(error)}`);
      console.error('Error in sendToConfigFile:', error);
      // Reset the flag on error so user can retry manually
      setConfigSentAttempted(false);
    }
  };

  // Clear session data
  const clearSessionData = () => {
    const keys = [
      'autotag_complete_session_data',
      'autotag_step1_clientId',
      'autotag_step1_clientSecret',
      'autotag_step1_scope',
      'autotag_step1_token',
      'autotag_property_id',
      'autotag_report_suite_dev',
      'autotag_report_suite_staging',
      'autotag_report_suite_prod',
      'autotag_project_id',
      'autotag_config_id',
      'autotag_access_token',
      'autotag_client_id',
      'autotag_organization_id',
      'autotag_company_id'
    ];
    
    keys.forEach(key => sessionStorage.removeItem(key));
    addLog('INFO', '🧹 Session data cleared');
  };

  // Initialize the process
  useEffect(() => {
    const initializeProcess = async () => {
      try {
        setIsStarting(true);
        setError(null);
        
        addLog('INFO', '🔍 Initializing Auto-Tag process...');
        
        // Get session data first before clearing
        const sessionDataStr = sessionStorage.getItem('autotag_complete_session_data');
        if (!sessionDataStr) {
          throw new Error('No autotag session data found. Please complete the configuration first.');
        }

        const sessionData = JSON.parse(sessionDataStr);
        addLog('SUCCESS', '✅ Session data loaded successfully');
        addLog('INFO', `📊 Project: ${sessionData.project_name} (ID: ${sessionData.project_id})`);
        addLog('INFO', `🏠 Property: ${sessionData.property_name}`);
        addLog('INFO', `🏢 Company ID: ${sessionData.company_id}`);
        addLog('INFO', `📈 Report Suites: Dev(${sessionData.report_suite_dev}), Staging(${sessionData.report_suite_staging}), Prod(${sessionData.report_suite_prod})`);

        // Send data to config file (only once)
        addLog('INFO', '🚀 Starting configuration update...');
        await sendToConfigFile();

        // Only clear session data if config was sent successfully
        if (configSent) {
          addLog('INFO', '🧹 Clearing session data after successful processing...');
          clearSessionData();
        } else {
          addLog('WARNING', '⚠️ Config not sent successfully, keeping session data for retry');
        }

        // Simulate process steps with mock data
        addLog('INFO', '🚀 Starting simulated Auto-Tag process...');
        
        // Simulate property creation (already "done" since we have session data)
        addLog('SUCCESS', '✅ Property configuration ready');
        
        // Simulate extension creation process
        addLog('INFO', '🔧 Simulating extension creation...');
        await new Promise(resolve => setTimeout(resolve, 2000)); // Simulate 2 second delay
        addLog('SUCCESS', '✅ Adobe Analytics Extension created (simulated)');
        addLog('SUCCESS', '✅ Common Analytics Plugins Extension created (simulated)');
        addLog('SUCCESS', '✅ Adobe Client Data Layer Extension created (simulated)');
        
        // Simulate data elements creation
        addLog('INFO', '📊 Simulating data elements creation...');
        await new Promise(resolve => setTimeout(resolve, 1500)); // Simulate 1.5 second delay
        addLog('SUCCESS', '✅ Data elements created (simulated)');
        
        // Simulate rules creation
        addLog('INFO', '📋 Simulating rules creation...');
        await new Promise(resolve => setTimeout(resolve, 1000)); // Simulate 1 second delay
        addLog('SUCCESS', '✅ Rules created (simulated)');
        
        // Mark process as completed
        addLog('SUCCESS', '🎉 Auto-Tag process completed successfully (simulated)');
        addLog('INFO', '📝 Configuration data sent to backend');
        addLog('INFO', '💡 No actual API calls were made to Adobe or database');
        
        // Set completed status
        setStatus({
          status: 'completed',
          progress: 100,
          steps: {
            property_created: true,
            extension_created: true,
            data_element_created: true,
            rules_created: true
          },
          logs: []
        });

      } catch (error) {
        console.error('Error initializing process:', error);
        const errorMessage = error instanceof Error ? error.message : 'Unknown error';
        setError(errorMessage);
        addLog('ERROR', `❌ Failed to initialize Auto-Tag process: ${errorMessage}`);
      } finally {
        setIsStarting(false);
      }
    };

    // Only initialize if we have an ID and haven't already attempted
    if (id && !configSentAttempted) {
      initializeProcess();
    }

    // Cleanup function
    return () => {
      // stopPolling();
    };
  }, [id, configSentAttempted]); // eslint-disable-line react-hooks/exhaustive-deps

  // Manual retry function
  const handleRetry = () => {
    setError(null);
    setConfigSentAttempted(false); // Reset the flag to allow retry
    setConfigSent(false); // Reset config sent status
    window.location.reload(); // Simple reload for now
  };

  // Manual config retry function
  const handleConfigRetry = async () => {
    addLog('INFO', '🔄 Manual config retry initiated...');
    setConfigSentAttempted(false); // Reset the flag
    setConfigSent(false); // Reset config sent status
    await sendToConfigFile();
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      {/* Session Data Status Banner */}
      <Alert className="border-blue-200 bg-blue-50">
        <AlertDescription className="flex items-center justify-between">
          <span className="text-blue-800">
            📋 Auto-Tag Process: Configuration data automatically sent to backend
            {configSent && <span className="ml-2 text-green-600">✅ Config Updated</span>}
          </span>
        </AlertDescription>
      </Alert>

      {/* Error Display */}
      {error && (
        <Alert className="border-red-200 bg-red-50">
          <AlertDescription className="flex items-center justify-between">
            <span className="text-red-800">{error}</span>
            <div className="flex gap-2">
              <Button onClick={handleConfigRetry} size="sm" variant="outline">
                Retry Config
              </Button>
              <Button onClick={handleRetry} size="sm" variant="outline">
                Retry All
              </Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      {/* Config Status Alert */}
      {!configSent && configSentAttempted && (
        <Alert className="border-yellow-200 bg-yellow-50">
          <AlertDescription className="flex items-center justify-between">
            <span className="text-yellow-800">
              ⚠️ Configuration update failed. You can retry the config update or restart the entire process.
            </span>
            <div className="flex gap-2">
              <Button onClick={handleConfigRetry} size="sm" variant="outline">
                Retry Config
              </Button>
              <Button onClick={handleRetry} size="sm" variant="outline">
                Restart
              </Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      {/* Process Status Header */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            Auto-Tag Process Status
            <Badge variant="default">
              {configSent ? 'Config Updated' : 'Processing'}
            </Badge>
            {isStarting && <Badge variant="outline">Processing</Badge>}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div>
              <span className="font-medium">Project ID:</span> {id}
            </div>
            <div>
              <span className="font-medium">Mode:</span> Automatic Config Update
            </div>
            <div>
              <span className="font-medium">Status:</span> {status?.status || 'pending'}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Log Data Section */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center justify-between">
            Auto-Tag Log Data
            <Badge variant="outline">{logs.length} entries</Badge>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex gap-2 mb-4">
            <Button 
              onClick={debugGoalsData} 
              variant="outline" 
              size="sm"
              className="text-xs"
            >
              🔍 Debug Goals Data
            </Button>
            <Button 
              onClick={handleConfigRetry} 
              variant="outline" 
              size="sm"
              className="text-xs"
              disabled={configSentAttempted && !configSent}
            >
              🔄 Retry Config Update
            </Button>
            <Button 
              onClick={() => setLogs([])} 
              variant="outline" 
              size="sm"
              className="text-xs"
            >
              🧹 Clear Logs
            </Button>
          </div>
          <div className="bg-gray-50 rounded-lg p-4 font-mono text-sm h-[500px] overflow-y-auto">
            {logs.map((log, index) => (
              <div key={index} className="whitespace-pre-wrap mb-1">
                <span className="text-gray-600">[{log.timestamp}] </span>
                <span className={cn(
                  log.level === 'INFO' && 'text-blue-600',
                  log.level === 'DEBUG' && 'text-yellow-600',
                  log.level === 'SUCCESS' && 'text-green-600',
                  log.level === 'ERROR' && 'text-red-600',
                  'font-semibold'
                )}>{log.level}: </span>
                <span className="text-gray-800">{log.message}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Process Status Section */}
      <Card>
        <CardHeader>
          <CardTitle>Process Status (Simulated)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div>
            <div className="flex justify-between mb-2">
              <span className="text-sm font-medium">Overall Progress</span>
              <span className="text-sm font-medium">{status?.progress || 0}%</span>
            </div>
            <Progress value={status?.progress || 0} className="h-2" />
          </div>

          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span>Property Configuration</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.property_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.property_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Extensions Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.extension_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.extension_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Data Elements Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.data_element_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.data_element_created ? "Completed" : "Pending"}
              </span>
            </div>

            <div className="flex items-center justify-between">
              <span>Rules Creation</span>
              <span className={cn(
                "px-2 py-1 rounded text-xs font-semibold",
                status?.steps.rules_created ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-800"
              )}>
                {status?.steps.rules_created ? "Completed" : "Pending"}
              </span>
            </div>
          </div>

          {/* Loading States */}
          {isStarting && (
            <Alert className="border-blue-200 bg-blue-50">
              <AlertDescription className="text-blue-800">
                🚀 Initializing process and updating configuration...
              </AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  )
}