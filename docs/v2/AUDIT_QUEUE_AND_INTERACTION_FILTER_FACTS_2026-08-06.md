# Audit Queue And `interaction_filter_key` Facts

Date: 2026-08-06

## Questions for me

**Q: `@backend/controllers/base_controller.py:4504-4863` Confirm if this only queues a new audit job, or does an audit**

**A:** It does both, depending on the path.

- Default/manual path: it does **not** queue to Celery. It creates the audit DB row, then starts work in-process via `loop.run_in_executor(..., _run_audit_in_thread, ...)` or `ScanRouter.schedule_in_executor(...)` in `backend/controllers/base_controller.py`.
- `_run_audit_in_thread()` calls `run_audit_background()` in the same file, which calls `AuditOrchestrator.create_comprehensive_audit(...)` in `backend/core/audit/orchestrator.py`. That is real audit execution, not just queueing.
- `scan_type=page_scan|deep_scan|tag_scan` with `ScanRouter.should_route(...)` still runs in-process/thread by default through `backend/core/audit/scan_router.py`.
- From the `/run` request alone:
  - `scan_type=tag_scan` -> in-thread/in-process
  - `scan_type=page_scan` -> in-thread/in-process for the current manual `/run` path
  - `scan_type` omitted -> legacy in-thread/in-process path
  - `scan_type=deep_scan` -> **cannot be distinguished from input alone**; it routes to `DeepScanService`, then becomes durable **only if** server-side durable orchestration is enabled, otherwise it falls back to in-thread/in-process
- **Durable Deep/Page scans** are the Celery + Redis path: orchestrator/discovery/page/aggregate tasks, Redis page ledger, watchdog/redispatch, and execution can continue outside the FastAPI process.
- **In-thread runs** are the FastAPI local executor/thread path: no Celery fan-out, no worker pickup, and no durable watchdog/redispatch layer. If the API process dies, the run dies with it.

**Q: Identify the tools used for queueing, and locate the code for picking up and running the queue**

**A:** Queueing uses Celery with Redis.

- Celery app and queue routing: `backend/core/jobs/audit_celery_app.py`
- Queue names:
  - `audit-orchestrator`
  - `audit-discovery`
  - `audit-page`
  - `audit-aggregate`
- Queue producers:
  - Scheduled scan enqueue: `backend/core/audit/scheduler.py::try_enqueue_durable_scheduled_scan`
  - Deep scan durable enqueue: `backend/core/audit/deep_scan/service.py`
  - Page fan-out: `backend/core/jobs/audit_tasks.py::_dispatch_scan_page`
  - Retry failed pages endpoint: `backend/controllers/base_controller.py` near `scan_page_task.delay(...)`
- Worker pickup and execution:
  - Task definitions: `backend/core/jobs/audit_tasks.py`
  - Orchestrators: `orchestrate_page_scan_task`, `orchestrate_deep_scan_task`
  - Discovery worker: `discover_urls_task`
  - Page worker: `scan_page_task`
  - Finish/aggregation worker: `aggregate_scan_task`
- Beat/timer:
  - Beat schedule registration: `backend/core/jobs/audit_celery_app.py`
  - Beat tasks: `audit.sweep_due_schedules`, `audit.watchdog`
  - Due-schedule claim/start logic: `backend/core/audit/scheduler.py::process_due_schedules_once_sync`
- Backup non-Celery timer:
  - FastAPI API loop: `backend/main.py` starts `scheduler_loop(...)`

**Q: Are there conditions in which the audit job is not queued, or is executed in a different way**

**A:** Yes.

- Manual controller run in `backend/controllers/base_controller.py` is usually **executed in-process**, not queued to Celery.
- `ScanRouter.should_route(...)` routes `tag_scan`, `page_scan`, and `deep_scan`, but still runs them in a local executor/thread unless the downstream service chooses durable Celery.
- Scheduled scans in `backend/core/audit/scheduler.py` are queued to Celery only when all are true:
  - `AUDIT_DEEP_DURABLE_ORCHESTRATION` is enabled
  - scan type is `page_scan` or `deep_scan`
  - `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR` is false
- If those conditions fail, scheduled scans fall back to `_dispatch_in_background(...)` in `backend/core/audit/scheduler.py`, which uses thread/executor execution.
- Deep Scan service explicitly falls back from Celery to in-process on enqueue failure in `backend/core/audit/deep_scan/service.py`.
- `audit.watchdog` and `audit.sweep_due_schedules` do nothing when their feature flags are off in `backend/core/jobs/audit_tasks.py`.

**Q: Locate all the code responsible for setting `interaction_filter_key` in the table `audit_presence_scenarios`**

**A:** The persisted table is `analytics_presence_scenarios` in `backend/models/analytics_presence.py`.

**Direct DB write sites for the table field**

- `backend/core/audit/aggregation/runtime_finish.py::persist_finish_scenario_rows`
  - Writes `interaction_filter_key` from `prepare_scenario_db_kwargs(...)`
- `backend/core/audit/orchestrator.py`
  - Final full-save path writes `interaction_filter_key=scenario_data.get("interaction_filter_key")`
  - Live partial-save path `_persist_completed_url_live(...)` also writes it
- `backend/core/audit/category_validator.py`
  - Duplicate full-save path writes `interaction_filter_key=scenario_data.get("interaction_filter_key")`
- `backend/core/audit/presence.py`
  - Older path creates scenario rows but does **not** set `interaction_filter_key`

**Code that computes/populates the value before DB write**

- `backend/core/audit/interaction_taxonomy.py`
  - `apply_interaction_filter_key(...)`
  - `apply_interaction_filter_keys(...)`
- `backend/core/audit/engines/launch.py`
  - Calls `_apply_interaction_filter_keys(...)`
  - Also has inline CTA classification/override logic that directly sets `scenario["interaction_filter_key"]`
- `backend/core/audit/engines/aep.py`
  - Calls taxonomy helper and also sets page-load keys directly
