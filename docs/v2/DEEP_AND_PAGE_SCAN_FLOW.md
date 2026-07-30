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
