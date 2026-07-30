# Real-Time Audit WebSocket — Backend Logic

**Version:** 1.0.0  
**Date:** 2026-06-29  
**Audience:** Backend engineers, DevOps  
**Related:** [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md)

This document explains how the backend delivers **live audit progress** over WebSockets, how database sessions interact with long-lived connections, and how to interpret common log lines (including fixes for MySQL `2013` and WebSocket `1006` errors).

---

## 1. Problem context

During multi-page analytics presence audits, the UI subscribes to a WebSocket for live status while the audit worker runs Playwright in a **separate thread/event loop**. Two infrastructure issues were observed in production logs:

| Symptom | Log example | Root cause |
|---------|-------------|------------|
| MySQL connection lost on teardown | `Could not rollback idle request session: (2013, 'Lost connection to MySQL server during query')` | WebSocket route held `Depends(get_db)` for the **entire** connection lifetime (minutes), keeping a pooled connection open until MySQL `wait_timeout` dropped it |
| WebSocket send failures | `websocket_manager - ERROR - Error sending WebSocket message:` (often empty) | Broadcast attempted to write to a client socket already closed (browser navigation → code `1006`) |
| Abnormal client closure | `failing connection with code 1006` | Client disconnected without a clean close frame; server now treats this as expected and prunes dead sockets |

**Important:** Lines such as `Audit flow failed at Validation | Reason: 10 scenario(s) failed validation` are **audit outcome logs**, not server crashes. The audit continues (`status: RUNNING`) and completes with `overall_status: WARN`. See §8.

---

## 2. Architecture overview

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  Uvicorn main event loop (FastAPI)                                      │
│  ┌──────────────────────┐    ┌─────────────────────────────────────┐   │
│  │ websocket_routes.py  │───▶│ AuditWebSocketManager (singleton)   │   │
│  │  /ws/audit/{id}      │    │  active_connections[session_id][]   │   │
│  └──────────────────────┘    └──────────────▲──────────────────────┘   │
│                                            │ send_json on main loop    │
└────────────────────────────────────────────┼────────────────────────────┘
                                             │
                    run_coroutine_threadsafe │
                                             │
┌────────────────────────────────────────────┼────────────────────────────┐
│  Audit worker thread (Playwright)        │                            │
│  ┌──────────────────────┐    ┌───────────┴──────────┐                 │
│  │ comprehensive_audit  │───▶│ audit_logger         │                 │
│  │ _service / engines   │    │ notify_broadcast()   │                 │
│  └──────────────────────┘    └──────────────────────┘                 │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 File map

| File | Responsibility |
|------|----------------|
| `backend/routers/websocket_routes.py` | WebSocket endpoint, accept/auth/receive loop |
| `backend/websocket_manager.py` | Connection registry, cross-loop broadcast |
| `backend/websocket_auth.py` | JWT + project access validation |
| `backend/database.py` | `get_db()`, `get_db_session()`, pool config, stale-connection handling |
| `backend/services/audit_logger.py` | `send_websocket_update()` → `notify_broadcast()` |
| `backend/services/comprehensive_audit_service.py` | Async `send_audit_status_update()` during URL batch |
| `backend/main.py` | `register_main_loop()` on startup |
| `frontend/services/audit-websocket.ts` | Client connect, reconnect, polling fallback |

---

## 3. WebSocket connection lifecycle

**Endpoint:** `WS /ws/audit/{audit_session_id}?token={jwt}`

### 3.1 Sequence (current implementation)

```mermaid
sequenceDiagram
    participant UI as Browser (audit-websocket.ts)
    participant Route as websocket_routes
    participant Mgr as websocket_manager
    participant Auth as websocket_auth
    participant DB as get_db_session()

    UI->>Route: WebSocket connect + JWT query param
    Route->>Route: await websocket.accept()
    Route->>Mgr: connect(websocket, session_id)
    Note over Mgr: Socket registered immediately for broadcasts
    Route->>DB: with get_db_session() as db
    Route->>Auth: validate_websocket_connection()
    Auth->>DB: resolve_user_from_token, load audit + project
    DB-->>Route: session closed (short-lived)
    Route->>Mgr: handle_websocket(..., already_connected=True)
    loop Receive loop
        Mgr->>UI: receive_json (client pings / future commands)
    end
    UI--xRoute: WebSocketDisconnect
    Route->>Mgr: disconnect(websocket, session_id)
```