- `backend/core/interaction/probes/*.py`
  - Several probes emit explicit subtype keys directly, for example:
  - `internal_search_probe.py`
  - `gesture_probe.py`
  - `feedback_probe.py`
  - `navigation_probe.py`
  - `selection_probe.py`
  - `input_probe.py`
  - `phone_whatsapp_probe.py`
  - `location_probe.py`
  - `dropdown_probe.py`
  - `hover_probe.py`
- `backend/core/heal/launch/core/scenario_registry.py::interaction_filter_key_for_scenario`
  - Fallback resolver used in some downstream flows

**Non-persisted backfill on read**

- `backend/controllers/base_controller.py` in the audit-results read path backfills `scenario.interaction_filter_key` in memory when null. This affects API output but does **not** save the DB row.

**Q: Identify the redundant code in `@backend/core/` and `@backend/controllers/`**

**A:** “Redundant” here means dead leftovers, compat shims, overlapping concerns that should not need separate homes, or parallel timers/paths that exist because older stacks were never retired. Comprehensive inventory (highest impact first):

**Dead / unused leftovers**

- `backend/core/audit/category_validator.py`
  - Full second `ComprehensiveAuditService` (~1.4k lines) with the same role as `orchestrator.py` (`create_comprehensive_audit`, URL processing, scenario save).
  - Filename suggests category validation; content is an old comprehensive-audit + mock/random helpers.
  - **No production imports** found; orphan relative to live `/run` and Celery paths.
- `backend/core/audit/presence.py` `AnalyticsPresenceService.run_audit` / `_save_audit_results`
  - Older engine+save path; omits `interaction_filter_key` and the finish spine.
  - Controller still imports `AuditPresence` for get/delete helpers, but live `/run` does not use `run_audit`.
- `backend/experiments/cdp-arch/` (`interactive_scan.py`, `cdp_main.py`, …)
  - Prototype CDP BFS / button-click / beacon-hook mirror of production `cdp_slice/` + `page_scan/`; not on the production import graph.
- `backend/core/audit/real_time_audit_monitor.py`
  - Compat re-export shim only; real code lives in `real_time_monitor.py`.
- `backend/core/audit/deep_scan/discovery/bfs_frontier.py`
  - Re-export facade over `deep_scan/frontier.py`; no unique logic.

**Controller owning work that belongs in core services**

- `backend/controllers/base_controller.py`
  - `_schedule_platform_audit` — ScanRouter vs legacy branch (mirrored in scheduler).
  - `_run_audit_in_thread` / `run_audit_background` — thread + event-loop + `AuditOrchestrator` execution.
  - `retry_failed_pages` — ledger requeue + `scan_page_task.delay` (watchdog-like producer).
  - `run_audit_schedule_now` — schedule fire without Beat (parallel to `scheduler.py`).
  - Results read path soft-fills `scenario.interaction_filter_key` in memory when null instead of fixing write-time persistence.

**Overlapping orchestration / finish / timers that were never collapsed**

- Dual schedule timers both default ON:
  - Celery Beat: `audit_celery_app.py` → `sweep_due_schedules_task` → `process_due_schedules_once_sync`
  - FastAPI loop: `main.py` → `scheduler_loop` → same processor
  - Config: `AUDIT_SCHEDULE_BEAT_ENABLED` + `AUDIT_SCHEDULE_API_LOOP_ENABLED` (CAS on `next_run_at` prevents double-fire, but two timers remain)
- Dual stuck-run recovery:
  - `audit_reaper.py` (API lifecycle) vs `audit_watchdog.py` (Beat durable guardian)
- Dual finish spines for the same audit outcome:
  - Legacy: `orchestrator.py` final `_save_audit_data` + scoring + WS
  - CDP/durable: `aggregation/runtime_finish.py` (`persist_finish_scenario_rows` / `finish_runtime_verification`)
  - Deep in-process can hit orchestrator save **and** `RuntimeScanSession.finish` → finish replace
- Dual browser stacks still maintained for similar interaction catalogs:
  - Playwright engines + probes: `engines/launch.py`, `engines/aep.py`, `interaction/probes/*`, `cta_engine.py`, `pipeline/*`
  - CDP production: `cdp_slice/runner.py`, `page_scan/cdp_runner.py`, `interaction/cdp/*`
- Adjacent product surface with overlapping “crawl + analytics test” ideas:
  - `analytics_service.py` (`BrowserManager`, `AnalyticsTestRunner`) wired from `main.py`; separate from `analytics_presence_*` but conceptually parallel.
- Multiple progress channels for the same audit row UX:
  - Direct WS from orchestrator / crawlers
  - `coverage/stamp.py` DB stamps
  - `realtime/audit_progress_bridge.py` Redis publish (durable)
  - `real_time_monitor.py` in-memory monitor

**Filter-key / scenario write redundancy (extra layers beyond one source of truth)**

- Write-time key assignment is spread across taxonomy, engines, probes, CDP, heal, and contract infer — see duplicate Q below for the full list.
- Read-time backfill in the controller is redundant with write-time persistence once writers are consistent.
- Tag Scan maps into Page/Deep-compatible scenario shapes via `tag_scan/xdr_mapper.py` without writing scenario rows, while Page/Deep write the same conceptual catalog to DB — dual representation models.

**Q: Identify the duplicate code/logic in `@backend/core/` and `@backend/controllers/`**

**A:** “Duplicate” here means true copied logic, near-identical algorithms in two files, or parallel stacks that implement the same job. Comprehensive inventory by cluster:

**1. Audit entry / dispatch (same trigger → multiple starters)**

