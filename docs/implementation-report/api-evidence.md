# Phase 3 — Deploy approval flow: live API evidence (SQLite)
_Captured on the running SQLite dev backend (`database_url: sqlite`). Two seeded admin users: tkadmin (id=2, submitter) and admin@example.com (id=1, the different approver). All data is throwaway. No Adobe calls._

### 1. Submit a deploy request (tkadmin) → pending
`POST http://localhost:8000/api/deploy-requests` → **HTTP 200**
```json
{"id":1,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"pending","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":null,"reviewed_by_email":null,"review_comment":null,"implementation_id":null,"available_actions":["approve","reject","cancel"],"created_at":"2026-06-24T20:10:29.647123","updated_at":"2026-06-24T20:10:29.647123"}
```

_(request id = 1)_

### 2. tkadmin approves their OWN request → 403 (separation of duties)
`POST http://localhost:8000/api/deploy-requests/1/approve` → **HTTP 403**
```json
{"detail":"You cannot review your own deploy request (separation of duties)","status_code":403}
```

### 3. A DIFFERENT approver (admin@example.com) approves → 200 approved
`POST http://localhost:8000/api/deploy-requests/1/approve` → **HTTP 200**
```json
{"id":1,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"approved","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":1,"reviewed_by_email":"admin@example.com","review_comment":"reviewed, looks good","implementation_id":null,"available_actions":[],"created_at":"2026-06-24T20:10:29.647123","updated_at":"2026-06-24T20:10:31.049036"}
```

### 4a. Submit another (tkadmin) → pending (for the recheck-precondition check)
`POST http://localhost:8000/api/deploy-requests` → **HTTP 200**
```json
{"id":2,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"pending","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":null,"reviewed_by_email":null,"review_comment":null,"implementation_id":null,"available_actions":["approve","reject","cancel"],"created_at":"2026-06-24T20:10:31.524181","updated_at":"2026-06-24T20:10:31.524181"}
```

### 4b. Re-check a NON-approved request → 409 (must be approved first)
`POST http://localhost:8000/api/deploy-requests/2/recheck` → **HTTP 409**
```json
{"detail":"A deploy request can only be re-checked once it is approved","status_code":409}
```

### 5a. Submit another (tkadmin) → pending
`POST http://localhost:8000/api/deploy-requests` → **HTTP 200**
```json
{"id":3,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"pending","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":null,"reviewed_by_email":null,"review_comment":null,"implementation_id":null,"available_actions":["approve","reject","cancel"],"created_at":"2026-06-24T20:10:32.743884","updated_at":"2026-06-24T20:10:32.743884"}
```

### 5b. Owner cancels it → cancelled
`POST http://localhost:8000/api/deploy-requests/3/cancel` → **HTTP 200**
```json
{"id":3,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"cancelled","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":2,"reviewed_by_email":"tkadmin@xerago.com","review_comment":null,"implementation_id":null,"available_actions":[],"created_at":"2026-06-24T20:10:32.743884","updated_at":"2026-06-24T20:10:33.522052"}
```

### 5c. Approve a cancelled (terminal) request → 409
`POST http://localhost:8000/api/deploy-requests/3/approve` → **HTTP 409**
```json
{"detail":"Request is already 'cancelled' (terminal); cannot move to 'approved'","status_code":409}
```

### 6. List all deploy requests (approver sees all)
`GET http://localhost:8000/api/deploy-requests` → **HTTP 200**
```json
[{"id":3,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"cancelled","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":2,"reviewed_by_email":"tkadmin@xerago.com","review_comment":null,"implementation_id":null,"available_actions":[],"created_at":"2026-06-24T20:10:32.743884","updated_at":"2026-06-24T20:10:33.522052"},{"id":2,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"pending","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":null,"reviewed_by_email":null,"review_comment":null,"implementation_id":null,"available_actions":["approve","reject","cancel"],"created_at":"2026-06-24T20:10:31.524181","updated_at":"2026-06-24T20:10:31.524181"},{"id":1,"project_id":1,"config_id":1,"deployment_type":"adobe","status":"approved","requested_by_user_id":2,"requested_by_email":"tkadmin@xerago.com","requested_by_role":"admin","reviewed_by_user_id":1,"reviewed_by_email":"admin@example.com","review_comment":"reviewed, looks good","implementation_id":null,"available_actions":[],"created_at":"2026-06-24T20:10:29.647123","updated_at":"2026-06-24T20:10:31.049036"}]
```

### 7. Download the package (zip) for the approved request
`GET http://localhost:8000/api/deploy-requests/1/bundle` → **HTTP 200**, `Content-Type: application/zip`
Saved to [`screenshots/bundle-sample.zip`](./screenshots/bundle-sample.zip) (2 members: `manifest.json`, `summary.txt`). The `summary.txt`:
```
Deploy Request Bundle (v1.0)
Generated: 2026-06-24T20:10:35.042933+00:00

Request #1 | project 1 | adobe | status: approved
Requested by: tkadmin@xerago.com (admin)
Reviewed by: admin@example.com  comment: reviewed, looks good
Implementation id: None

Audit results (re-checks): 0

Deploy log entries: 2
  - 2026-06-24T20:10:29.674396 DEPLOY_REQUEST_SUBMIT by tkadmin@xerago.com: Submitted deploy request 1 for project 1
  - 2026-06-24T20:10:31.069164 DEPLOY_REQUEST_APPROVE by admin@example.com: Approved deploy request 1 for project 1

Deploy execution log: none
```

> This proves the full flow end-to-end: submit (tkadmin) → separation-of-duties block on self-approval → approval by a different admin → the package bundles the request + its **deploy log** (the SUBMIT and APPROVE activity entries, linked by `deploy_request_id`). Role gates for non-admin roles (viewer→403 submit, auditor/editor/publisher→403 approve) and the re-check pass/fail verdict are covered by the automated suite (`test_deploy_request_routes.py`, `test_deploy_recheck.py`) — a live multi-role demo would need additional users (we used only the two seeded admins) and the live re-check needs a test URL.
