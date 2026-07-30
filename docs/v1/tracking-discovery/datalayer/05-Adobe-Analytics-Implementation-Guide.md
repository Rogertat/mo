# Adobe Analytics Implementation Guide

**Version:** 1.0.0
**Date:** 2026-07-02
**Audience:** Adobe Launch / AppMeasurement implementers, Adobe Analytics
admins, QA.
**Project:** `Citibank` (and any future consumer using the same taxonomy).

---

## 1. Property & report suite prerequisites

1. **Report Suite:** active, fully-provisioned, processed at hourly granularity
   or finer.
2. **eVars 40–43, 46, 50, 20–23** allocated; not expired. Allocation matrix
   below in § 3.
3. **Events 8, 20–23, 40–46** enabled in Report Suite settings.
4. **AppMeasurement.js:** v2.22 or later. Loaded via Adobe Launch.
5. **Adobe Launch property:** Web property, library type *Hosted*.
6. **DataLayer:**
   ```js
   window.adobeDataLayer = window.adobeDataLayer || [];
   ```
   Pushes flow through Adobe Client-Side Web SDK Web SDK
   (`alloy("sendEvent")`) OR via AppMeasurement `s.tl` rule actions.
   Choose one path per project; do NOT mix.

> This guide describes the **AppMeasurement path**, which mirrors the legacy
> "Citibank Project" tech spec. An AEP Web SDK variant is in
> `../06-Parity-Matrix.md` § 4.

---

## 2. AppMeasurement variable map

For every event the implementation must populate the following before calling
`s.t()` or `s.tl()`. The values come from the
`adobeDataLayer.push({ event, ... })` payload via data-element mappings in
Adobe Launch.

### 2.1 Standard mappings

| AppMeasurement var | Source payload key | Constant / example |
|---|---|---|
| `s.eVar40` | `form.name` | `"<Form Name>"` |
| `s.eVar41` | `form.category` | `"<Form Category>"` |
| `s.eVar42` | `form.applicationStatus` | `"<Application Status>"` |
| `s.eVar43` | `form.fieldAbandonment` | `"<Field Abandonment>"` |
| `s.eVar46` | `form.validationError` | `"<Validation Error Name with Field Name>"` |
| `s.eVar20` | `internalCampaign.category` | `"<Internal Campaign Category>"` |
| `s.eVar21` | `internalCampaign.title` | `"<Internal Campaign Title>"` |
| `s.eVar22` | `internalCampaign.ctatext` | `"<Internal Campaign CTA Text>"` |
| `s.eVar23` | `internalCampaign.slot` | `"<Internal Campaign Slot>"` |
| `s.eVar50` | `searches.withResult` / `searches.withoutResult` / `search.resultClick` | `"<Search Keyword>"` |

### 2.2 Event numbers

| AppMeasurement `s.events` | Trigger event key | Notes |
|---|---|---|
| `event40` | `formLoad` | |
| `event41,event8` | `formStart` | Both required (counter `event8`). |
| `event42` | `formComplete` | |
| `event43` | `formStepsComplete` | |
| `event44` | `formAbandonment` | Link beacon only (`pe=lnk_o`). |
| `event45` | `formCompletionTime` | |
| `event46` | `formValidationError` | |
| `event20` | `internalcampaignClick` | Link beacon only. |
| `event21` | `searcheswithResult` | |
| `event22` | `searcheswithoutResult` | |
| `event23` | `searchresultClick` | Link beacon only. |

---

## 3. Per-event Launch rule

A Launch rule has three columns: **Event**, **Condition**, **Action**. Create
one rule per interaction.

### 3.1 Form Load (`event40`)

```
Event:    Custom Event = formLoad   (from adobeDataLayer)
Action:
    - Set s.eVar40 = {{DL form.name}}
    - Set s.eVar41 = {{DL form.category}}
    - Set s.eVar42 = {{DL form.applicationStatus}}
    - Set s.eVar43 = {{DL form.fieldAbandonment}}
    - Set s.eVar46 = {{DL form.validationError}}
    - Set s.linkTrackVars = "events,eVar40,eVar41,eVar42,eVar43,eVar46"
    - Clear s.events; Set s.events = "event40"
    - Send Beacon (s.t)            <-- page-view beacon
```

### 3.2 Form Start (`event41, event8`)

Identical to §3.1 except the last two action steps:

```
    - Set s.linkTrackVars = "events,eVar40,eVar41,eVar42,eVar43,eVar46"
    - Clear s.events; Set s.events = "event41,event8"
    - Send Beacon (s.t)
```

### 3.3 Form Complete (`event42`)

