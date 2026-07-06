# AEP Auto-Heal — Live Test Runbook (run it yourself)

**What this proves:** the full loop against real Adobe — deploy a fix into a Launch property,
prove it fires on the site, then roll it back so nothing is left behind. Writes go ONLY to our
demo-org test property (`sandboxprovision - web-enablement`), never to any client property.

**Safety recap:** the demo org holds other people's properties too. The script below is pinned
to `PRfad223143a5841d89265b36e0960a9eb` and a free dev environment; do not change those ids.

---

## 0. One-time prerequisites (already true on Roger's machine)

- Backend venv exists at `backend/venv` with Playwright installed.
- The xerabank test site is at `C:\Users\roger.a\Desktop\xerabank-Web-App` with our snippet on
  all 9 pages, pointing at dev env **`EN5dfa6009…`** (`launch-02d543d81593-development.min.js`).
- The working demo-org credential (`b514d987…`) is on file (credentials checklist doc).
- The live-test runner script from the last session is in the session scratchpad as
  `live_heal_test.py` (deploy→prove→rollback in one pass). If it's gone, it can be regenerated —
  ask Claude; the parameters are all in the credentials checklist + progress doc.

---

## 1. Serve the xerabank site locally

Open a terminal (Git Bash or PowerShell) and run:

```
cd C:\Users\roger.a\Desktop\xerabank-Web-App\html
C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\backend\venv\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1
```

Leave it running. Check it: open http://127.0.0.1:8765/index.html — it should load and (in
DevTools → Network) fetch `launch-02d543d81593-development.min.js` from `assets.adobedtm.com`.

**Why:** the site doesn't need to be on the internet — the browser loads it locally, and the
Adobe snippet still reaches out to Adobe. The empty bundle means "AEP tracking missing" — which
is exactly the gap the heal fills.

## 2. (Optional) Watch it happen

By default the runner is **headless** (no visible window). To WATCH the browser click, edit the
runner: change `headless=True` to `headless=False` (and optionally add `slow_mo=800` to the
`chromium.launch(...)` call so it's slow enough to follow). Tell Claude "run it headed" and it
will flip this for you.

## 3. Run the live test (deploy → prove → rollback)

In a second terminal:

```
cd C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\backend
.\venv\Scripts\python.exe -u <path-to>\live_heal_test.py
```

What you'll see, in order (each line is timestamped):
1. `IMS token: OK` — logged into Adobe.
2. `baseline embed bundle … alloy present: True/False` — what the site serves before the heal.
3. `orchestrator.execute() — deploying to Adobe now` — creates the data element + click rule,
   builds + publishes the library to the pinned dev environment.
4. `waiting for OUR build on the CDN …` then `CDN serves OUR bundle` — Adobe finished compiling;
   the new tracking is now live at the snippet URL (~10–60s).
5. The big JSON result. Look for **`"status": "HEALED"`**, `proof.summary.PASS = 1`, and
   `evidence` rows showing your correlation id on `web.webinteraction.linkclicks` events —
   that's hard proof the click was tracked.
6. `rolling the fix back to restore the property` → `rollback: deleted={…}` — the rule + data
   element are removed and the bundle rebuilt empty.
7. `POST-RUN VERIFICATION`: `active leftovers: NONE` and `bundle restored … True`.
8. `FINAL STATUS: HEALED`.

Full log is saved to `backend/live-heal-test-<date>.txt`.

## 4. If it stops midway (what to do)

The deploy now **self-cleans** a partial failure (2026-07-05 fix): if a step fails after some
resources were created, the orchestrator rolls back what it made and the result shows
`rolled_back: True` with `(partial deploy cleaned up)` in the note. So a failed run should leave
the property clean on its own.

If you ever need to check/clean manually, any leftovers are named with the prefix **`AEP Heal`**:
- List them: the read-only preflight/scratch scripts print active `AEP Heal …` rules/data
  elements on the property.
- The safe manual cleanup order (Adobe refuses to delete a resource while a library still holds
  its revision): delete the heal **library** first (name starts `AEP Auto-Heal …`), then the
  `AEP Heal` rule and data element. Ask Claude to run the cleanup — it has the exact script.

## 5. Success criteria checklist

- [ ] `FINAL STATUS: HEALED`
- [ ] proof `PASS = 1`, evidence carries the run's correlation id
- [ ] negative control `ok: true` (no unrelated tracking fired)
- [ ] rollback `deleted` lists the rule + data element
- [ ] post-run `active leftovers: NONE` and `bundle restored: True`

If all five hold, the end-to-end auto-heal works live and leaves no trace.

---

## Notes / current limits (2026-07-05)

- This runbook uses the **reference recipe** (`aep_button_click_tracking`) directly. The next
  milestone is **audit-driven**: run a real audit on xerabank so it detects the gap and heals
  what it finds (not yet wired into this script).
- **Edge delivery receipts:** the proof now reads Adobe's response (2026-07-05 fix). Receipt
  validation is OFF by default (`AEP_HEAL_EDGE_VALIDATION` env flag) — turn it on to also require
  that Adobe *accepted* the beacon, not just that it was sent.
- The three dev environments on the property: `EN71c9d38a…` is held by a colleague's
  "true_measure library" (untouched); we use the free `EN5dfa6009…`. Don't repoint the site's
  snippet without also updating the runner's `ENVIRONMENT_ID`.
