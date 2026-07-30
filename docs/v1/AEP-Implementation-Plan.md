# AEP Implementation Plan

## Executive summary

Today, teams can set goals, scan a website, and run full checks with downloadable results. The app only finishes part of the Adobe setup — users still complete tracking setup in Adobe by hand. Next we will finish setup inside the app, let managers approve before going live, and later fix one issue at a time without starting over.

---

## User journey — before and after AEP

**Before (today)**

- Create project, scan site, define goals and events — all in the app
- 
- Finish datastream
- Deploy builds schema and dataset in Adobe cloud, then **stops**, Web SDK, rules, and publish **manually in Adobe**
- Put tracking on the site yourself or via engineering
- Run full site check; fix failures by re-editing Adobe or full re-deploy
- No manager approval in app; report has no deploy or approval log

**After AEP is built**

- Same project setup and goals — deploy settings **saved on the project**
- One deploy run: schema → datastream → Web SDK → rules from goals → **push live**
- Optional **manager approve/reject** with audit trail
- Re-run site check in app; fix **one issue** without starting over (Phase 4)
- Download **one package**: check results + deploy log for compliance

**The shift:** halfway deploy + strong checks today → full deploy, sign-off, and proof in one flow.

---

## Today vs target

```mermaid
flowchart LR
    subgraph NOW["Today"]
        direction TB
        N1["Goals and events saved"]
        N2["Quick scan finds tracking"]
        N3["Full site check runs"]
        N4["Adobe login works"]
        N5["Part of Adobe setup done"]
        N6["Tracking setup not finished"]
        N7["No easy way to fix issues"]
    end

    subgraph TARGET["After we build"]
        direction TB
        T1["Goals and events saved"]
        T2["Quick scan finds tracking"]
        T3["Full site check runs"]
        T4["Adobe login works"]
        T5["Full Adobe setup in app"]
        T6["Manager can approve deploy"]
        T7["Check again and download report"]
    end

    N1 --> N2 --> N3
    N3 -.-> N4 --> N5 --> N6
    N6 -.-> N7

    T1 --> T2 --> T3
    T3 --> T4 --> T5 --> T6 --> T7

    classDef now fill:#fef2f2,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px
    classDef target fill:#ecfdf5,stroke:#047857,color:#064e3b,stroke-width:2px
    classDef gap fill:#fffbeb,stroke:#d97706,color:#92400e,stroke-width:2px

    class N1,N2,N3,N4,N5 now
    class N6,N7 gap
    class T1,T2,T3,T4,T5,T6,T7 target

    style NOW fill:#fef2f2,stroke:#b91c1c,stroke-width:3px
    style TARGET fill:#ecfdf5,stroke:#047857,stroke-width:3px
```



### AEP only — what is there vs what is not

```mermaid
flowchart LR
    subgraph HAVE["AEP — there today"]
        direction TB
        H1["Goals + AEP XDM paths"]
        H2["Quick scan + Web SDK audit"]
        H3["OAuth login"]
        H4["Datatypes · field group"]
        H5["Web Event schema · dataset"]
        H6["Live deploy progress"]
    end

    subgraph MISSING["AEP — not there today"]
        direction TB
        M1["Datastream in app"]
        M2["Web SDK extension"]
        M3["Rules from goals"]
        M4["Push live to site"]
        M5["Manager approval"]
        M6["Fix one issue · undo"]
    end

    H1 --> H2 --> H3 --> H4 --> H5 --> H6
    H6 -.->|"stops here"| M1
    M1 --> M2 --> M3 --> M4
    M4 -.-> M5
    M4 -.-> M6

    classDef have fill:#ecfdf5,stroke:#047857,color:#064e3b,stroke-width:2px
    classDef miss fill:#fef2f2,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px

    class H1,H2,H3,H4,H5,H6 have
    class M1,M2,M3,M4,M5,M6 miss

    style HAVE fill:#ecfdf5,stroke:#047857,stroke-width:2px
    style MISSING fill:#fef2f2,stroke:#b91c1c,stroke-width:2px
```