```
    - Set s.linkTrackVars = "events,eVar40,eVar41,eVar42,eVar43,eVar46"
    - Clear s.events; Set s.events = "event42"
    - Send Beacon (s.t)
```

### 3.4 Form Steps Complete (`event43`)

Same eVars as §3.1. Set `s.events = "event43"`. Optionally store step index in
`eVar44` and step name in `eVar45` (project-configurable). Beacon `s.t`.

### 3.5 Form Abandonment (`event44`)

```
    - Set s.linkTrackVars = "events,eVar40,eVar41,eVar42,eVar43,eVar46"
    - Clear s.events; Set s.events = "event44"
    - Send Beacon (s.tl, linkType="o")   <-- LINK beacon, pe=lnk_o
```

> Without linkType `"o"`, the beacon will be classified as a page view and
> inflate bounce/exit metrics. See § 6 for the exact AppMeasurement code.

### 3.6 Form Completion Time (`event45`)

Same eVars as §3.1. Add a custom eVar to surface `form.completionTimeMs` if
the implementation requires a numeric view. Beacon `s.t`.

### 3.7 Form Validation Error (`event46`)

Same eVars as §3.1. Set `s.events = "event46"`. Beacon `s.t`.

### 3.8 Internal Campaign Click (`event20`)

```
Event:    Click - Filter "Internal Campaign Slot" present (or custom event = internalcampaignClick)
Action:
    - Set s.eVar20 = {{DL internalCampaign.category}}
    - Set s.eVar21 = {{DL internalCampaign.title}}
    - Set s.eVar22 = {{DL internalCampaign.ctatext}}
    - Set s.eVar23 = {{DL internalCampaign.slot}}
    - Set s.linkTrackVars = "events,eVar20,eVar21,eVar22,eVar23"
    - Clear s.events; Set s.events = "event20"
    - Send Beacon (s.tl, linkType="o")   <-- LINK beacon
```

### 3.9 Searches with Result (`event21`)

```
Event:    Custom Event = searcheswithResult
Action:
    - Set s.eVar50 = {{DL searches.withResult}}
    - Set s.linkTrackVars = "events,eVar50"
    - Clear s.events; Set s.events = "event21"
    - Send Beacon (s.t)
```

### 3.10 Searches without Result (`event22`)

Same as §3.9 with `searches.withoutResult` and `s.events = "event22"`.

### 3.11 Search Result Click (`event23`)

```
Event:    Click on [data-search-results] a / button, or custom event = searchresultClick
Action:
    - Set s.eVar50 = {{DL search.resultClick}}
    - Set s.linkTrackVars = "events,eVar50"
    - Clear s.events; Set s.events = "event23"
    - Send Beacon (s.tl, linkType="o")
```

---

## 4. Data elements in Adobe Launch

Create these **Data Elements → Add** to expose the `adobeDataLayer` payload
keys to rule actions:

| Data element name | Path | Used by events |
|---|---|---|
| `DL form.name` | `_satellite.getVar("adobeDataLayer.form.name")` | 1–7 |
| `DL form.category` | `_satellite.getVar("adobeDataLayer.form.category")` | 1–7 |
| `DL form.applicationStatus` | `_satellite.getVar("adobeDataLayer.form.applicationStatus")` | 1–7 |
| `DL form.fieldAbandonment` | `_satellite.getVar("adobeDataLayer.form.fieldAbandonment")` | 1–7 |
| `DL form.validationError` | `_satellite.getVar("adobeDataLayer.form.validationError")` | 1–7 |
| `DL internalCampaign.category` | `_satellite.getVar("adobeDataLayer.internalCampaign.category")` | 8 |
| `DL internalCampaign.title` | `_satellite.getVar("adobeDataLayer.internalCampaign.title")` | 8 |
| `DL internalCampaign.ctatext` | `_satellite.getVar("adobeDataLayer.internalCampaign.ctatext")` | 8 |
| `DL internalCampaign.slot` | `_satellite.getVar("adobeDataLayer.internalCampaign.slot")` | 8 |
| `DL searches.withResult` | `_satellite.getVar("adobeDataLayer.searches.withResult")` | 9 |
| `DL searches.withoutResult` | `_satellite.getVar("adobeDataLayer.searches.withoutResult")` | 10 |
| `DL search.resultClick` | `_satellite.getVar("adobeDataLayer.search.resultClick")` | 11 |

> When using the **AEP Web SDK** instead of AppMeasurement, replace `_satellite.getVar(...)`
> with the XDM-mapped equivalents (see [06-Parity-Matrix.md](./06-Parity-Matrix.md) § 4).

---

## 5. Allocation matrix (eVars)

