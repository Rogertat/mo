# AEP Auto-Heal — How It Actually Works, Click by Click

_Written 2026-07-02 (hands-free session). This is the plain-language, end-to-end explanation you
asked for: what happens when you press **Auto Heal Now**, which credentials it asks for, whether we
already have them, where each request goes, what gets created in Adobe, and what is still missing
before it works for real. Everything below was verified against the current code, not older docs._

---

## 1. The one-paragraph version

When you click **Auto Heal Now** on an AEP audit finding, the app takes the failed findings you
selected, looks up a matching **fix recipe** (e.g. "button clicks are not tracked → add a click
rule that sends a `linkClicks` event"), logs into Adobe with the saved API credentials, and then —
inside your Adobe Launch property — **creates an XDM data element + a Web SDK rule, builds a
library, and publishes it to staging**. Afterwards, a separate read-only "proof" step opens the
website in a headless browser, performs the interaction (clicks the button), and checks that the
new tracking beacon really fires **with a hidden fingerprint** (`healCorrelationId`) proving it
came from *our* fix. If the proof fails, the fix can be rolled back automatically.

**Today, the Adobe-write part runs in simulation (mock) mode.** Everything is wired and tested,
but no real change is made in Adobe yet — deliberately, because the only Launch properties our key
can see are **live client production properties** (banks/enterprises), and writing to those is
forbidden. Flipping to real writes is a config change once we have a safe test property. Details
in §7.

---

## 2. What happens on screen, step by step

1. **You run an AEP audit** (Audit → results). Failed rows show an **Auto Heal Now** button.
2. **First time only — the connect dialog.** If no Adobe configuration is saved for the project,
   clicking Auto Heal opens **"Connect with AEP Web SDK"**. This is where the credentials are
   entered (see §3). They are saved to the database (table `autotag_configure`, JSON column
   `auto_tag_schema_details`) — **not** to `.env`.
3. **You confirm the heal.** The UI collects the selected findings (scenario ids, categories) and
   calls the backend: `POST /api/autotag/aep/trigger-implementation`.
4. **The backend heals in the background** (§4) and the UI polls a progress dialog
   (`implementation-status`) until it says completed / failed.
5. **Verification and rollback** are separate actions (§5): the runtime proof runs via
   `POST /api/autotag/aep/heal-runtime-proof` (read-only browser check) or the scheduled re-check;
   rollback via `POST /api/autotag/aep/rollback`.

---

## 3. The credentials — what it asks for, why, and whether we have them

The connect dialog asks for these fields. They all end up in `auto_tag_schema_details`:

| Field in the dialog | What it is used for | Do we have it? |
|---|---|---|
| **Client ID** (`client_id`) | Identifies our Adobe API project when logging in (IMS) and on every Reactor/Platform call (`x-api-key` header) | ✅ Yes — `e6658088e43947e1a735fb03d55a22bc` |
| **Client Secret** (`client_secret`) | The password half of the API login | ✅ Yes (you have it; it has been used in testing — **rotate it** at some point and keep it out of git/docs) |
| **Scope** (`scope`) | Which permissions the login token asks for | ✅ Yes — the value you have is exactly the app's built-in default (`AdobeID,openid,read_organizations,…`) |
| **Organization ID** (`organization_id`) | Your Adobe org (`71A2F92C57DB73627F000101@AdobeOrg`) — sent as `x-gw-ims-org-id` on Platform calls | ✅ Yes |
| **Company ID** (`company_id`) | The Reactor "company" that owns the Launch properties (`COb1810b6d6b6e44b396ec27f59817a292`) — used to list properties | ✅ Yes |
| **Launch property** (pick from a list) | **Which Launch property the fix is written INTO.** The dialog fetches the list live from Reactor | ⚠️ **This is the dangerous one.** The 25 properties our key can see are **live client production sites**. We must NEVER pick one of those. We need a **throwaway test property** (see §7) |
| **Sandbox name** (`x_sandbox_name`, AEP-only field) | Which AEP sandbox Platform-side calls target | ✅ Defaults to `xerago3`; your free-trial sandbox (applied 2026-06-30) can replace it once granted |
| **Report suites (dev/staging/prod)** | **Left EMPTY for AEP on purpose** — empty report suites are the internal marker that routes the deploy down the AEP Web SDK path instead of the classic Analytics path | ✅ Nothing needed. (The `ageo1xxsindigitalanalytics` suite you listed belongs to the classic **Adobe Analytics** flow, not AEP) |

Two things from your list that the API flow does **not** use:

- **`digitalanalytics@xerago.com` / its password** — that is a human UI login for experience.adobe.com.
  The backend never uses a username/password; it authenticates server-to-server with client id +
  secret. Keep it for checking results in the Adobe UI by hand.
- **Technical account id** — not required for our OAuth server-to-server login.

**Bottom line: we have every credential the dialog asks for.** What we do *not* have is (a) a safe
Launch property to write into, and (b) the AEP Platform API entitlement (see §7).

---

## 4. What the backend actually does after you click (the heal pipeline)

`POST /api/autotag/aep/trigger-implementation` → background task → these steps in order:

### Step 1 — Log into Adobe (ALWAYS real, even in mock mode)
`POST https://ims-na1.adobelogin.com/ims/token/v3` with `client_id`, `client_secret`, `scope`.
Returns a bearer token. If the secret is wrong, the heal fails right here with
"Authentication failed". *(This is a real network call every time — so a heal run always proves
the credentials work, even when the writes are simulated.)*

### Step 2 — Build the heal plan (pure logic, no network)
`build_aep_heal_plan` maps each selected finding to a **recipe**. Resolution order: exact
scenario id → alias → keyword ("click", "scroll", "hover"…) → the finding's interaction key
(`button_click`, `dropdown`, `form`…). There are currently **15 recipes**:

| # | Recipe | Fixes | What it creates |
|---|---|---|---|
| 1 | `aep_button_click_tracking` | Button/CTA/link clicks not tracked | click rule → `web.webInteraction.linkClicks` event |
| 2 | `aep_page_view` | Page views not sent | page-load rule → `pageViews` event |
| 3 | `aep_form_submit_classified` | Form submits | submit rule → `formSubmit` event |
| 4 | `aep_form_start_tracking` | Form starts | field-focus rule → `formStart` event |
| 5 | `aep_form_field_error_tracking` | Field validation errors | change rule → `formError` event |
| 6 | `aep_form_load_tracking` | Form views | form-view rule → `formView` event |
| 7 | `aep_form_abandon_tracking` | Form abandons | blur rule → `formAbandon` event |
| 8 | `aep_internal_search_classified` | Site search not tracked | submit rule → `internalSearch` event |
| 9 | `aep_scroll_depth` | Scroll depth not tracked | scroll rule → `scroll` event |
| 10 | `aep_commerce_events_classified` | Commerce events missing | page-load rule → `commerce.productViews` |
| 11 | `aep_hover_tracking` | Hover not tracked | mouseover rule → `hover` event |
| 12 | `aep_dropdown_tracking` | Dropdown selections | dropdown-selector click rule |
| 13 | `aep_location_tracking` | Store/branch locator clicks | location-selector click rule |
| 14 | `aep_duplicate_events` | Same event fired 2+ times | *corrects* the existing rule (dedupe) — no new rule |
| 15 | `aep_excessive_firing` | Event spam (>2/s) | *corrects* the existing rule (throttle) |

Infrastructure findings (datastream/config/schema problems) intentionally get **no recipe** —
those are "Tier 3", blocked on the Platform entitlement.

### Step 3 — Write the fix into Adobe Launch (mock today, real later)
For each recipe, via the **TagsClient** (`TAGS_MODE=mock` → simulated with realistic fake IDs;
`live` → real `reactor.adobe.io` calls):

1. **Find the Web SDK (alloy) extension** on the property — reuse it, never reinstall.
   `GET /properties/{id}/extensions`
2. **Create an XDM data element** — the payload of the new event, e.g. "AEP Heal - Link Clicks
   XDM" with `web.webInteraction.linkClicks = 1` **plus the hidden fingerprint**
   `_{tenant}.healCorrelationId = <unique id>`. `POST /properties/{id}/data_elements`
3. **Create a rule** ("AEP Heal - Button Click Tracking"): a **trigger** (Core click event on
   `a, button, [role=button]…` — or scroll / submit / mouseover / the dropdown & location
   selectors, per recipe) plus an **action** (Web SDK "Send Event" using that data element).
   `POST /properties/{id}/rules` + two `POST /properties/{id}/rule_components`
4. **Build & publish to staging** — `POST /properties/{id}/libraries`, add the new resources,
   build. `publish_environment` comes from the UI (default `staging`; production would need the
   approval workflow).
5. **Record a manifest** — every created id is written into a rollback manifest, persisted in the
   DB (`completion_details.aep_heal_manifest`) together with the correlation id and the healed URL.

### Step 4 — Done (status "completed")
The UI progress dialog shows completion. Note what did **not** happen yet: nobody has verified
the fix actually works on the website. That's deliberate — Launch takes time to propagate a new
library, so proving immediately would false-fail and roll back a good fix.

### Sanity check — is this the *correct* way to auto-heal? (yes, and here's why)

This is not a flow we invented. On a Web SDK site, **tracking behaviour lives in the Launch
property, not in the page's source code** — the website only carries one `<script>` tag (the
"embed code") that downloads whatever the property publishes. So when an Adobe consultant fixes
"button clicks aren't tracked" **by hand**, they do exactly these steps in the browser:

