"use client";

import { Activity, TrendingUp, Upload, CheckCircle } from "lucide-react";
import { StatCardValue } from "@/components/stat-card-value";

interface WelcomeCardProps {
  readonly dashboardCounts: {
    readonly total_websites: number;
    readonly total_projects: number;
    readonly total_goals: number;
  };
  readonly deployCount?: number;
  readonly validatedCount?: number;
  readonly isLoading?: boolean;
}

export function WelcomeCard({
  dashboardCounts,
  deployCount = 0,
  validatedCount = 0,
  isLoading = false,
}: WelcomeCardProps) {
  const counts = dashboardCounts || { total_projects: 0, total_goals: 0, total_websites: 0 };

  const cards = [
    {
      label: "Active Websites",
      value: counts.total_projects,
      icon: Activity,
      iconBg: "bg-[#EEF3FF]",
      iconColor: "text-[#4F7FFF]",
    },
    {
      label: "Goals Tracked",
      value: counts.total_goals,
      icon: TrendingUp,
      iconBg: "bg-[#E9F8EF]",
      iconColor: "text-primary",
    },
    {
      label: "Deploys Initiated",
      value: deployCount ?? 0,
      icon: Upload,
      iconBg: "bg-[#E9F8EF]",
      iconColor: "text-primary",
    },
    {
      label: "Validates Performed",
      value: validatedCount ?? 0,
      icon: CheckCircle,
      iconBg: "bg-[#EEF3FF]",
      iconColor: "text-[#4F7FFF]",
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="dashboard-card p-6 transition-shadow hover:shadow-card-hover"
            data-testid={`metric-card-${card.label.toLowerCase().replace(/\s+/g, "-")}`}
          >
            <div className={`mb-4 inline-flex rounded-lg p-2.5 ${card.iconBg}`}>
              <Icon className={`h-5 w-5 ${card.iconColor}`} strokeWidth={1.5} />
            </div>
            <p className="text-[13px] font-medium text-gray-500">{card.label}</p>
            <StatCardValue
              isLoading={isLoading}
              value={card.value}
              className="mt-1 text-[32px] font-bold leading-tight text-[#202124]"
            />
          </div>
        );
      })}
    </div>
  );
}