| eVar | Line of business | Allocation | Expire |
|---|---|---|---|
| 20 | Internal Campaign Category | Visit | After 31 days |
| 21 | Internal Campaign Title | Visit | After 31 days |
| 22 | Internal Campaign CTA Text | Visit | After 31 days |
| 23 | Internal Campaign Slot | Visit | After 31 days |
| 40 | Form Name | Visit | After 31 days |
| 41 | Form Category | Visit | After 31 days |
| 42 | Application Status | Visit | After 31 days |
| 43 | Field Abandonment | Visit | After 31 days |
| 46 | Validation Error (with Field) | Visit | After 31 days |
| 50 | Search Keyword | Visit | After 31 days |

> If the project cannot claim eVar 50 for search keywords (collides with an
> existing eVar), the blueprint registry should be updated to point at the
> new slot before the contract generator runs.

---

## 6. AppMeasurement code skeleton for link beacons

When the Launch rule action set `s.tl(..., "o")` is not configurable (very old
Launch installations), use this manual code in a Custom Code action:

```js
// Custom Code action — only for Form Abandonment / Internal Campaign / Search Result Click
s.linkTrackVars = "events,eVar40,eVar41,eVar42,eVar43,eVar46";   // adjust per event
s.linkTrackEvents = "event44";                                   // adjust per event
s.events = "event44";                                            // adjust per event
s.tl(true, "o", "<linkName>");
```

If `<linkName>` is non-empty, the report's **Custom Links** report will
include the events under that name. Leave it empty to attribute to the
*Non-typed* report.

---

## 7. Cross-domain handling

For forms that submit to a different domain (rare, but possible for OAuth
hand-offs):

1. Call `s.useLinkTrackVars = true` so eVars persist across domains.
2. Configure **Cross-Domain Tracking** in the Report Suite.
3. `s.linkTrackVars` MUST include every eVar in § 2.1 — do not omit
   `eVar40`–`eVar43` or `eVar46`.

---

## 8. Publishing checklist (Launch)

Before clicking **Save and Build to Library**:

- [ ] All 11 data elements created.
- [ ] All 11 rules created (or fewer if multiple data-layer events share one
      rule — use the Custom Event condition for `formLoad`, `formStart`,
      `formComplete`, `formStepsComplete`, `formAbandonment`,
      `formCompletionTime`, `formValidationError`, `searcheswithResult`,
      `searcheswithoutResult`).
- [ ] Three rules use `s.tl(..., "o")` for transport: abandonment, internal
      campaign, search result click.
- [ ] eVar and event allocations confirmed in Admin Console.
- [ ] Library approved via **Submit for Approval → Approve → Publish**.
- [ ] Tag manager changes documented in
      [08-QA-and-Validation-Playbook.md](./08-QA-and-Validation-Playbook.md).

---

## 9. AEP Web SDK variant (appendix)

If the project migrates to Adobe Experience Platform Web SDK, replace each
`Send Beacon (s.t / s.tl)` action with the following:

```js
alloy("sendEvent", {
  xdm: { eventType: "form.load" /* per row below */ },
  data: {
    form: {
      name: "{{DL form.name}}", category: "{{DL form.category}}",
      applicationStatus: "{{DL form.applicationStatus}}",
      fieldAbandonment: "{{DL form.fieldAbandonment}}",
      validationError: "{{DL form.validationError}}"
    }
  }
});
```

`eventType` mapping for AEP:

| AppMeasurement event | AEP eventType | AEP data payload key |
|---|---|---|
| `event40` | `form.load` | `data.form.*` |
| `event41,event8` | `form.start` | `data.form.*` |
| `event42` | `form.complete` | `data.form.*` |
| `event43` | `form.stepsComplete` | `data.form.*` |
| `event44` | `form.abandonment` | `data.form.*` |
| `event45` | `form.completionTime` | `data.form.*` |
| `event46` | `form.validationError` | `data.form.*` |
| `event20` | `internalCampaign.click` | `data.internalCampaign.*` |
| `event21` | `search.withResult` | `data.searches.*` |
| `event22` | `search.withoutResult` | `data.searches.*` |
| `event23` | `search.resultClick` | `data.search.*` |

AEP parity vs AppMeasurement:

| AppMeasurement | AEP XDM |
|---|---|
| `eVar40`–`eVar43, eVar46` | experienceEvent.custom.form.{name,category,applicationStatus,fieldAbandonment,validationError} |
| `eVar20`–`eVar23` | experienceEvent.custom.internalCampaign.{category,title,ctatext,slot} |
| `eVar50` | experienceEvent.custom.search.keyword |
