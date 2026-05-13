"use client";

import { useEffect, useState } from "react";
import { getProjectById } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { useParams, useNavigate } from "react-router-dom";
import { AutoTagConfigureForm } from "@/components/auto-tag-configure-form";

/**
 * Standalone configure route — uses the same wizard as the deploy dashboard modal
 * (GTM: OAuth + split steps; no legacy combined Step 1/2 form).
 */
export default function AutoTagConfigurePage() {
  const params = useParams();
  const projectId = Number.parseInt(params.id as string, 10);
  const navigate = useNavigate();
  const [projectName, setProjectName] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        setLoading(true);
        setError(null);
        const project = await getProjectById(projectId);
        if (cancelled) return;
        if (!project) {
          setError("Project not found.");
          setProjectName(null);
        } else {
          setProjectName(project.name);
        }
      } catch {
        if (!cancelled) {
          setError("Failed to load project details.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  if (loading) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <p>Loading project configuration...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex flex-col items-center justify-center gap-4">
        <p className="text-red-500">{error}</p>
        <Link to="/deploy">
          <Button variant="outline" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Deploy Dashboard
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <Link to="/deploy">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Deploy Dashboard
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">
          Buy Product Pack Conqure{projectName ? `: ${projectName}` : ""}
        </h2>
      </div>

      <AutoTagConfigureForm
        projectId={projectId}
        onClose={() => navigate("/deploy")}
      />
    </div>
  );
}
