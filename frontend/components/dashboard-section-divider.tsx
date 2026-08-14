interface DashboardSectionDividerProps {
  readonly title: string;
}

export function DashboardSectionDivider({ title }: DashboardSectionDividerProps) {
  return (
    <div className="flex items-center gap-4">
      <div className="h-px flex-1 bg-border" />
      <span className="dashboard-section-label shrink-0">{title}</span>
      <div className="h-px flex-1 bg-border" />
    </div>
  );
}
