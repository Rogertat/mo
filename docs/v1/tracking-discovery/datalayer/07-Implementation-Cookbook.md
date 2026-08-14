# Implementation Cookbook

**Version:** 1.0.0
**Date:** 2026-07-02
**Audience:** Frontend engineers wiring up the data layer on the page.
**Goal:** Provide copy-paste-grade code for every event in both `dataLayer`
and `adobeDataLayer`. Where the API of the two diverges, both versions are
shown side-by-side.

---

## 0. Bootstrap

```html
<!-- index.html / header -->
<script>
  // GTM
  window.dataLayer = window.dataLayer || [];
  // Adobe
  window.adobeDataLayer = window.adobeDataLayer || [];
</script>
```

Both arrays must be initialised **before** any GTM / Launch container code
loads. The bootstrap is platform-agnostic.

---

## 1. Form events (1–7)

### 1.1 formLoad

**Trigger:** `DOMContentLoaded` after the form has mounted.

```js
// GTM
window.dataLayer.push({
  event: "formLoad",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "",
          validationError: "" }
});

// Adobe
window.adobeDataLayer.push({
  event: "formLoad",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "",
          validationError: "" }
});
```

### 1.2 formStart

**Trigger:** First `focus` or `input` inside the form.

```js
function attachFormStart(formEl, formMeta) {
  const handler = () => {
    const payload = {
      event: "formStart",
      form: { ...formMeta, fieldAbandonment: "", validationError: "" }
    };
    window.dataLayer.push(payload);
    window.adobeDataLayer.push(payload);
    formEl.removeEventListener("focusin", handler);
    formEl.removeEventListener("input", handler);
  };
  formEl.addEventListener("focusin", handler, { once: true });
  formEl.addEventListener("input", handler, { once: true });
}
```

### 1.3 formComplete

**Trigger:** Successful submit.

