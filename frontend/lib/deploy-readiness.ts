import type { ImplementationStep } from "@/lib/api/autotag-api"
import { isStepMocked } from "@/lib/deploy-step-view"

/**
 * Per-area "ready" status indicator (WBS 2.5), derived from the deploy steps.
 *
 * Groups the unified Web SDK deploy steps into user-facing areas (cloud,
 * datastream, Web SDK extension, Web SDK rules, build/publish) and reports
 * whether each is ready and whether it ran simulated (mock). Cloud/datastream
 * flip from simulated to live automatically once the steps run live.
 */

export interface ReadinessArea {
  key: string
  label: string
  ready: boolean
  mock: boolean
}

export interface DeployReadiness {
  areas: ReadinessArea[]
  overallReady: boolean
  allLive: boolean
}

const AREA_DEFS: { key: string; label: string; stepIds: string[] }[] = [
  { key: "cloud", label: "Adobe cloud", stepIds: ["tenant_id", "datatypes", "fieldgroup", "schema", "dataset"] },
  { key: "datastream", label: "Data link", stepIds: ["datastream"] },
  { key: "tags_extension", label: "Web SDK extension", stepIds: ["websdk_extension"] },
  { key: "tags_rules", label: "Web SDK rules", stepIds: ["xdm_data_elements", "websdk_rules"] },
  // library_prepare/revisions/attach only exist on runs after the publish row was
  // split into sub-steps; older runs carry just library_build (absent ids are skipped).
  { key: "publish", label: "Build & publish", stepIds: ["library_prepare", "library_revisions", "library_attach", "library_build"] },
]

export function deployReadiness(steps?: ImplementationStep[] | null): DeployReadiness {
  const byId = new Map((steps ?? []).map((s) => [s.id, s]))

  const areas: ReadinessArea[] = AREA_DEFS.map((def) => {
    const present = def.stepIds.map((id) => byId.get(id)).filter(Boolean) as ImplementationStep[]
    const ready = present.length > 0 && present.every((s) => s.status === "completed")
    const mock = present.some((s) => isStepMocked(s))
    return { key: def.key, label: def.label, ready, mock }
  })

  return {
    areas,
    overallReady: areas.every((a) => a.ready),
    allLive: areas.every((a) => a.ready && !a.mock),
  }
}