| AEP layer             | There today                                     | Not there today                               |
| --------------------- | ----------------------------------------------- | --------------------------------------------- |
| Requirements (XDR)    | Goals, events, optional XDM paths, export       | —                                             |
| Detect & validate     | Quick scan, Web SDK audit, results download     | Scheduled re-check tied to deploy approval    |
| Adobe cloud           | Datatypes, field group, schema, dataset         | Datastream created and saved from app         |
| Website (Launch/tags) | Property picker, basic extensions (Launch path) | Web SDK extension, goal-driven rules, publish |
| Governance            | Direct deploy only                              | Approval queue, reviewer traceability         |
| Recovery              | Full re-deploy only                             | Fix one issue, preview, undo, AEP Auto-Heal   |


---

## What we have now

### Working today


| Area              | What works                                                                    | Status                  |
| ----------------- | ----------------------------------------------------------------------------- | ----------------------- |
| Project setup     | Save website URLs and project details                                         | Done                    |
| Goals and events  | Link goals to events and save how each event should be tracked                | Done                    |
| Quick scan        | See if AEP tracking is already on the site                                    | Done                    |
| Full site check   | Walk through pages and check clicks, forms, scrolling, and data sent to Adobe | Done                    |
| Results screen    | Show pass/fail, proof, and download                                           | Done                    |
| Adobe login       | Sign in with client ID and secret                                             | Done                    |
| Adobe event setup | Create the event structure in Adobe cloud                                     | Partial — stops halfway |
| Live progress     | Show a progress bar while jobs run                                            | Done                    |
| Who can deploy    | Limit deploy and review to certain users                                      | Partial                 |


### Partly done or manual today


| Area             | What we have                               | What is missing                                     |
| ---------------- | ------------------------------------------ | --------------------------------------------------- |
| Deploy screen    | Adobe login, sandbox name, property picker | Data link to Adobe is typed in by hand              |
| Deploy run       | Creates event structure in Adobe           | Does not install tracking code, rules, or push live |
| Adobe setup APIs | Property and basic extensions              | Tracking extension not included                     |
| Fix after check  | Can re-run full deploy                     | Cannot fix one issue; cannot undo                   |
| Manager approval | Planned                                    | No approval queue in the app yet                    |


### Not built today


| Area                                             | Status    |
| ------------------------------------------------ | --------- |
| Create data link in Adobe from the app           | Not built |
| Add tracking code to the site                    | Not built |
| Create rules that send events from goals         | Not built |
| Push changes to the live website                 | Not built |
| Fix one issue found in a check                   | Not built |
| Undo after a fix                                 | Not built |
| Ask a manager to approve before deploy           | Not built |
| Put tracking script on the website automatically | Not built |


---

## Adobe setup has two sides

```mermaid
flowchart TD
    subgraph CLOUD["Adobe cloud — where data is stored"]
        DT["Data types"]
        FG["Field groups"]
        SC["Event layout"]
        DS["Dataset"]
        DC["Data link to website"]
        DT --> FG --> SC --> DS --> DC
    end

    subgraph TAGS["Website — where tracking runs"]
        PR["Property"]
        EX["Tracking extension"]
        RL["Rules that send events"]
        PB["Push live to website"]
        PR --> EX --> RL --> PB
    end

    SITE["Customer website"] --> TAGS
    TAGS --> CLOUD

    classDef built fill:#ecfdf5,stroke:#047857,color:#064e3b,stroke-width:2px
    classDef missing fill:#fef2f2,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px

    class DT,FG,SC,DS built
    class DC,PR,EX,RL,PB missing

    style CLOUD fill:#f0fdf4,stroke:#047857,stroke-width:2px
    style TAGS fill:#fef2f2,stroke:#b91c1c,stroke-width:2px
```




| Side        | Built today                                     | Not built today                      |
| ----------- | ----------------------------------------------- | ------------------------------------ |
| Adobe cloud | Data types, field groups, event layout, dataset | Data link to website                 |
| Website     | Property picker and basic extensions            | Tracking extension, rules, push live |


---

## What we need


| Need                            | Why                                                     |
| ------------------------------- | ------------------------------------------------------- |
| Finish the data link in Adobe   | Website events need a clear path into Adobe             |
| Finish tracking on the website  | The site must load code and send events                 |
| Connect goals to rules          | What users define in goals should drive what gets built |
| Save deploy settings in the app | Browser-only storage is easy to lose                    |
| Show each deploy step clearly   | Users need to see what passed and what failed           |
| Optional manager approval       | Some teams must review before going live                |
| Check again after deploy        | Confirm the live site matches goals                     |
| Download a report               | Share proof with managers and auditors                  |