| Job | Locations |
|---|---|
| Manual start + route | `base_controller.py`:`run_analytics_presence_audit` → `_schedule_platform_audit` |
| Scan type routing | `scan_router.py`:`should_route` / `schedule_in_executor` / `start_scan` → `PageScanService` / `DeepScanService` / `TagScanService` |
| Legacy depth path | `base_controller.py`:`_run_audit_in_thread` → `run_audit_background` → `orchestrator.py`:`create_comprehensive_audit` |
| Schedule claim/fire | `scheduler.py`:`process_due_schedules_once_sync` → `_start_scheduled_audit` |
| Schedule durable enqueue | `scheduler.py`:`try_enqueue_durable_scheduled_scan` → `orchestrate_page_scan_task` / `orchestrate_deep_scan_task` |
| Schedule in-process mirror of `/run` | `scheduler.py`:`_dispatch_in_background` (ScanRouter **or** `_run_audit_in_thread` — same branch shape as `_schedule_platform_audit`) |
| Deep durable cutover | `deep_scan/service.py` → `orchestrate_deep_scan_task.delay` **or** in-process orchestrator fallback |
| Deep durable helpers | `deep_scan/orchestrator.py`:`prepare_durable_deep_scan` overlapping `audit_tasks.py` orchestrate tasks |
| Run-now vs Beat | `base_controller.py`:`run_audit_schedule_now` vs Beat `sweep_due_schedules_task` |
| Legacy presence runner | `presence.py`:`run_audit` (parallel historical starter) |
| Dead copy of orchestrator | `category_validator.py`:`ComprehensiveAuditService.create_comprehensive_audit` |

**2. Page fan-out / aggregate trigger (near-identical dispatch math)**

| Job | Locations |
|---|---|
| Cap inflight + dispatch queued ledger pages | `audit_tasks.py`:`_top_up_page_dispatches` / `_dispatch_scan_page` |
| Same cooldown / inflight / `scan_page_task.delay` logic | `audit_watchdog.py`:`redispatch_queued_pages` |
| Manual third producer | `base_controller.py`:`retry_failed_pages` |
| Aggregate when drained | `scan_page_task` → `aggregate_scan_task.delay` **and** `audit_watchdog.py`:`maybe_dispatch_aggregate` |

**3. Scenario DB writers (`analytics_presence_scenarios`) — multiple rebuild paths**

| Writer | File / function |
|---|---|
| Live per-URL insert | `orchestrator.py`:`_persist_completed_url_live` (+ async wrapper) |
| Final replace-all (orchestrator) | `orchestrator.py` nested `_save_audit_data` inside `create_comprehensive_audit` |
| Finish spine replace-all | `aggregation/runtime_finish.py`:`persist_finish_scenario_rows` (via `prepare_scenario_db_kwargs`) |
| Finish callers | `finish_runtime_verification`, `run_finish_runtime_verification`, `coverage/runtime_session.py`:`RuntimeScanSession.finish` |
| Legacy selective save | `presence.py`:`_save_audit_results` |
| Dead duplicate save | `category_validator.py` nested `_save_audit_data` |
| Post-heal status patch | `heal/launch/core/impact.py`:`apply_heal_impact_to_audit` |
| Staging before finish flatten | `page_collections.py`:`upsert_page_collection` ← `page_scan/cdp_runner.py` / `scan_page_task` |

**4. `interaction_filter_key` classification / resolution (many algorithms → same column)**

| Layer | Locations |
|---|---|
| DB mapping resolver | `interaction_filter_mappings.py`:`AuditInteractionFilters.resolve_filter_key` |
| Service / cache | `interaction_filter_service.py`, `interaction_classification_cache.py` |
| Seed/defaults | `interaction_filter_defaults.py` + `constants/audit_interaction_registry.json` |
| Apply helpers | `interaction_taxonomy.py`:`apply_interaction_filter_key(s)` |
| Discovery classifier | `interaction/discovery/classifier.py`:`classify_interaction` |
| GTM click segregation | `gtm_click_segregation.py`:`classify_gtm_click_interaction` |
| Legacy key normalize | `legacy_click_filter_keys.py`:`normalize_legacy_click_filter_key` |
| Engine batch + inline CTA overrides | `engines/launch.py`, `engines/aep.py` (`_apply_interaction_filter_keys`, hard-coded subtype keys) |
| Probe literals | `interaction/probes/*.py` (search, gesture, feedback, navigation, selection, input, phone/whatsapp, location, dropdown, hover, …) |
| CDP slice | `cdp_slice/runner.py` / `waits.py` (`classify_interaction`, `final_interaction_filter_key`) |
| Heal fallback map | `heal/launch/core/scenario_registry.py`:`interaction_filter_key_for_scenario`; also `contract_bridge.py`, `deploy_plan.py`, `metrics_matcher.py`, `runtime_proof.py` |
| Separate heuristic infer | `contract/goal_generator_from_observed.py`:`_infer_interaction_filter_key` (does not use DB mappings) |
| API soft-fill (non-durable) | `base_controller.py` audit-results read path |

**5. URL discovery / link extraction (parallel crawlers)**

| Job | Locations |
|---|---|
| Legacy HTTP/sitemap BFS | `crawler.py` (`crawl_page`, sitemap + HTML link extract) |
| CDP BFS | `deep_scan/cdp_bfs_crawler.py`:`discover_urls_cdp_bfs` |
| Link extract helper | `deep_scan/link_extractor.py`:`extract_links_from_html` |
| Celery discovery wrapper | `audit_tasks.py`:`discover_urls_task` |
| Inventory reconcile (reuses sitemap helper) | `deep_scan/inventory_reconciler.py` |
| Analytics browser link extract | `analytics_service.py`:`BrowserManager.extract_links` |
| Validate stack extract | `validate/common.py`, `validate/xrapper.py` |
| Deep fallback between stacks | DeepScan can use CDP BFS then `legacy_http_crawler_fallback` |

**6. Browser interaction / beacon capture (parallel stacks + copied hooks)**

| Job | Locations |
|---|---|
| Playwright probe runner | `engines/launch.py` / `aep.py` + `interaction/probes/runner.py` + stage engines (`cta_engine`, `scroll_engine`, `form_engine`) + `pipeline/pipeline.py` |
| CDP interaction slice | `cdp_slice/runner.py`:`run_cdp_interaction_slice`; thin wrap `page_scan/cdp_runner.py`:`collect_page_via_cdp` |
| CDP action helpers | `interaction/cdp/action_engine.py`, `safety_policy.py` |
| Deep journeys | `deep_scan/journey_executor.py` → `journey_runner.py` |
| SendBeacon/fetch hook copies | `sendbeacon_hook.py` (`SENDBEACON_CAPTURE_HOOK_SCRIPT`); `cdp_slice/runtime.py` (`SENDBEACON_HOOK`); `browser/cdp_network_collector.py` (`SENDBEACON_AND_FETCH_HOOK`); `experiments/cdp-arch/*` (another copy) |
| Related DL hook | `data_layer_hook.py` |

