"use client"

import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  ChevronRight,
  FileText,
  LayoutGrid,
  ThumbsUp,
  AlertTriangle,
  EyeOff,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import type { WebsiteMenuLabelNode, WebsiteMenuResults } from "@/lib/audit-api"
import { useRegionalTime } from "@/context/regional-time-context"

function scoreChipClass(score: number | null, overallStatus?: string | null): {
  label: string
  bg: string
  text: string
} {
  const status = String(overallStatus ?? "").toUpperCase()
  if (status === "CANCELLED" || status === "CANCELED") {
    return { label: "Cancelled", bg: "bg-[#EF6C00]", text: "text-white" }
  }
  if (status === "FAILED" || status === "ERROR") {
    return { label: "Failed", bg: "bg-[#C62828]", text: "text-white" }
  }
  if (score == null || !Number.isFinite(score)) {
    return { label: status || "—", bg: "bg-[#4B5563]", text: "text-white" }
  }
  if (score >= 90) return { label: "Excellent", bg: "bg-[#198754]", text: "text-white" }
  if (score >= 75) return { label: "Good", bg: "bg-[#2E7D32]", text: "text-white" }
  if (score >= 60) return { label: "Fair", bg: "bg-[#EF6C00]", text: "text-white" }
  if (score >= 40) return { label: "Poor", bg: "bg-[#E65100]", text: "text-white" }
  return { label: "Critical", bg: "bg-[#C62828]", text: "text-white" }
}

function getArcPath(startAngle: number, endAngle: number): string {
  const start = ((startAngle - 180) * Math.PI) / 180
  const end = ((endAngle - 180) * Math.PI) / 180
  const x1 = 120 + 90 * Math.cos(start)
  const y1 = 110 + 90 * Math.sin(start)
  const x2 = 120 + 90 * Math.cos(end)
  const y2 = 110 + 90 * Math.sin(end)
  const large = endAngle - startAngle > 180 ? 1 : 0
  return `M ${x1} ${y1} A 90 90 0 ${large} 1 ${x2} ${y2}`
}

function healthScoreStrokeColor(score: number): string {
  if (score >= 75) return "#198754"
  if (score >= 60) return "#EF6C00"
  return "#C62828"
}