### 3.2 Backend logic (`websocket_routes.py`)

```python
# 1. Accept connection
await websocket.accept()

# 2. Register BEFORE auth so audit broadcasts are not missed during JWT/DB lookup
await websocket_manager.connect(websocket, audit_session_id)

# 3. Short-lived DB session — NOT Depends(get_db)
with get_db_session() as db:
    auth_middleware = get_websocket_auth_middleware(db)
    await auth_middleware.validate_websocket_connection(websocket, audit_session_id)

# 4. Long-lived receive loop (no DB session held)
await websocket_manager.handle_websocket(websocket, audit_session_id, already_connected=True)
```

**Why `already_connected=True`:** `connect()` was called in step 2; `handle_websocket()` must not register the socket twice.

**Why not `Depends(get_db)`:** FastAPI keeps dependency generators alive for the full handler scope. On WebSockets that scope is the entire connection (minutes). A pooled MySQL connection sitting idle that long exceeds `wait_timeout` and fails on rollback with error `2013`.

**Cleanup:** `WebSocketDisconnect`, `HTTPException`, and generic `Exception` paths all call `websocket_manager.disconnect()` so `active_connections` does not retain dead sockets.

---

## 4. Authentication (`websocket_auth.py`)

`WebSocketAuthMiddleware.authenticate_websocket()` validates:

1. **JWT** — from `Authorization: Bearer` header or `?token=` query param (browser WebSockets use query param).
2. **Audit session exists** — `AuditSessionLogDB.audit_session_id`.
3. **Project access** — admin role or matching `project.owner` email.

Auth failures are logged as warnings; the connection **continues without auth** (backward compatibility). Production clients should always send a valid token.

Auth DB work runs inside `get_db_session()` and completes before the receive loop starts.

---

## 5. Broadcast manager (`websocket_manager.py`)

### 5.1 Singleton and main loop

```python
# main.py — startup
websocket_manager.register_main_loop(asyncio.get_running_loop())
```

WebSocket objects are bound to the loop that accepted them. Audits run on a **worker thread** with its own asyncio loop (Playwright on Windows). All sends must be marshalled back to the main loop.

### 5.2 Cross-loop dispatch

| Caller context | Method | Mechanism |
|----------------|--------|-----------|
| Main loop (async route) | `await broadcast()` | Direct `await _do_broadcast()` |
| Worker loop (async audit) | `await send_audit_status_update()` | `_run_on_main_loop()` → `run_coroutine_threadsafe` |
| Worker thread (sync logger) | `notify_broadcast()` | `run_coroutine_threadsafe` (fire-and-forget) |

### 5.3 `_do_broadcast()` — send safety

For each socket in `active_connections[audit_session_id]`:

1. **`_socket_is_connected()`** — skip if `client_state != WebSocketState.CONNECTED`.
2. **`await websocket.send_json(message)`** — try send.
3. On `WebSocketDisconnect` or any send error → add to `disconnected_sockets`, log at **debug** (not error).
4. **`disconnect()`** dead sockets from the registry.

This prevents empty `Error sending WebSocket message:` lines when the browser navigates away mid-audit.

### 5.4 Message envelope

All server → client messages use:

```json
{
  "type": "audit_status_update" | "scenario_update" | "audit_completed",
  "payload": { ... }
}
```

`audit_logger.send_websocket_update()` builds `audit_status_update` payloads with `level`, `message`, `timestamp`, `audit_session_id`, `project_id`, `url`, and `data`.

---

## 6. Database session lifecycle (`database.py`)

### 6.1 Two session patterns

| Pattern | Use case | Lifetime |
|---------|----------|----------|
| `Depends(get_db)` | HTTP REST handlers | Request scope (milliseconds–seconds) |
| `get_db_session()` context manager | WebSocket auth, background tasks, long external work | Explicit `with` block |

For long-running work, prefer `close_read_session(db)` (see `repositories/autotag_config_repository.py`) before Playwright or external HTTP so the request-scoped session is not held open.

### 6.2 Pool configuration (MySQL)

Development defaults (overridable via env):

- `pool_pre_ping=True` — verify connection before checkout
- `pool_recycle=1800` — recycle before MySQL `wait_timeout`
- `pool_reset_on_return='rollback'`
- `read_timeout` / `write_timeout`: 60s

### 6.3 Idle rollback and error `2013`

`get_db()` teardown for read-only requests (no pending ORM changes):

