# URL Crawl & Per-Interaction Diagnosis Flow

**Version:** 1.1.0  
**Date:** 2026-06-26  
**Audience:** Backend, frontend, and QA engineers  
**Related:** [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) · [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) · [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md)

**Changelog (1.1.0):** Playwright requirement for JavaScript-rendered sites; dual crawl modes (HTTP vs browser).

---

## 1. Three stages (do not confuse them)

| Stage | Question it answers | Technology | Output |
|-------|---------------------|------------|--------|
| **URL crawl** | Which **pages** exist on this site? | Sitemap: HTTP · BFS links: **HTTP or Playwright** (see §3.1) | `urls_to_process[]` |
| **Interaction discovery** | What **DOM elements** exist on each page? | **Playwright** collectors | `discovered_interactions[]` |
| **Interaction diagnosis** | Does **tracking fire** for each interaction? | **Playwright** engines + probes | `scenario_results[]` per URL |

**URL crawl does not detect buttons, hovers, or scroll behavior** — only page URLs.  
**Interaction discovery and diagnosis require Playwright** because they operate on the live, JavaScript-rendered DOM.

### Why Playwright for JS-heavy websites

Sites that load UI from `.js` bundles (React, Vue, Angular, Next.js, etc.) often expose navigation links only **after** the browser executes JavaScript. A plain HTTP GET returns the initial HTML shell; many `<a href>` tags are injected client-side and are invisible to BeautifulSoup on raw HTML.

| Site type | Recommended URL crawl | Diagnosis / discovery |
|-----------|----------------------|------------------------|
| Static HTML + sitemap | HTTP BFS (`aiohttp`) is sufficient | Playwright (required) |
| SPA / heavy JavaScript | **Playwright BFS** (rendered DOM links) | Playwright (required) |
| Mixed (marketing SPA + blog) | Playwright BFS + sitemap HTTP | Playwright (required) |

```text
Audit request
    │
    ├─► STAGE 1: URL crawl (optional)          → urls_to_process[]
    │       sitemap/robots: HTTP
    │       BFS link follow: HTTP or Playwright (JS sites)
    │
    ├─► STAGE 2a: Interaction discovery (opt)  → discovered_interactions[]
    │       Playwright DOM scan per URL
    │
    └─► STAGE 2b: Diagnosis (per URL)          → scenario rows per interaction key
            Playwright engines + probes
```

---

## 2. When URL crawl runs

Orchestrator: `ComprehensiveAuditService.create_comprehensive_audit()` in  
`backend/services/comprehensive_audit_service.py`.

```mermaid
flowchart TD
    Start([Start audit]) --> Depth{audit_depth?}

    Depth -->|single| NoCrawl[1 URL only — NO crawl]
    Depth -->|10 / 25 / 50 / 100 / all| MayCrawl[Crawl may run]

    MayCrawl --> Source{URL source?}

    Source -->|No explicit urls[]| FullCrawl[Full crawl from seed URL]
    Source -->|Explicit urls[]| Explicit[Normalize + dedupe list]

    Explicit --> Scope{interaction_scope set?}
    Scope -->|Yes| NoExpand[Keep explicit URLs — no crawl expansion]
    Scope -->|No| Size{List smaller than depth cap?}

    Size -->|Yes| Expand[Expand via crawl_page]
    Size -->|No| CapOnly[Cap list to depth limit]

    FullCrawl --> Crawl
    Expand --> Crawl
    Crawl[crawl_page] --> Post
    CapOnly --> Post
    NoExpand --> Post
    NoCrawl --> Diagnosis

    Post[Post-crawl: dedupe → reachability → depth cap] --> Diagnosis([Diagnosis per URL])

    style NoCrawl fill:#e8f5e9
    style Crawl fill:#fff3e0
    style Diagnosis fill:#e3f2fd
```

### Depth limits

| `audit_depth` | Max pages audited | Discovery window (`max_links` passed to crawler) |
|---------------|-------------------|-----------------------------------------------|
| `single` | 1 | Crawl **skipped** |
| `10` | 10 | `max(10×10, 200)` = **200** |
| `25` | 25 | **250** |
| `50` | 50 | **500** |
| `100` | 100 | **1000** |
| `all` / `entire` | 100,000 | **50,000** |

---

## 3. Inside `crawl_page()` — URL discovery

**File:** `backend/services/url_crawler.py` → `crawl_page(url, max_links)`

### 3.1 Crawl fetch modes — HTTP vs Playwright

