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
} from "@/lib/api/autotag-api";
import { Switch } from "@/components/ui/switch";
import Link from "next/link";
import { Label } from "@/components/ui/label";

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

  // Add log entry with timestamp
  const addLog = (level: string, message: string) => {
    const newLog: Log = {
      timestamp: new Date().toISOString(),
      level,
      message,
    };
    setLogs((prev) => [...prev, newLog]);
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
      const status = await getImplementationStatus(implementationId);
      setImplementationStatus(status);

      // Reset retry count on successful fetch
      setRetryCount(0);

      // Guard against missing progress details during initialization
      const progressDetails = status.progress_details || {};
      const steps = progressDetails.steps || [];

      // Update process status based on implementation status
      const newStatus: ProcessStatus = {
        status: status.status,
        progress: Math.round(
          ((progressDetails.current_step || 0) /
            (progressDetails.total_steps || 1)) *
            100
        ),
        steps: {
          property_created: steps.some(
            (step: ImplementationStep) =>
              step &&
              step.name &&
              step.name.toLowerCase().includes("property") &&
              step.status === "completed"
          ),
          extension_created: steps.some(
            (step: ImplementationStep) =>
              step &&
              step.name &&
              step.name.toLowerCase().includes("extension") &&
              step.status === "completed"
          ),
          data_element_created: steps.some(
            (step: ImplementationStep) =>
              step &&
              step.name &&
              step.name.toLowerCase().includes("data element") &&
              step.status === "completed"
          ),
          rules_created: steps.some(
            (step: ImplementationStep) =>
              step &&
              step.name &&
              step.name.toLowerCase().includes("rule") &&
              step.status === "completed"
          ),
        },
        logs: logs,
      };

      setStatus(newStatus);

      // Add logs for completed steps
      steps.forEach((step: ImplementationStep) => {
        if (step && step.name) {
          if (step.status === "completed" && step.completed_at) {
            addLog("SUCCESS", `✅ ${step.name} completed`);
            if (step.result) {
              // Add detailed results
              if (step.result.count) {
                addLog(
                  "INFO",
                  `📊 Created ${step.result.count} ${step.name.toLowerCase()}`
                );
              }
              if (step.result.extension_ids) {
                addLog(
                  "INFO",
                  `🔧 Extensions installed: ${Object.keys(
                    step.result.extension_ids
                  ).join(", ")}`
                );
              }
            }
          } else if (step.status === "error" && step.error) {
            addLog("ERROR", `❌ ${step.name} failed: ${step.error}`);
            setError(step.error);
          } else if (step.status === "running") {
            addLog("INFO", `⏳ ${step.name} in progress...`);
          } else if (step.status === "building") {
            addLog("INFO", `🏗️ ${step.name} is building...`);
          } else if (step.status === "validating") {
            addLog("INFO", `🔎 ${step.name} is validating...`);
          }
        }
      });

      // If completed, show results and stop monitoring
      if (status.status === "completed" && progressDetails.results) {
        addLog("SUCCESS", "🎉 Auto-tag implementation completed successfully!");
        addLog(
          "INFO",
          `📄 Property: ${progressDetails.results.property_name} (${progressDetails.results.property_id})`
        );
        addLog(
          "INFO",
          `🔧 Extensions: ${progressDetails.results.extensions_count}`
        );
        addLog(
          "INFO",
          `📊 Data Elements: ${progressDetails.results.data_elements_count}`
        );
        addLog(
          "INFO",
          `📝 Rules: ${progressDetails.results.rules_count} (including global rule)`
        );
        addLog(
          "INFO",
          `🌍 Environments: ${progressDetails.results.environments_count}`
        );

        // Add environment details with report suite info
        if (progressDetails.results.environment_list) {
          progressDetails.results.environment_list.forEach((env: any) => {
            addLog("INFO", `🌐 ${env.stage} environment: ${env.report_suite}`);
          });
        }

        if (progressDetails.results.library_url) {
          addLog(
            "SUCCESS",
            `✅ Library ready at: ${progressDetails.results.library_url}`
          );
          setEmbedCode(
            progressDetails.results.head_tag_scripts?.development || ""
          );
        }

        setIsCompleted(true);
        setIsMonitoring(false);
        return;
      }

      // If failed, show error and stop monitoring
      if (status.status === "error") {
        addLog("ERROR", "❌ Auto-tag implementation failed!");

        // If there's an error details field, parse and show it
        if (status.error_details) {
          const errorMsg =
            typeof status.error_details === "string"
              ? status.error_details
              : JSON.stringify(status.error_details);
          addLog("ERROR", `🔍 Error details: ${errorMsg}`);
          setError(errorMsg);
        } else {
          // Generic error message
          const genericError =
            "Implementation encountered an error. Please check the logs for details.";
          addLog("ERROR", `🔍 ${genericError}`);
          setError(genericError);
        }

        setIsCompleted(true);
        setIsMonitoring(false);
        return;
      }
    } catch (error) {
      console.error("Error monitoring implementation:", error);

      // Increment retry count and handle retries
      const newRetryCount = retryCount + 1;
      setRetryCount(newRetryCount);

      if (newRetryCount <= maxRetries) {
        addLog(
          "WARNING",
          `⚠️ Retry ${newRetryCount}/${maxRetries}: Connection issue, retrying...`
        );
        // Wait longer between retries
        await new Promise((resolve) =>
          setTimeout(resolve, newRetryCount * 2000)
        );
      } else {
        addLog(
          "ERROR",
          `❌ Failed to get implementation status after ${maxRetries} retries: ${
            error instanceof Error ? error.message : String(error)
          }`
        );
        setError(
          `Failed to monitor implementation after ${maxRetries} retries. Please refresh the page or contact support.`
        );
      }
    } finally {
      setIsMonitoring(false);
    }
  };

  // Start monitoring if we have an implementation ID
  useEffect(() => {
    // Ensure this only runs on the client side
    if (typeof window === "undefined") {
      return;
    }

    if (implementationId && !isCompleted && !error) {
      console.log(
        "🔍 Starting client-side monitoring for implementation:",
        implementationId
      );
      addLog("INFO", `🔍 Monitoring implementation: ${implementationId}`);

      // Start initial monitoring
      monitorImplementation();

      // Set up polling every 3 seconds
      const interval = setInterval(() => {
        if (isCompleted || error) {
          console.log("🛑 Stopping monitoring interval");
          clearInterval(interval);
        } else {
          monitorImplementation();
        }
      }, 3000);

      return () => {
        console.log("🧹 Cleaning up monitoring interval");
        clearInterval(interval);
      };
    }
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
          await new Promise((resolve) => setTimeout(resolve, 2000));
          addLog("SUCCESS", "✅ Property configuration ready (simulated)");

          // Simulate extension creation process
          addLog("INFO", "🔧 Simulating extension creation...");
          await new Promise((resolve) => setTimeout(resolve, 2000));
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
          await new Promise((resolve) => setTimeout(resolve, 1500));
          addLog("SUCCESS", "✅ Data elements created (simulated)");

          // Simulate rules creation
          addLog("INFO", "📋 Simulating rules creation...");
          await new Promise((resolve) => setTimeout(resolve, 1000));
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
  };

  // Function to render success screen
  const renderSuccessScreen = () => {
    if (!implementationStatus?.progress_details?.results) return null;
    const { data_elements_count, rules_count, environment_list } =
      implementationStatus.progress_details.results;
    const devEnvironment = environment_list?.find(
      (env: any) => env.stage.toLowerCase() === "development"
    );

    return (
      <div className="flex flex-col items-center justify-center space-y-8 py-12">
        <div className="flex flex-col items-center text-center space-y-4">
          <CheckCircle className="h-16 w-16 text-green-500" />
          <h2 className="text-2xl font-semibold text-green-500">
            Auto-Tag Successfully Deployed
          </h2>
          <div className="text-gray-600">
            <p>{data_elements_count} Data Elements Created</p>
            <p>{rules_count} Rules Created</p>
          </div>
        </div>

        <Card className="w-full max-w-2xl">
          <CardHeader>
            <CardTitle>Deployment & Validation</CardTitle>
            <CardDescription>
              Your auto-tag configuration has been implemented. Use the embed
              code below to deploy it to your website.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {embedCode ? (
              <div className="space-y-2">
                <Label htmlFor="embedCode">Embed Code (Development)</Label>
                <div className="relative">
                  <pre className="bg-gray-100 p-4 rounded-lg overflow-x-auto">
                    <code>{embedCode}</code>
                  </pre>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="absolute top-2 right-2"
                    onClick={() => copyToClipboard(embedCode)}
                  >
                    <Copy className="h-4 w-4" />
                  </Button>
                </div>
                <p className="text-sm text-gray-500">
                  Paste this code inside the &lt;head&gt; tag of your document.
                </p>
              </div>
            ) : (
              <p>
                Embed code will be available upon successful completion and
                validation.
              </p>
            )}

            <div className="space-y-2">
              <p className="text-sm text-gray-600">
                After installing the embed code, you can validate your
                implementation using the Adobe Experience Cloud Debugger
                extension.
              </p>
              <div className="flex gap-2">
                <Link
                  href="https://chrome.google.com/webstore/detail/adobe-experience-cloud-deb/ocdmogmohccmeicdhlhhgepeaijenapj"
                  target="_blank"
                  className="text-blue-600 hover:underline"
                >
                  Chrome Extension
                </Link>
                <Link
                  href="https://addons.mozilla.org/en-US/firefox/addon/adobe-experience-platform-dbg/"
                  target="_blank"
                  className="text-blue-600 hover:underline"
                >
                  Firefox Extension
                </Link>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-4">
          <Button asChild variant="outline">
            <Link href={`/auto-tag`}>
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Auto-Tag
            </Link>
          </Button>
          <Button onClick={() => window.location.reload()}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Rerun Auto-Tag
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
                  Auto-Tagging in progress...
                </span>
                <span className="text-sm text-gray-500">
                  {status.progress}% Complete
                </span>
              </div>
              <Progress value={status.progress} className="h-2" />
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
    </div>
  );
}