```python
if not _session_has_pending_changes(session):
    try:
        session.rollback()
    except (OperationalError, DisconnectionError):
        # Connection already dead — invalidate pool entry, log at debug
        _invalidate_session_connection(session)
```

`_invalidate_session_connection()` calls `session.connection().invalidate()` so the pool discards the dead socket and opens a fresh one on next checkout.

---

## 7. Audit → WebSocket data flow

### 7.1 During URL processing

`comprehensive_audit_service.py` calls:

- `await websocket_manager.send_audit_status_update(audit_session_id, {...})` — progress, URL completion
- `await websocket_manager.send_scenario_update(...)` — per-scenario results
- `await websocket_manager.send_audit_completed(...)` — final payload

### 7.2 During step logging

`AuditLogger.info()` / `.error()` → `_log_to_database()` + `send_websocket_update()` → `notify_broadcast()` from the worker thread.

High-volume log lines (beacon detection, probe results, validation summaries) all flow through this path.

### 7.3 Frontend fallback

`frontend/services/audit-websocket.ts`:

- On connection error → `enablePollingFallback()` polls `GET /api/analytics-presence-audit/{session_id}/status` every 3s
- Code `1006` (abnormal closure) is expected during navigation; polling covers the gap
- HTTP fallback: `GET /ws/audit/{session_id}/logs`

---

## 8. Log interpretation — audit outcomes vs infrastructure errors

### 8.1 Infrastructure errors (fix or monitor)

| Level | Message | Meaning |
|-------|---------|---------|
| WARNING | `Could not rollback idle request session` | Stale MySQL connection on HTTP teardown (mitigated in §6.3) |
| DEBUG | `WebSocket client disconnected during broadcast` | Normal client disconnect during send |
| ERROR | `WebSocket error for audit session` | Unexpected handler exception |

### 8.2 Audit step logs (expected during WARN/FAIL audits)

When per-URL validation finds failed scenarios, `audit_logger.log_audit_step()` records:

```text
ERROR - Audit flow failed at Validation | Last successful: Beacon Capture | URL: ... | Reason: N scenario(s) failed validation
```

Payload includes:

- `audit_step_failure: true`
- `overall_status: "WARN"` (or FAIL)
- `failed_scenarios`, `health_score`, step manifest

The audit **does not stop**. Subsequent logs show `status: RUNNING`, data-layer scenario walks, and the next URL in the batch. This ERROR level is used for **visibility in the audit log stream**, not to signal a process crash.

Related step failures in the same URL (also expected audit findings):

| Step | Example reason |
|------|----------------|
| `data_layer_capture` | `No Data Layer pushes captured` |
| `interaction_detection` | `scroll_result: FAIL`, form scenarios failed |
| `validation` | `N scenario(s) failed validation` |

---

## 9. HTTP WebSocket utilities

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/ws/audit/{id}/status` | Connection count for session |
| POST | `/ws/audit/{id}/broadcast` | Manual broadcast (debug) |
| GET | `/ws/connections` | All active sessions |
| GET | `/ws/audit/{id}/logs` | HTTP log fallback |
| WS | `/ws/test` | Connectivity smoke test |

---

## 10. Troubleshooting checklist

1. **Restart backend** after deploying WebSocket/DB session changes.
2. **Confirm main loop registered** — startup log should not show `No main event loop available for WebSocket dispatch`.
3. **JWT in query string** — `?token=` must be present for authenticated sessions.
4. **MySQL `wait_timeout`** — ensure `DB_POOL_RECYCLE` &lt; server `wait_timeout` (default 1800s dev / 600s prod).
5. **Browser navigation** — code `1005`/`1006` during page changes is normal; UI falls back to polling.
6. **Distinguish audit WARN from server failure** — if `GET .../status` returns `RUNNING` and URLs advance, infrastructure is healthy.

---

## 11. Tests

| File | Coverage |
|------|----------|
| `backend/tests/test_websocket_manager.py` | Main-loop broadcast, worker-thread `notify_broadcast`, dead socket removal |
| `backend/tests/test_database.py` | `get_db()` rollback/commit paths |

Run:

```bash
cd backend
python -m pytest tests/test_websocket_manager.py -q -o addopts=
```

---

## 12. Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2026-06-29 | Initial doc: WebSocket session lifecycle, short-lived DB auth, broadcast safety, MySQL 2013 handling, log interpretation |