The crawler uses a **hybrid** strategy:

| Step | Transport | Why |
|------|-----------|-----|
| Sitemap / `robots.txt` | HTTP (`aiohttp` / `urlopen`) | XML/text; no JS execution needed |
| BFS page fetch (default today) | HTTP (`aiohttp` + BeautifulSoup) | Fast; works on static HTML sites |
| BFS page fetch (JS sites) | **Playwright Chromium** | Renders JS; extracts links from live DOM |
| Optional wrapper | **crawl4ai** `AsyncWebCrawler` | Playwright-based; retries + link metadata |

#### Playwright link extraction (JS sites)

```mermaid
flowchart LR
    A[Playwright Chromium] --> B[page.goto url wait_until domcontentloaded]
    B --> C[page.content or locator a href]
    C --> D[Normalize + filter same-domain links]
    D --> E[Enqueue BFS queue]
```

**Implementation:** `_playwright_fetch_html(context, url)` in `url_crawler.py`:

- Opens a new page in a shared browser context
- Navigates with `wait_until="domcontentloaded"` (60s timeout)
- Returns **rendered HTML** and **final URL** (after redirects)
- Matches audit engine behavior for JS-heavy sites

**Browser config:** Reuse `playwright_audit_browser.py` — stealth, user-agent, viewport, `--disable-blink-features=AutomationControlled`.

#### crawl4ai path (optional)

When `crawl4ai` is installed, `_crawl_html_with_retry()` uses `AsyncWebCrawler.arun()`:

- Playwright under the hood
- Returns HTML, status, final URL, and structured link metadata
- Bounded retries (3 attempts, 70s timeout)

#### Current vs target behavior

| Path | Status in code |
|------|----------------|
| HTTP BFS (`fetch_and_extract_links`) | **Active** — main `crawl_page()` loop |
| Playwright `_playwright_fetch_html` | **Implemented** — helper ready, wire into BFS for JS mode |
| crawl4ai `_crawl_html_with_retry` | **Implemented** — optional dependency |

> For JavaScript-heavy targets, the BFS batch fetch should use Playwright (or crawl4ai) instead of raw HTTP so discovered URLs include client-rendered routes.

### 3.2 Full crawl flow diagram

```mermaid
flowchart TD
    A([crawl_page]) --> B[Parse seed URL · normalize host]

    B --> C{CSV cache exists?<br/>discovered_urls_recursive_fast.csv}

    C -->|Yes| D[Import URLs from CSV]
    D --> E[Filter: same domain · analyzable pages]
    E --> F[Cap to max_links]
    F --> Z([Return URL list — fast path])

    C -->|No| H[Sitemap discovery — HTTP]
    H --> I[robots.txt + sitemap.xml candidates]
    I --> J[Parse XML · extract loc URLs]
    J --> M[Seed unique_urls + BFS queue]

    M --> N{BFS loop<br/>queue not empty AND<br/>unique_urls less than max_links}

    N --> O[Batch up to 15 URLs]
    O --> P{Fetch mode}
    P -->|http default| Q1[aiohttp GET · 12s timeout]
    P -->|playwright / js| Q2[Playwright goto · rendered DOM]
    Q1 --> R[BeautifulSoup · all a href]
    Q2 --> R2[page.content or a href locators]
    R --> T{Link filters}
    R2 --> T

    T -->|External domain| Drop1[Skip]
    T -->|javascript / mailto / tel| Drop2[Skip]
    T -->|Asset extension pdf css js images| Drop3[Skip]
    T -->|OK| Strip[remove_tracking_params]
    Strip --> V[normalize_url · add to set]
    V --> W[Enqueue new URLs]
    W --> Cache[Rewrite CSV cache]
    Cache --> Sleep[sleep 50ms]
    Sleep --> N

    N -->|Done| Z2([Return sorted URL list])

    style Z fill:#c8e6c9
    style N fill:#fff9c4
    style Q2 fill:#e3f2fd
```

### Link filters (what crawl keeps)

| Rule | Examples dropped |
|------|------------------|
| Same domain or subdomain | `external.com` links |
| `http` / `https` only | `javascript:`, `mailto:`, `tel:` |
| Analyzable page | `.pdf`, `.css`, `.js`, `.jpg`, `.zip`, … |
| Tracking params stripped | `utm_*`, `gclid`, `fbclid`, … |
| Normalized | trailing slash, scheme, port |

### Sitemap sub-flow