**7. Coverage / ledger / scoring parallels**

| Job | Locations |
|---|---|
| Page/Deep coverage ledger | `coverage/ledger.py` + `ledger_repository.py` → `audit_scan_pages` |
| Tag Scan coverage ledger | `coverage/tag_scan_ledger.py` |
| Durable page work units | `deep_scan/page_ledger.py` (`MemoryPageLedger` / `RedisPageLedger`) |
| Interaction ledger recording | `page_scan/service.py`:`_record_interactions_from_inventory` **and** `coverage/interaction_recorder.py`:`record_slice_interactions` |
| Health scoring entry points | `scoring.py` (stated single entry) **plus** engine `*_calculate_weighted_score`, `tag_scan/xdr_mapper.py`:`calculate_tag_scan_health_score`, orchestrator, `runtime_finish`, controller response builders |

**8. Presence / tag detection (runtime vs artifact)**

| Job | Locations |
|---|---|
| Runtime engines | `engines/launch.py`, `engines/gtm.py`, `engines/aep.py` |
| Tag Scan static parsers | `tag_scan/container_discovery.py`, `gtm_parser.py`, `adobe_parser.py`, `aep_parser.py`, `xdr_mapper.py` |
| Exact-validation adapters | `aggregation/exact_validation_adapter.py` **and** `tag_scan/exact_validation_adapter.py` |

**Priority for cleanup (same clusters, ordered)**

1. Delete or quarantine dead `category_validator.py`; retire unused `presence.run_audit` save path.
2. Unify `_top_up_page_dispatches` and `redispatch_queued_pages` into one dispatch helper; have retry endpoint call it.
3. Collapse scenario writers onto `persist_finish_scenario_rows` / `prepare_scenario_db_kwargs`; stop hand-rolled orchestrator/presence inserts.
4. Pick one browser stack long-term (CDP vs Playwright probes) or strictly gate which scan types own which stack.
5. Deduplicate SendBeacon hook scripts and link extractors.
6. Move controller thread/dispatch helpers into core; keep controller HTTP-only.
7. Disable one of the dual schedule timers by default; keep Beat or API loop, not both ON.

## Issues

**Q: If an audit job is queued, under what condition is it not picked up, or that the queue is not reducing in size**

**A:** Main conditions visible in code:

- No Celery worker is running, or the worker is not listening on the required queues from `backend/core/jobs/audit_celery_app.py`.
- Beat is running without a worker on `audit-orchestrator`; then schedules/watchdog enqueue but nothing consumes them.
- `AUDIT_DEEP_DURABLE_ORCHESTRATION` is off; durable tasks return early and no durable page/deep orchestration runs.
- Redis is unavailable or misconfigured; durable orchestration depends on Redis for broker and page ledger state.
- `scan_page_task` may keep retrying on domain-concurrency pressure:
  - `backend/core/jobs/audit_tasks.py` retries when `get_domain_concurrency_gate().acquire(...)` fails.
- Queue may appear stuck by design because inflight dispatch is capped:
  - `max_inflight_pages_per_audit` in `backend/core/jobs/audit_task_config.py`
  - `_top_up_page_dispatches(...)` and `redispatch_queued_pages(...)` both limit fan-out.
- Queue may not drain if ledger pages remain queued but were recently dispatched; cooldown prevents immediate redispatch.
- `aggregate_scan_task` will not finish while `ledger.is_drain_complete()` is false.
- For schedules specifically, if the FastAPI loop/Beat did not claim the schedule row, the schedule itself is not converted into work.

**Q: Why is the audit having different results based on how the website is implemented (i.e. SPA or Wordpress etc.)**

**A:** Because the runtime evidence path depends on rendered behavior, timing, and DOM shape.

- Page/Deep scans use a real browser/CDP path, not static HTML:
  - `backend/core/audit/page_scan/cdp_runner.py`
  - `backend/core/audit/cdp_slice/runner.py`
- Discovery for Deep Scan is rendered BFS, so SPA route/render behavior changes what pages are discovered.
- Consent handling is explicit and implementation-dependent; banners/selectors and delayed firing change observed beacons.
- Beacon waits are bounded; tags that fire later, only after route changes, or after site-specific JS readiness may be missed in some implementations.
- Interaction classification depends on DOM metadata/class names/selectors; different site frameworks produce different `interaction_filter_key` classifications.
- The docs already state this behavior:
  - `docs/v2/THREE_SCAN_SYSTEM_COMPREHENSIVE.md` — **Expected runtime variance (SPA / CMS vs Tag Scan)**; Deep/Page are runtime/SPA-aware, Tag Scan is config/artifact-based. Variance is by design.
  - Ticket proof: `docs/v2/audit-issues-tickets/T06_spa.md` (audit **1015** UI + `…_8e5f7da7` crawl logs + DB `interaction_filter_key` / beacon evidence; SPA multi-route BFS enqueue still fixture/T14).

**Q: Why can the audit results differ between a simple HTML+CSS site and a Wordpress/CMS-driven site?**

**A:** Because a simple static site usually exposes a stable DOM and immediate page-load behavior, while CMS/framework-driven sites add more runtime variability.

- Simple HTML+CSS sites usually have:
  - fewer delayed scripts
  - fewer consent/plugin overlays
  - simpler links/buttons/forms
  - more predictable page-load beacons and DOM selectors
- Wordpress/CMS-driven sites often add:
  - plugin-injected scripts and banners
  - theme-specific DOM wrappers/classes
  - delayed or conditional tag firing
  - client-side widgets, popups, forms, and redirects
- That changes:
  - what the browser-based collector can see
  - when beacons fire
  - what interactions are discovered
  - how controls are classified into `interaction_filter_key`
