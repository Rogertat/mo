# AEP Interaction Manual Test Guide

> How to verify every one of the 70 AEP interactions by hand, one at a time. Each entry
> is complete on its own — URL, wizard clicks, page action, heal, verification, rollback —
> so you never need to scroll back. Written 2026-07-13 from the live closure campaign.

## One-time setup (do once, then jump to any interaction)

1. Backend running: from `backend\` run `.\venv\Scripts\python.exe main.py`
   (check http://localhost:8000/docs answers).
2. Test bench running: `backend\venv\Scripts\python.exe C:\Users\roger.a\Desktop\aep-live-test\serve-https.py`
   then open https://localhost:8443/interactions.html — accept the self-signed-certificate
   warning once. This is the page every entry below uses.
3. Frontend running and logged in (admin user).
4. Adobe deploy credentials: the first heal of a session may show a credentials dialog —
   the values are pre-filled from the saved configuration (config 61); just confirm it.
5. To watch tracking calls yourself: press F12 → Network tab → type `interact` in the
   filter box. Every real AEP tracking call goes to `edge.adobedc.net` and contains an
   `eventType`.

**Statuses you will see:** `PASS` = tracking fired and matched the expected shape;
`FAIL` = the element exists but no (or wrong) tracking fired; `WARN` = partial evidence;
`INFO` = the element was not found on the page.


## Page Lifecycle Interactions

### Page Load

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Page Lifecycle Interactions”** click only the **“Page Load”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Just let the page finish loading — no clicks needed.
4. **Expected result before any heal:** FAIL — with no rules in the property the page sends no page-view call at all.
5. **Auto Heal:** in the audit results table find the “Page Load” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_page_view`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Page Load”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, reloading the page fires one request to edge.adobedc.net containing "web.webpagedetails.pageViews".


## Click Interactions

### Button click

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Button click”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click any ordinary button on the page, for example the "Check eligibility" button in the Feedback section.
4. **Expected result before any heal:** FAIL on buttons that navigate nowhere (plain buttons are not auto-collected).
5. **Auto Heal:** in the audit results table find the “Button click” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Button click”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Text link click

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Text link click”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click a plain text link, for example the "Contact" link in the top navigation bar.
4. **Expected result before any heal:** PASS for real navigation links (auto-collected); FAIL for javascript-only links.
5. **Auto Heal:** in the audit results table find the “Text link click” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Text link click”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Logo/Home click

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Logo/Home click”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the "Xera Bank — Home" logo at the top-left of the page.
4. **Expected result before any heal:** PASS already — the logo is a real link and the Web SDK auto-collects link clicks.
5. **Auto Heal:** in the audit results table find the “Logo/Home click” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Logo/Home click”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Click to phone

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Click to phone”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the telephone ("Call us") link on the page. Your browser may ask which app should open tel: links — cancel that dialog; the tracking call has already been sent.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Click to WhatsApp

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Click to WhatsApp”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the WhatsApp chat link. A new tab to wa.me may open — close it; the tracking call has already been sent from the original tab.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Click to top

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Click to top”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll down the page a little, then click the "↑ Back to top" button.
4. **Expected result before any heal:** FAIL — the back-to-top button is a plain button (not auto-collected).
5. **Auto Heal:** in the audit results table find the “Click to top” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Click to top”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Card click

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Card click”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one of the product/offer cards in the Filters card grid (any card).
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Image click

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Click Interactions”** click only the **“Image click”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click a clickable image — the "Xera Bank — Home" logo image, or one of the "Show image" thumbnails in the Media section.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).


## Hover Interactions

### Hover highlight

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Hover Interactions”** click only the **“Hover highlight”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Move your mouse slowly over one of the cards that highlights when hovered, and rest there for two seconds.
4. **Expected result before any heal:** FAIL — no hover tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Hover highlight” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hover_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hover highlight”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The hover rule fires after the mouse RESTS on the element for ~100 ms (a deliberate hover-intent threshold) — move onto the element and pause; a fast drive-by crossing will not count.

### Hover animation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Hover Interactions”** click only the **“Hover animation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Move your mouse over an element that animates on hover and rest there for two seconds.
4. **Expected result before any heal:** FAIL — no hover tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Hover animation” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hover_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hover animation”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The hover rule fires after the mouse RESTS on the element for ~100 ms (a deliberate hover-intent threshold) — move onto the element and pause; a fast drive-by crossing will not count.

