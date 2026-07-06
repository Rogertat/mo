# Email draft — discovery inventory bug (re-created 2026-07-04; original drafted 2026-07-03 in a lost session)

**To:** jotheeswaran.m
**Subject:** Discovery inventory comes back empty on some sites — root cause + two small fix options

---

Hi Jotheeswaran,

While testing audits on troweprice.com I hit a case I wanted to share with you. The interaction discovery inventory comes back completely empty (`DISCOVERY SUMMARY: total=0 classified=0`) even though the collectors actually found 17 clickable candidates on the page. When the inventory is empty, the CTA phase falls back to blind DOM clicking — on troweprice it clicked the 14 "English" links in the country picker, each timing out at ~9 seconds — so the audit becomes very slow and the detection results come out mostly empty. I reproduced it twice.

I traced it through the discovery pipeline, and it looks like a classification gap rather than a collector problem. The chain:

1. In `link_collector.py`, `link_kind` is only stamped for `tel:` and WhatsApp links. Generic links only get a `placement_id`. (The registry already has a `text_link -> text_link` mapping, but it never triggers because `link_kind` is never set for normal links.)
2. The placement-to-filter-key mapping only covers `hero_banner`, `carousel` and `card_listing`. Links sitting in `header_nav`, `footer`, `sidebar`, `sticky_bar` or `body` resolve to `None`.
3. `classifier.py` intentionally leaves unresolved items null (it doesn't apply `default_click_filter_key`).
4. `filter_discoveries_by_scope` then drops everything unclassified — so on any site whose clickable content is mostly header/footer/body links, the scoped audit starts with zero inventory.

Sites like truist.com work fine only because their links happen to sit in hero/card placements.

Two small options that I think would close it — your call which fits your design better:

- stamp `link_kind='text_link'` for generic links in `link_collector.py` (the registry mapping already exists, so classification would then just work), **or**
- add placement mappings for the missing placements (`header_nav`/`footer`/`body` → `text_link` or `button_click`).

I've deliberately not changed anything in the discovery code since it's your area — happy to help test on troweprice/ibm/intel once you've had a look.

One tiny unrelated thing I noticed after pulling the latest develop: `frontend/tests/lib/audit-heal-possibility.test.ts` imports from `"vitest"`, but the frontend test runner configured in `package.json` is Jest — so that suite can't run on a fresh clone (`Cannot find module 'vitest'`). Probably just needs the import swapped to Jest globals.

Thanks!
Roger