- So the audit is not only testing the analytics code. It is also testing the runtime shape and timing of the implemented site.

**Q: Based on `@docs/v2/` , identify errors in the logic used for setting `interaction_filter_key` in the table `audit_presence_scenarios`**

**A:** The docs in `docs/v2/TAG_DIAGNOSTICS_FIX_IMPLEMENTATION_PLAN.md` describe these logic errors:

- Click elements can be misclassified as `hover_dropdown` too early by heuristic/class-token logic.
- After that flip, CTA probing can skip those rows, so the wrong `interaction_filter_key` suppresses auditing.
- The classifier logic is not single-sourced; shared taxonomy exists, but `backend/core/audit/engines/launch.py` still contains inline override logic.
- `backend/controllers/base_controller.py` backfills missing `interaction_filter_key` only on read, so API output can differ from the persisted DB row.
- `backend/core/audit/presence.py` persists scenario rows without setting `interaction_filter_key` at all.

**Q: The jobs being picked up from the queue and the running of audits on various webpages seems to be performance extensive. Why?**

**A:** Because each queued page task does real browser work plus multiple persistence steps.

- Every page task runs CDP collection: browser open/use, page load, interaction execution, beacon capture.
- Deep Scan also does discovery/BFS before page auditing.
- Optional journeys add more browser steps after page collection.
- Each page task performs multiple writes:
  - page result ledger write
  - page collection upsert
  - interaction ledger sync
  - final aggregate later
- Watchdog/reaper/redispatch add more bookkeeping.
- The code deliberately caps inflight tasks and domain concurrency, which reduces overload but also slows drain rate.

**Q: There are multiple files writing into analytics_presence_scenarios. Examine these, identify scope for simplifying and cutting down**

**A:** Simplification scope is clear.

- Keep one canonical table-write path:
  - `backend/core/audit/aggregation/runtime_finish.py::persist_finish_scenario_rows`
- Remove or retire duplicate row-building code from:
  - `backend/core/audit/orchestrator.py`
  - `backend/core/audit/category_validator.py`
  - `backend/core/audit/presence.py`
- Make `interaction_filter_key` assignment write-time only:
  - compute once before persistence
  - stop read-time patching in `backend/controllers/base_controller.py`
- Reuse `prepare_scenario_db_kwargs(...)` everywhere instead of open-coded truncation/field mapping.
- Reuse `record_slice_interactions(...)` instead of `PageScanService._record_interactions_from_inventory(...)`.

**Q: The simple, basic audit logic can be found in `@backend/experiments/` . Compare with the existing code in `@backend/` and identify issues/unnecessary additions/modifications.**

**A:** The experiment path is much simpler and highlights production complexity growth.

- `backend/experiments/cdp-arch/interactive_scan.py`
  - simple crawl
  - simple page scan
  - simple beacon matching
  - no DB orchestration layers
  - no Celery/Redis/ledger/watchdog
- `backend/experiments/cdp-arch/cdp_main.py`
  - single runner owns crawl, page processing, journeys, XDR-lite compare, and report
- Production additions that materially increase complexity:
  - multiple execution paths: controller thread path, `ScanRouter`, Page Scan service, Deep Scan service, durable Celery path
  - multiple persistence layers: audit row, scenario rows, page collections, coverage ledger, progress bridge
  - duplicate save paths and duplicate classification logic
  - watchdog/reaper/dead-letter/retry/cancellation layers
- Unnecessary or high-cost additions:
  - read-time `interaction_filter_key` repair in controller
  - duplicate scenario DB write code
  - duplicate queue redispatch/top-up logic
  - keeping both legacy JSON-blob compatibility and page-collection storage paths active

**Q: A single page audit uses FastAPI code instead of the audit workers. Evaluate this design and identify other inconsistencies**

**A:** That design is inconsistent with the durable worker architecture.

- Manual single-page/controller audit runs in the FastAPI process thread/executor path from `backend/controllers/base_controller.py`.
- Scheduled/durable page scans use Celery tasks in `backend/core/jobs/audit_tasks.py`.
- This creates two execution models for similar work:
  - manual/in-process
  - scheduled/durable
- Other inconsistencies:
  - Page Scan uses `PageScanService` and shared finish spine; legacy/manual path can still go through `AuditOrchestrator`.
  - Deep Scan has both in-process and Celery durable implementations.
  - `interaction_filter_key` can be repaired on read instead of being guaranteed on write.
  - scenario persistence happens in several places instead of one finish layer.

**Q: Is the audit beat code reusing/re-implementing logic for audit, instead of just queueing a new job or something else**

**A:** Yes. It does more than just queue a new job.

- `audit.sweep_due_schedules` does:
  - due-row lookup
  - DB claim/compare-and-swap
  - audit row creation
  - decision between durable enqueue and in-process fallback
  - stuck-scheduled-audit recovery
- `audit.watchdog` does:
  - durable audit enumeration
  - stale-lease reconciliation
  - redispatch of queued pages
  - aggregate dispatch
  - run deadline enforcement
- So Beat is not only a timer. The sweep/watchdog code partially re-implements orchestration/guardianship logic instead of being a thin enqueue trigger.

**Q: Explain watchdog.**

**A:** `watchdog` is the guardian for RUNNING durable audits.

- Main code: `backend/core/jobs/audit_watchdog.py`
- Beat task entry: `backend/core/jobs/audit_tasks.py::watchdog_durable_audits_task`
- It:
  - lists RUNNING audits that are marked durable
  - snapshots them
  - enforces a whole-run deadline
  - reconciles stale page leases
  - redispatches queued pages that need a worker
  - dispatches aggregation when the ledger is drained
  - aborts the audit on unrecoverable durable failures such as Redis unavailability
- It exists because durable Deep/Page scans are split across many Celery tasks and Redis ledger state, so a separate recovery/guard process is needed.

**Q: What is the difference between a durable scan and the other audit execution modes?**

**A:** “Durable” is a specific Deep/Page execution mode, not a separate product scan type.