### Hover tooltip

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Hover Interactions”** click only the **“Hover tooltip”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Move your mouse over the "Rates info ⓘ" button and wait for the tooltip to appear.
4. **Expected result before any heal:** FAIL — no hover tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Hover tooltip” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hover_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hover tooltip”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The hover rule fires after the mouse RESTS on the element for ~100 ms (a deliberate hover-intent threshold) — move onto the element and pause; a fast drive-by crossing will not count.

### Hover dropdown

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Hover Interactions”** click only the **“Hover dropdown”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Move your mouse over "Products ▾" in the top navigation and wait for the menu to drop down.
4. **Expected result before any heal:** FAIL — no hover tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Hover dropdown” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hover_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hover dropdown”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The hover rule fires after the mouse RESTS on the element for ~100 ms (a deliberate hover-intent threshold) — move onto the element and pause; a fast drive-by crossing will not count.

### Hover zoom

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Hover Interactions”** click only the **“Hover zoom”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Move your mouse over the zoomable image in the Media section and rest there for two seconds.
4. **Expected result before any heal:** FAIL — no hover tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Hover zoom” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hover_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hover zoom”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The hover rule fires after the mouse RESTS on the element for ~100 ms (a deliberate hover-intent threshold) — move onto the element and pause; a fast drive-by crossing will not count.


## Scroll Interactions

### Vertical scroll

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Vertical scroll”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll the page down smoothly to the very bottom.
4. **Expected result before any heal:** FAIL — no scroll tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Vertical scroll” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Vertical scroll”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, scrolling to the bottom fires one request containing "web.webinteraction.scroll" (once per page load — reload before retrying).

### Horizontal scroll

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Horizontal scroll”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Drag the "Horizontal Offer Strip" sideways (shift+mouse-wheel also works).
4. **Expected result before any heal:** FAIL — and the scroll-depth rule measures VERTICAL depth only, so it stays FAIL even after heal; a horizontal-scroll signal needs its own rule (known product gap).
5. **Auto Heal:** in the audit results table find the “Horizontal scroll” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Horizontal scroll”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** Do not expect this row to flip: sideways movement never crosses a vertical depth threshold. This is the one scroll subtype the current recipe genuinely cannot reach.

### Infinite scroll

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Infinite scroll”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll inside the "Transaction History (loads more as you scroll)" list until new rows append, and continue to the page bottom.
4. **Expected result before any heal:** WARN/FAIL — behaviour is detected but no tracking fires.
5. **Auto Heal:** in the audit results table find the “Infinite scroll” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Infinite scroll”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Sticky scroll

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Sticky scroll”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll the page past the "Sticky Rate Note" so it pins, and continue to the page bottom.
4. **Expected result before any heal:** FAIL — no scroll tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Sticky scroll” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Sticky scroll”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Scroll reveal animation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Scroll reveal animation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll down to the "Reveal-on-Scroll Highlights" so the items animate in, and continue to the page bottom.
4. **Expected result before any heal:** WARN/FAIL — behaviour is detected but no tracking fires.
5. **Auto Heal:** in the audit results table find the “Scroll reveal animation” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Scroll reveal animation”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Parallax scroll

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Scroll Interactions”** click only the **“Parallax scroll”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Scroll through the "Parallax Banner" section, and continue to the page bottom.
4. **Expected result before any heal:** WARN/FAIL — behaviour is detected but no tracking fires.
5. **Auto Heal:** in the audit results table find the “Parallax scroll” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_scroll_depth`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Parallax scroll”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.


## Input Interactions

### Text input

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Text input”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click into the "Standalone text input" field, type a few characters, then click elsewhere.
4. **Expected result before any heal:** FAIL — nothing tracks field changes.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Search input

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Search input”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Type a word (e.g. "savings") into the "Search Xera Bank" box (Input section) and press Enter.
4. **Expected result before any heal:** FAIL — no search tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Search input” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_internal_search_classified`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Search input”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal the search fires one request containing "web.webinteraction.internalSearch" named "Internal search".