```mermaid
flowchart LR
    Root[site_root] --> Robots[robots.txt]
    Root --> SM1[/sitemap.xml]
    Root --> SM2[/sitemap_index.xml]
    Robots --> Q[Queue of sitemap files]
    SM1 --> Q
    SM2 --> Q
    Q --> Type{XML root?}
    Type -->|sitemapindex| Child[Enqueue child sitemaps]
    Type -->|urlset| Locs[Extract loc URLs]
    Child --> Q
    Locs --> Out[Add to discovered set]
```

---

## 4. Post-crawl processing

Before diagnosis starts, `ComprehensiveAuditService` applies:

```mermaid
flowchart TD
    A[Raw discovered URLs] --> B[Normalize all URLs]
    B --> C[Deduplicate · base URL first]
    C --> D[Reachability filter<br/>httpx concurrent checks]
    D --> E[Keep base URL always]
    E --> F[Drop unreachable URLs]
    F --> G{Below depth cap?}
    G -->|Yes| H[Backfill unreachable / soft-excluded paths]
    G -->|No| I[Cap to url_limit]
    H --> I
    I --> J[urls_to_process]
    J --> K([Diagnosis batches<br/>6 URLs concurrent])
```

**Reachability:** `_filter_deduped_urls_by_reachability()` in `comprehensive_audit_service.py`  
— quick HTTP check; unreachable URLs may still be backfilled so banking/WAF sites do not collapse to 1 page.

---

## 5. End-to-end sequence

```mermaid
sequenceDiagram
    participant UI as Frontend / API
    participant CAS as ComprehensiveAuditService
    participant WC as url_crawler.crawl_page
    participant RF as Reachability filter
    participant ENG as Audit engine
    participant PW as Playwright

    UI->>CAS: Start audit (depth, seed URL, interaction_scope)
    CAS->>CAS: Resolve urls_to_process

    alt multi-page
        CAS->>WC: crawl_page(seed, max_links)
        Note over WC: sitemap HTTP · BFS HTTP or Playwright
        WC-->>CAS: Discovered URLs
        CAS->>RF: HTTP reachability
        RF-->>CAS: Filtered URL list
    else single page
        CAS->>CAS: urls_to_process = [seed]
    end

    CAS->>ENG: Batch urls (max 6 parallel)

    loop Each URL in urls_to_process
        ENG->>PW: New isolated browser context
        ENG->>ENG: Run interaction engines (scoped)
        opt discovery_mode inventory_only or prescriptive
            ENG->>PW: DOM collectors on live page
        end
        ENG-->>CAS: scenario_results for URL
    end

    CAS-->>UI: Aggregated audit results
```

---

## 6. Per-interaction flow (after crawl)

Once `urls_to_process` is ready, **each URL** is opened in Playwright via  
`_process_url_batch()` → `AdvancedAnalyticsAuditEngine.run_comprehensive_audit()`  
(or `AepWebSdkAuditEngine` for AEP).

`interaction_scope` (if set) gates which engines run. If omitted, all active keys run.

### 6.1 Master interaction map (15 keys)

| # | Filter key | Category | Engine gate | Module | Runs on |
|---|------------|----------|-------------|--------|---------|
| 1 | `page_load` | Page lifecycle | `infrastructure_audit` | `advanced_analytics_audit_engine.py` | Every URL |
| 2 | `cta` | Click | `cta_tracking` | `cta_tracking_engine.py` | Every URL |
| 3 | `text_link` | Click | `cta_tracking` | `cta_tracking_engine.py` | Every URL |
| 4 | `logo_home` | Click | `cta_tracking` | `cta_tracking_engine.py` | Every URL* |
| 5 | `hero_banner` | Click | `cta_tracking` | `cta_tracking_engine.py` | Every URL |
| 6 | `popup` | Overlay | `cta_tracking` | `cta_tracking_engine.py` | Every URL |
| 7 | `click_phone` | Click | `cta_tracking` → light probe | `phone_whatsapp_probe.py` | Every URL |
| 8 | `click_whatsapp` | Click | `cta_tracking` → light probe | `phone_whatsapp_probe.py` | Every URL |
| 9 | `click_to_top` | Click | `click_to_top_probe` | `click_to_top_probe.py` | Every URL |
| 10 | `form` | Form | `form_tracking` | `form_tracking_engine.py` | Every URL |
| 11 | `search` | Search | `internal_search` | `internal_search_probe.py` | Every URL |
| 12 | `dropdown` | Navigation | `dropdown_probe` | `dropdown_probe.py` | Every URL |
| 13 | `hover` | Engagement | `hover_probe` | `hover_probe.py` | Every URL |
| 14 | `scroll` | Engagement | `scroll_depth` | `scroll_depth_analyzer.py` | Every URL |
| 15 | `location` | Location | `location_probe` | `location_probe.py` | Every URL |