| | **Durable scan** | **Other modes (in-thread / legacy / ScanRouter services)** |
|---|---|---|
| Trigger | Scheduled page/deep when durable flags are on; manual `deep_scan` when `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` | Manual `/run` (default); scheduled fallback; legacy path when `scan_type` omitted |
| Where it runs | Celery workers (outside FastAPI) | FastAPI process thread/executor |
| Work shape | Split into orchestrator → discovery → many `scan_page` → aggregate | One continuous in-process run (`PageScanService`, `TagScanService`, or `AuditOrchestrator.create_comprehensive_audit`) |
| State | Redis page ledger + optional frontier; watchdog/redispatch | No page ledger; no watchdog |
| Survives API restart | Yes (if workers + Redis stay up) | No |
| How to tell after start | `technical_details.durable_orchestration=true`, `celery_task_id`, `mode=celery_cutover` or `celery_beat_or_worker_*` | No `celery_task_id`; may use `page_scan_pipeline=cdp_direct` or legacy orchestrator metadata |

- Tag Scan and Page Scan on manual `/run` are **never** durable today; they always use in-process `ScanRouter` services.
- Deep Scan is the only manual `/run` path that can switch to durable based on server config.

**Q: How can the full audit logic run inside FastAPI only, without Celery workers, Beat, or Redis queueing?**

**A:** This is already the default for most manual runs. To keep **all** audit work in-process:

**Operator runbook (env + processes + scan_type matrix):** repo-root [`OPERATOR_FASTAPI_ONLY_AUDITS.md`](../../OPERATOR_FASTAPI_ONLY_AUDITS.md) and `run-backend-fastapi-only.bat`.

**Environment (`backend/.env` or the fastapi-only bat)**

- `AUDIT_DEEP_DURABLE_ORCHESTRATION=0` or unset (default off) — Deep Scan stays in-process via `AuditOrchestrator.create_comprehensive_audit(...)` instead of `orchestrate_deep_scan_task.delay(...)`.
- `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1` — scheduled scans use `_dispatch_in_background(...)` instead of Celery enqueue.
- `AUDIT_SCHEDULE_API_LOOP_ENABLED=1` (default on) — FastAPI `scheduler_loop(...)` in `backend/main.py` can fire due schedules without Celery Beat.
- `AUDIT_SCHEDULE_BEAT_ENABLED=0` — disable Beat schedule sweep if you do not run Celery at all.

**Processes to run**

- FastAPI backend only (`run-backend-fastapi-only.bat`, or `run-backend.bat` with the env above).
- Do **not** require `run-audit-worker.bat` or `run-audit-beat.bat` for in-process audits.
- DB still required. Browser/CDP (nodriver) still required for Page/Deep runtime scans.

**API usage (`POST /api/analytics-presence-audit/run`)**

- `scan_type=page_scan` → `PageScanService.run_page_scan()` in-process.
- `scan_type=tag_scan` → `TagScanService.run_tag_scan()` in-process.
- `scan_type=deep_scan` with durable off → `DeepScanService` → in-process `AuditOrchestrator`.
- `scan_type` omitted → legacy in-process path via `run_audit_background()` → `AuditOrchestrator`.

**Schedule timer health:** both `AUDIT_SCHEDULE_API_LOOP_ENABLED=0` and `AUDIT_SCHEDULE_BEAT_ENABLED=0` logs `AUDIT_SCHEDULE_RUNTIME_ERROR code=no_schedule_timer` (fails loud).

**Caveats**

- If FastAPI stops, in-process audits stop; there is no watchdog redispatch.
- Large multi-page Deep Scans run serially/batched inside the API process and can load the server heavily.
- Scheduled durable page/deep scans still need Celery workers unless `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1` and durable orchestration is off.

**Q: During Deep Scan, why are large sites' crawling getting interrupted before all pages are audited?**

**A:** Deep Scan almost never crawls “the whole site.” It discovers and audits an **inventory capped by config**, then finishes when that inventory drains. On large sites that looks like interruption.

**Most common causes (highest first)**

1. **CDP discovery page cap (default 200)**  
   - `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES` (default **200**) via `env_defaults` / `depth_limits.effective_discovery_max_pages` / `cdp_bfs_crawler`.  
   - When visited hits the limit with a non-empty frontier, discovery sets `inventory_truncated=True` and stops.  
   - Applies to **in-process and durable** (service pre-discovers in FastAPI; Celery `discover_urls` also uses the same floor and often omits a higher `requested_page_target`).

2. **Depth tier is not “all pages on the internet”**  
   - `single`→1, `10/25/50/100`→that count, `all`→up to **100000** (`depth_limits`).  
   - Discovery limit is `max(env_cap, requested_page_target)`. Depth `100` still floors at the env cap of 200 unless you raise the env.

3. **Durable run deadline abort**  
   - Watchdog `enforce_run_deadline` → `abort_durable_run(reason="run_deadline_exceeded")`.  
   - Default roughly `max(3600, page_count * page_hard * 1.5)` with `page_hard=120` (~180s/page, min 1h), or explicit `AUDIT_RUN_DEADLINE_S`.  
   - Slow drain (inflight **5**, domain concurrency **2**, few page workers) makes large inventories hit this before every page is done.

4. **Celery discovery/page time kills**  
   - Discovery soft/hard **2400 / 2700 s** (`AUDIT_TASK_DISCOVERY_*`).  
   - Page soft/hard **105 / 120 s** vs in-page budget **180 s** — Celery can kill a page before the CDP budget finishes.  
   - Page max retries default **1**; then that URL fails and the ledger still drains.

5. **In-process path dies with the API**  
   - FastAPI restart → orphan reaper (`AUDIT_ORPHAN_REAPER_STALE_S` default **900**) fails non-durable RUNNING audits.  
   - Even durable cutover often runs CDP BFS **inside FastAPI first**; crash during discovery truncates inventory before Celery starts.  
   - In-process batch timeout (`AUDIT_BATCH_TIMEOUT_SECONDS` default **2400**) cancels pending URLs in a batch.

