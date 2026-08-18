import { filterOpsJobs, refreshedAgoLabel, type OpsDashboardJob } from "@/lib/ops-dashboard"

function job(group: OpsDashboardJob["group"], band: OpsDashboardJob["band"] = "watch"): OpsDashboardJob {
  return {
    id: `${group}-1`,
    band,
    group,
    tone: "warn",
    status: group,
    title: group,
    meta: "meta",
    progress: null,
    action: "Open",
    action_href: "/audit",
    secondary: null,
    secondary_href: null,
    created_at: null,
    blocking: band === "now",
    requester: "",
  }
}

describe("ops dashboard helpers", () => {
  it("filters jobs by group and restores all", () => {
    const jobs = [job("failed", "now"), job("gaps"), job("never", "later")]
    expect(filterOpsJobs(jobs, "gaps")).toHaveLength(1)
    expect(filterOpsJobs(jobs, "all")).toHaveLength(3)
  })

  it("formats refreshed-ago labels", () => {
    const now = Date.parse("2026-08-17T12:00:00.000Z")
    expect(refreshedAgoLabel("2026-08-17T11:59:50.000Z", now)).toBe("10s ago")
    expect(refreshedAgoLabel("2026-08-17T11:50:00.000Z", now)).toBe("10 min ago")
  })
})