\* `logo_home` classification prefers header/nav logo links; nav CTAs on inner pages may be excluded when not on base URL.

**404 tagging** (`page404_error_tagging`) runs on **base URL only**, not every crawled page.

Seed definitions: `backend/services/audit_interaction_filter_defaults.py`.

---

### 6.2 Per-URL diagnosis pipeline (Adobe Launch / GTM)

```mermaid
flowchart TD
    URL([Crawled URL opened in Playwright]) --> PL[page_load · infrastructure_audit]
    PL --> DISC[Interaction discovery DOM scan]
    DISC --> CTA{cta_tracking scoped?}
    CTA -->|Yes| CTAR[Run CTA engine · classify clicks]
    CTA -->|No| Form
    CTAR --> Form{form_tracking scoped?}
    Form -->|Yes| FormR[Form engine]
    Form -->|No| Scroll
    FormR --> Scroll{scroll_depth scoped?}
    Scroll -->|Yes| ScrollR[Scroll analyzer · new browser session]
    Scroll -->|No| Probes
    ScrollR --> Probes{interaction probes scoped?}
    Probes -->|Yes| PR[phone · whatsapp · dropdown · hover · location · click_to_top]
    Probes -->|No| Search
    PR --> Search{internal_search scoped?}
    Search -->|Yes| SR[Search probe]
    Search -->|No| FourOhFour
    SR --> FourOhFour{Base URL only?}
    FourOhFour -->|Yes| F404[404 error page test]
    FourOhFour -->|No| Val
    F404 --> Val[Validate · score · prescriptive compare]
    Val --> OUT([scenario_results for this URL])

    style URL fill:#e3f2fd
    style OUT fill:#c8e6c9
```

Probe orchestrator: `backend/services/interaction_probes/runner.py` → `run_interaction_probes()`.

---

### 6.3 Per-interaction detail (what happens on each crawled page)

#### `page_load` — infrastructure audit

```mermaid
flowchart LR
    A[Navigate URL] --> B[Detect Launch / AA beacons / RSID / pageName]
    B --> C[Cookie consent]
    C --> D[Simulate light interactions]
    D --> E[Capture network + data layer]
    E --> F[Emit infrastructure scenarios]
```

- **When:** First step on every URL  
- **File:** `advanced_analytics_audit_engine.py` → `_detect_adobe_analytics()`  
- **Output scenarios:** `adobe_launch`, `adobe_analytics_beacons`, `rsid_detection`, `pagename_detection`, …

---

#### `cta`, `text_link`, `logo_home`, `hero_banner`, `popup` — CTA tracking (heavy)

```mermaid
flowchart TD
    A[Scope includes heavy CTA keys?] -->|Yes| B[Launch separate Playwright workers]
    B --> C[Reload page in worker]
    C --> D[Find buttons + links<br/>button, role=button, a.btn, a href]
    D --> E[Click each element]
    E --> F[Capture /b/ss/ or GA4 beacons]
    F --> G[Classify via resolver rules]
    G --> H{Classification}
    H -->|tel:| click_phone
    H -->|wa.me| click_whatsapp
    H -->|hero/carousel placement| hero_banner
    H -->|header logo| logo_home
    H -->|popup pattern| popup
    H -->|generic link| text_link
    H -->|default| cta
```

- **When:** `full_cta_tracking_enabled()` — runs if scope includes any `execution_profile=heavy` key  
- **File:** `cta_tracking_engine.py` → `run_parallel_analysis()` (2 workers × 4 iterations)  
- **Note:** Does **not** use the shared audit browser; spawns its own Chromium per worker

---

#### `click_phone` / `click_whatsapp` — light probes

```mermaid
flowchart LR
    A[Find tel: / WhatsApp links] --> B[Click link]
    B --> C[capture_tracking_during]
    C --> D{prescriptive_mode?}
    D -->|Yes| E[Compare to blueprint contract]
    D -->|No| F[Legacy beacon count PASS/FAIL]
```

- **When:** Scoped alone → light probe without full CTA sweep  
- **File:** `interaction_probes/phone_whatsapp_probe.py`  
- **Prescriptive:** `prescriptive_probe.py` → `evaluate_probe_interaction()`

---

#### `click_to_top` — light probe