6. **Legacy HTTP crawler / seed caps (when CDP discovery is off or falls back)**  
   - `AUDIT_DISCOVERY_BUDGET_S` default **900**; sitemap/seed `AUDIT_DEEP_SITEMAP_SEED_LIMIT` default **200**; URL policy drops non-http, binary extensions, too-long paths, off-domain links.

7. **Looks “complete” while truncated**  
   - Durable ledger drain = “all **declared** pages done,” not “all site pages found.”  
   - Aggregate often finishes with `frontier_empty=True` on the truncated inventory, so completeness can grade a capped crawl as done.

**Operator knobs for large sites**

- Raise `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES` (and sitemap seed limit if used).  
- Use depth `all` or a high numeric depth so `requested_page_target` lifts discovery.  
- For durable: raise `AUDIT_PAGE_WORKERS` / `AUDIT_TASK_MAX_INFLIGHT_PAGES_PER_AUDIT` / `AUDIT_TASK_PER_DOMAIN_CONCURRENCY`, and set `AUDIT_RUN_DEADLINE_S` to match inventory size.  
- Keep Redis/workers/watchdog healthy; Redis loss aborts durable runs.

**Q: How to modify `@backend/` to promote the logic in `@backend/experiments/`, including different scan types, with minimal edits, without breaking existing systems?**

**A:** Most of `backend/experiments/cdp-arch/` is **already** in production (`cdp_slice`, `page_scan`, `deep_scan` BFS/journeys, `ScanRouter`). Promote **gaps and fixtures**, not a wholesale swap of the PoC runner. Tag Scan has no experiment counterpart — leave it on `TagScanService`.

**Short clear steps**

1. **Freeze the rule:** experiments stay reference-only. Do **not** import `experiments/` from production runtime paths.

2. **Diff only remaining gaps:** fixtures + fixture server, lean `scan_report`-style oracle rows, any small beacon enrichments still missing from `cdp_slice/beacon.py`. Skip hooks/click/BFS already covered by production.

3. **Promote fixtures first (zero product risk):** move/copy `fixtures/` + `fixture_server.py` under `backend/tests/` or `backend/tools/`; add a nodriver smoke for page_view / click / scroll / no-beacon on localhost.

4. **Land tiny prod changes behind flags or tools only:** e.g. optional lean-report adapter for `audit_oracle` / debug; optional beacon summary fields. Do not rewrite services.

5. **Keep `ScanRouter` as the only branch:** put behavior in `TagScanService` / `PageScanService` / `DeepScanService` / shared `collect_page_via_cdp`. Never add a fourth runner or wire `CdpPocRunner` into `/run`.

6. **Cut over by existing flags, not rewrite:**  
   - Tag: already routed — leave alone.  
   - Page: stay on in-process `PageScanService` + CDP.  
   - Deep: keep `AUDIT_DEEP_DURABLE_ORCHESTRATION=0` as safe default; enable durable only after workers + Redis + watchdog are proven.  
   - Legacy (no `scan_type`): leave the controller/`AuditOrchestrator` path intact until callers opt in.

7. **Parity gate, then widen:** fixture suite + one live canary; compare completeness and beacon evidence to baseline; then soak with existing canary/durable knobs.

8. **Retire dead code last:** quarantine `category_validator` / unused presence runners only after import-graph + tests prove unused — not mid-cutover.

**Do not**

- Big-bang replace production with the experiment CLI runner.  
- Force Tag Scan through page CDP.  
- Flip durable ON globally without workers/watchdog.  
- Delete Playwright / dual finish mid-flight without a checklist.  
- Treat “click every button” as product parity (prod uses catalog + interaction filters).

**Q: How to ensure that, during Deep Scan, the code updates the audit tables with intermediate page data (e.g. 3 pages scanned + results, then later more), and that this is visible in the UI?**

**A:** Intermediate UI visibility requires **two DB surfaces** updated after each finished page, while the audit stays `RUNNING` with `live_partial=true`. The Results UI already polls both.

**What the UI already does**

- Live Results (`frontend/components/audit-results-real.tsx`) polls while the run is not finished:
  - audit row: `getAuditById` / session fetch (counts, `live_partial`, progress)
  - scenario rows: `getAuditScenarios` → `GET /api/analytics-presence-audit/{id}/scenarios`
- Progress UI (`audit-loading`, websocket/status) reads `completed_urls` / `total_urls` / `progress_percentage` / `current_activity`.
- Frontend treats `evidence_summary.live_partial` or `technical_details.live_partial` as still in progress (`frontend/lib/audit-in-progress-polling.ts`).

**What must be written per finished page**

| Surface | Table / fields | Purpose |
|---|---|---|
| Scenario results | `analytics_presence_scenarios` rows for that `source_url` | What Live Results lists as pass/fail scenarios |
| Audit header | `analytics_presence_audits`: keep `overall_status=RUNNING`; set `live_partial=true`; update `health_score`, scenario counts, `evidence_summary.completed_urls` / `total_urls` | Progress + “still live” gating |
| Page staging (optional but useful) | `audit_page_collections` upsert per URL | Durable/CDP inventory; finish later flattens to scenarios |
| Realtime (optional) | WS / Redis progress bridge | Loading bar without waiting for next poll |

**Path that already does this (in-process / legacy Deep)**

- `orchestrator.py`:`_persist_completed_url_live` (+ async wrapper) after each URL:
  - deletes prior live rows for that URL, inserts new `AnalyticsPresenceScenarioDB` rows
  - updates audit aggregates, forces `RUNNING` + `live_partial=true`
- Also upserts `persist_page_collection_to_audit(...)` in the multi-URL loop.
- Discovery/progress: `coverage/stamp.py`:`stamp_live_progress_counters` (sets `live_partial`, counters).
- WS: `websocket_manager.send_audit_status_update(...)`.

So for **manual / in-process Deep** (`AUDIT_DEEP_DURABLE_ORCHESTRATION` off, or durable enqueue failed → orchestrator fallback), intermediate page results are already designed to land in DB and show in the UI as pages complete.

**Durable Deep gap (Celery page workers)**

