# backend/tools

Developer tools (not imported by the app).

## audit_oracle.py — interaction-detection oracle

Verifies that the audit's **interaction probes** agree with the **real tracking** a site emits, and
flags false positives / false negatives. It's the harness used to find and fix the navigation
page-view counting bugs documented in [`docs/Interaction-Detection-Accuracy.md`](../../docs/Interaction-Detection-Accuracy.md).

### Run

```bash
# from the repo root, using the project venv (Playwright + Chromium required)
backend/venv/Scripts/python.exe backend/tools/audit_oracle.py <URL> [<URL> ...]
```

```powershell
# Windows PowerShell
& ".\backend\venv\Scripts\python.exe" ".\backend\tools\audit_oracle.py" "https://luma.enablementadobe.com/"
```

### What it does (per URL)
1. **Ground truth** — opens the page in Chromium, **blocks navigation** (so a click's beacon can't be
   lost to a page unload), performs each interaction (scroll / hover / form / search / link & button
   clicks), and classifies every analytics beacon by **reading its payload**: AEP XDM `eventType`,
   Adobe Analytics `pe=`, GA4 `en=`. An interaction is "tracked" only if a real, non-page-view,
   non-housekeeping event fired.
2. **Project probes** — runs the real `run_interaction_probes` + internal-search + hover-subtype
   probes and reads each PASS/FAIL.
3. **Mismatches** — `false_positive` (probe PASS but not tracked) / `false_negative` (probe FAIL but
   tracked). Exit code is `1` if any URL had a mismatch, else `0` (handy for CI).

Output: a human summary plus a JSON blob between `<ORACLE_JSON> … </ORACLE_JSON>`.

### Notes
- **Read-only**: it only navigates and clicks the target site; it never writes to the site or to Adobe.
- Ground truth is **per interaction family** (any link/button click vs any hover vs search), not
  per-element — so a click-family `false_negative` can be a coarseness artifact rather than a real
  bug. See the doc above.
- Some sites block headless Chromium (Akamai/Cloudflare); those report `reachable=false` and are
  skipped gracefully.