```mermaid
flowchart LR
    A[Scroll page down] --> B[Find scroll-to-top control]
    B --> C[Click · capture beacons]
    C --> D[Prescriptive or legacy result]
```

- **File:** `interaction_probes/click_to_top_probe.py`

---

#### `form` — form tracking

```mermaid
flowchart LR
    A[Find visible forms] --> B[Fill sample fields]
    B --> C[Submit or trigger formStart]
    C --> D[Capture form beacons / data layer]
    D --> E[Emit form_tracking scenarios]
```

- **File:** `form_tracking_engine.py`  
- **Runs on:** Every crawled URL that has a visible form

---

#### `search` — internal search

```mermaid
flowchart LR
    A[Find search input] --> B[Type query · submit]
    B --> C[Wait for tracking events]
    C --> D[Prescriptive or legacy PASS/FAIL]
```

- **File:** `interaction_probes/internal_search_probe.py`

---

#### `dropdown` — navigation probe

```mermaid
flowchart LR
    A[Find nav dropdown triggers] --> B[Open menu · click item]
    B --> C[Capture beacons during action]
    C --> D[Prescriptive or legacy result]
```

- **File:** `interaction_probes/dropdown_probe.py`

---

#### `hover` — engagement probe

```mermaid
flowchart LR
    A[Find hoverable nav/header items] --> B[mouse.move + hover]
    B --> C[Capture beacons / data layer]
    C --> D[Prescriptive or legacy result]
```

- **File:** `interaction_probes/hover_probe.py`  
- **Note:** Generic `hover` only — not hover-tooltip / hover-zoom subtypes

---

#### `scroll` — scroll depth

```mermaid
flowchart LR
    A[Open NEW browser] --> B[Navigate URL · networkidle]
    B --> C[Scroll 25% · 50% · 75% · 90% · 100%]
    C --> D[2s pause per milestone]
    D --> E[Count scroll beacons / pev2=scroll]
```

- **File:** `scroll_depth_analyzer.py`  
- **Note:** Vertical scroll depth only; uses its own browser instance

---

#### `location` — location probe

```mermaid
flowchart LR
    A[Find store/locator links] --> B[Click · capture beacons]
    B --> C[Prescriptive or legacy result]
```

- **File:** `interaction_probes/location_probe.py`

---

### 6.4 Prescriptive mode overlay

When `discovery_mode: prescriptive` (Launch audits):

```mermaid
flowchart LR
    Probe[Interaction probe runs] --> Contract[generate_contract from blueprint]
    Contract --> Observed[build_observed_tracking from beacons + DL]
    Observed --> Compare[compare expected vs observed]
    Compare --> Gap[gap_code: missing_datalayer · missing_tracking · …]
```

- **Files:** `tracking_contract_generator.py`, `tracking_contract_comparator.py`, `prescriptive_probe.py`  
- **Applies to:** Probe-based interactions (phone, WhatsApp, dropdown, hover, location, click-to-top, search) and enriched CTA/form/scroll scenarios  
- **Does not change crawl** — only changes how diagnosis results are scored

---

### 6.5 Multi-page: how interactions scale with crawl

```text
Crawl discovers N URLs
        │
        ▼
urls_to_process = [url₁, url₂, … urlₙ]   (capped by audit_depth)
        │
        ▼
For EACH urlᵢ (batches of 6 concurrent):
        │
        ├── page_load      → run on urlᵢ
        ├── cta / links    → run on urlᵢ
        ├── form           → run on urlᵢ (if form exists)
        ├── scroll         → run on urlᵢ
        ├── probes         → run on urlᵢ
        ├── search         → run on urlᵢ (if search box exists)
        └── 404 test       → ONLY if urlᵢ == base URL
        │
        ▼
scenario_results tagged with source_url = urlᵢ
```

**Inner-page rule:** Some nav-only checks (e.g. full nav CTA sweep, 404) are limited to the **base URL** to avoid redundant menu testing on every crawled page.

---

## 7. Scope gating (which interactions run)

`InteractionScopeRunner` in `backend/services/audit_interaction_scope.py` maps filter keys → engine gates.

```mermaid
flowchart TD
    Scope[interaction_scope from UI] --> Runner[InteractionScopeRunner]
    Runner --> Gates{Deduplicate engine gates}

    Gates --> Infra[infrastructure_audit]
    Gates --> CTA[cta_tracking heavy]
    Gates --> Form[form_tracking]
    Gates --> Scroll[scroll_depth]
    Gates --> Search[internal_search]
    Gates --> Probes[dropdown · hover · location · click_to_top · phone · whatsapp]

    Infra --> Run[Only scoped engines execute per URL]
    CTA --> Run
    Form --> Run
    Scroll --> Run
    Search --> Run
    Probes --> Run
```