- `scan_page_task` already calls `persist_page_collection_to_audit` → `audit_page_collections` grows page-by-page.
- It publishes Redis `page_completed` progress events.
- It does **not** call `_persist_completed_url_live` / write `analytics_presence_scenarios` until `aggregate_scan_task` → `runtime_finish.persist_finish_scenario_rows`.
- The scenarios API only reads `analytics_presence_scenarios`, so Live Results can show **empty or stale scenarios** until aggregate finishes, even though page collections exist.

**How to ensure intermediate visibility (minimal, ordered)**

1. **Prefer the path that already live-persists scenarios** for product demos / UI validation: run Deep with durable off so work goes through `AuditOrchestrator` live persist. Confirm polls show growing scenario counts while status stays `RUNNING`.

2. **If durable must stay on, close the mid-run scenario gap** (small edit, do not wait for aggregate):
   - After a successful `persist_page_collection_to_audit` in `scan_page_task`, also upsert that page’s scenarios into `analytics_presence_scenarios` (reuse orchestrator live-persist helper or a shared “persist one URL live” function).
   - Stamp the audit row: `live_partial=true`, `completed_urls` / `total_urls` from ledger snapshot (`stamp_live_progress_counters` or equivalent), keep `overall_status=RUNNING`.
   - Keep final `persist_finish_scenario_rows` as the authoritative replace-all at finish (idempotent with per-URL live deletes).

3. **Do not only update Redis/WS.** Progress bars alone are not enough; Results UI needs scenario rows in DB.

4. **Do not flip `overall_status` to PASS/FAIL/COMPLETED mid-run.** That stops live polling (`isAuditRunFinished`). Status stays `RUNNING` until finish spine / final save clears `live_partial`.

5. **Verify end-to-end:**
   - DB: after N pages, `analytics_presence_scenarios` has rows for those URLs; audit `evidence_summary.completed_urls == N` and `live_partial == true`.
   - API: `GET .../scenarios` returns those rows while status is still `RUNNING`.
   - UI: Live Results panel fills page-by-page without waiting for 100%.

**Summary:** In-process Deep already updates audit + scenario tables per page for the UI. Durable Deep currently stages in `audit_page_collections` and only materializes scenario rows at aggregate — to match the “3 pages then more” UX there, add per-page live scenario + counter stamps in `scan_page_task` while leaving final finish replace intact.

**Q: `@run-audit-worker.bat` — why does it open three separate CMD windows?**

**A:** By design. The bat starts **one control-plane worker plus `AUDIT_PAGE_WORKERS` page workers**, each via Windows `start` (a new CMD). Default `AUDIT_PAGE_WORKERS=2` → **1 + 2 = 3** windows.

What the bat launches (repo-root `run-audit-worker.bat`):

1. **`audit-control`** — one Celery worker with `--pool=solo -c 1` on queues:
   - `audit-orchestrator` (`audit.sweep_due_schedules`, `audit.watchdog`, `audit.orchestrate_*`)
   - `audit-discovery` (`audit.discover_urls`)
   - `audit-aggregate` (`audit.aggregate_scan`)
2. **`audit-page-1` … `audit-page-N`** — `N = AUDIT_PAGE_WORKERS` (default **2** from the bat and from `backend/env_defaults.py::env_audit_page_workers` / `backend/core/jobs/audit_task_config.py::audit_page_workers`) each solo on queue `audit-page` only (`audit.scan_page`).

Why separate processes (not one CMD):

- On Windows the workers use **`--pool=solo`**. Solo cannot run tasks in parallel inside one process; concurrency requires **multiple OS processes**.
- Comments in the bat and `backend/core/jobs/README.md` state the goal: **one hung page must not freeze the whole audit**. Separate page processes isolate browser/page work from control/discovery/aggregate.
- Queue routing is defined in `backend/core/jobs/audit_celery_app.py` (`task_routes`); splitting control vs page queues keeps orchestration responsive while page workers scan.

Not required for FastAPI-only / in-process audits (`AUDIT_DEEP_DURABLE_ORCHESTRATION` off) — see `OPERATOR_FASTAPI_ONLY_AUDITS.md` and `run-backend-fastapi-only.bat`. On Linux/prod, the same topology often uses one prefork page worker with `-c $AUDIT_PAGE_WORKERS` instead of N solo CMDs.

**Q: Can I run durable audit workers in 1 CMD?**

**A:** Yes for local/dev, but you lose Windows page parallelism and hang isolation.

From `backend/` (same venv as the bat):

```bat
py -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1 --pool=solo --prefetch-multiplier=1
```

That matches the single-worker example in `docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md` and the comment in `backend/core/jobs/audit_celery_app.py`.

Tradeoffs vs `run-audit-worker.bat` (3 CMDs):

| | 1 solo CMD (all queues) | Default bat (1 control + 2 page) |
|---|---|---|
| Windows concurrency | Serial only (`solo -c 1`) | Up to 2 pages in parallel |
| Hung `audit.scan_page` | Blocks orchestrator/discovery/aggregate too | Isolated to that page process |
| Celery hard time limits | Not enforced under solo | Still not enforced under solo; isolation helps instead |

`run-audit-worker.bat` always uses `start`, so it will not stay in one window. To run one CMD you must invoke celery yourself (or set `AUDIT_PAGE_WORKERS=1` and still get **2** windows: control + one page).

Prefer FastAPI-only (`run-backend-fastapi-only.bat`, durable off) if you do not need Celery at all.

**Q: Where are Celery worker logs stored?**

**A:** Console only by default (CMD / `-l info`). File logs under `backend/logs/celery/` are opt-in via `ENABLE_CELERY_LOGS` (default **false**).

- Env: `ENABLE_CELERY_LOGS=true` in `backend/.env` (or the shell).
- Path: `logs/celery/celery_<timestamp>_<pid>.log` (one file per worker process).
- Wired in `backend/core/jobs/audit_celery_app.py` via Celery `after_setup_logger` / `after_setup_task_logger` → `monitoring.logging_config.attach_celery_file_handler`.
- When the flag is off, no `logs/celery/` directory is created.

