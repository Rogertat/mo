"use client";

import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  CheckCircle,
  AlertTriangle,
  Clock,
  Play,
  RefreshCw,
  Copy,
  ArrowLeft,
} from "lucide-react";
import { toast } from "@/hooks/use-toast";
import {
  getImplementationStatus,
  ImplementationStatus,
  ImplementationStep,
  pollImplementationStatus,
  PollImplementationResponse,
  AutotagCompletionResponse,
  getAutotagCompletionStatus,
} from "@/lib/api/autotag-api";
import { Switch } from "@/components/ui/switch";
import Link from "next/link";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface ProcessStatus {
  status:
    | "pending"
    | "running"
    | "completed"
    | "error"
    | "building"
    | "validating";
  progress: number;
  steps: {
    property_created: boolean;
    extension_created: boolean;
    data_element_created: boolean;
    rules_created: boolean;
  };
  logs: Log[];
  error?: string;
}

interface Log {
  timestamp: string;
  level: string;
  message: string;
}

export default function AutoTagProcessPage() {
  const { id } = useParams();
  const searchParams = useSearchParams();
  const implementationId = searchParams.get("implementationId");

  const [status, setStatus] = useState<ProcessStatus>({
    status: "pending",
    progress: 0,
    steps: {
      property_created: false,
      extension_created: false,
      data_element_created: false,
      rules_created: false,
    },
    logs: [],
  });

  const [implementationStatus, setImplementationStatus] =
    useState<ImplementationStatus | null>(null);
  const [logs, setLogs] = useState<Log[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isMonitoring, setIsMonitoring] = useState(false);
  const [retryCount, setRetryCount] = useState(0);
  const [isCompleted, setIsCompleted] = useState(false);
  const maxRetries = 3;
  const [embedCode, setEmbedCode] = useState<string>("");
  const [completionData, setCompletionData] =
    useState<AutotagCompletionResponse | null>(null);
  const [pollData, setPollData] = useState<PollImplementationResponse | null>(
    null
  );
  const [loadLibraryAsync, setLoadLibraryAsync] = useState(true);
  const [isManualStepModalOpen, setIsManualStepModalOpen] = useState(false);

  // Function to add logs
  const addLog = (level: string, message: string) => {
    const newLog: Log = {
      timestamp: new Date().toISOString(),
      level,
      message,
    };
    setLogs((prevLogs) => [...prevLogs, newLog]);
  };

  // Monitor implementation progress
  const monitorImplementation = async () => {
    if (!implementationId) return;

    // Ensure this only runs on the client side
    if (typeof window === "undefined") {
      console.warn("Monitoring attempted on server side, skipping...");
      return;
    }

    // Don't monitor if already completed or errored
    if (isCompleted || error) {
      return;
    }

    setIsMonitoring(true);
    try {
      const response = await getImplementationStatus(implementationId);
      console.log("Implementation status response:", response); // Debug log

      // Update implementation status
      setImplementationStatus(response);

      // Reset retry count on successful fetch
      setRetryCount(0);

      // Update logs if they exist
      if (response.logs && Array.isArray(response.logs)) {
        setLogs(response.logs);
      }

      // Update process status
      const newStatus: ProcessStatus = {
        status: response.status,
        error: response.error || "",
        progress: response.progress || 0,
        steps: {
          property_created:
            response.steps?.some(
              (step) =>
                step.name.toLowerCase().includes("property") &&
                step.status === "completed"
            ) || false,
          extension_created:
            response.steps?.some(
              (step) =>
                step.name.toLowerCase().includes("extension") &&
                step.status === "completed"
            ) || false,
          data_element_created:
            response.steps?.some(
              (step) =>
                step.name.toLowerCase().includes("data element") &&
                step.status === "completed"
            ) || false,
          rules_created:
            response.steps?.some(
              (step) =>
                step.name.toLowerCase().includes("rule") &&
                step.status === "completed"
            ) || false,
        },
        logs: response.logs || [],
      };
      setStatus(newStatus);

      // Check if process is completed
      if (response.status === "completed") {
        setIsCompleted(true);
        setIsMonitoring(false);

        // Try to poll for additional script data
        try {
          const pollResponse = await pollImplementationStatus(implementationId);
          setPollData(pollResponse);

          // Extract script data for embed code
          const envDetails = pollResponse.environment_details;
          const headTagScripts = pollResponse.head_tag_scripts;

          if (headTagScripts && headTagScripts.development) {
            setEmbedCode(headTagScripts.development);
          }
        } catch (pollError) {
          console.warn("Could not poll for script data:", pollError);
        }
      } else if (response.status === "error") {
        // Find the last error log entry for a more detailed message
        const lastErrorLog = response.logs
          ?.filter((log) => log.level === "ERROR")
          .pop();
        const errorMessage = lastErrorLog
          ? lastErrorLog.message
          : response.error || "An unknown error occurred during implementation";

        setError(errorMessage);
        setIsMonitoring(false);
      }
    } catch (err) {
      console.error("Error monitoring implementation:", err);

      // Immediately set error state and stop monitoring
      const errorMessage =
        err instanceof Error ? err.message : "An unknown error occurred";
      setError(`Failed to monitor implementation status: ${errorMessage}`);
      setIsMonitoring(false);

      // No need for retry count/backoff here; the useEffect handles re-polling if error is cleared
    } finally {
      setIsMonitoring(false);
    }
  };

  // Poll for implementation status
  useEffect(() => {
    if (!implementationId || isCompleted || error) return;

    const pollInterval = setInterval(monitorImplementation, 3000);
    return () => clearInterval(pollInterval);
  }, [implementationId, isCompleted, error]);

  // Initialize the process
  useEffect(() => {
    const initializeProcess = async () => {
      if (!implementationId) {
        addLog(
          "INFO",
          "🔍 No implementation ID provided, starting with mock process..."
        );
        setIsStarting(true);

        // Fallback to mock process if no implementation ID
        try {
          addLog("INFO", "🚀 Starting simulated Auto-Tag process...");

          // Simulate property creation
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", "✅ Property configuration ready (simulated)");

          // Simulate extension creation process
          addLog("INFO", "🔧 Simulating extension creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", "✅ Adobe Analytics Extension created (simulated)");
          addLog(
            "SUCCESS",
            "✅ Common Analytics Plugins Extension created (simulated)"
          );
          addLog(
            "SUCCESS",
            "✅ Adobe Client Data Layer Extension created (simulated)"
          );

          // Simulate data elements creation
          addLog("INFO", "📊 Simulating data elements creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", "✅ Data elements created (simulated)");

          // Simulate rules creation
          addLog("INFO", "📋 Simulating rules creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", "✅ Rules created (simulated)");

          // Mark process as completed
          addLog(
            "SUCCESS",
            "🎉 Auto-Tag process completed successfully (simulated)"
          );

          setStatus({
            status: "completed",
            progress: 100,
            steps: {
              property_created: true,
              extension_created: true,
              data_element_created: true,
              rules_created: true,
            },
            logs: [],
          });
        } catch (error) {
          console.error("Error in mock process:", error);
          const errorMessage =
            error instanceof Error ? error.message : "Unknown error";
          setError(errorMessage);
          addLog(
            "ERROR",
            `❌ Failed to complete mock process: ${errorMessage}`
          );
        } finally {
          setIsStarting(false);
        }
      }
    };

    initializeProcess();
  }, [implementationId]);

  // Function to copy text to clipboard
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    toast({
      title: "Copied to clipboard",
      description: "The code has been copied to your clipboard.",
    });
    setIsManualStepModalOpen(true); // Open manual step modal
  };

  // Function to handle proceed to Xrapper
  const handleProceedToXrapper = () => {
    setIsManualStepModalOpen(false);
    // Navigate to Xrapper page
    window.location.href = "/xrapper";
  };

  // Function to render success screen
  const renderSuccessScreen = () => {
    // Get data elements and rules count from either poll data or implementation status
    const dataElementsCount =
      pollData?.data_elements_count ||
      implementationStatus?.results?.data_elements_count ||
      0;
    const rulesCount =
      pollData?.rules_count || implementationStatus?.results?.rules_count || 0;

    // Get environment details
    const envDetails = pollData?.environment_details?.development;
    const envId = envDetails?.environment_id || "N/A"; // Default to "N/A" if not available
    const envName = envDetails?.environment_name || "N/A"; // Default to "N/A" if not available

    const minifiedScriptUrl =
      pollData?.meta?.script_sources?.[0]?.minified ||
      embedCode ||
      pollData?.head_tag_scripts?.development;

    // Only generate the script tag if a URL is available
    if (!minifiedScriptUrl) {
      return (
        <div className="flex flex-col items-center justify-center space-y-4 py-12">
          <AlertTriangle className="h-16 w-16 text-yellow-500" />
          <h2 className="text-2xl font-semibold text-yellow-700">
            Script Tag Not Available
          </h2>
          <p className="text-gray-600 text-center">
            The script URL could not be retrieved from the Adobe tool. Please
            ensure the environment details are correctly configured.
          </p>
          <Button asChild variant="outline">
            <Link href={`/auto-tag`}>
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Auto-Tag
            </Link>
          </Button>
        </div>
      );
    }

    const baseScriptTag = `<script src="${minifiedScriptUrl}"></script>`;

    const scriptWithAsync = loadLibraryAsync
      ? `<script src="${minifiedScriptUrl}" async></script>`
      : baseScriptTag;

    return (
      <div className="flex flex-col items-center justify-center space-y-8 py-12">
        {/* Success Header */}
        <div className="flex flex-col items-center text-center space-y-4">
          <CheckCircle className="h-16 w-16 text-green-500" />
          <h2 className="text-2xl font-semibold text-green-500">
            Auto-Tag Successfully Deployed
          </h2>
          <div className="text-gray-600 space-y-1">
            <p className="text-lg">{dataElementsCount} Data Elements Created</p>
            <p className="text-lg">{rulesCount} Rules Created</p>
          </div>
        </div>

        {/* Web Install Instructions Card */}
        <Card className="w-full max-w-3xl">
          <CardHeader>
            <CardTitle className="text-xl">Web Install Instructions</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            {/* Environment Information */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label className="text-sm font-medium text-gray-700">
                  Environment
                </Label>
                <div className="text-base font-medium">Development</div>
                {/* <div className="text-base font-medium">{envName}</div> */}
              </div>
              <div className="space-y-2">
                {/* <Label className="text-sm font-medium text-gray-700">
                  Environment ID
                  <Button
                    variant="ghost"
                    size="sm"
                    className="ml-2 h-6 w-6 p-0"
                    onClick={() => copyToClipboard(envId)}
                  >
                    <Copy className="h-3 w-3" />
                  </Button>
                </Label>
                <div className="text-base font-mono text-gray-900">{envId}</div> */}
              </div>
            </div>

            {/* Load Library Asynchronously Toggle */}
            {/* <div className="flex items-center space-x-3">
              <Switch
                id="load-async"
                checked={loadLibraryAsync}
                onCheckedChange={setLoadLibraryAsync}
              />
              <Label htmlFor="load-async" className="text-sm font-medium">
                Load Library Asynchronously
              </Label>
            </div> */}

            {/* Script Instructions */}
            <div className="space-y-3">
              <Label className="text-sm font-medium text-gray-700">
                Paste this code inside the &lt;head&gt; tag of your Website.
              </Label>

              {/* Standard Implementation */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label className="text-sm font-medium">Standard</Label>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-8"
                    onClick={() => copyToClipboard(scriptWithAsync)}
                  >
                    <Copy className="h-4 w-4 mr-1" />
                    Copy
                  </Button>
                </div>
                <div className="relative">
                  <pre className="bg-gray-50 border rounded-lg p-4 text-sm overflow-x-auto">
                    <code className="text-gray-800">{scriptWithAsync}</code>
                  </pre>
                </div>
              </div>
            </div>

            {/* Validation Information */}
            <div className="space-y-3 pt-4 border-t">
              <p className="text-sm text-gray-600">
                After installing the embed code and deploying your changes, you
                can validate your implementation using the Adobe Experience
                Cloud Debugger extension.
              </p>
              <div className="flex gap-3">
                <Link
                  href="https://chrome.google.com/webstore/detail/adobe-experience-cloud-deb/ocdmogmohccmeicdhlhhgepeaijenapj"
                  target="_blank"
                  className="text-blue-600 hover:underline text-sm font-medium"
                >
                  • Chrome Extension
                </Link>
                <Link
                  href="https://addons.mozilla.org/en-US/firefox/addon/adobe-experience-platform-dbg/"
                  target="_blank"
                  className="text-blue-600 hover:underline text-sm font-medium"
                >
                  • Firefox Extension
                </Link>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Action Buttons */}
        <div className="flex gap-4">
          <Button asChild variant="outline">
            <Link href={`/auto-tag`}>
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Auto-Tag
            </Link>
          </Button>
          <Button onClick={() => window.location.reload()}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Create New Auto-Tag
          </Button>
        </div>
      </div>
    );
  };

  // Function to render process screen
  const renderProcessScreen = () => {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Auto-Tag Log Data</CardTitle>
            <CardDescription>
              Real-time output from the Auto-Tag configuration process.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-[500px] overflow-y-auto font-mono text-sm bg-gray-50 p-4 rounded-lg">
              {logs.map((log, index) => (
                <div key={index} className="whitespace-pre-wrap">
                  <span className="text-gray-500">
                    [{new Date(log.timestamp).toLocaleTimeString()}]
                  </span>{" "}
                  <span
                    className={`font-semibold ${
                      log.level === "ERROR"
                        ? "text-red-600"
                        : log.level === "WARNING"
                        ? "text-yellow-600"
                        : log.level === "SUCCESS"
                        ? "text-green-600"
                        : "text-blue-600"
                    }`}
                  >
                    {log.level}:
                  </span>{" "}
                  {log.message}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Process Status</CardTitle>
            <CardDescription>
              Current progress and outcome of the Auto-Tag process.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-lg font-medium">
                  {status.status === "error"
                    ? "Auto-Tagging Failed"
                    : "Auto-Tagging in progress..."}
                </span>
                <span className="text-sm text-gray-500">
                  {Math.floor(status.progress)}% Complete
                </span>
              </div>
              <Progress
                value={Math.floor(status.progress)}
                className="w-full"
              />
            </div>

            <div className="space-y-4">
              <div className="flex items-center gap-2">
                {status.steps.property_created ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <Clock className="h-5 w-5 text-gray-400" />
                )}
                <span>Property Created</span>
              </div>

              <div className="flex items-center gap-2">
                {status.steps.extension_created ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <Clock className="h-5 w-5 text-gray-400" />
                )}
                <span>Extension Created</span>
              </div>

              <div className="flex items-center gap-2">
                {status.steps.data_element_created ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <Clock className="h-5 w-5 text-gray-400" />
                )}
                <span>Data Element Created</span>
              </div>

              <div className="flex items-center gap-2">
                {status.steps.rules_created ? (
                  <CheckCircle className="h-5 w-5 text-green-500" />
                ) : (
                  <Clock className="h-5 w-5 text-gray-400" />
                )}
                <span>Rules Created</span>
              </div>
            </div>

            {error && (
              <Alert variant="destructive">
                <AlertTriangle className="h-4 w-4" />
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>
      </div>
    );
  };

  return (
    <div className="container py-6 space-y-6">
      <div className="flex items-center gap-2">
        <Link href="/auto-tag" className="hover:opacity-80">
          <ArrowLeft className="h-6 w-6" />
        </Link>
        <h1 className="text-2xl font-semibold">Auto-Tag Process: {id}</h1>
      </div>

      {isCompleted ? renderSuccessScreen() : renderProcessScreen()}

      {/* Manual Step Required Modal */}
      <Dialog open={isManualStepModalOpen} onOpenChange={setIsManualStepModalOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader className="text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-green-100 mb-4">
              <div className="flex space-x-1">
                <div className="w-1 h-4 bg-green-600 rounded transform -rotate-12"></div>
                <div className="w-1 h-4 bg-green-600 rounded transform rotate-12"></div>
              </div>
            </div>
            <DialogTitle className="text-xl font-semibold text-center">Manual Step Required</DialogTitle>
            <DialogDescription className="text-center text-gray-600 mt-2">
              Paste the embed code inside the &lt;head&gt; tag of your landing page. 
              This is a manual step required to activate the auto-tag setup. 
              Once you've added the code and published your changes, you can proceed.
            </DialogDescription>
          </DialogHeader>
          
          <DialogFooter className="sm:justify-center mt-6">
            <Button 
              onClick={handleProceedToXrapper}
              className="bg-green-600 hover:bg-green-700 text-white px-6"
            >
              I'm Done, Proceed to Xrapper
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