If `interaction_scope` is **empty / null**, all active keys run (full audit).

If `interaction_scope` is **set**, crawl expansion is **skipped** when the explicit URL list is smaller than the depth cap — scoped diagnosis stays on user-provided URLs only.

---

## 8. What is NOT covered by crawl or current engines

Your full interaction taxonomy (card click, gestures, auth, media subtypes, etc.) is **not** discovered during URL crawl. Most are also **not** implemented as diagnosis engines yet.

| Status | Examples |
|--------|----------|
| **Implemented (15 keys)** | See §6.1 table |
| **Planned** | `card_click`, `image_click`, hover subtypes, modal close, tabs, gestures, auth |
| **Never from crawl** | Any interaction type — crawl only yields URLs |

See [Interaction-Engine-Architecture.md § Full taxonomy hierarchy](./Interaction-Engine-Architecture.md) for the target tree.

---

## 9. File map

| Concern | File |
|---------|------|
| Crawl orchestration | `backend/services/comprehensive_audit_service.py` |
| URL crawler | `backend/services/url_crawler.py` |
| Playwright browser config | `backend/services/playwright_audit_browser.py` |
| Playwright fetch helper | `url_crawler.py` → `_playwright_fetch_html()` |
| crawl4ai wrapper (optional) | `url_crawler.py` → `_crawl_html_with_retry()` |
| DOM interaction discovery | `backend/services/interaction_discovery/` |
| Reachability filter | `comprehensive_audit_service.py` → `_filter_deduped_urls_by_reachability()` |
| Per-URL batch | `comprehensive_audit_service.py` → `_process_url_batch()` |
| Launch/GTM diagnosis | `backend/services/advanced_analytics_audit_engine.py` |
| AEP diagnosis | `backend/services/aep_websdk_audit_engine.py` |
| Interaction scope | `backend/services/audit_interaction_scope.py` |
| Filter key seeds | `backend/services/audit_interaction_filter_defaults.py` |
| Probe runner | `backend/services/interaction_probes/runner.py` |
| Prescriptive compare | `backend/services/interaction_probes/prescriptive_probe.py` |
| CSV crawl cache | `discovered_urls_recursive_fast.csv` (workspace root or backend/) |

### Playwright setup

```bash
cd backend
pip install playwright
# optional for crawl4ai-based discovery:
pip install crawl4ai
playwright install chromium
```

Environment variables (shared with audit engines):

| Variable | Default | Purpose |
|----------|---------|---------|
| `AUDIT_PLAYWRIGHT_STEALTH` | `true` | Apply stealth evasions to browser context |
| `AUDIT_PLAYWRIGHT_USER_AGENT` | Chrome 120 UA | Request user-agent |
| `AUDIT_PLAYWRIGHT_CHROMIUM_ARGS` | — | Extra Chromium launch flags (space-separated) |
| `AUDIT_PLAYWRIGHT_LOCALE` | `en-US` | Browser locale |
| `AUDIT_PLAYWRIGHT_TIMEZONE` | `America/New_York` | Browser timezone |

---

## 10. Quick reference

```text
CRAWL (static)     = find pages via HTTP links + sitemap
CRAWL (JS sites)   = find pages via Playwright rendered DOM + sitemap
DISCOVER           = inventory DOM elements on each page (Playwright collectors)
DIAGNOSE           = test interactions on each page (Playwright engines + probes)
PRESCRIPTIVE       = compare observed tracking to blueprint contract

single depth  → no crawl
multi depth   → crawl → cap → discover (opt) → diagnose each URL
scoped audit  → may skip crawl expansion
JS-heavy site → use Playwright for BFS link extraction (not HTTP-only)
```

---

## 11. Related guides

| Document | Use when |
|----------|----------|
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy, engine gates, probe design |
| [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) | Platform gaps (Launch / GTM / AEP) |
| [tracking-discovery/01-Overview-and-Improved-Flow.md](./tracking-discovery/01-Overview-and-Improved-Flow.md) | Future Discover → Prescribe layer |
| [tracking-discovery/05-Prescriptive-Audit-Comparator.md](./tracking-discovery/05-Prescriptive-Audit-Comparator.md) | Gap codes and contract comparison |