1. Log in to experience.adobe.com → **Data Collection** → open the property.
2. Create a **data element** describing the event payload (the XDM object).
3. Create a **rule**: *Event* = Core extension "Click" on a CSS selector, *Action* = Web SDK
   extension "Send Event" using that data element.
4. Add both to a **library**, press **Build**, publish it through dev → staging → production.

Our pipeline performs those same steps through **Adobe's official Reactor API**
(`reactor.adobe.io`) — the API Adobe publishes precisely so this can be automated. The only other
way to add tracking would be editing the website's own source code (inserting `alloy("sendEvent")`
calls into the site's JS), which no external tool can do — that's exactly the problem tag managers
like Launch exist to solve.

**What this flow honestly cannot fix** (so you know the boundary):
- **Removing bad calls fired by the site's own code.** Launch can only *add or change its own
  rules*. If the website's JS itself fires a duplicate or empty-field beacon (vasopotweb does
  both), we can deploy a *correct* event beside it, but we cannot delete the site's broken call —
  that needs a site-side code fix.
- **Data that exists nowhere on the page.** A rule can grab the button label, the URL, the page
  title. It cannot conjure a product price the page never renders or exposes in a data layer.

### Worked example — healing one button click, end to end (the "W" button on vasopotweb)

The audit found: clicking **W** (wishlist) sends **no click event** — only a stray scroll beacon —
so the row is FAIL, interaction key `card_click`, gap `wrong_event`. You tick it and press
**Auto Heal Now**. Here is every hop, in order, assuming live mode:

