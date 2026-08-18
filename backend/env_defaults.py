"""
Fallback values when environment variables are unset or blank.

Load order: os.environ first; if missing/empty, use the built-in defaults below.
Prefer setting real secrets in `.env` in production rather than relying on code defaults.
"""

from __future__ import annotations

import os
from typing import Optional


def _first_non_blank(*values: Optional[str]) -> str:
    for v in values:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            return s
    return ""


# --- Built-in defaults (mirror typical demo / internal deployment) ---
_DEFAULT_AEP_SANDBOX_NAME = "xerago3"
_DEFAULT_AEP_MODE = "auto"
_VALID_AEP_MODES = ("auto", "mock", "live")
_DEFAULT_TAGS_MODE = "live"
_VALID_TAGS_MODES = ("live",)
_DEFAULT_SMTP_HOST = "xmail.xerago.com"
_DEFAULT_SMTP_PORT = 465
_DEFAULT_SMTP_USERNAME = "xeragotruemeasure@xerago.com"
_DEFAULT_FROM_EMAIL = "xeragotruemeasure@xerago.com"
_DEFAULT_FROM_NAME = "TrueMeasure Team"
_DEFAULT_APPLICATION_URL = "https://truemeasuredemo.xerago.com"


def env_aep_sandbox_name() -> str:
    return _first_non_blank(os.getenv("AEP_SANDBOX_NAME"), _DEFAULT_AEP_SANDBOX_NAME)


def env_aep_mode() -> str:
    """AEP client mode: 'auto' | 'mock' | 'live' (default 'auto').

    'auto' lets the read-only preflight decide live vs mock. An unrecognised
    value falls back to 'auto' so a typo can never silently force live calls.
    """
    value = _first_non_blank(os.getenv("AEP_MODE"), _DEFAULT_AEP_MODE).lower()
    return value if value in _VALID_AEP_MODES else _DEFAULT_AEP_MODE


def env_tags_mode() -> str:
    """Tags (Reactor) sub-flow mode — always ``live`` (real Reactor writes).

    ``MockTagsClient`` remains available for unit tests only; production deploy/heal
    paths always use ``RealTagsClient``. Use a designated test property — never deploy
    to production client Launch properties.
    """
    value = _first_non_blank(os.getenv("TAGS_MODE"), _DEFAULT_TAGS_MODE).lower()
    return value if value in _VALID_TAGS_MODES else _DEFAULT_TAGS_MODE


def env_adobe_heal_legacy_contract_publish_enabled() -> bool:
    """Compatibility escape hatch; default-off and recorded in each manifest."""
    value = _first_non_blank(
        os.getenv("ADOBE_HEAL_ALLOW_LEGACY_CONTRACT_PUBLISH"),
        "false",
    ).lower()
    return value in {"1", "true", "yes", "on"}