---

## What we plan to build

### Phase 1 — Finish deploy setup


| We will build              | What users get                                     |
| -------------------------- | -------------------------------------------------- |
| Data link in Adobe         | Created and saved from the app                     |
| Saved deploy settings      | Stored in the database, not the browser            |
| Step-by-step deploy screen | Login → event setup → data link → tags → push live |
| Plain error messages       | See what failed and try again                      |


```mermaid
flowchart LR
    A["User saves settings"] --> B["App saves to database"]
    B --> C["Create event structure"]
    C --> D["Create data link"]
    D --> E["Step marked complete"]

    classDef step fill:#ffffff,stroke:#1d4ed8,color:#1e3a8a,stroke-width:2px
    class A,B,C,D,E step

    style A fill:#eff6ff
    style E fill:#ecfdf5,stroke:#047857
```



### Phase 2 — Finish tracking on the website


| We will build      | What users get                  |
| ------------------ | ------------------------------- |
| Tracking extension | Added to the Adobe property     |
| Rules from goals   | One rule per saved event        |
| Push live          | Live website picks up changes   |
| Ready-to-go status | App shows if the site is set up |


```mermaid
flowchart TD
    GOALS["Saved goals and events"] --> EXT["Add tracking extension"]
    EXT --> RULES["Create rules per event"]
    RULES --> PUB["Push live"]
    PUB --> LIVE["Website sends events"]

    classDef input fill:#ede9fe,stroke:#6366f1,color:#312e81,stroke-width:2px
    classDef action fill:#ffffff,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px
    classDef done fill:#991b1b,stroke:#7f1d1d,color:#ffffff,stroke-width:2px

    class GOALS input
    class EXT,RULES,PUB action
    class LIVE done
```



### Phase 3 — Approval and proof


| We will build        | What users get                             |
| -------------------- | ------------------------------------------ |
| Deploy request queue | Submit deploy; manager approves or rejects |
| Permission checks    | Only allowed users can push live           |
| Check after deploy   | Same full site check to confirm it worked  |
| Download package     | Check results and deploy log in one file   |


```mermaid
flowchart TD
    REQ["Submit deploy request"] --> REV{"Manager approves?"}
    REV -->|No| STOP["Rejected and logged"]
    REV -->|Yes| RUN["Run deploy"]
    RUN --> MON["Watch progress"]
    MON --> CHECK["Run site check again"]
    CHECK --> EXP["Download report"]

    classDef flow fill:#ffffff,stroke:#4338ca,color:#312e81,stroke-width:2px
    classDef decision fill:#fffbeb,stroke:#d97706,color:#92400e,stroke-width:2px
    classDef end fill:#f3f4f6,stroke:#6b7280,color:#374151,stroke-width:2px
    classDef success fill:#ecfdf5,stroke:#047857,color:#064e3b,stroke-width:2px

    class REQ,RUN,MON,CHECK,EXP flow
    class REV decision
    class STOP end
    class EXP success
```



### Phase 4 — Fix one issue at a time (later)


| We will build | What users get                     |
| ------------- | ---------------------------------- |
| Fix one issue | Change only what the check flagged |
| Preview first | See changes before applying        |
| Undo          | Roll back if something breaks      |



| Note     | Detail                                           |
| -------- | ------------------------------------------------ |
| When     | After Phases 1–3 are stable                      |
| Why wait | Full re-deploy works today but is slow and risky |


---

## Build timeline

```mermaid
flowchart LR
    subgraph P1["Phase 1 · 11 weeks"]
        direction TB
        P1A["Data link and saved settings"]
        P1B["Deploy screen and errors"]
        P1A --> P1B
    end

    subgraph P2["Phase 2 · 13 weeks"]
        direction TB
        P2A["Tracking extension and rules"]
        P2B["Push live and status"]
        P2A --> P2B
    end

    subgraph P3["Phase 3 · 11 weeks"]
        direction TB
        P3A["Approval queue"]
        P3B["Re-check and download"]
        P3A --> P3B
    end

    subgraph P4["Phase 4 · 9 weeks"]
        P4A["Fix one issue and undo"]
    end

    P1 --> P2 --> P3 --> P4

    classDef phase fill:#ffffff,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px
    class P1A,P1B,P2A,P2B,P3A,P3B,P4A phase

    style P1 fill:#fef2f2,stroke:#b91c1c,stroke-width:2px
    style P2 fill:#fff7ed,stroke:#c2410c,stroke-width:2px
    style P3 fill:#eff6ff,stroke:#1d4ed8,stroke-width:2px
    style P4 fill:#ecfdf5,stroke:#047857,stroke-width:2px
```