| # | Where it goes | What it does |
|---|---|---|
| 1 | *(no network)* | `card_click` → recipe **`aep_button_click_tracking`** (all 11 click sub-types — button, text link, logo, card, hero, popup, phone, WhatsApp, back-to-top, image, generic CTA — fan into this one recipe; they differ in *detection*, but the *cure* is the same kind of rule) |
| 2 | `ims-na1.adobelogin.com/ims/token/v3` | Real login with client id + secret → bearer token |
| 3 | `reactor.adobe.io` → `GET /properties/{id}/extensions` | Find the already-installed **Web SDK (alloy) extension** — reused, never reinstalled |
| 4 | `POST /properties/{id}/data_elements` | Create **"AEP Heal - Link Clicks XDM"** — the event payload: `eventType: web.webinteraction.linkClicks`, `web.webInteraction.name` (the control's label), `.linkClicks.value: 1`, **plus the hidden `_xerago.healCorrelationId` fingerprint** |
| 5 | `POST /properties/{id}/rules` + 2× `POST /rule_components` | Create rule **"AEP Heal - Button Click sendEvent"**: EVENT = Core click on a button/link selector; ACTION = Web SDK **Send Event** with the step-4 data element as its XDM |
| 6 | `POST /properties/{id}/libraries` → add resources → build | Adobe compiles a **new JS bundle** onto `assets.adobedtm.com` and transitions it to the chosen environment (staging by default) |
| 7 | *(nothing — this is the magic)* | **No change is made to the website itself.** Its existing embed `<script>` simply downloads the new bundle on the next page load. Visitor clicks W → the new rule fires → alloy sends the event to `edge.adobedc.net/ee/…/v1/interact` with the datastream id → the Edge writes it into the dataset |
| 8 | Proof (`/aep/heal-runtime-proof`) | Headless browser opens the page, clicks W, and PASSes only if a `linkClicks` event **carrying our healCorrelationId** fires **and the Edge accepted it**. FAIL → rollback deletes exactly the step-4/5 resources and republishes |

And the other two vasopot findings, for contrast:

- **ADD TO CART — `missing_field`** (fires `linkClicks` but with an empty name): there is no
  Tier-2 "field-fix" recipe yet, so this routes to the same Tier-1 click recipe — we deploy a
  *correct* fully-populated event beside the site's broken one. Editing the site's own broken call
  from Launch is impossible (see the boundary above).
- **HOME — `duplicate_tracking`** (fires twice per click): routes to Tier-2
  **`aep_duplicate_events`**, which *corrects an existing Launch rule* (dedupe) instead of adding
  one. That works when the duplicate comes from a Launch rule; on vasopot the double-fire comes
  from the **site's own code**, so no Launch write can remove it — the heal reports it as needing
  a site-side fix rather than pretending.

---

## 5. Proving the fix worked (the closed loop)

- **`POST /api/autotag/aep/heal-runtime-proof`** (or the scheduled re-check, when
  `AEP_HEAL_RECHECK_ENABLED=true`): opens the healed page in a headless browser, performs the
  recipe's interaction (click / scroll / hover / submit…), and watches the Adobe Edge beacons
  (`/ee/v1/interact`). **PASS** needs the expected event type at least twice **carrying our
  `healCorrelationId`** — so a pre-existing rule can't masquerade as our fix. A negative control
  flags "bleed" (events firing without our id). Since 2026-07-02 the proof also reads the **Edge
  reply**: if Adobe positively rejected the beacon (HTTP 400/403 or an `errors` array), a would-be
  PASS is downgraded — "we sent it" is no longer enough, Adobe must have accepted it.
- **`POST /api/autotag/aep/rollback`**: deletes exactly the rules/data elements in the manifest,
  restores any Tier-2-corrected rules, republishes. The orchestrator (`AepHealOrchestrator`) can
  do deploy→prove→score→rollback automatically in one run; the production UI currently does
  deploy and proof as separate actions.

---

## 6. Which switches control all this (current defaults)

| Switch | Default today | Meaning |
|---|---|---|
| `TAGS_MODE` | **mock** | The Launch writes in §4 are simulated. `live` = real Reactor writes. **No auto mode, on purpose.** |
| `AEP_MODE` | auto → resolves to **mock** | Platform-side calls (schema/datastream). Auto probes the API; since our key gets 403, it stays mock. |
| `AEP_HEAL_ENABLED` | **false** | Only gates the *generic* resolver path (colleague's framework). The Auto Heal button's endpoint builds its plan directly and does **not** need this flag. |
| `AEP_HEAL_RECHECK_ENABLED` | **false** | Scheduled automatic re-proof stays off. |
| `AEP_HEAL_EDGE_VALIDATION` | **true** (flipped 2026-07-02) | Beacons Adobe rejected don't count as proof — in the heal proof *and* in audit detection. |
| `AEP_UNIFIED_PRESENCE` | **true** (flipped 2026-07-02) | Deep audit and quick scan share one "AEP is present" definition. |

**So if you click Auto Heal Now today:** credentials are checked for real (IMS login), the plan
is built for real, the Launch writes are **simulated** with fake ids, a manifest/correlation id is
persisted, and the UI reports success. Adobe itself is untouched. That is the intended safe state.

---

## 7. What is missing before it works for real (the honest gap list)

1. **A throwaway Launch test property.** Why this matters so much, in plain words: a Launch
   property is a **container of JavaScript that every visitor of the connected website downloads**.
   "Publish" literally means *ship new code to a live site*. The 25 properties our API key can see
   belong to live client sites (banks/enterprises) — publishing our heal rule into one would make
   it run in every real customer's browser. So before `TAGS_MODE=live` can ever be set, we need a
   property whose embed code is only on a page we own. Creating one is **free and takes minutes**
   for someone with admin rights in Data Collection — it is an org/permissions task, not a code
   task. **UPDATE 2026-07-02 — SOLVED:** the digital analytics team provided exactly this — an
   empty Launch property **"sandboxprovision - Demo System - Xerago (web-enablement)"**
   (`PRfad223143a5841d89265b36e0960a9eb`) in demo org `65B229AE5ED637A00A495E96@AdobeOrg` (the
   same org that serves vasopotweb). Its dev embed code has been added to the xerabank test site
   (`xerabank.xerago.com`, repo cloned to Desktop). Remaining for live writes: **API credentials
   for that demo org** (an API project in its Developer Console with the Tags/Reactor service),
   since our stored credentials belong to the main org and cannot see this property.
2. **AEP Platform API entitlement (403 today).** One key, two doors. Door 1 — the **Tags/Reactor
   API** (`reactor.adobe.io`, everything in §4) — is **open**: our key authenticates and lists
   properties successfully. Door 2 — the **AEP Platform API** (`platform.adobe.io`: schemas,
   datasets, datastreams, and querying whether healed data actually *landed* in the dataset) —
   returns **403 "Api Key is invalid"**, which in Adobe-speak means the Developer Console project
   simply doesn't have the "Adobe Experience Platform API" service added (plus product-profile
   access to the sandbox). Important consequence: **all 15 heal recipes only need door 1** — for a
   button-click heal the entitlement is *not* a blocker; only the test property is. Door 2 is
   needed for Tier-3 fixes (datastream/schema/dataset problems) and for dataset-level verification.
   Fix: an Adobe System Admin adds the service in Developer Console — or your **free-trial sandbox
   application (2026-06-30)** comes through.
3. **One supervised live validation (Plan Phase 6).** The three payload shapes that were written
   to spec but never sent to a real Adobe (alloy send-event field shapes, publish-to-staging
   transition, datastream payload) should be validated read-only first, then one guarded
   deploy→prove→rollback run on the test property. Also resolves the real `_{tenant}` name for
   the correlation field (currently defaulting to `_xerago`).
4. **Small wiring niceties (code, low risk):** the UI does deploy and proof as two separate calls —
   an automatic "prove after N minutes and roll back on failure" scheduler exists behind
   `AEP_HEAL_RECHECK_ENABLED` but is dark; turning it on is a config choice after Phase 6.

---

## 8. Where things live (for the next session)

- **UI:** `frontend/components/audit-results-real.tsx` (Auto Heal Now / connect dialog),
  `frontend/components/auto-tag-configure-form.tsx` (credential form),
  `frontend/lib/audit-auto-heal-service.ts` (the API calls).
- **Routes:** `backend/routers/autotag_routes.py` — `/aep/trigger-implementation`,
  `/aep/heal-runtime-proof`, `/aep/rollback`.
- **Pipeline:** `backend/services/aep_heal_plan.py` (recipes) → `aep_heal_setup.py`
  (apply/publish/rollback) → `backend/autotag_main.py` (Reactor/IMS calls) →
  `aep_heal_runtime_proof.py` + `aep_heal_proof_driver.py` (proof) →
  `aep_heal_orchestrator.py` (closed loop).
- **Credentials at rest:** DB `autotag_configure.auto_tag_schema_details` (JSON), read by
  `resolve_adobe_credentials_from_storage` in `backend/autotag_main.py`.
- **Safety switches:** `backend/env_defaults.py`.
