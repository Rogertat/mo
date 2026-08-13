"use client";

import { useEffect, useMemo, useState } from "react";
import { useRegionalTime } from "@/context/regional-time-context";
import { useParams, useSearchParams, useNavigate } from "react-router-dom";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  CheckCircle,
  AlertTriangle,
  Clock,
  RefreshCw,
  Copy,
  ArrowLeft,
} from "lucide-react";
import { toast } from "@/components/ui/use-toast";
import {
  getImplementationStatus,
  ImplementationStatus,
  ImplementationStep,
  pollImplementationStatus,
  PollImplementationResponse,
  fetchActiveImplementations,
} from "@/lib/api/autotag-api";
import { isStepMocked, MOCK_BADGE_LABEL } from "@/lib/deploy-step-view";
import { deployBannerState } from "@/lib/aep-preflight-banner";
import { Link } from "react-router-dom";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useProgress } from "@/context/progress-context";
import { updateProjectStatus } from "@/app/actions";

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
  currentStep?: number;
  totalSteps?: number;
}

interface Log {
  timestamp: string;
  level: string;
  message: string;
}

export default function AutoTagProcessPage() {
  const { formatTime } = useRegionalTime();
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const implementationId = searchParams.get("implementationId");

  const projectId = useMemo(() => {
    if (typeof id === "string") {
      const parsed = Number(id);
      return Number.isFinite(parsed) ? parsed : null;
    }
    return null;
  }, [id]);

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
  const [isCompleted, setIsCompleted] = useState(false);
  const [embedCode, setEmbedCode] = useState<string>("");
  const [aepDatastreamDev, setAepDatastreamDev] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return sessionStorage.getItem("aep_datastream_dev") ?? "";
  });
  const [aepDatastreamStaging, setAepDatastreamStaging] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return sessionStorage.getItem("aep_datastream_staging") ?? "";
  });
  const [aepDatastreamProd, setAepDatastreamProd] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return sessionStorage.getItem("aep_datastream_prod") ?? "";
  });
  const [aepProceedToDatastream, setAepProceedToDatastream] = useState(false);
  const [pollData, setPollData] = useState<PollImplementationResponse | null>(
    null
  );
  const [isManualStepModalOpen, setIsManualStepModalOpen] = useState(false);
  const { setCurrentMainStep, setCurrentSubStep } = useProgress();

  useEffect(() => {
    setCurrentMainStep("auto-tag");
    setCurrentSubStep(isCompleted ? "paste-code" : "configure");
  }, [setCurrentMainStep, setCurrentSubStep, isCompleted]);

  // Restore ?implementationId when user returns via /deploy/process/:id (e.g. configure "Create Deploy" or stale bookmark).
  useEffect(() => {
    if (implementationId || projectId == null) return;
    let cancelled = false;
    void (async () => {
      try {
        const list = await fetchActiveImplementations();
        const found = list.find((a) => a.project_id === projectId);
        if (!cancelled && found) {
          navigate(
            `/deploy/process/${projectId}?implementationId=${encodeURIComponent(found.implementation_id)}`,
            { replace: true }
          );
        }
      } catch {
        /* no-op: mock / empty flow below */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [implementationId, projectId, navigate]);

  // Function to add logs
  const addLog = (level: string, message: string) => {
    const newLog: Log = {
      timestamp: new Date().toISOString(),
      level,
      message,
    };
    setLogs((prevLogs: Log[]) => [...prevLogs, newLog]);
  };

  // Helper function to check if a step is completed
  const isStepCompleted = (steps: any[], stepName: string): boolean => {
    return steps?.some(
      (step) =>
        step.name.toLowerCase().includes(stepName.toLowerCase()) &&
        step.status === "completed"
    ) ?? false;
  };

  // Helper function to create process status
  const createProcessStatus = (response: any): ProcessStatus => {
    return {
      status: response.status,
      error: response.error ?? "",
      progress: response.progress ?? 0,
      currentStep: response.current_step ?? 0,
      totalSteps: response.total_steps ?? 0,
      steps: {
        property_created: isStepCompleted(response.steps, "property"),
        extension_created: isStepCompleted(response.steps, "extension"),
        data_element_created: isStepCompleted(response.steps, "data element"),
        rules_created: isStepCompleted(response.steps, "rule"),
      },
      logs: response.logs ?? [],
    };
  };

  const renderBackendSteps = () => {
    const steps = implementationStatus?.steps;
    if (!steps || !Array.isArray(steps) || steps.length === 0) return null;

    const banner = deployBannerState(undefined, steps);

    return (
      <>
        {banner.show ? (
          <Alert variant="warning" className="mb-3">
            <AlertTriangle className="h-4 w-4" />
            <AlertDescription>
              <strong>{banner.title}.</strong> {banner.message}
            </AlertDescription>
          </Alert>
        ) : null}
        {steps.map((s) => {
          const st = (s.status ?? "pending") as string;
          const isDone = st === "completed";
          const isErr = st === "error";
          const Icon = (() => {
            if (isDone) return CheckCircle
            if (isErr) return AlertTriangle
            return Clock
          })()
          const iconClass = (() => {
            if (isDone) return "text-green-500"
            if (isErr) return "text-red-500"
            return "text-gray-400"
          })()
          return (
            <div key={s.id || s.name} className="flex items-center gap-2">
              <Icon className={`h-5 w-5 ${iconClass}`} />
              <div className="flex-1">
                <span className="inline-flex items-center gap-2">
                  {s.name}
                  {isStepMocked(s) ? (
                    <Badge
                      variant="inactive"
                      size="sm"
                      title="Simulated — AEP cloud step ran against the mock"
                    >
                      {MOCK_BADGE_LABEL}
                    </Badge>
                  ) : null}
                </span>
                {isErr && s.error ? (
                  <div className="text-xs text-red-600 mt-1 break-words">
                    {s.error}
                  </div>
                ) : null}
              </div>
            </div>
          );
        })}
      </>
    );
  };

  // Helper function to handle completion logic
  const handleCompletion = async (implementationId: string) => {
    setIsCompleted(true);

    try {
      const pollResponse = await pollImplementationStatus(implementationId);
      setPollData(pollResponse);

      const headTagScripts = pollResponse.head_tag_scripts;
      if (headTagScripts?.development) {
        setEmbedCode(headTagScripts.development);
      }

      if (projectId !== null) {
        try {
          await updateProjectStatus(projectId, { tagxpert_status: 100 });
        } catch (statusError) {
          console.error("Failed to update TagXpert status:", statusError);
        }
      }
    } catch (pollError) {
      console.warn("Could not poll for script data:", pollError);
    }
  };

  // Helper function to handle error processing
  const handleError = (response: any) => {
    const lastErrorLog = response.logs
      ?.filter((log: any) => log.level === "ERROR")
      .pop();
    const errorMessage = lastErrorLog
      ? lastErrorLog.message
      : response.error ?? "An unknown error occurred during implementation";

    setError(errorMessage);
  };

  // Monitor implementation progress
  const monitorImplementation = async () => {
    if (!implementationId) return;

    if (typeof window === "undefined") {
      console.warn("Monitoring attempted on server side, skipping...");
      return;
    }

    if (isCompleted || error) {
      return;
    }

    try {
      const response = await getImplementationStatus(implementationId);
      console.log("Implementation status response:", response);

      setImplementationStatus(response);

      if (response.logs && Array.isArray(response.logs)) {
        setLogs(response.logs);
      }

      const newStatus = createProcessStatus(response);
      setStatus(newStatus);

      if (response.status === "completed") {
        await handleCompletion(implementationId);
      } else if (response.status === "error") {
        handleError(response);
      }
    } catch (err) {
      console.error("Error monitoring implementation:", err);

      const errorMessage =
        err instanceof Error ? err.message : "An unknown error occurred";
      setError(`Failed to monitor implementation status: ${errorMessage}`);
    }
  };

  // Poll for implementation status
  useEffect(() => {
    if (!implementationId || isCompleted || error) return;

    // Run an immediate check so the UI updates right away,
    // then continue polling every 3 seconds.
    void monitorImplementation();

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

        // Fallback to mock process if no implementation ID
        try {
          addLog("INFO", "🚀 Starting simulated Auto-Tag process...");

          // Simulate property creation
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", " Property configuration ready (simulated)");

          // Simulate extension creation process
          addLog("INFO", "🔧 Simulating extension creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", " Adobe Analytics Extension created (simulated)");
          addLog(
            "SUCCESS",
            " Common Analytics Plugins Extension created (simulated)"
          );
          addLog(
            "SUCCESS",
            " Adobe Client Data Layer Extension created (simulated)"
          );

          // Simulate data elements creation
          addLog("INFO", "📊 Simulating data elements creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", " Data elements created (simulated)");

          // Simulate rules creation
          addLog("INFO", "📋 Simulating rules creation...");
          await new Promise((resolve) => setTimeout(resolve, 3000));
          addLog("SUCCESS", " Rules created (simulated)");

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
    window.location.href = "/validate";
  };

  // Function to render success screen
  const renderSuccessScreen = () => {
    const isGtmImplementation =
      typeof implementationId === "string" &&
      implementationId.toLowerCase().startsWith("gtm_impl_");
    const isAepWebSdkImplementation =
      !!implementationStatus?.steps?.some((s: ImplementationStep) =>
        String(s?.id ?? "")
          .toLowerCase()
          .includes("tenant_id")
      ) ||
      !!implementationStatus?.steps?.some((s: ImplementationStep) =>
        String(s?.name ?? "").toLowerCase().includes("tenant id")
      );

    if (isGtmImplementation) {
      const gtmResults = (implementationStatus as any)?.results ?? {};
      const gtmDeployTypeLabel =
        String(gtmResults?.deploy_type ?? "").toLowerCase() === "server"
          ? "Server Side GTM Deploy"
          : "Client Side GTM Deploy";
      const tagsCreated = Number(gtmResults?.tags_count ?? 0);
      const tagsUpdated = Number(gtmResults?.tags_updated ?? 0);
      const triggersCreated = Number(gtmResults?.rules_count ?? 0);
      const triggersUpdated = Number(gtmResults?.triggers_updated ?? 0);
      const variablesCreated = Number(gtmResults?.data_elements_count ?? 0);
      const variablesUpdated = Number(gtmResults?.variables_updated ?? 0);
      const eventsCovered = Number(gtmResults?.events_covered ?? 0);
      const isServerGtmSuccess =
        String(gtmResults?.deploy_type ?? "").toLowerCase() === "server";

      return (
        <div className="flex flex-col items-center justify-center space-y-8 py-12">
          <div className="flex flex-col items-center text-center space-y-4">
            <CheckCircle className="h-16 w-16 text-green-500" />
            <h2 className="text-2xl font-semibold text-green-500">
              {gtmDeployTypeLabel} Completed Successfully
            </h2>
            <div className="text-gray-600 space-y-1">
              {!isServerGtmSuccess ? (
                <p className="text-lg">Events Covered: {eventsCovered}</p>
              ) : (
                <p className="text-lg">Server deploy: one custom trigger and one GA4 tag (sgtmgaaw).</p>
              )}
              <p className="text-lg">GA4 Tags - Created: {tagsCreated}, Updated: {tagsUpdated}</p>
              <p className="text-lg">Triggers - Created: {triggersCreated}, Updated: {triggersUpdated}</p>
              {isServerGtmSuccess ? (
                <>
                  <p className="text-lg">
                    Custom variables - Created: {variablesCreated}, Updated: {variablesUpdated}
                  </p>
                  <p className="text-lg">
                    Built-in variables enabled: Client Name, Visitor Region
                  </p>
                </>
              ) : (
                <p className="text-lg">Variables - Created: {variablesCreated}, Updated: {variablesUpdated}</p>
              )}
            </div>
          </div>

          <Card className="w-full max-w-3xl">
            <CardHeader>
              <CardTitle className="text-xl">Deployment Summary</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-gray-700">
              <p>Your {gtmDeployTypeLabel.toLowerCase()} flow has completed.</p>
              <p>
                {isServerGtmSuccess
                  ? "Server container was verified (and tagging server URL applied when configured), then the server client, built-in variables (Client Name for the trigger filter, Visitor Region for the client region field), custom trigger, and a single Google Analytics: GA4 server tag; container version was created and published."
                  : "Data layer variables, custom event triggers, an All Pages trigger, a Google Tag (googtag) base for your GA4 measurement ID, GA4 event tags (gaawe), and container version publish were applied per the configured GTM event contract."}
              </p>
            </CardContent>
          </Card>

          <div className="flex gap-4">
            <Button asChild variant="outline">
              <Link to={`/deploy`}>
                <ArrowLeft className="mr-2 h-4 w-4" />
                Back to Deploy
              </Link>
            </Button>
            <Button onClick={() => navigate("/deploy")}>
              <RefreshCw className="mr-2 h-4 w-4" />
              Create New Deploy
            </Button>
          </div>
        </div>
      );
    }

    // Get data elements and rules count from either poll data or implementation status
    const dataElementsCount = pollData?.data_elements_count ?? implementationStatus?.results?.data_elements_count ?? 0;
    const rulesCount = pollData?.rules_count ?? implementationStatus?.results?.rules_count ?? 0;


    const minifiedScriptUrl = pollData?.meta?.script_sources?.[0]?.minified ?? embedCode ?? pollData?.head_tag_scripts?.development;

    // Only generate the script tag if a URL is available
    if (!minifiedScriptUrl) {
      if (isAepWebSdkImplementation) {
        const schemaStep = implementationStatus?.steps?.find(
          (s: ImplementationStep) => String(s?.id ?? "").toLowerCase() === "schema"
        );
        const datasetStep = implementationStatus?.steps?.find(
          (s: ImplementationStep) => String(s?.id ?? "").toLowerCase() === "dataset"
        );
        const schemaTitle = (schemaStep as any)?.result?.schema_title as string | undefined;
        const datasetName = (datasetStep as any)?.result?.dataset_name as string | undefined;

        if (!aepProceedToDatastream) {
          return (
            <div className="flex flex-col items-center justify-center space-y-8 py-12">
              <div className="flex flex-col items-center text-center space-y-3">
                <CheckCircle className="h-16 w-16 text-green-500" />
                <h2 className="text-2xl font-semibold text-green-600">
                  AEP Deploy Configured
                </h2>
                <p className="text-gray-600 max-w-2xl">
                  Please configure datastreams manually in Adobe Experience Platform, then proceed to the next step to record your Dev/Staging/Prod datastream values here.
                </p>
              </div>

              <Card className="w-full max-w-3xl">
                <CardHeader>
                  <CardTitle className="text-xl">Steps to Create Datastrem</CardTitle>
                  <CardDescription>
                    In AEP, create/verify datastreams for each environment and ensure they map to the Web Event dataset.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-gray-700">
                  <ul className="list-disc pl-5 space-y-1 text-sm">
                    <li>Login to Adobe Experience Platform (AEP).</li>
                    <li>Go to <span className="font-medium">Data Collection</span>.</li>
                    <li>Open <span className="font-medium">Datastreams</span>.</li>
                    <li>Click <span className="font-medium">New datastream</span>.</li>
                  </ul>
                </CardContent>
              </Card>

              <div className="flex gap-3">
                <Button onClick={() => setAepProceedToDatastream(true)}>
                  Proceed to next step
                </Button>
                <Button asChild variant="outline">
                  <Link to={`/deploy`}>
                    <ArrowLeft className="mr-2 h-4 w-4" />
                    Back to Deploy
                  </Link>
                </Button>
              </div>
            </div>
          );
        }

        const canSubmit =
          aepDatastreamDev.trim() &&
          aepDatastreamStaging.trim() &&
          aepDatastreamProd.trim();

        const handleContinueToLaunchConfiguration = () => {
          sessionStorage.setItem("aep_datastream_dev", aepDatastreamDev.trim());
          sessionStorage.setItem("aep_datastream_staging", aepDatastreamStaging.trim());
          sessionStorage.setItem("aep_datastream_prod", aepDatastreamProd.trim());
          toast({
            title: "Datastreams Saved",
            description: "Dev/Staging/Prod datastream values saved for this project.",
          });
        };

        return (
          <div className="flex flex-col items-center justify-center space-y-8 py-12">
            <div className="flex flex-col items-center text-center space-y-3">
              <CheckCircle className="h-16 w-16 text-green-500" />
              <h2 className="text-2xl font-semibold text-green-600">
                Web Event Schema & Web Event Dataset created
              </h2>
              <p className="text-gray-600 max-w-2xl">
                {schemaTitle || datasetName
                  ? "Confirm the created resources and enter the datastreams to be used for each environment."
                  : "Please enter the datastreams to be used for each environment."}
              </p>
            </div>

            <Card className="w-full max-w-3xl">
              <CardHeader>
                <CardTitle className="text-xl">Datastream Configuration</CardTitle>
                <CardDescription>
                  Required for the next steps of AEP implementation.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {schemaTitle ? (
                  <div className="text-sm text-muted-foreground">
                    <span className="font-medium text-gray-700">Schema</span>: {schemaTitle}
                  </div>
                ) : null}
                {datasetName ? (
                  <div className="text-sm text-muted-foreground">
                    <span className="font-medium text-gray-700">Dataset</span>: {datasetName}
                  </div>
                ) : null}
                <div className="space-y-2">
                  <Label htmlFor="aepDsDev">Dev Datastream Suite</Label>
                  <Input
                    id="aepDsDev"
                    value={aepDatastreamDev}
                    onChange={(e) => setAepDatastreamDev(e.target.value)}
                    placeholder="Enter Dev datastream"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="aepDsStaging">Staging Datastream Suite</Label>
                  <Input
                    id="aepDsStaging"
                    value={aepDatastreamStaging}
                    onChange={(e) => setAepDatastreamStaging(e.target.value)}
                    placeholder="Enter Staging datastream"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="aepDsProd">Prod Datastream Suite</Label>
                  <Input
                    id="aepDsProd"
                    value={aepDatastreamProd}
                    onChange={(e) => setAepDatastreamProd(e.target.value)}
                    placeholder="Enter Prod datastream"
                  />
                </div>

                <div className="flex gap-3 pt-2">
                  <Button onClick={handleContinueToLaunchConfiguration} disabled={!canSubmit}>
                    Continue to Launch Configuration
                  </Button>
                  <Button asChild variant="outline">
                    <Link to={`/deploy`}>
                      <ArrowLeft className="mr-2 h-4 w-4" />
                      Back to Deploy
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>
        );
      }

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
            <Link to={`/deploy`}>
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Deploy
            </Link>
          </Button>
        </div>
      );
    }

    const baseScriptTag = `<script src="${minifiedScriptUrl}"></script>`;

    const scriptWithAsync = true // loadLibraryAsync
      ? `<script src="${minifiedScriptUrl}" async></script>`
      : baseScriptTag;

    return (
      <div className="flex flex-col items-center justify-center space-y-8 py-12">
        {/* Success Header */}
        <div className="flex flex-col items-center text-center space-y-4">
          <CheckCircle className="h-16 w-16 text-green-500" />
          <h2 className="text-2xl font-semibold text-green-500">
            Deployed Successfully Deployed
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
            </div>

            {/* Load Library Asynchronously Toggle */}        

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
                <a
                  href="https://chrome.google.com/webstore/detail/adobe-experience-cloud-deb/ocdmogmohccmeicdhlhhgepeaijenapj"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-600 hover:underline text-sm font-medium"
                >
                  • Chrome Extension
                </a>
                <a
                  href="https://addons.mozilla.org/en-US/firefox/addon/adobe-experience-platform-dbg/"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-600 hover:underline text-sm font-medium"
                >
                  • Firefox Extension
                </a>
              </div>
            </div>
          </CardContent>
        </Card>


        {/* Action Buttons */}
        <div className="flex gap-4">
          <Button asChild variant="outline">
            <Link to={`/deploy`}>
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Deploy
            </Link>
          </Button>
          <Button onClick={() => navigate("/deploy")}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Create New Deploy
          </Button>
        </div>
      </div>
    );
  };

  // Function to render process screen
  const renderProcessScreen = () => {
    const isGtmImplementation =
      typeof implementationId === "string" &&
      implementationId.toLowerCase().startsWith("gtm_impl_");
    const hasServerStepIds = !!implementationStatus?.steps?.some((s: ImplementationStep) =>
      [
        "configure_server_container",
        "ensure_server_client",
        "create_builtin_variable",
        "create_custom_trigger",
        "create_server_ga4_tag",
      ].includes(String(s?.id ?? ""))
    );
    const isServerGtmImplementation =
      isGtmImplementation &&
      (
        String((implementationStatus as any)?.results?.deploy_type ?? "").toLowerCase() === "server" ||
        hasServerStepIds
      );

    const currentStep = status.currentStep ?? 0;
    const totalSteps = status.totalSteps ?? 0;
    const progressPercent = Math.floor(status.progress);
    const completedFromProgress =
      totalSteps > 0
        ? Math.max(
            0,
            Math.min(totalSteps, Math.floor((progressPercent / 100) * totalSteps))
          )
        : 0;
    const completedSteps = Math.max(currentStep, completedFromProgress);

    const gtmStagesFallback = [
      "Authentication Validated",
      "Workspace Verified",
      "Data Layer Variables Created",
      "Triggers Created",
      "Base Google Tag Created",
      "GA4 Event Tags Created",
      "Version Created",
      "Version Published",
    ];
    const gtmStepsFromApi =
      isGtmImplementation &&
      Array.isArray(implementationStatus?.steps) &&
      implementationStatus.steps.length > 0;

    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Deploy Log Data</CardTitle>
            <CardDescription>
              Real-time output from the Deploy configuration process.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-[500px] overflow-y-auto font-mono text-sm bg-gray-50 p-4 rounded-lg">
              {logs.length === 0 ? (
                <p className="text-sm text-gray-500">
                  Waiting for deployment logs...
                </p>
              ) : (
                logs.map((log: Log, index: number) => {
                  let logLevelColor;
                  if (log.level === "ERROR") {
                    logLevelColor = "text-red-600";
                  } else if (log.level === "WARNING") {
                    logLevelColor = "text-yellow-600";
                  } else if (log.level === "SUCCESS") {
                    logLevelColor = "text-green-600";
                  } else {
                    logLevelColor = "text-blue-600";
                  }

                  return (
                    <div key={`${log.timestamp}-${index}`} className="whitespace-pre-wrap">
                      <span className="text-gray-500">
                        [{formatTime(log.timestamp)}]
                      </span>{" "}
                      <span className={`font-semibold ${logLevelColor}`}>
                        {log.level}:
                      </span>{" "}
                      {log.message}
                    </div>
                  );
                })
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Process Status</CardTitle>
            <CardDescription>
              Current progress and outcome of the Deploy process.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-lg font-medium">
                  {status.status === "error"
                    ? "Deploying Failed"
                    : "Deploying in progress..."}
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
              {(() => {
                if (!isGtmImplementation) {
                  return (
                    renderBackendSteps() || (
                  <>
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
                  </>
                    )
                  )
                }
                if (gtmStepsFromApi) return renderBackendSteps()
                if (isServerGtmImplementation) {
                  return (
                    renderBackendSteps() ?? (
                      <p className="text-sm text-gray-500">Waiting for deployment steps...</p>
                    )
                  )
                }
                return gtmStagesFallback.map((label, idx) => {
                  const done = completedSteps >= idx + 1;
                  return (
                    <div key={label} className="flex items-center gap-2">
                      {done ? (
                        <CheckCircle className="h-5 w-5 text-green-500" />
                      ) : (
                        <Clock className="h-5 w-5 text-gray-400" />
                      )}
                      <span>{label}</span>
                    </div>
                  );
                })
              })()}
            </div>

            {error && (
              <Alert variant="error">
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
        <Link to="/deploy" className="hover:opacity-80">
          <ArrowLeft className="h-6 w-6" />
        </Link>
        <h1 className="text-2xl font-semibold">Deploy Process: {id}</h1>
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
              I'm Done, Proceed to Validation
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