def env_approval_enabled() -> bool:
    """Whether the manager-approval gate is active for heal/rollback (default OFF).

    Set ``APPROVAL_ENABLED=true`` in ``backend/.env`` (or the process env) to
    require the deploy-request queue. When unset/false, editors execute
    heal/rollback immediately. Connect/configure stay admin-gated either way.
    """
    value = _first_non_blank(os.getenv("APPROVAL_ENABLED"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_deploy_notifications_enabled() -> bool:
    """Whether deploy-request approval emails actually send (default OFF).

    Default-off so the feature ships dark: real SMTP delivery requires an explicit
    opt-in (``DEPLOY_EMAIL_NOTIFICATIONS=true``). Off, the notifier no-ops (the
    template still builds and is testable), so no mail is sent in dev / unattended
    runs / until ops enables it.
    """
    value = _first_non_blank(os.getenv("DEPLOY_EMAIL_NOTIFICATIONS"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_scheduled_recheck_enabled() -> bool:
    """Whether the scheduled post-deploy re-check actually runs (default OFF).

    Default-off so the Celery task ships dark: even if a worker/beat is started,
    it no-ops until ``SCHEDULED_RECHECK_ENABLED=true``. Prevents an unattended run
    from firing live scans (no designated test URL yet).
    """
    value = _first_non_blank(os.getenv("SCHEDULED_RECHECK_ENABLED"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_aep_tenant() -> str:
    """XDM tenant namespace for the heal correlation field (default ``_aeppsemea``).

    The heal stamps ``xdm._{tenant}.healCorrelationId`` into deployed data elements and the
    runtime proof matches the same path. ``_aeppsemea`` is the demo org's tenant, confirmed
    live 2026-07-04 via ``schemaregistry/stats`` (and visible in the real rule payloads in
    ``docs/aep-live-rule-samples/``). Override with ``AEP_TENANT`` for another org. The value
    is normalized to carry exactly one leading underscore.
    """
    value = _first_non_blank(os.getenv("AEP_TENANT"), "_aeppsemea").strip()
    return "_" + value.lstrip("_") if value.lstrip("_") else "_aeppsemea"


def env_aep_heal_enabled() -> bool:
    """Whether AEP Web SDK heal is routed through the generic resolver (default OFF).

    Default-off so AEP heal ships dark: with the flag unset the generic resolver
    still raises AEPNotSupported (existing behavior) and the orchestrator reports the
    AEP platform as unsupported. Set ``AEP_HEAL_ENABLED=true`` to let AEP rows flow
    through ``resolve_heal_actions`` and emit real ``aep_rule`` actions. Live Reactor
    writes also require a throwaway test property — this flag only enables
    resolution/planning, never a live write on its own.
    """
    value = _first_non_blank(os.getenv("AEP_HEAL_ENABLED"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_adobe_heal_post_reaudit_enabled() -> bool:
    """Whether Adobe Launch heal runs post-deploy verification (runtime proof / re-audit hooks).

    Default OFF so heal completes after Launch publish without an automatic follow-up audit.
    Set ``ADOBE_HEAL_POST_REAUDIT_ENABLED=true`` to re-enable backend auto_verify after deploy.
    """
    value = _first_non_blank(os.getenv("ADOBE_HEAL_POST_REAUDIT_ENABLED"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_aep_heal_recheck_enabled() -> bool:
    """Whether the scheduled re-check runs the AEP Web SDK heal runtime-proof (default OFF).

    Separate from ``SCHEDULED_RECHECK_ENABLED`` so the (headless-browser) AEP proof stays
    independently dark and the Analytics/Launch scan re-check is byte-identical until this is
    explicitly turned on (``AEP_HEAL_RECHECK_ENABLED=true``). The proof is read-only against the
    target site and writes nothing to Adobe.
    """
    value = _first_non_blank(os.getenv("AEP_HEAL_RECHECK_ENABLED"), "false").lower()
    return value in ("1", "true", "yes", "on")


def env_aep_edge_validation_enabled() -> bool:
    """Whether AEP Edge Network responses factor into PASS/FAIL decisions (default ON since 2026-07-02).

    ON: a beacon whose ONLY readable Edge receipts were rejections (HTTP >= 400 or an ``errors``
    array) does not count as proof — the heal runtime-proof downgrades a would-be PASS to
    LOW_CONFIDENCE, and the audit interaction probes stop counting positively-rejected AEP beacons
    as tracked interactions. An unreadable/absent receipt (fire-and-forget sendBeacon /collect)
    NEVER downgrades — see ``services.aep_edge_response`` (the 'unreadable != failure' rule), so
    this can only catch real rejections, never invent a failure. Set
    ``AEP_HEAL_EDGE_VALIDATION=false`` to restore request-only PASS semantics (kill switch).
    """
    value = _first_non_blank(os.getenv("AEP_HEAL_EDGE_VALIDATION"), "true").lower()
    return value in ("1", "true", "yes", "on")


def env_aep_unified_presence_enabled() -> bool:
    """Whether the AEP audit engine adopts the unified 'AEP present' definition (default ON since 2026-07-02).

    ON: the audit engine and quick_scan share ONE presence verdict
    (services.aep_presence.aep_websdk_present) — the alloy global / __alloyNS registry alone counts
    as 'present', else Launch plus a live /ee Edge call. This stops the deep audit reporting 'not
    detected' on real Web SDK sites whose /ee call fires late or that use a custom alloy instance
    name, which quick_scan already detected (the two engines disagreed). Set
    ``AEP_UNIFIED_PRESENCE=false`` to restore the old strict gate (Launch AND alloy AND live /ee)
    as a kill switch.
    """
    value = _first_non_blank(os.getenv("AEP_UNIFIED_PRESENCE"), "true").lower()
    return value in ("1", "true", "yes", "on")


def env_scheduled_recheck_interval_seconds() -> int:
    """How old a request's last re-check may be before it's due again (default 24h)."""
    raw = _first_non_blank(os.getenv("SCHEDULED_RECHECK_INTERVAL_SECONDS"), "86400")
    try:
        return max(60, int(raw))
    except ValueError:
        return 86400


def env_audit_cta_adaptive_wait_enabled() -> bool:
    """Whether Launch/AEP CTA post-click wait early-exits on beacon (default ON).

    Set ``AUDIT_CTA_ADAPTIVE_WAIT=0`` to force the legacy fixed sleep window.
    """
    value = _first_non_blank(os.getenv("AUDIT_CTA_ADAPTIVE_WAIT"), "true").lower()
    return value not in ("0", "false", "off", "no")


def env_audit_attempt_max_secs() -> float:
    """Shared fail-fast wall for CTA/search/form attempts (default 20s).

    Overridable per path via ``AUDIT_CTA_ATTEMPT_MAX_SECS``,
    ``AUDIT_SEARCH_ATTEMPT_MAX_SECS``, or ``AUDIT_FORM_PHASE_ATTEMPT_MAX_SECS``.
    """
    raw = _first_non_blank(os.getenv("AUDIT_ATTEMPT_MAX_SECS"), "20")
    try:
        return max(1.0, float(raw))
    except ValueError:
        return 20.0


def env_application_url() -> str:
    return _first_non_blank(os.getenv("APPLICATION_URL"), _DEFAULT_APPLICATION_URL).rstrip("/")


def env_from_name() -> str:
    return _first_non_blank(os.getenv("FROM_NAME"), _DEFAULT_FROM_NAME)


def _env_truthy(name: str, default: str = "false") -> bool:
    value = _first_non_blank(os.getenv(name), default).lower()
    return value in ("1", "true", "yes", "on")


def env_heal_proof_enabled() -> bool:
    """Master switch for deferred heal runtime proof (Release 5). Default ON."""
    return _env_truthy("HEAL_PROOF_ENABLED", "true")


def env_launch_heal_proof_enabled() -> bool:
    """Per-platform kill switch for Adobe Launch deferred proof. Default ON."""
    return _env_truthy("LAUNCH_HEAL_PROOF_ENABLED", "true")


def env_gtm_heal_proof_enabled() -> bool:
    """Per-platform kill switch for GTM deferred proof. Default OFF."""
    return _env_truthy("GTM_HEAL_PROOF_ENABLED", "false")


def env_aep_heal_proof_enabled() -> bool:
    """Per-platform kill switch for AEP Web SDK deferred proof. Default OFF."""
    return _env_truthy("AEP_HEAL_PROOF_ENABLED", "false")


def env_heal_proof_rollback_on_fail() -> bool:
    """When ON, definitive proof FAIL triggers rollback (Release 5). Default OFF."""
    return _env_truthy("HEAL_PROOF_ROLLBACK_ON_FAIL", "false")


def env_heal_proof_allow_side_effects() -> bool:
    """When ON, form/search/video proof may submit/navigate/play unmuted. Default OFF."""
    return _env_truthy("HEAL_PROOF_ALLOW_SIDE_EFFECTS", "false")


def env_heal_proof_allow_generic_click() -> bool:
    """When ON, click/hover proof may fall back to first visible control. Default OFF."""
    return _env_truthy("HEAL_PROOF_ALLOW_GENERIC_CLICK", "false")


def env_heal_recheck_proof_enabled() -> bool:
    """Master switch for interaction proof during manual/scheduled re-check (Release 6).

    Default OFF — re-check stays presence-only until ``HEAL_RECHECK_PROOF_ENABLED=true``.
    When ON, re-check uses the canonical proof orchestrator when heal proof context exists
    (requires ``HEAL_PROOF_ENABLED`` and the per-platform proof flag, except AEP may also
    use the legacy ``AEP_HEAL_RECHECK_ENABLED`` alias).
    """
    return _env_truthy("HEAL_RECHECK_PROOF_ENABLED", "false")


def env_aep_live_correction_enabled() -> bool:
    """Whether live AEP Tier-2 firing correction may run (Release 7B). Default OFF.

    Release 7A keeps Tier-2 ``correct_firing`` out of live deploys until this flag is
    explicitly enabled after live correction is implemented and verified.
    """
    return _env_truthy("AEP_LIVE_CORRECTION_ENABLED", "false")


def env_audit_deep_durable_orchestration_enabled() -> bool:
    """Phase 4 durable Deep Scan orchestration (Celery/Redis). Default OFF."""
    return _env_truthy("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")


def env_audit_run_deadline_s() -> int:
    """Explicit whole-run deadline seconds (0 = auto-scale in audit_task_config)."""
    raw = _first_non_blank(os.getenv("AUDIT_RUN_DEADLINE_S"), "0")
    try:
        return max(0, int(str(raw).strip()))
    except ValueError:
        return 0


def env_audit_page_workers() -> int:
    """Page worker processes / prefork concurrency for durable scans."""
    return _env_positive_int("AUDIT_PAGE_WORKERS", 2)


def env_audit_orphan_reaper_stale_s() -> int:
    """Stale RUNNING heartbeat threshold for startup reaper."""
    return _env_positive_int("AUDIT_ORPHAN_REAPER_STALE_S", 900)


def env_audit_deep_cdp_discovery_enabled() -> bool:
    """Phase 3 CDP rendered BFS discovery — feature-flagged default ON.

    Explicit ``AUDIT_DEEP_CDP_DISCOVERY=false`` forces the legacy HTTP crawler.
    Actual CDP execution still requires ``AUDIT_BROWSER_ENGINE=nodriver|cdp``.
    """
    return _env_truthy("AUDIT_DEEP_CDP_DISCOVERY", "true")


def _env_positive_int(name: str, default: int) -> int:
    raw = _first_non_blank(os.getenv(name), str(default))
    try:
        return max(1, int(str(raw).strip()))
    except ValueError:
        return max(1, int(default))


def env_audit_deep_cdp_discovery_max_pages() -> int:
    """Default CDP BFS discovery page cap for Deep Scan (default 20,000).

    Aligns with ``AUDIT_MAX_PAGES_PER_RUN``. Explicit UI/schedule
    ``requested_page_target`` (10/25/50/100) still wins when provided — see
    ``core.audit.depth_limits.effective_discovery_max_pages``.
    """
    return _env_positive_int("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", 20000)


def env_audit_max_pages_per_run() -> int:
    """Hard safety cap for pages in one audit run (default 20,000)."""
    return _env_positive_int("AUDIT_MAX_PAGES_PER_RUN", 20000)


def env_audit_deep_sitemap_seed_limit() -> int:
    """Sitemap / seed inventory cap feeding Deep Scan (default 20,000).

    Kept in lockstep with discovery / safety caps so manual, diagnose, and
    scheduled Deep Scans share one inventory ceiling.
    """
    return _env_positive_int("AUDIT_DEEP_SITEMAP_SEED_LIMIT", 20000)


def env_audit_max_concurrent_urls() -> int:
    """In-process Deep/comprehensive audit batch size (default 6)."""
    return _env_positive_int("AUDIT_MAX_CONCURRENT_URLS", 6)


def env_audit_max_concurrent_pages() -> int:
    """In-process shared-browser page semaphore (default 8)."""
    return _env_positive_int("AUDIT_MAX_CONCURRENT_PAGES", 8)


def env_audit_batch_timeout_seconds() -> int:
    """In-process URL batch wait timeout in seconds (default 2400)."""
    return _env_positive_int("AUDIT_BATCH_TIMEOUT_SECONDS", 2400)


def env_audit_page_nav_timeout_s() -> int:
    """Timeout for tab.get / navigation (default 30s)."""
    return _env_positive_int("AUDIT_PAGE_NAV_TIMEOUT_S", 30)


def env_audit_cdp_eval_timeout_s() -> int:
    """Timeout for CDP evaluate / snapshot calls (default 10s)."""
    return _env_positive_int("AUDIT_CDP_EVAL_TIMEOUT_S", 10)


def env_audit_page_total_budget_s() -> int:
    """Hard deadline for one page's full audit execution (default 180s)."""
    return _env_positive_int("AUDIT_PAGE_TOTAL_BUDGET_S", 180)


def env_audit_browser_checkout_timeout_s() -> int:
    """Max wait for a nodriver browser pool slot (default 120s)."""
    return _env_positive_int("AUDIT_BROWSER_CHECKOUT_TIMEOUT_S", 120)


def env_audit_browser_teardown_timeout_s() -> int:
    """Max wait for browser.aclose before force-kill (default 10s)."""
    return _env_positive_int("AUDIT_BROWSER_TEARDOWN_TIMEOUT_S", 10)


def env_audit_discovery_budget_s() -> int:
    """Max wall time for HTTP/sitemap URL discovery crawl (default 900s)."""
    return _env_positive_int("AUDIT_DISCOVERY_BUDGET_S", 900)


def _env_positive_float(name: str, default: float, *, minimum: float = 0.1) -> float:
    raw = _first_non_blank(os.getenv(name), str(default))
    try:
        return max(float(minimum), float(str(raw).strip()))
    except ValueError:
        return max(float(minimum), float(default))


def env_audit_deep_cdp_discovery_budget_s() -> int:
    """Minimum / base floor for CDP BFS discovery wall time (default 900s).

    Actual run budget is the ideal scaled time
    (``base + pages × avg × url_factor``), floored at this value. An optional
    ``AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S`` can still truncate; by default the
    max is sized to the discovery page cap so ideal time is not cut short.
    """
    return _env_positive_int("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", 900)


def env_audit_deep_cdp_discovery_budget_base_s() -> int:
    """Fixed overhead before per-page average (browser, seeds, warm-up)."""
    return _env_positive_int("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", 300)


def env_audit_deep_cdp_discovery_avg_s_per_page() -> float:
    """Average CDP BFS seconds per discovered page (default 1.5s)."""
    return _env_positive_float(
        "AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", 1.5, minimum=0.1
    )


def env_audit_deep_cdp_discovery_budget_max_s() -> int:
    """Optional absolute ceiling for scaled CDP discovery budget.

    Default is the ideal budget for the discovery page cap
    (``base + max_pages × avg``, e.g. ~30300s). Used for health/docs; the
    scaler prefers each run's ideal time unless this env is set to throttle.
    """
    base_s = int(env_audit_deep_cdp_discovery_budget_base_s())
    avg_s = float(env_audit_deep_cdp_discovery_avg_s_per_page())
    try:
        max_pages = int(env_audit_deep_cdp_discovery_max_pages())
    except Exception:
        max_pages = 20000
    default_max = max(7200, int(round(base_s + max_pages * avg_s)))
    return _env_positive_int("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", default_max)


def _discovery_budget_max_explicit() -> Optional[int]:
    """Return operator MAX only when the env var is explicitly set."""
    raw = (os.getenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S") or "").strip()
    if not raw:
        return None
    try:
        return max(1, int(raw))
    except ValueError:
        return None


def _discovery_url_budget_factor(entry_url: Optional[str]) -> float:
    """Mild multiplier from URL shape (deeper paths / query → slightly slower)."""
    from urllib.parse import urlparse

    raw = str(entry_url or "").strip()
    if not raw:
        return 1.0
    try:
        parsed = urlparse(raw)
    except Exception:
        return 1.0
    path_depth = len([part for part in (parsed.path or "").split("/") if part])
    query_n = len([part for part in (parsed.query or "").split("&") if part])
    factor = 1.0 + 0.05 * max(0, path_depth - 1) + 0.02 * min(query_n, 5)
    return min(1.35, max(1.0, factor))


def scaled_deep_cdp_discovery_budget_s(
    *,
    requested_page_target: Optional[int] = None,
    estimated_pages: Optional[int] = None,
    entry_url: Optional[str] = None,
) -> int:
    """Scale discovery budget to ideal time: base + pages × avg × url_factor.

    ``pages`` is the best available size hint: max(requested_page_target,
    estimated_pages from sitemap/inventory seeds).

    - Floor: ``AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S`` (default 900)
    - Ideal: used as the run budget (still exits early when frontier empties)
    - Max: only applied when ``AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S`` is set;
      otherwise ideal wins (e.g. 10k pages → ~15300s, not 7200)
    """
    floor_s = int(env_audit_deep_cdp_discovery_budget_s())
    base_s = int(env_audit_deep_cdp_discovery_budget_base_s())
    avg_s = float(env_audit_deep_cdp_discovery_avg_s_per_page())

    pages = max(
        1,
        int(requested_page_target or 0),
        int(estimated_pages or 0),
    )
    # If neither hint is set, keep the historic flat floor.
    if int(requested_page_target or 0) <= 0 and int(estimated_pages or 0) <= 0:
        return int(floor_s)

    url_factor = _discovery_url_budget_factor(entry_url)
    ideal = int(round(float(base_s) + float(pages) * avg_s * url_factor))
    ideal = max(int(floor_s), ideal)

    explicit_max = _discovery_budget_max_explicit()
    if explicit_max is not None:
        return int(max(floor_s, min(ideal, explicit_max)))
    return int(ideal)


def env_audit_schedule_stuck_audit_seconds() -> int:
    """Scheduled zero-scenario cancel age (default 420s).

    Shorter than discovery on purpose; Deep discovering is phase-skipped.
    """
    return _env_positive_int("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", 420)


def env_audit_defer_max_attempts() -> int:
    """Page/discovery defer-to-end attempts before terminal fail (default 1)."""
    return _env_positive_int("AUDIT_DEFER_MAX_ATTEMPTS", 1)


def env_audit_reachability_budget_s() -> int:
    """Max wall time for discovery reachability probing (default 300s)."""
    return _env_positive_int("AUDIT_REACHABILITY_BUDGET_S", 300)


def env_audit_cdp_beacon_wait_seconds() -> float:
    """Bounded wait for platform beacons after load/consent (default 4s).

    For ~1 minute Page Scan canaries, operators often set ``1`` (with
    ``AUDIT_CDP_MAX_PER_KEY=1`` and ``AUDIT_PAGE_TOTAL_BUDGET_S=55``).
    For CMS / WordPress delayed tags, raise to ``6`` (see cdp_slice README T07).
    """
    return _env_positive_float("AUDIT_CDP_BEACON_WAIT_SECONDS", 4.0, minimum=0.5)


def env_audit_cdp_beacon_miss_seconds() -> float:
    """Early exit when an interaction produces *no* platform traffic.

    Default ``0`` = disabled (wait the full beacon wait). Set e.g. ``0.6`` so
    dead probes do not burn the full ``AUDIT_CDP_BEACON_WAIT_SECONDS``.
    When wrong-kind platform traffic is present, the full wait still applies.
    """
    raw = _first_non_blank(os.getenv("AUDIT_CDP_BEACON_MISS_SECONDS"), "0")
    try:
        return max(0.0, float(str(raw).strip()))
    except ValueError:
        return 0.0


def env_audit_cdp_beacon_grace_seconds() -> float:
    """Post-action grace before draining delayed beacons (default 0.75s)."""
    raw = _first_non_blank(os.getenv("AUDIT_CDP_BEACON_GRACE_SECONDS"), "0.75")
    try:
        return max(0.0, float(str(raw).strip()))
    except ValueError:
        return 0.75


def env_audit_consent_recollect() -> bool:
    """After CMP accept, re-wait (and optionally reload) for page-load beacons."""
    return _env_truthy("AUDIT_CONSENT_RECOLLECT", "true")


def env_audit_page_readiness_max_s() -> float:
    """Bounded SPA/page readiness wait after navigation (default 5s)."""
    return _env_positive_float("AUDIT_PAGE_READINESS_MAX_S", 5.0, minimum=0.5)


def env_audit_consent_dismiss_timeout_s() -> float:
    """Bounded wait for CMP banner dismissal after accept click (default 3s)."""
    return _env_positive_float("AUDIT_CONSENT_DISMISS_TIMEOUT_S", 3.0, minimum=0.2)


def env_audit_discovery_readiness_max_s() -> float:
    """BFS discovery SPA readiness before link extraction (default 5s).

    Replaces a fixed short sleep so client-routed links can appear before enqueue.
    """
    return _env_positive_float("AUDIT_DISCOVERY_READINESS_MAX_S", 5.0, minimum=0.5)


def env_audit_deep_frontier_redis_enabled() -> bool:
    """Redis-backed discovery frontier. Explicit flag wins; else follows durable ORCH."""
    explicit = os.getenv("AUDIT_DEEP_FRONTIER_REDIS")
    if explicit is not None and str(explicit).strip():
        return _env_truthy("AUDIT_DEEP_FRONTIER_REDIS", "false")
    return env_audit_deep_durable_orchestration_enabled()


def env_audit_alloy_hook_enabled() -> bool:
    """Tracking Collector Phase 1: wrap ``window.alloy`` / ``__alloyNS`` call sites.

    Default ON. Set ``AUDIT_ALLOY_HOOK=0`` to disable (network-only AEP proof).
    """
    return _env_truthy("AUDIT_ALLOY_HOOK", "true")


def env_audit_event_collector_enabled() -> bool:
    """Event Collector Phase 2: passive DOM event timeline in evidence windows.

    Default ON. Set ``AUDIT_EVENT_COLLECTOR=0`` to disable.
    """
    return _env_truthy("AUDIT_EVENT_COLLECTOR", "true")


def env_cdp_enabled() -> bool:
    return _env_truthy("CDP_ENABLED", "false")


def env_cdp_shadow_mode() -> bool:
    return _env_truthy("CDP_SHADOW_MODE", "false")


def env_cdp_scan_types_enabled() -> bool:
    """Gate Deep/Page scan routing behind operator opt-in. Tag Scan always routes."""
    return _env_truthy("CDP_SCAN_TYPES_ENABLED", "true")


def env_audit_page_load_reconcile() -> bool:
    """Restamp FAIL page_load to PASS when a page-view beacon exists.

    Default ON. Set ``AUDIT_PAGE_LOAD_RECONCILE=false`` to disable. Does not
    alter wait/miss defaults or non-page_load interaction keys.
    """
    return _env_truthy("AUDIT_PAGE_LOAD_RECONCILE", "true")


def env_audit_strict_interaction_kind() -> bool:
    """Non-page_load rows cannot PASS on a page-view-only hit.

    Default ON. Set ``AUDIT_STRICT_INTERACTION_KIND=false`` to disable.
    Page load is not modified.
    """
    return _env_truthy("AUDIT_STRICT_INTERACTION_KIND", "true")


def env_audit_deep_fast_probes() -> bool:
    """Cap Page/Deep Scan to 1 probe family per key.

    Default ON. Set ``AUDIT_DEEP_FAST_PROBES=false`` to disable. Does not
    rewrite ``AUDIT_RUN_AUDIT_BEACON_WAIT_S`` / miss defaults.
    """
    return _env_truthy("AUDIT_DEEP_FAST_PROBES", "true")


def env_audit_click_every_cta() -> bool:
    """Click every in-scope CTA and stamp its text on the row.

    Default ON. Set ``AUDIT_CLICK_EVERY_CTA=false`` to disable. Overrides
    the fast-probe 1-family click cap when both are on.
    """
    return _env_truthy("AUDIT_CLICK_EVERY_CTA", "true")


def env_audit_run_audit_page_parallel() -> bool:
    """Diagnose Deep Scan runs up to N pages at once inside one /run_audit task.

    Default ON. Set ``AUDIT_RUN_AUDIT_PAGE_PARALLEL=false`` for sequential
    pages. Does not change wait/miss defaults.
    """
    return _env_truthy("AUDIT_RUN_AUDIT_PAGE_PARALLEL", "true")


def env_audit_run_audit_page_parallel_n() -> int:
    """In-flight page cap when ``AUDIT_RUN_AUDIT_PAGE_PARALLEL`` is on.

    Default 5, clamped 1–8.
    """
    raw = _first_non_blank(os.getenv("AUDIT_RUN_AUDIT_PAGE_PARALLEL_N"), "5")
    try:
        value = int(str(raw).strip())
    except ValueError:
        return 5
    return max(1, min(8, value))


def env_audit_run_audit_single_soft_time_limit_s() -> int:
    """Celery soft time limit for single-URL ``/run_audit`` tasks (seconds)."""
    raw = _first_non_blank(os.getenv("AUDIT_RUN_AUDIT_SINGLE_SOFT_TIME_LIMIT_S"), "3600")
    try:
        return max(60, int(str(raw).strip()))
    except ValueError:
        return 3600


def env_audit_run_audit_single_hard_time_limit_s() -> int:
    """Celery hard time limit for single-URL ``/run_audit`` tasks (seconds)."""
    raw = _first_non_blank(os.getenv("AUDIT_RUN_AUDIT_SINGLE_HARD_TIME_LIMIT_S"), "3900")
    try:
        return max(90, int(str(raw).strip()))
    except ValueError:
        return 3900


def env_audit_run_audit_multi_soft_time_limit_s() -> int:
    """Celery soft time limit for multi-URL ``/run_audit`` tasks (seconds)."""
    raw = _first_non_blank(os.getenv("AUDIT_RUN_AUDIT_MULTI_SOFT_TIME_LIMIT_S"), "14400")
    try:
        return max(300, int(str(raw).strip()))
    except ValueError:
        return 14400


def env_audit_run_audit_multi_hard_time_limit_s() -> int:
    """Celery hard time limit for multi-URL ``/run_audit`` tasks (seconds)."""
    raw = _first_non_blank(os.getenv("AUDIT_RUN_AUDIT_MULTI_HARD_TIME_LIMIT_S"), "15300")
    try:
        return max(360, int(str(raw).strip()))
    except ValueError:
        return 15300


def env_audit_run_audit_sweep_orphan_chrome() -> bool:
    """After ``/run_audit`` finishes, kill leftover nodriver ``uc_*`` Chrome roots.

    Default OFF. Set ``AUDIT_RUN_AUDIT_SWEEP_ORPHAN_CHROME=true`` on dev/local
    when orphan headless trees block the solo worker.
    """
    return _env_truthy("AUDIT_RUN_AUDIT_SWEEP_ORPHAN_CHROME", "false")


def env_audit_run_audit_stay_on_page() -> bool:
    """Diagnose clicks do not navigate; pick/restore are timed out.

    Default ON. Set ``AUDIT_RUN_AUDIT_STAY_ON_PAGE=false`` to disable.
    Does not change wait/miss defaults.
    """
    return _env_truthy("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")


def env_cdp_browser_canary_percent() -> int:
    """Phase 10 prep: sticky CDP browser canary percentage (0–100). Default 0.

    No production behaviour changes while this returns 0. Operators raise to
    10 → 50 → 100 during cutover; see docs/v2/CDP_PHASE10_CUTOVER_CHECKLIST.md.
    """
    raw = _first_non_blank(os.getenv("CDP_BROWSER_CANARY_PERCENT"), "0")
    try:
        value = int(str(raw).strip())
    except ValueError:
        return 0
    return max(0, min(100, value))


def project_in_cdp_browser_canary(project_id: int | str | None) -> bool:
    """Sticky hash canary: True when project falls under ``env_cdp_browser_canary_percent``.

    Default percent is 0 → always False (no engine switch).
    """
    percent = env_cdp_browser_canary_percent()
    if percent <= 0:
        return False
    if percent >= 100:
        return True
    import hashlib

    digest = hashlib.sha256(str(project_id or "").encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 100
    return bucket < percent


def env_smtp_settings() -> dict[str, str | int]:
    host = _first_non_blank(os.getenv("SMTP_HOST"), _DEFAULT_SMTP_HOST)
    port_raw = _first_non_blank(os.getenv("SMTP_PORT"), str(_DEFAULT_SMTP_PORT))
    try:
        port = int(port_raw)
    except ValueError:
        port = _DEFAULT_SMTP_PORT
    username = _first_non_blank(os.getenv("SMTP_USERNAME"), _DEFAULT_SMTP_USERNAME)
    password = _first_non_blank(os.getenv("SMTP_PASSWORD"))
    from_email = _first_non_blank(os.getenv("FROM_EMAIL"), username, _DEFAULT_FROM_EMAIL)
    from_name = env_from_name()
    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "from_email": from_email,
        "from_name": from_name,
    }