### Form

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Form”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Fill the Login form (any Customer ID and password) and click its submit button.
4. **Expected result before any heal:** FAIL — no form-submit tracking exists without a rule.
5. **Auto Heal:** in the audit results table find the “Form” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_form_submit_classified`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Form”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, YOUR hand-submit fires one request containing "web.webinteraction.formSubmit" named "Form submit" — verified live. Caveat: the audit ROW may still show FAIL even after heal, because the audit's automated form simulation currently produces no tracking calls at all (known issue in the form engine's synthetic clicks — fix pending). Trust your own DevTools check here.

### Checkbox selection

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Checkbox selection”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Tick one of the alert checkboxes (SMS / Email / Push) in the Input section.
4. **Expected result before any heal:** FAIL — nothing tracks field changes.
5. **Auto Heal:** in the audit results table find the “Checkbox selection” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_checkbox_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Checkbox selection”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, ticking a box fires one request containing "web.webinteraction.fieldChange" named after the checkbox.

### Radio button selection

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Radio button selection”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Pick one of the statement-frequency radio buttons (Monthly / Quarterly / Yearly).
4. **Expected result before any heal:** FAIL — nothing tracks field changes.
5. **Auto Heal:** in the audit results table find the “Radio button selection” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_radio_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Radio button selection”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, picking an option fires one request containing "web.webinteraction.fieldChange" named after the chosen value (e.g. "monthly").

### Date picker

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“Date picker”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Open the date picker and choose any date.
4. **Expected result before any heal:** FAIL — nothing tracks field changes.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### File upload

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“File upload”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the file-upload control and choose any small file from your computer.
4. **Expected result before any heal:** FAIL — nothing tracks uploads.
5. **Auto Heal:** in the audit results table find the “File upload” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_file_upload_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “File upload”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** After heal, choosing a file fires one request containing "web.webinteraction.fileUpload" named by the FIELD (never the file name — that is deliberate: the browser's fake path must not leak).

### OTP input

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Input Interactions”** click only the **“OTP input”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Type a digit into each of the six OTP boxes in the Input section.
4. **Expected result before any heal:** FAIL — nothing tracks field changes.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).


## Selection Interactions

### Dropdown menus

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Dropdown menus”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Open the "Products ▾" dropdown in the top navigation and click one of its menu items.
4. **Expected result before any heal:** FAIL on the menu items; note the native <select> version of this card only fires on "change", which a click rule cannot see (known caveat).
5. **Auto Heal:** in the audit results table find the “Dropdown menus” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_dropdown_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Dropdown menus”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Multi-select dropdown

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Multi-select dropdown”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Multi-select dropdown" list, Ctrl+click two or more options.
4. **Expected result before any heal:** FAIL — nothing tracks the selection.
5. **Auto Heal:** in the audit results table find the “Multi-select dropdown” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_multi_select_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Multi-select dropdown”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Tabs

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Tabs”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the "Cards" tab, then the "Loans" tab, in the Tabs card.
4. **Expected result before any heal:** FAIL — nothing tracks tab switches.
5. **Auto Heal:** in the audit results table find the “Tabs” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_tab_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Tabs”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Filters

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Filters”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one or two of the filter chips above the card grid.
4. **Expected result before any heal:** FAIL — nothing tracks filter clicks.
5. **Auto Heal:** in the audit results table find the “Filters” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_filter_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Filters”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Sort selection

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Sort selection”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Change the "Sort" dropdown to a different order.
4. **Expected result before any heal:** FAIL — nothing tracks the change.
5. **Auto Heal:** in the audit results table find the “Sort selection” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_sort_selection_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Sort selection”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Category selection

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Category selection”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one of the category tiles/links.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Location selection

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Selection Interactions”** click only the **“Location selection”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the "Find a branch" button in the Location selection card.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal (this button is auto-collected — proven live).
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).


## Popup & Overlay Interactions

### Pop up interaction

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Pop up interaction”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Pop up" card, click the open button so the promo pop-up appears, then close it.
4. **Expected result before any heal:** FAIL/INFO — nothing tracks the pop-up.
5. **Auto Heal:** in the audit results table find the “Pop up interaction” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Pop up interaction”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Modal interaction

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Modal interaction”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Modal" card, click the open button, then click "Confirm" inside the modal.
4. **Expected result before any heal:** FAIL — nothing tracks the modal buttons.
5. **Auto Heal:** in the audit results table find the “Modal interaction” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_modal_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Modal interaction”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Alert popup

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Alert popup”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Alert popup" card, click the open button, then click "OK".
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Tooltip

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Tooltip”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Hover over (or click) the "Rates info ⓘ" button so the tooltip shows.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Side drawer

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Side drawer”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Side drawer" card, click the open button so the drawer slides in, then close it.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** in the audit results table find the “Side drawer” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_side_drawer_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Side drawer”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Full-screen overlay

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Popup & Overlay Interactions”** click only the **“Full-screen overlay”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** In the "Full-screen overlay" card, click the open button so the overlay covers the page, then close it.
4. **Expected result before any heal:** FAIL — nothing tracks the overlay.
5. **Auto Heal:** in the audit results table find the “Full-screen overlay” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_overlay_impression_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Full-screen overlay”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.


## Navigation Interactions

### Menu navigation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Menu navigation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one of the main navigation menu links at the top of the page.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Hamburger menu

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Hamburger menu”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the "☰" button at the top of the page.
4. **Expected result before any heal:** FAIL — the hamburger is a plain button (not auto-collected).
5. **Auto Heal:** in the audit results table find the “Hamburger menu” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_hamburger_menu_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hamburger menu”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Breadcrumb navigation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Breadcrumb navigation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one of the breadcrumb links (e.g. "Accounts") in the Breadcrumb card.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Pagination

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Pagination”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click page "2" in the Pagination card.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Sidebar navigation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Sidebar navigation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click one of the sidebar links in the Sidebar navigation card.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Anchor link navigation

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Navigation Interactions”** click only the **“Anchor link navigation”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click an in-page anchor link, e.g. "Home" in the top navigation (it jumps within the page).
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).


## Gesture Interactions

### Swipe

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Gesture Interactions”** click only the **“Swipe”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** On a touch screen, swipe the offer card sideways; on desktop use its ‹ › buttons.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

> **Note:** Real gestures need a touch device. On a desktop the bench provides fallback buttons, but the tracking story is honest only on touch hardware.

### Drag and drop

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Gesture Interactions”** click only the **“Drag and drop”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Drag one of the chips (e.g. chip 1) into the "Approved" zone.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

> **Note:** Real gestures need a touch device. On a desktop the bench provides fallback buttons, but the tracking story is honest only on touch hardware.

### Pinch zoom

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Gesture Interactions”** click only the **“Pinch zoom”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** On a touch screen, pinch the image in the Pinch zoom card; on desktop use its −/+ buttons.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

> **Note:** Real gestures need a touch device. On a desktop the bench provides fallback buttons, but the tracking story is honest only on touch hardware.

### Pull to refresh

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Gesture Interactions”** click only the **“Pull to refresh”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** On a touch screen, pull the list down and release; on desktop click its refresh button.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

> **Note:** Real gestures need a touch device. On a desktop the bench provides fallback buttons, but the tracking story is honest only on touch hardware.

### Long press

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Gesture Interactions”** click only the **“Long press”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Press and HOLD the long-press button until its fill bar completes (about a second).
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

> **Note:** Real gestures need a touch device. On a desktop the bench provides fallback buttons, but the tracking story is honest only on touch hardware.


## Media Interactions

### Hero banner interaction

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Hero banner interaction”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the large hero banner at the top of the Media section.
4. **Expected result before any heal:** FAIL/INFO — nothing tracks the banner.
5. **Auto Heal:** in the audit results table find the “Hero banner interaction” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_button_click_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Hero banner interaction”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Carousel/slider

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Carousel/slider”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the carousel's next (›) and previous (‹) arrows in the Media section.
4. **Expected result before any heal:** FAIL — nothing tracks the arrows.
5. **Auto Heal:** in the audit results table find the “Carousel/slider” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_carousel_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Carousel/slider”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Video play/pause

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Video play/pause”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click play on the video in the Media section (then pause it).
4. **Expected result before any heal:** FAIL — nothing tracks playback.
5. **Auto Heal:** in the audit results table find the “Video play/pause” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_video_play_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Video play/pause”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The heal rule uses the browser's native media-play event — it fires when the video actually starts playing, not when the button is merely clicked.

### Image zoom

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Image zoom”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Hover/click the zoomable image in the Media section.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Lightbox interaction

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Lightbox interaction”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the lightbox thumbnail so the large image opens, then close it with its ✕ button.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Gallery interaction

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Media Interactions”** click only the **“Gallery interaction”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click through two or three thumbnails in the Gallery grid.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).


## Feedback Interactions

### Loading indicators

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Loading indicators”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click "Check eligibility" and watch the spinner appear and finish.
4. **Expected result before any heal:** FAIL — nothing tracks the loading state.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Progress bars

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Progress bars”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the Transfer button and watch the progress bar fill to completion.
4. **Expected result before any heal:** FAIL — nothing tracks the progress state.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Success messages

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Success messages”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the Save button so the green success banner appears.
4. **Expected result before any heal:** FAIL — nothing tracks the banner.
5. **Auto Heal:** in the audit results table find the “Success messages” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_success_message_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Success messages”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The heal rule fires when the banner ENTERS VIEW (an impression), not on the click — make sure the banner is actually visible on screen.

### Error messages

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Error messages”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the Pay button so the red error banner appears.
4. **Expected result before any heal:** FAIL — nothing tracks the banner.
5. **Auto Heal:** in the audit results table find the “Error messages” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_error_message_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Error messages”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

> **Note:** The heal rule fires when the banner ENTERS VIEW (an impression), not on the click — make sure the banner is actually visible on screen.

### Toast notifications

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Toast notifications”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the toast button so a toast notification pops up in the corner.
4. **Expected result before any heal:** FAIL — nothing tracks it.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Confirmation dialogs

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Feedback Interactions”** click only the **“Confirmation dialogs”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click "Close account" so the confirmation dialog appears, then click "Yes" (or "No").
4. **Expected result before any heal:** FAIL — nothing tracks the dialog buttons.
5. **Auto Heal:** in the audit results table find the “Confirmation dialogs” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_modal_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Confirmation dialogs”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.


## Authentication Interactions

### Login

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“Login”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Fill the Login form (any Customer ID and password) and click its submit button.
4. **Expected result before any heal:** PASS already — the submit button is auto-collected; the dedicated heal rule adds a clearly-named login event on top.
5. **Auto Heal:** in the audit results table find the “Login” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_login_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Login”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Signup

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“Signup”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Fill the Signup form and click "Create account".
4. **Expected result before any heal:** PASS already — the submit button is auto-collected; the dedicated heal rule adds a clearly-named signup event on top.
5. **Auto Heal:** in the audit results table find the “Signup” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_signup_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Signup”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

### Password toggle

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“Password toggle”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the eye (👁) button next to the Login password field to show/hide the password.
4. **Expected result before any heal:** FAIL — nothing tracks the toggle.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### OTP verification

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“OTP verification”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Type the 6-digit code into the OTP verification boxes and click "Verify".
4. **Expected result before any heal:** FAIL — nothing tracks the verification.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Forgot password

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“Forgot password”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click the "Forgot password?" link, enter an email, and submit.
4. **Expected result before any heal:** PASS already — the Web SDK's automatic click collection tracks this element even with zero rules in the property, so there is nothing to heal.
5. **Auto Heal:** not available for this row — no heal recipe exists for it yet, so the Auto Heal button is not offered. The audit's verdict itself is still fully testable (steps 1–4).

### Social login

1. **Open** https://localhost:8443/interactions.html
2. **Audit it:** start a new AEP Web SDK audit for that exact URL. In the interaction picker click **Clear**, then under **“Authentication Interactions”** click only the **“Social login”** chip (it turns solid). Leave everything else unselected and run the audit.
3. **On the page:** Click "Continue with Google" (or "Continue with Facebook").
4. **Expected result before any heal:** FAIL — the social buttons are plain buttons (not auto-collected).
5. **Auto Heal:** in the audit results table find the “Social login” row and click its **Auto Heal** button. If a credentials dialog appears, confirm it (values are pre-filled). Watch the progress dialog run through its steps (sandbox → schema → dataset → datastream → rule → library build → publish) — about 3 minutes. Recipe deployed: `aep_social_login_tracking`.
6. **Verify the heal:** re-run the same one-interaction audit (same URL, same single chip “Social login”) and repeat the page action — the row should now be **PASS**. In DevTools (F12 → Network → filter `interact`) the action now produces a call to `edge.adobedc.net`. In Adobe Data Collection the property's development library now contains the new “AEP Heal …” rule.
7. **Rollback:** on the same audit page click the row's **Rollback** button and confirm. When it finishes, repeat the page action once more — the DevTools Network tab must show **no** new `interact` call (the property is back to zero rules), and a fresh audit shows the row back at its before-heal status.