| Phase | Focus                        | What changes for users                   |
| ----- | ---------------------------- | ---------------------------------------- |
| 1     | Data link and saved settings | Deploy does not stop halfway             |
| 2     | Tracking on the live site    | Website actually sends events from goals |
| 3     | Approval and proof           | Manager sign-off and downloadable report |
| 4     | Small fixes                  | Faster recovery when checks fail         |


---

## How we compare to GTM and Adobe Launch


| Feature             | Google Tag Manager | Adobe Launch | AEP today | AEP after build |
| ------------------- | ------------------ | ------------ | --------- | --------------- |
| Quick scan          | Yes                | Yes          | Yes       | Yes             |
| Full site check     | Yes                | Yes          | Yes       | Yes             |
| Connect account     | Yes                | Yes          | Yes       | Yes             |
| Full setup from app | Yes                | Yes          | No        | Yes             |
| Manager approval    | Partial            | Partial      | No        | Yes             |
| Fix one issue       | Yes                | Partial      | No        | Phase 4         |
| Undo a fix          | Yes                | Partial      | No        | Phase 4         |
| Download report     | Yes                | Yes          | Yes       | Yes             |


---

## Full flow after we build

```mermaid
flowchart TD
    S1["1. Create project"]
    S2["2. Scan site"]
    S3["3. Set goals and events"]
    S4["4. Connect Adobe"]
    S5["5. Deploy setup"]
    S6["6. Get approval if needed"]
    S7["7. Watch progress"]
    S8["8. Run full site check"]
    S9["9. Review results"]
    S10["10. Download report"]

    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7 --> S8 --> S9 --> S10
    S9 -->|"Still issues"| S5
    S10 -->|"All good"| DONE["Tracking matches goals"]

    classDef stage fill:#ffffff,stroke:#b91c1c,color:#7f1d1d,stroke-width:2px
    classDef success fill:#991b1b,stroke:#7f1d1d,color:#ffffff,stroke-width:2px

    class S1,S2,S3,S4,S5,S6,S7,S8,S9,S10 stage
    class DONE success

    style DONE fill:#991b1b,color:#ffffff
```




| Step | User does                         | App does                                          |
| ---- | --------------------------------- | ------------------------------------------------- |
| 1    | Add website URLs and project info | Save project and show status                      |
| 2    | Start scan                        | Check if AEP tracking is on the site              |
| 3    | Set goals and events              | Save how each event should be tracked             |
| 4    | Enter Adobe login details         | Sign in and check access                          |
| 5    | Start deploy                      | Build event setup, data link, tags, and push live |
| 6    | Submit or approve request         | Record who asked and who approved                 |
| 7    | Stay on the screen                | Show live progress for each step                  |
| 8    | Start full check                  | Walk the site and compare to goals                |
| 9    | Read pass/fail list               | Show proof for each page                          |
| 10   | Download report                   | Bundle results for sharing                        |


---

## How we know it worked


| Measure                                      | Goal                                 |
| -------------------------------------------- | ------------------------------------ |
| Time from new project to first passing check | Less than today                      |
| Setup done without opening Adobe console     | All steps in the app                 |
| Mistakes caught before going live            | Approval used where needed           |
| Problems found on repeat checks              | Faster with scheduled checks         |
| Confidence for managers                      | Logs and downloads saved per project |


---

## Summary


|                  | Today         | After build                  |
| ---------------- | ------------- | ---------------------------- |
| Scan and check   | Strong        | Same                         |
| Goals and events | Strong        | Same                         |
| Deploy           | Stops halfway | Full setup through push live |
| Manager approval | Not in app    | Optional queue               |
| Fix issues       | Not available | Phase 4                      |
| Download report  | Available     | Includes deploy log          |