```js
async function onSubmitSucceeded(formEl, formMeta) {
  const payload = {
    event: "formComplete",
    form: { ...formMeta, applicationStatus: "submitted",
            fieldAbandonment: "", validationError: "" }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

### 1.4 formStepsComplete

**Trigger:** "Next" handler in a multi-step form.

```js
function onStepAdvanced(formMeta, stepNumber, stepName) {
  const payload = {
    event: "formStepsComplete",
    form: { ...formMeta, stepNumber, stepName,
            fieldAbandonment: "", validationError: "" }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

### 1.5 formAbandonment — **`pe=lnk_o` transport**

**Trigger:** `beforeunload` while form is dirty (alternative signals in
`03-Per-Interaction-Reference.md` § 5).

```js
window.addEventListener("beforeunload", () => {
  const dirty = formEl?.matches(".dirty");
  if (!dirty) return;
  const lastField = formEl?.dataset.lastField ?? "";
  const payload = {
    event: "formAbandonment",
    form: { ...formMeta, fieldAbandonment: lastField,
            validationError: "" }
  };
  // Order matters: push to GTM first so the GA4 hit is queued
  // before the unload fires; Adobe's sendBeacon-based pipeline
  // handles the rest on its own.
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
});
```

> The Adobe `s.tl(..., "o")` rule will fire AFTER the data-layer push, so
> the `eVar43 = <Field Abandonment>` value will be populated at beacon time.

### 1.6 formCompletionTime

**Trigger:** Right after `formComplete`.

```js
async function reportCompletionTime(formMeta, startTs) {
  const completionTimeMs = Date.now() - startTs;
  const payload = {
    event: "formCompletionTime",
    form: { ...formMeta, completionTimeMs,
            fieldAbandonment: "", validationError: "" }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

### 1.7 formValidationError

**Trigger:** Inline validator returns error on blur.

```js
function onValidationFailed(formMeta, fieldName, errorMessage) {
  const payload = {
    event: "formValidationError",
    form: { ...formMeta, fieldAbandonment: fieldName,
            validationError: `${errorMessage} with ${fieldName}` }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

---

## 2. Internal campaign click (8)

**Trigger:** Click on any element with `data-campaign-slot`.

```js
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-campaign-slot]");
  if (!el) return;
  const payload = {
    event: "internalcampaignClick",
    internalCampaign: {
      category:   el.dataset.campaignCategory   ?? "",
      title:      el.dataset.campaignTitle      ?? "",
      ctatext:    el.dataset.campaignCtaText    ?? "",
      slot:       el.dataset.campaignSlot       ?? ""
    }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
});
```

---

## 3. Search events (9–11)

### 3.1 searcheswithResult / searcheswithoutResult (9, 10)

**Trigger:** After the search API resolves AND the result UI renders.

```js
async function trackSearchResult(query, hitCount) {
  const event = hitCount > 0 ? "searcheswithResult" : "searcheswithoutResult";
  const key   = hitCount > 0 ? "withResult"        : "withoutResult";
  const payload = { event, searches: { [key]: query } };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

### 3.2 searchresultClick (11) — **`pe=lnk_o` transport**

**Trigger:** Click on any item inside `[data-search-results]`.

```js
let lastQuery = "";

document.addEventListener("click", (e) => {
  const link = e.target.closest("[data-search-results] a, [data-search-results] button");
  if (!link) return;
  const payload = {
    event: "searchresultClick",
    search: { resultClick: lastQuery }
  };
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
});

// call this whenever a search query is committed
function setSearchContext(query) { lastQuery = query; }
```

---

## 4. Multi-form page discriminator

When a single page contains more than one form, add the optional `form.id`
so the comparator can attribute events correctly:

```js
const formA = { id: "contact_us",   name: "contact_us",   category: "support", ... };
const formB = { id: "newsletter",   name: "newsletter",   category: "marketing", ... };

attachFormStart(formElA, formA);
attachFormStart(formElB, formB);
```

The `form.id` is advisory (optional in the schema, § 3.1 of the payload
catalog) but recommended for any page with more than one form.

---

## 5. Helper: dual-push

To keep code DRY when both wrappers need the same payload:

```js
function dualPush(payload) {
  window.dataLayer.push(payload);
  window.adobeDataLayer.push(payload);
}
```

Use it like:

```js
dualPush({
  event: "formComplete",
  form: { ...formMeta, applicationStatus: "submitted" }
});
```

---

## 6. Console-sniffer snippet (development only)

Add to a dev-only bookmark or development build to assert correct wiring:

```js
(function assertTracking() {
  const seen = new Set();
  ["dataLayer", "adobeDataLayer"].forEach((arr) => {
    const ref = (window[arr] = window[arr] || []);
    const originalPush = ref.push.bind(ref);
    ref.push = function (entry) {
      const event = entry?.event;
      if (!event) return originalPush(entry);
      if (seen.has(event)) return originalPush(entry);
      seen.add(event);
      console.info(`%c[${arr}]`, "color:#08f", event, entry);
      return originalPush(entry);
    };
  });
})();
```

> Remove this in any production build — it intercepts and logs every push.

---

## 7. SSR-safe guidance

For React/Vue/Next.js apps:

1. Initialise the arrays in `<head>` (no React state needed).
2. Call `dualPush(...)` inside event handlers / effects / mutations after the
   container code has loaded; do NOT race with the GTM/Launch snippet.
3. For formAbandonment, register the `beforeunload` listener inside the
   mount effect; remove it in the cleanup function.

```jsx
// React
useEffect(() => {
  const onUnload = () => dualPush({ event: "formAbandonment", form: {...} });
  window.addEventListener("beforeunload", onUnload);
  return () => window.removeEventListener("beforeunload", onUnload);
}, []);
```

---

## 8. Don'ts

- **Do not push PII** into any field. Form fields are categorised, never raw.
- **Do not push the same event twice** for the same logical occurrence. The
  comparator will classify the second one as `over_fire`.
- **Do not rename** the reserved top-level `event` key. Rule actions in
  Adobe Launch will break silently.
- **Do not merge `searches.*` and `search.*` namespaces** — both must remain
  in the pushed payloads even if downstream they collapse to the same
  dimension/eVar.
- **Do not bypass `dualPush`** when both wrappers are loaded on the same page.

