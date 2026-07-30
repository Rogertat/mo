# Page Scan & Deep Scan — Simple Flow

---

## 1. Page Scan

### Flow diagram

```mermaid
flowchart TD
    A[Start Page Scan] --> B[Select 1 to 5 URLs]
    B --> C[Open each URL in browser]
    C --> D[Collect tags / beacons / data layer<br/>using CDP nodriver]
    D --> E[Run interactions if enabled]
    E --> F[Save results]
    F --> G[Show in UI]
```

### Explanation

| Step | What happens | In simple words |
|------|--------------|-----------------|
| 1 | Start Page Scan | User picks Page Scan |
| 2 | Select 1 to 5 URLs | You give the pages to check (max 5) |
| 3 | Open each URL in browser | System opens those pages one by one |
| 4 | Collect tags / beacons / data layer using CDP nodriver | Checks if analytics is firing correctly |
| 5 | Run interactions if enabled | Clicks buttons / forms if you turned that on |
| 6 | Save results | Stores findings in the database |
| 7 | Show in UI | User sees pass / fail / issues |

**Key points**

| Point | Detail |
|-------|--------|
| Input | 1–5 URLs only |
| Discovery | No crawl / no BFS |
| Purpose | Quick check of selected pages |
| Best for | Home, PDP, checkout, or any known pages |

---

## 2. Deep Scan

### Flow diagram

```mermaid
flowchart TD
    A[Start Deep Scan] --> B[Enter one starting URL]
    B --> C[Discover all pages using BFS]
    C --> D[Freeze the URL list]
    D --> E[Open each URL in browser]
    E --> F[Collect tags / beacons / data layer<br/>using CDP nodriver]
    F --> G[Run interactions if enabled]
    G --> H[Check coverage is complete]
    H --> I[Save results]
    I --> J[Show in UI]
```

### Explanation

| Step | What happens | In simple words |
|------|--------------|-----------------|
| 1 | Start Deep Scan | User picks Deep Scan |
| 2 | Enter one starting URL | Give the site entry page (e.g. homepage) |
| 3 | Discover all pages using BFS | System finds links level by level across the site |
| 4 | Freeze the URL list | Locks the final list of pages to audit |
| 5 | Open each URL in browser | Opens every discovered page |
| 6 | Collect tags / beacons / data layer using CDP nodriver | Checks analytics on each page |
| 7 | Run interactions if enabled | Clicks / forms / journeys if enabled |
| 8 | Check coverage is complete | Confirms all declared pages were audited |
| 9 | Save results | Stores findings in the database |
| 10 | Show in UI | User sees full-site coverage results |

**Key points**

| Point | Detail |
|-------|--------|
| Input | One entry URL (+ optional seed URLs) |
| Discovery | Yes — BFS (Breadth-First Search) |
| Purpose | Full site / declared inventory audit |
| Best for | Complete coverage, not a sample |

---

## 3. Page Scan vs Deep Scan

| Point | Page Scan | Deep Scan |
|-------|-----------|-----------|
| URLs | You select 1–5 | System discovers many from entry URL |
| Crawl | No | Yes (BFS) |
| Speed | Faster | Longer (more pages) |
| Goal | Spot-check | Full coverage |
| Same after URLs known | Yes — both open page → collect → interact → results | Same |

---

## 4. Architecture

Both scan types share the same browser and evidence engine. They only differ in **how URLs are chosen**.

### High-level diagram

```mermaid
flowchart TD
  UI[Frontend — pick Page Scan or Deep Scan] --> API[FastAPI / scan router]
  API --> PS[Page Scan path]
  API --> DS[Deep Scan path]

  PS --> URL1[Use 1–5 user URLs<br/>no crawl]
  DS --> BFS[CDP rendered BFS discovery]
  BFS --> FREEZE[Freeze declared URL list]

  URL1 --> PAGE[Shared CDP page executor]
  FREEZE --> PAGE

  PAGE --> COLLECT[Collect tags / beacons / data layer]
  COLLECT --> INTERACT[Interactions / journeys if enabled]
  INTERACT --> FINISH[Coverage ledger + completeness gate]
  FINISH --> DB[(Save results)]
  DB --> UI2[Show results in UI]
```

### What each layer does

| Layer | Role | In simple words |
|-------|------|-----------------|
| Frontend | Scan-type picker + progress + results | User chooses Page or Deep, then watches status |
| Scan router | Routes by `scan_type` | Sends the job to the right pipeline |
| Page Scan path | Accepts 1–5 URLs | No discovery — audit only those pages |
| Deep Scan path | Entry URL → BFS → freeze inventory | Find the site map first, then audit every declared page |
| CDP browser (nodriver) | Opens real Chromium via DevTools Protocol | Sees JS-rendered pages, network beacons, data layer |
| Shared page executor | One page at a time: navigate → collect → interact | Same engine for both scan types after URLs are known |
| Coverage / finish | Ledger + ExactValidation + completeness gate | Prove what was checked and what is still missing |
| Storage + UI | DB + WebSocket progress | Persist findings and show them live |

### Deep Scan discovery (BFS) inside the architecture

```mermaid
flowchart LR
  SEED[Entry URL + optional seeds] --> Q[Frontier queue FIFO]
  Q --> OPEN[Open next URL in browser]
  OPEN --> LINKS[Extract rendered links]
  LINKS --> FILTER[Same-site URL policy]
  FILTER --> Q
  Q -->|empty or max pages| DONE[Freeze URL list]
  DONE --> AUDIT[Audit each URL]
```

| Why BFS here | Easy meaning |
|--------------|--------------|
| Wide coverage first | Nearby important pages before deep rabbit holes |
| Fair under page limits | Cap (e.g. 200) spreads across the site, not one deep path |
| SPA-aware | Real browser render finds JS links static crawl would miss |
| Inventory then audit | Discovery finishes first; audit does not sample after freeze |

### Shared vs different

| Part | Page Scan | Deep Scan |
|------|-----------|-----------|
| URL source | User supplies 1–5 | BFS discovers from entry URL (+ seeds) |
| Frontier / crawl | Not used | Used during discovery only |
| CDP page collect | Yes | Yes |
| Interactions | Optional | Optional (+ journeys) |
| Completeness check | Yes (declared set is small) | Yes (full declared inventory) |
| Durable workers (Celery/Redis) | Usually sequential in-process | Optional durable fan-out when enabled |

### One-line architecture summary

**Page Scan** = pick URLs → CDP audit.  
**Deep Scan** = BFS discover → freeze list → same CDP audit → prove coverage.
