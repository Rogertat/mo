"use client"

import { useEffect, useMemo, useState } from "react"
import { useNavigate } from "react-router-dom"
import {
  AlertTriangle,
  Check,
  ChevronDown,
  LayoutDashboard,
} from "lucide-react"

import { fetchOpsDashboard } from "@/lib/api/ops-dashboard-api"
import { getStoredUserFirstName } from "@/lib/dashboard-ui"
import {
  OPS_BANDS,
  OPS_JOB_CHIPS,
  OPS_TONES,
  deltaLabel,
  filterOpsJobs,
  refreshedAgoLabel,
  type OpsDashboardJob,
  type OpsDashboardPayload,
  type OpsJobGroup,
} from "@/lib/ops-dashboard"
import { canRunAudit, getStoredUserRole } from "@/lib/user-roles"
import { WorkspaceLoader } from "@/components/workspace-loader"

const WINDOW_OPTIONS = [
  { days: 7, label: "Last 7 days" },
  { days: 14, label: "Last 14 days" },
  { days: 30, label: "Last 30 days" },
] as const

function HelpTip({ text }: Readonly<{ text: string }>) {
  return (
    <span
      title={text}
      className="inline-flex h-[17px] w-[17px] shrink-0 cursor-help items-center justify-center rounded-full border border-[#D7DCE0] text-[10.5px] font-bold text-[#9AA1A7] hover:border-[#198754] hover:text-[#198754]"
    >
      i
    </span>
  )
}

function JobGlyph({ job }: Readonly<{ job: OpsDashboardJob }>) {
  const glyph =
    job.group === "failed"
      ? "!"
      : job.group === "approvals"
        ? "⚑"
        : job.group === "running"
          ? "◉"
          : job.group === "schedules"
            ? "◷"
            : job.group === "never"
              ? "◇"
              : "◍"
  return <span className="text-[14px] font-bold leading-none">{glyph}</span>
}

