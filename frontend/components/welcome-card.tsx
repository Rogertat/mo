"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Plus, Activity, TrendingUp, Users } from "lucide-react";
import Link from "next/link";

interface WelcomeCardProps {
  dashboardCounts: {
    total_websites: number;
    total_projects: number;
    total_goals: number;
  };
  onCreateProject?: () => void;
}

export function WelcomeCard({ dashboardCounts, onCreateProject }: WelcomeCardProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-col space-y-2">
        <h2 className="text-2xl font-bold tracking-tight">Welcome to QuantiX</h2>
        <p className="text-muted-foreground">
          Overview of your projects and recent activities. Manage your entire data strategy from one unified dashboard.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="flex items-center space-x-4 rounded-lg border p-4">
          <div className="rounded-full bg-blue-100 p-2">
            <Activity className="h-6 w-6 text-blue-600" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Active Projects</p>
            <h3 className="text-2xl font-bold">{dashboardCounts.total_projects}</h3>
          </div>
        </div>

        <div className="flex items-center space-x-4 rounded-lg border p-4">
          <div className="rounded-full bg-green-100 p-2">
            <TrendingUp className="h-6 w-6 text-green-600" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Goals Tracked</p>
            <h3 className="text-2xl font-bold">{dashboardCounts.total_goals}</h3>
          </div>
        </div>

        <div className="flex items-center space-x-4 rounded-lg border p-4">
          <div className="rounded-full bg-purple-100 p-2">
            <Users className="h-6 w-6 text-purple-600" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Websites</p>
            <h3 className="text-2xl font-bold">{dashboardCounts.total_websites}</h3>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <Button onClick={onCreateProject} className="gap-2">
          <Plus className="h-4 w-4" />
          Create New Project
        </Button>
        <Link href="/xdr">
          <Button variant="outline">
           Design
          </Button>
        </Link>
        <Link href="/auto-tag">
          <Button variant="outline">
            Deploy
          </Button>
        </Link>
        <Link href="/xrapper">
          <Button variant="outline">
            Validate
          </Button>
        </Link>
      </div>

      <div className="rounded-lg bg-muted/50 p-4">
        <h4 className="text-sm font-medium mb-2">Quick Start</h4>
        <p className="text-sm text-muted-foreground">
          Begin by creating a new project, defining your goals, and implementing tracking. 
          Use our automated tools to streamline your analytics implementation process.
        </p>
      </div>
    </div>
  );
} 