function MenuLabelList({
  nodes,
  depth = 0,
}: Readonly<{ nodes: WebsiteMenuLabelNode[]; depth?: number }>) {
  if (!nodes.length) return null
  return (
    <ul className={cn("space-y-1", depth > 0 && "mt-1 border-l border-[#E5E7EB] pl-3")}>
      {nodes.map((node) => (
        <li key={node.key}>
          <div
            className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm text-[#202124]"
            style={{ paddingLeft: depth === 0 ? undefined : undefined }}
          >
            {node.children?.length ? (
              <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#9CA3AF]" aria-hidden />
            ) : (
              <span className="inline-block w-3.5 shrink-0" aria-hidden />
            )}
            <span className="font-medium">{node.label}</span>
          </div>
          {node.children?.length ? (
            <MenuLabelList nodes={node.children} depth={depth + 1} />
          ) : null}
        </li>
      ))}
    </ul>
  )
}

type AuditWebsiteMenuFirstProps = {
  readonly results: WebsiteMenuResults
  readonly onBack: () => void
}

export function AuditWebsiteMenuFirst({ results, onBack }: AuditWebsiteMenuFirstProps) {
  const { formatDate, formatTime } = useRegionalTime()
  const boxes = results.boxes
  const score = boxes.diagnostic_score
  const chip = scoreChipClass(score, boxes.overall_status)
  const scoreAngle =
    score != null && Number.isFinite(score)
      ? Math.max(0, Math.min(180, (Number(score) / 100) * 180))
      : 0

  const diagnosisRaw = boxes.diagnosis_on
  let diagnosisDateLabel = "—"
  let diagnosisTimeLabel = ""
  if (diagnosisRaw) {
    try {
      diagnosisDateLabel = formatDate(diagnosisRaw)
      diagnosisTimeLabel = formatTime(diagnosisRaw)
    } catch {
      diagnosisDateLabel = String(diagnosisRaw)
    }
  }

  const johariCards = [
    {
      title: "Overview",
      count: boxes.overview,
      icon: LayoutGrid,
      iconBorder: "border-purple-400",
      iconColor: "text-purple-600",
      lines: ["All results in one view—see what's working and what needs fixing."],
    },
    {
      title: "Accurate",
      count: boxes.accurate,
      icon: ThumbsUp,
      iconBorder: "border-green-500",
      iconColor: "text-green-600",
      lines: ["Tagged accurate? → yes", "In digital analytics? → yes"],
    },
    {
      title: "Mistracked",
      count: boxes.mistracked,
      icon: AlertTriangle,
      iconBorder: "border-amber-400",
      iconColor: "text-amber-600",
      lines: ["Tagged accurate? → no", "In digital analytics? → yes"],
    },
    {
      title: "Dark Data",
      count: boxes.dark_data,
      icon: EyeOff,
      iconBorder: "border-slate-400",
      iconColor: "text-slate-600",
      lines: ["Tagged accurate? → no", "In digital analytics? → no"],
    },
    {
      title: "Unutilized",
      count: boxes.unutilized,
      icon: AlertCircle,
      iconBorder: "border-violet-400",
      iconColor: "text-violet-600",
      lines: ["Tagged accurate? → yes", "In digital analytics? → no"],
    },
  ] as const

  return (
    <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
      <Button
        variant="ghost"
        onClick={onBack}
        className="mb-0 h-auto px-0 text-[#5F6368] hover:bg-transparent hover:text-[#202124]"
      >
        <ArrowLeft className="mr-2 h-4 w-4" />
        Back to Dashboard
      </Button>

      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
              Diagnostic
            </h2>
            <p className="mt-1 text-sm text-[#5F6368]">
              {results.home_host || results.audit_url}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="mb-3 flex items-start justify-between gap-2">
              <p className="text-sm font-bold leading-5 text-[#202124]">Diagnostic Score</p>
              <Badge
                className={cn(
                  "shrink-0 rounded-full border-0 px-2.5 py-0.5 text-xs font-medium hover:!bg-inherit",
                  chip.bg,
                  chip.text
                )}
              >
                {chip.label}
              </Badge>
            </div>
            <div className="flex flex-1 items-center justify-center pt-1">
              <svg width="160" height="80" viewBox="0 0 240 120" className="overflow-visible">
                <path
                  d={getArcPath(0, 180)}
                  fill="none"
                  stroke="#E5E7EB"
                  strokeWidth="20"
                  strokeLinecap="round"
                />
                {score != null && Number.isFinite(score) ? (
                  <path
                    d={getArcPath(0, scoreAngle)}
                    fill="none"
                    stroke={healthScoreStrokeColor(Number(score))}
                    strokeWidth="20"
                    strokeLinecap="round"
                  />
                ) : null}
                <text x="120" y="82" textAnchor="middle" className="text-5xl font-bold" fill="#202124">
                  {score != null && Number.isFinite(score) ? score : "--"}
                </text>
                <text x="120" y="102" textAnchor="middle" className="text-base" fill="#5F6368">
                  {score != null && Number.isFinite(score) ? "out of 100" : ""}
                </text>
              </svg>
            </div>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Pages Scanned</span>
              <FileText className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]">
              {boxes.total_pages_scanned}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">pages included</p>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Issues Found</span>
              <AlertCircle className="h-6 w-6 text-[#C62828]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#C62828]">
              {boxes.total_issues_found}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">across scanned pages</p>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Diagnosis On</span>
              <Calendar className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <div className="mt-3 min-w-0 space-y-0.5">
              <p className="text-xl font-extrabold leading-tight text-[#202124]">{diagnosisDateLabel}</p>
              {diagnosisTimeLabel ? (
                <p className="text-base font-semibold leading-tight text-[#202124]">
                  {diagnosisTimeLabel}
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            Issue Summary
          </h2>
          <p className="mt-1 text-sm text-[#5F6368]">
            Overview of Issues by accuracy and impact.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {johariCards.map((card) => {
            const Icon = card.icon
            return (
              <div
                key={card.title}
                className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-left"
              >
                <div className="flex items-start justify-between gap-2">
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 bg-white ${card.iconBorder}`}
                    aria-hidden
                  >
                    <Icon className={`h-4 w-4 ${card.iconColor}`} strokeWidth={2.25} />
                  </div>
                  <div className="text-2xl font-extrabold tabular-nums text-[#202124]">
                    {card.count}
                  </div>
                </div>
                <div className="mt-3 text-sm font-bold text-[#202124]">{card.title}</div>
                <div className="mt-1.5 space-y-0.5 text-xs leading-snug text-[#5F6368]">
                  {card.lines.map((line) => (
                    <div key={line}>{line}</div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="space-y-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            Results by website menu
          </h2>
          <p className="mt-1 text-sm text-[#5F6368]">
            Site sections for this audit. Page URLs are not shown on this view.
          </p>
        </div>
        <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
          {results.labels.length === 0 ? (
            <p className="text-sm text-[#5F6368]">No website menu sections available.</p>
          ) : (
            <MenuLabelList nodes={results.labels} />
          )}
        </div>
      </div>
    </div>
  )
}