export function OpsDashboard() {
  const navigate = useNavigate()
  const firstName = getStoredUserFirstName()
  const canInspect = canRunAudit(getStoredUserRole())
  const [windowDays, setWindowDays] = useState(7)
  const [windowOpen, setWindowOpen] = useState(false)
  const [filter, setFilter] = useState<"all" | OpsJobGroup>("all")
  const [expanded, setExpanded] = useState(false)
  const [payload, setPayload] = useState<OpsDashboardPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadingPct, setLoadingPct] = useState(0)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!loading || payload) return
    setLoadingPct(0)
    const timer = window.setInterval(() => {
      setLoadingPct((current) => {
        if (current >= 92) return current
        return Math.min(92, current + 4 + Math.round(Math.random() * 6))
      })
    }, 350)
    return () => window.clearInterval(timer)
  }, [loading, payload])

  useEffect(() => {
    let cancelled = false
    const run = async () => {
      try {
        const next = await fetchOpsDashboard(windowDays)
        if (cancelled) return
        setPayload(next)
        setError(null)
      } catch (err) {
        if (cancelled) return
        setError(err instanceof Error ? err.message : "Could not load dashboard")
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void run()
    const timer = window.setInterval(() => {
      void run()
    }, 30_000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [windowDays])

  const matching = useMemo(
    () => filterOpsJobs(payload?.jobs ?? [], filter),
    [payload?.jobs, filter]
  )
  const visible = expanded || matching.length <= 5 ? matching : matching.slice(0, 5)
  const bands = OPS_BANDS.map((band) => ({
    ...band,
    rows: visible.filter((job) => job.band === band.key),
  })).filter((band) => band.rows.length > 0)

  const go = (href: string) => {
    if (href) navigate(href)
  }

  const hero = payload?.hero
  const tracking = hero?.tracking_verified
  const delta = deltaLabel(tracking?.delta_pts ?? 0)
  const scanDays = payload?.scan_success.days ?? []
  const maxRun = Math.max(1, ...scanDays.map((day) => day.ok + day.fail))
  const interactions = payload?.key_interactions
  const interactionTotal = Math.max(1, interactions?.required ?? 1)
  const windowLabel =
    WINDOW_OPTIONS.find((item) => item.days === windowDays)?.label ?? "Last 7 days"

  return (
    <div className="min-h-full bg-[#F7F8F8] px-6 py-9 sm:px-11">
      <style>{`@keyframes tmStripe { from { background-position: 0 0; } to { background-position: 28px 0; } }`}</style>
      <div className="mx-auto max-w-[1160px]">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
          <div>
            <div className="mb-1.5 text-[13.5px] text-[#6C757D]">
              Welcome back, <span className="font-semibold text-[#198754]">{firstName}</span>
            </div>
            <h1 className="m-0 text-[33px] font-bold leading-[1.15] tracking-[-0.8px] text-[#202124]">
              What needs you now
            </h1>
            <p className="mt-2 max-w-[660px] text-[14.5px] text-[#6C757D]">
              Health on top, the work queue below. Every row in the queue is a job with one next step.
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <div className="relative">
              <button
                type="button"
                onClick={() => setWindowOpen((open) => !open)}
                className="flex h-10 items-center gap-2 whitespace-nowrap rounded-[9px] border border-[#E8ECEF] bg-white px-4 text-sm font-semibold text-[#3F464C] hover:bg-[#F4F6F5]"
              >
                {windowLabel}
                <ChevronDown className="h-4 w-4" />
              </button>
              {windowOpen ? (
                <div className="absolute right-0 z-20 mt-1 w-40 overflow-hidden rounded-lg border border-[#E8ECEF] bg-white py-1 shadow-sm">
                  {WINDOW_OPTIONS.map((option) => (
                    <button
                      key={option.days}
                      type="button"
                      className={`flex w-full items-center justify-between px-3 py-2 text-left text-sm ${
                        option.days === windowDays ? "bg-[#E9F8EF] font-semibold text-[#198754]" : "text-[#3F464C]"
                      }`}
                      onClick={() => {
                        setWindowDays(option.days)
                        setWindowOpen(false)
                        setLoading(true)
                      }}
                    >
                      {option.label}
                      {option.days === windowDays ? <Check className="h-3.5 w-3.5" /> : null}
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
            {canInspect ? (
              <button
                type="button"
                onClick={() => navigate("/")}
                className="flex h-10 items-center gap-2 whitespace-nowrap rounded-[9px] bg-[#198754] px-[18px] text-sm font-semibold text-white hover:bg-[#12693f]"
              >
                Inspect the site
              </button>
            ) : null}
          </div>
        </div>

        {error ? (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-[#F1D0D3] bg-[#FEF7F8] px-4 py-3 text-sm text-[#DC3545]">
            <span>{error}</span>
            <button
              type="button"
              className="font-semibold underline"
              onClick={() => {
                setLoading(true)
                void fetchOpsDashboard(windowDays)
                  .then((next) => {
                    setPayload(next)
                    setError(null)
                  })
                  .catch((err) => {
                    setError(err instanceof Error ? err.message : "Could not load dashboard")
                  })
                  .finally(() => setLoading(false))
              }}
            >
              Retry
            </button>
          </div>
        ) : null}

        {loading && !payload ? (
          <WorkspaceLoader
            pct={loadingPct}
            title="Loading dashboard"
            subtitle="Pulling health, jobs, and recent scans."
            ariaLabel="Loading dashboard"
          />
        ) : (
          <>
            <div className="mb-3.5 grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-5">
              <div className="rounded-[13px] bg-[#10251A] px-5 py-[18px] text-white">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[11.5px] font-bold uppercase tracking-[0.9px] text-[#8FBBA3]">
                    Tracking verified
                  </div>
                  <span
                    title="Share of your required tracking that a scan has actually seen firing in the browser. Higher is better."
                    className="inline-flex h-[17px] w-[17px] shrink-0 cursor-help items-center justify-center rounded-full border border-white/30 text-[10.5px] font-bold text-[#8FBBA3]"
                  >
                    i
                  </span>
                </div>
                <div className="mt-3 flex items-end gap-2.5">
                  <span className="text-[38px] font-bold leading-none tracking-[-1.4px]">
                    {tracking?.percent ?? 0}
                    <span className="text-xl">%</span>
                  </span>
                  <span className="pb-1.5 text-[12.5px] font-semibold" style={{ color: delta.color }}>
                    {delta.text}
                  </span>
                </div>
                <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/14">
                  <div
                    className="h-full rounded-full bg-[#2EB871]"
                    style={{ width: `${Math.max(0, Math.min(100, tracking?.percent ?? 0))}%` }}
                  />
                </div>
                <div className="mt-2.5 text-xs text-[#A9C7B7]">
                  {tracking?.proven ?? 0} of {tracking?.required ?? 0} tracking requirements proven working
                </div>
              </div>

              <HeroCard
                label="Sites healthy"
                value={String(hero?.sites_healthy.healthy ?? 0)}
                unit={`of ${hero?.sites_healthy.total ?? 0} sites`}
                color="#198754"
                barWidth={`${hero?.sites_healthy.total ? Math.round((100 * (hero.sites_healthy.healthy || 0)) / hero.sites_healthy.total) : 0}%`}
                sub={`${hero?.sites_healthy.not_recent ?? 0} sites not checked recently`}
                help="Sites whose last scan passed and is recent enough to trust. The rest either failed, drifted, or were never scanned."
              />
              <HeroCard
                label="Jobs open"
                value={String(hero?.jobs_open.total ?? 0)}
                unit={`${hero?.jobs_open.urgent ?? 0} urgent`}
                color="#DC3545"
                barWidth={`${payload?.jobs.length ? Math.round((100 * (hero?.jobs_open.urgent || 0)) / Math.max(1, payload.jobs.length)) : 0}%`}
                sub={`Typical job is ${hero?.jobs_open.typical_age_hours ?? 0}h old · ${hero?.jobs_open.added_today ?? 0} added today`}
                help="Everything in the queue below. Urgent means it blocks tracking from being fixed or verified right now."
              />
              <HeroCard
                label="Longest waiting"
                value={hero?.longest_waiting.label || "0m"}
                unit={`of ${hero?.longest_waiting.sla_hours ?? 24}h target`}
                color="#B26A00"
                barWidth={`${Math.min(100, Math.round((100 * (hero?.longest_waiting.minutes || 0)) / ((hero?.longest_waiting.sla_hours || 24) * 60)))}%`}
                sub={
                  hero?.longest_waiting.title
                    ? `${hero.longest_waiting.title}${hero.longest_waiting.requester ? ` · ${hero.longest_waiting.requester}` : ""}`
                    : "No waiting jobs"
                }
                help="How long the oldest untouched job has been waiting, against your 24-hour response target."
              />
              <HeroCard
                label="Fixes that worked"
                value={String(hero?.fixes_that_worked.percent ?? 0)}
                unit="% last window"
                color="#2A3289"
                barWidth={`${hero?.fixes_that_worked.percent ?? 0}%`}
                sub={
                  (hero?.fixes_that_worked.applied || 0) > 0
                    ? `${hero?.fixes_that_worked.applied} fixes applied · ${hero?.fixes_that_worked.undone} undone`
                    : "No fixes applied in this window"
                }
                help="Of the fixes applied to your tag setup in this window, the share that were verified firing afterwards. The rest were rolled back."
              />
            </div>

            <div className="mb-6 grid grid-cols-1 gap-3.5 lg:grid-cols-3">
              <div className="rounded-[13px] border border-[#E8ECEF] bg-white px-5 py-[18px]">
                <div className="flex items-baseline justify-between gap-2.5">
                  <div className="flex items-center gap-1.5">
                    <div className="text-[13.5px] font-bold">Scan success</div>
                    <HelpTip text="How dependable the scans themselves have been. Each bar is one day: green ran fine, red failed or stopped. A rising red share usually means bad URLs, timeouts or expired credentials — not a tracking problem." />
                  </div>
                  <div className="text-xs text-[#9AA1A7]">last {windowDays} days</div>
                </div>
                <div className="mt-3.5 flex h-[54px] items-end gap-1">
                  {scanDays.map((day, index) => (
                    <div key={`day-${index}`} className="flex h-full flex-1 flex-col justify-end gap-0.5">
                      <div
                        className="rounded-t-[3px] bg-[#E8636F]"
                        style={{ height: `${Math.round((day.fail / maxRun) * 100)}%` }}
                      />
                      <div
                        className="rounded-b-[3px] bg-[#BFE0CD]"
                        style={{ height: `${Math.round((day.ok / maxRun) * 100)}%` }}
                      />
                    </div>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap gap-x-[18px] gap-y-1.5 text-[12.5px] text-[#6C757D]">
                  <span>
                    {payload?.scan_success.total_runs ?? 0} scans run ·{" "}
                    <span className="font-bold text-[#DC3545]">{payload?.scan_success.failed_runs ?? 0} failed</span>
                  </span>
                  <span>
                    Typical scan takes{" "}
                    <span className="font-bold text-[#202124]">
                      {payload?.scan_success.typical_duration_label || "—"}
                    </span>
                  </span>
                </div>
              </div>

              <div className="rounded-[13px] border border-[#E8ECEF] bg-white px-5 py-[18px]">
                <div className="flex items-baseline justify-between gap-2.5">
                  <div className="flex items-center gap-1.5">
                    <div className="text-[13.5px] font-bold">Key interactions tracked</div>
                    <HelpTip text="Your most important user actions — clicks, form submits, page views. Not tracked: nothing fires. Tracked wrong: fires with bad data. Never fire: tracked but unused for 30 days." />
                  </div>
                  <div className="text-xs text-[#9AA1A7]">{interactions?.required ?? 0} required</div>
                </div>
                <div className="mt-4 flex items-baseline gap-2">
                  <span className="text-[28px] font-bold leading-none tracking-[-1px]">
                    {interactions?.percent_correct ?? 0}
                    <span className="text-base">%</span>
                  </span>
                  <span className="text-[12.5px] text-[#6C757D]">tracked correctly</span>
                </div>
                <div className="mt-3.5 flex h-2.5 gap-0.5">
                  <div
                    className="rounded-[3px] bg-[#198754]"
                    style={{ flex: Math.max(1, interactions?.accurate ?? 0) }}
                  />
                  <div
                    className="rounded-[3px] bg-[#DC3545]"
                    style={{ flex: Math.max(interactions?.untracked ? interactions.untracked : 0, 0.0001) }}
                  />
                  <div
                    className="rounded-[3px] bg-[#F59E0B]"
                    style={{ flex: Math.max(interactions?.mistracked ? interactions.mistracked : 0, 0.0001) }}
                  />
                  <div
                    className="rounded-[3px] bg-[#C3C9CD]"
                    style={{ flex: Math.max(interactions?.unused ? interactions.unused : 0, 0.0001) }}
                  />
                </div>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-[12.5px] text-[#6C757D]">
                  <span>
                    <span className="font-bold text-[#DC3545]">{interactions?.untracked ?? 0}</span> not tracked
                  </span>
                  <span>
                    <span className="font-bold text-[#B26A00]">{interactions?.mistracked ?? 0}</span> tracked wrong
                  </span>
                  <span>
                    <span className="font-bold">{interactions?.unused ?? 0}</span> never fire
                  </span>
                </div>
                <span className="sr-only">Distribution over {interactionTotal} required interactions</span>
              </div>

              <div className="rounded-[13px] border border-[#E8ECEF] bg-white px-5 py-[18px]">
                <div className="flex items-baseline justify-between gap-2.5">
                  <div className="flex items-center gap-1.5">
                    <div className="text-[13.5px] font-bold">Platform connections</div>
                    <HelpTip text="GTM, Adobe Launch and AEP accounts linked to TrueMeasure. A broken connection stops fixes from being applied and stops verification." />
                  </div>
                  <div className="text-xs font-semibold text-[#DC3545]">
                    {payload?.platforms_healthy ?? 0} of {payload?.platforms.length ?? 0} healthy
                  </div>
                </div>
                <div className="mt-3 flex flex-col gap-2">
                  {(payload?.platforms ?? []).map((platform) => {
                    const ok = platform.tone === "ok"
                    return (
                      <div
                        key={platform.key}
                        className="flex items-center gap-2.5 rounded-[9px] border border-[#F1F3F4] bg-[#FCFDFD] px-2.5 py-2"
                      >
                        <span
                          className="h-2 w-2 shrink-0 rounded-full"
                          style={{ background: ok ? "#198754" : "#DC3545" }}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="text-[13px] font-semibold">{platform.short}</div>
                          <div className="text-[11.5px] text-[#7A8288]">{platform.state}</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => go(platform.href)}
                          className="h-7 whitespace-nowrap rounded-[7px] border px-2.5 text-[12.5px] font-semibold"
                          style={{
                            background: ok ? "#fff" : "#DC3545",
                            color: ok ? "#3F464C" : "#fff",
                            borderColor: ok ? "#E8ECEF" : "#DC3545",
                          }}
                        >
                          {platform.action}
                        </button>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>

            <div className="overflow-hidden rounded-[14px] border border-[#E8ECEF] bg-white shadow-[0_1px_2px_rgba(16,24,40,.04)]">
              <div className="flex flex-wrap items-center justify-between gap-x-2.5 gap-y-3 border-b border-[#E8ECEF] px-[22px] py-[18px]">
                <div>
                  <div className="flex items-center gap-2.5">
                    <AlertTriangle className="h-[17px] w-[17px] text-[#F59E0B]" />
                    <span className="text-base font-bold">Jobs that need you</span>
                    <span className="text-[13px] text-[#7A8288]">{matching.length} open</span>
                  </div>
                  <div className="mt-1.5 max-w-[620px] text-[13.5px] text-[#6C757D]">
                    Running inspects, tracking gaps, approvals, retries, and disconnected platforms.
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {OPS_JOB_CHIPS.map((chip) => {
                    const on = filter === chip.key
                    const count =
                      chip.key === "all"
                        ? payload?.job_counts.all ?? 0
                        : payload?.job_counts[chip.key] ?? 0
                    return (
                      <button
                        key={chip.key}
                        type="button"
                        onClick={() => {
                          setFilter(on ? "all" : chip.key)
                          setExpanded(false)
                        }}
                        className="min-h-8 whitespace-nowrap rounded-full border px-3.5 text-[12.5px] font-semibold"
                        style={{
                          background: on ? "#198754" : "#fff",
                          color: on ? "#fff" : "#3F464C",
                          borderColor: on ? "#198754" : "#E8ECEF",
                        }}
                      >
                        {chip.label} · {count}
                      </button>
                    )
                  })}
                </div>
              </div>

              {bands.length === 0 ? (
                <div className="flex items-center gap-3 px-[22px] py-10 text-sm text-[#6C757D]">
                  <LayoutDashboard className="h-4 w-4 text-[#198754]" />
                  Nothing needs you right now. Latest scans are healthy.
                </div>
              ) : (
                bands.map((band) => (
                  <div key={band.key}>
                    <div
                      className="flex items-center gap-2.5 border-b border-[#F1F3F4] px-[22px] py-2.5"
                      style={{ background: band.headBg }}
                    >
                      <span
                        className="text-[11.5px] font-bold uppercase tracking-[0.8px]"
                        style={{ color: band.accent }}
                      >
                        {band.title}
                      </span>
                      <span className="text-xs text-[#7A8288]">{band.note}</span>
                    </div>
                    {band.rows.map((job) => {
                      const tone = OPS_TONES[job.tone]
                      return (
                        <div
                          key={job.id}
                          className="flex items-center gap-4 border-b border-[#F1F3F4] bg-white px-[22px] py-[18px] hover:bg-[#FAFBFB]"
                        >
                          <div
                            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px]"
                            style={{ background: tone.iconBg, color: tone.accent }}
                          >
                            <JobGlyph job={job} />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2.5">
                              <span className="text-[14.5px] font-semibold">{job.title}</span>
                              <span
                                className="rounded-md px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.3px]"
                                style={{ background: tone.iconBg, color: tone.accent }}
                              >
                                {job.status}
                              </span>
                            </div>
                            <div className="mt-1 text-[13px] text-[#6C757D]">{job.meta}</div>
                            {job.progress != null ? (
                              <div className="mt-2 flex max-w-[400px] items-center gap-2.5">
                                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#EDEFEF]">
                                  <div
                                    className="h-full rounded-full"
                                    style={{
                                      width: `${job.progress}%`,
                                      background:
                                        "repeating-linear-gradient(115deg, #2A3289 0 10px, #3D46A8 10px 20px)",
                                      backgroundSize: "28px 100%",
                                      animation: "tmStripe 1.1s linear infinite",
                                    }}
                                  />
                                </div>
                                <span className="min-w-[34px] text-[12.5px] font-semibold text-[#2A3289]">
                                  {job.progress}%
                                </span>
                              </div>
                            ) : null}
                          </div>
                          <div className="flex shrink-0 items-center gap-2">
                            {job.secondary ? (
                              <button
                                type="button"
                                onClick={() => go(job.secondary_href || job.action_href)}
                                className="h-[34px] whitespace-nowrap rounded-lg border border-[#E8ECEF] bg-white px-3 text-[13px] font-semibold text-[#3F464C] hover:bg-[#F4F6F5]"
                              >
                                {job.secondary}
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => go(job.action_href)}
                              className="h-[34px] whitespace-nowrap rounded-lg border px-[15px] text-[13px] font-semibold"
                              style={{
                                background: tone.solid ? tone.accent : "#fff",
                                color: tone.solid ? "#fff" : "#198754",
                                borderColor: tone.solid ? tone.accent : "#BFE0CD",
                              }}
                            >
                              {job.action}
                            </button>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                ))
              )}

              {matching.length > 5 ? (
                <div className="border-b border-[#F1F3F4] bg-white px-[22px] py-3 text-center">
                  <button
                    type="button"
                    onClick={() => setExpanded((value) => !value)}
                    className="h-[34px] rounded-lg border border-[#E8ECEF] bg-white px-4 text-[13px] font-semibold text-[#3F464C] hover:bg-[#F4F6F5]"
                  >
                    {expanded ? "Show top 5 only" : `Show all ${matching.length} jobs`}
                  </button>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center justify-between gap-2 bg-[#FAFBFB] px-[22px] py-3.5">
                <div className="text-[13px] text-[#7A8288]">
                  {hero?.jobs_open.urgent ?? 0} blocking · {payload?.job_counts.running ?? 0} running ·{" "}
                  {payload?.job_counts.all ?? 0} open in total · refreshed{" "}
                  {payload?.refreshed_at ? refreshedAgoLabel(payload.refreshed_at) : "just now"}
                </div>
                <div className="flex items-center gap-4">
                  {payload?.next_scheduled ? (
                    <span className="text-[13px] text-[#7A8288]">
                      Next scheduled inspect:{" "}
                      <span className="font-semibold text-[#202124]">{payload.next_scheduled.title}</span>
                    </span>
                  ) : (
                    <span className="text-[13px] text-[#7A8288]">No upcoming scheduled inspect</span>
                  )}
                  <button
                    type="button"
                    onClick={() => navigate("/schedule")}
                    className="text-[13.5px] font-semibold text-[#198754]"
                  >
                    Schedule
                  </button>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function HeroCard({
  label,
  value,
  unit,
  color,
  barWidth,
  sub,
  help,
}: Readonly<{
  label: string
  value: string
  unit: string
  color: string
  barWidth: string
  sub: string
  help: string
}>) {
  return (
    <div className="rounded-[13px] border border-[#E8ECEF] bg-white px-5 py-[18px] shadow-[0_1px_2px_rgba(16,24,40,.04)]">
      <div className="flex items-center justify-between gap-2">
        <div className="text-[11.5px] font-bold uppercase tracking-[0.9px] text-[#7A8288]">{label}</div>
        <HelpTip text={help} />
      </div>
      <div className="mt-3 flex items-end gap-2">
        <span className="text-[38px] font-bold leading-none tracking-[-1.4px]" style={{ color }}>
          {value}
        </span>
        <span className="pb-1.5 text-[13px] text-[#9AA1A7]">{unit}</span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[#EDEFEF]">
        <div className="h-full rounded-full" style={{ width: barWidth, background: color }} />
      </div>
      <div className="mt-2.5 text-xs text-[#6C757D]">{sub}</div>
    </div>
  )
}
