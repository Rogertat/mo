"use client";

import { Activity, TrendingUp, CheckCircle, Upload } from "lucide-react";
import { StatCardValue } from "@/components/stat-card-value";

interface WelcomeCardProps {
  readonly dashboardCounts: {
    readonly total_websites: number;
    readonly total_projects: number;
    readonly total_goals: number;
  };
  readonly deployStatusCount?: number;
  readonly validatedCount?: number;
  readonly deployCount?: number;
  readonly isLoading?: boolean;
  readonly onCreateProject?: () => void;
}

export function WelcomeCard({ dashboardCounts, deployStatusCount = 0, validatedCount = 0, deployCount = 0, isLoading = false, onCreateProject }: WelcomeCardProps) {
  // Ensure dashboardCounts has default values
  const counts = dashboardCounts || { total_projects: 0, total_goals: 0, total_websites: 0 };
  
  // Force render all cards - ensure they're always visible
  const cards = [
    { 
      label: 'Active Projects', 
      value: counts.total_projects, 
      icon: Activity, 
      bgColor: 'bg-blue-100', 
      iconColor: 'text-blue-600' 
    },
    { 
      label: 'Goals Tracked', 
      value: counts.total_goals, 
      icon: TrendingUp, 
      bgColor: 'bg-green-100', 
      iconColor: 'text-green-600' 
    },
    { 
      label: 'Deploys Initiated', 
      value: deployCount ?? 0, 
      icon: Upload, 
      bgColor: 'bg-teal-100', 
      iconColor: 'text-teal-600' 
    },
    { 
      label: 'Validates Performed', 
      value: validatedCount ?? 0, 
      icon: CheckCircle, 
      bgColor: 'bg-purple-100', 
      iconColor: 'text-purple-600' 
    },
  ];

  return (
    <div className="space-y-6 w-full">
      <div className="flex flex-col space-y-2">
        <h2 className="text-2xl font-bold tracking-tight">Welcome to AutoAnalytics</h2>
        <p className="text-muted-foreground">
          Overview of your projects and recent activities. Manage your entire data strategy from one unified dashboard.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 w-full">
        {cards && cards.length > 0 ? (
          cards.map((card, index) => {
            const IconComponent = card.icon;
            return (
              <div 
                key={`card-${index}-${card.label}`}
                className="flex items-center space-x-4 rounded-lg border border-gray-200 p-4 bg-white shadow-md transition-all duration-200 hover:border-primary/40 hover:border-t-[3px] hover:border-t-primary hover:shadow-card-hover hover:-translate-y-0.5"
                data-testid={`metric-card-${card.label.toLowerCase().replace(/\s+/g, '-')}`}
              >
                <div className={`rounded-full ${card.bgColor} p-2 flex-shrink-0`}>
                  <IconComponent className={`h-6 w-6 ${card.iconColor}`} />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-muted-foreground">{card.label}</p>
                  <StatCardValue isLoading={isLoading} value={card.value} className="text-2xl font-bold" />
                </div>
              </div>
            );
          })
        ) : (
          <div className="col-span-full text-center text-muted-foreground p-4">
            No cards to display
          </div>
        )}
      </div>


      {/* <div className="rounded-lg bg-muted/50 p-4">
        <h4 className="text-sm font-medium mb-2">Quick Start</h4>
        <p className="text-sm text-muted-foreground">
          Begin by creating a new project, defining your goals, and implementing tracking. 
          Use our automated tools to streamline your analytics implementation process.
        </p>
      </div> */}
    </div>
  );
} 