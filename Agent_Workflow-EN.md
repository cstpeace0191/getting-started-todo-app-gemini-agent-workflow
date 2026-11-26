# Backend Architecture and the Google ADK 2.x Workflow Processing Flow

This document explains **how the to-do app backend is organized** and **which path a client request takes** before a response comes back.
In particular, it follows step by step, from the client call to the returned response, how the AI features (auto-classification and schedule briefing)
run as **graph-based Workflows in Google ADK 2.x**.

| Part | Location |
| :--- | :--- |
| Backend entry point | [backend/src/main.py](backend/src/main.py) |
| API routes | [backend/src/routes/items.py](backend/src/routes/items.py), [backend/src/routes/greeting.py](backend/src/routes/greeting.py) |
| Data models (Pydantic) | [backend/src/models.py](backend/src/models.py) |
| Persistence layer | [backend/src/persistence/](backend/src/persistence/) (`sqlite.py`, `postgres.py`) |
| AI (ADK Workflow) | [backend/src/ai/](backend/src/ai/) (`agent.py`, `classifier.py`, `planner.py`) |
| Client (React) | [client/src/components/](client/src/components/) |

---

## 1. Overall Backend Architecture

### 1-1. Component diagram

```mermaid
flowchart LR
    subgraph Client["Client (browser)"]
        SPA["React SPA<br/>client/src/components"]
    end

    subgraph Edge["Entry path (per runtime environment)"]
        Vite["Development: Vite dev server<br/>/api → 127.0.0.1:3000 proxy"]
        Traefik["Docker Compose: Traefik<br/>Development: Host localhost + PathPrefix /api → backend:3000<br/>Production: PathPrefix / → backend:3000 (includes the SPA)"]
        K8s["Kubernetes: Service / Ingress"]
    end

    subgraph Backend["FastAPI backend (Uvicorn, :3000)"]
        Main["main.py<br/>lifespan: db.init / teardown<br/>CORS middleware"]
        Static["StaticFiles '/'<br/>Built SPA static files"]
        Greeting["routes/greeting.py<br/>GET /api/greeting"]
        Items["routes/items.py<br/>To-do CRUD · schedule · AI API"]
        Models["models.py<br/>Pydantic request/response validation"]
        Persist["persistence/__init__.py<br/>Backend selection"]
        SQLite["sqlite.py<br/>aiosqlite"]
        PG["postgres.py<br/>asyncpg"]
        AI["ai/ package<br/>classify_item · make_briefing"]
    end

    subgraph Data["Data stores"]
        SQLiteDB[("todo.db<br/>SQLite")]
        PGDB[("PostgreSQL 17")]
    end

    subgraph LLM["External model APIs"]
        Gemini["Gemini API<br/>(default, google-genai)"]
        Claude["Anthropic Claude<br/>(optional, via LiteLLM)"]
    end

    SPA -->|"fetch('/api/...')"| Vite
    SPA --> Traefik
    SPA --> K8s
    Vite --> Main
    Traefik --> Main
    K8s --> Main
    Main --> Static
    Main --> Greeting
    Main --> Items
    Items --> Models
    Items --> Persist
    Items --> AI
    Persist -->|"No POSTGRES_HOST"| SQLite
    Persist -->|"POSTGRES_HOST set"| PG
    SQLite --> SQLiteDB
    PG --> PGDB
    AI -->|"Read-only tools"| Persist
    AI -->|"AI_MODEL = gemini-*"| Gemini
    AI -->|"AI_MODEL = claude-*"| Claude
```

### 1-2. Components

| Component | Role |
| :--- | :--- |
| **main.py** | Creates the FastAPI app, calls `db.init()` on startup to connect to the DB and create tables (including migration), and calls `db.teardown()` on shutdown. It enables CORS, registers the routers, and then mounts the built React static files at `/`. |
| **routes/greeting.py** | `GET /api/greeting?lang=ko` greeting. The simplest API, using neither the DB nor AI. |
| **routes/items.py** | Handles to-do CRUD, schedule lookup, bulk delete, and the AI classification/briefing APIs. Calls the `ai` package when AI is needed. |
| **models.py** | Validates request bodies and responses with Pydantic models. Date (`YYYY-MM-DD`) and time (`HH:MM`) format checks and the AI structured-output schemas (`Classification`, `Briefing`) are here too. How it connects to the DB is explained in [Chapter 7](#7-modelspy-and-db-integration). |
| **persistence/** | Selects PostgreSQL (`asyncpg`) if the `POSTGRES_HOST` (or `POSTGRES_HOST_FILE`) environment variable is set, otherwise SQLite (`aiosqlite`). Both modules provide the same function names (`get_items`, `store_item` …), so the route code doesn't need to know which DB is in use. |
| **ai/** | AI features implemented as ADK 2.x graph Workflows. Model/authentication selection and workflow execution are in `agent.py`, the classification graph is in `classifier.py`, and the briefing graph is in `planner.py`. |

### 1-3. API list and internal processing paths

| Method · path | Client component that calls it | Backend processing | Uses AI |
| :--- | :--- | :--- | :---: |
| `GET /api/greeting` | `Greeting.tsx` | Returns a constant greeting | – |
| `GET /api/items` | `TodoListCard.tsx`, `SearchPanel.tsx` | `db.get_items(q, category, registered)` | – |
| `POST /api/items` | `AddNewItemForm.tsx` | **Classification workflow** → `db.store_item()` | ✅ |
| `PUT /api/items/{id}` | `ItemDisplay.tsx`, `ItemEditForm.tsx`, `DueEditor.tsx` | `db.get_item()` → merge → `db.update_item()` | – |
| `POST /api/items/{id}/classify` | `ItemDisplay.tsx` | **Classification workflow** → `db.update_item()` | ✅ |
| `DELETE /api/items/{id}` | `ItemDisplay.tsx`, `SearchPanel.tsx` | `db.remove_item()` | – |
| `POST /api/items/bulk-delete` | `BulkBar.tsx` | Remove duplicate ids → `db.remove_items(ids)` (1–1000 ids, returns the number deleted) | – |
| `GET /api/categories` | `SearchPanel.tsx` | `db.get_category_counts(registered)` | – |
| `GET /api/schedule` | `DatePanel.tsx` | `?date=` (default: server's today): `db.get_schedule()` / `?start=&end=`: `db.get_schedule_range()` | – |
| `GET /api/ai/status` | `TodoListCard.tsx`, `DatePanel.tsx` | `ai.is_enabled()` (only checks the model and key), returns `{"enabled": bool}` | – |
| `POST /api/ai/briefing` | `DatePanel.tsx` | **Briefing workflow** | ✅ |

> `GET/POST /items`, `PUT/DELETE /items/{id}`, and `GET /greeting` are backward-compatible aliases that work without `/api`. The same functions handle them, and they are not shown in the API docs (`/docs`) (`include_in_schema=False`).

### 1-4. Common flow for regular requests (no AI)

All requests that don't use AI follow the simple path below. The example is updating a to-do (`PUT /api/items/{id}`).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (React)
    participant F as FastAPI (items.py)
    participant M as models.py (Pydantic)
    participant P as persistence
    participant D as DB (SQLite / PostgreSQL)

    C->>F: PUT /api/items/{id} (JSON)
    F->>M: Validate the body as ItemUpdate
    alt Validation fails (empty name, invalid date, etc.)
        M-->>C: 422 Unprocessable Entity
    end
    F->>P: get_item(id)
    P->>D: SELECT
    D-->>P: row
    alt Item not found
        F-->>C: 404 Item not found
    end
    F->>F: Merge values: None keeps, "" clears<br/>(clearing the date also clears the time)
    F->>P: update_item(id, data)
    P->>D: UPDATE
    F->>P: get_item(id)
    P-->>F: Updated item
    F-->>C: 200 OK, Item JSON
```

---

## 2. How Google ADK 2.x Workflows Work

### 2-1. Key concepts

In the earlier approach, Python code controlled the flow and called the ADK Agent like a function. This project uses **graph-based `Workflow`s** in ADK 2.x, so the flow is **declared as nodes and edges**, and the **ADK runtime (`Runner`)** handles execution and state tracking.

| Concept | Meaning in this project |
| :--- | :--- |
| **Node** | A plain Python function (ADK wraps it in a `FunctionNode`) or an `LlmAgent` |
| **Edge** | `(START, a, b, c)` is a sequential chain; `(a, {"plan": b, "empty": c})` branches along the edge the node picks with `yield Event(route=...)` |
| **node_input** | The previous node's output. The result of an `LlmAgent`'s `output_schema` is parsed into a Pydantic model and passed to the next node |
| **Session state (ctx.state)** | The input values (`name`, `today`) that `run_workflow()` puts in. A function node's arguments are filled from here by name |
| **Event** | The result the runtime emits each time a node finishes. It holds `event.output`, `event.node_info.path`, `event.error_code`, and so on |
| **Terminal node** | A node with no outgoing edges. Its output is the workflow's final result |

### 2-2. Inside the shared executor `run_workflow()`

`run_workflow()` in [agent.py](backend/src/ai/agent.py) is the executor shared by both AI features.

```mermaid
flowchart TB
    In["run_workflow(workflow, state)<br/>state e.g.: name, today"] --> T["terminal_nodes(workflow)<br/>Compute names of nodes with no outgoing edges"]
    T --> S["InMemorySessionService<br/>Create a one-off session per request<br/>create_session(state=state)"]
    S --> R["Runner(app_name, node=workflow)"]
    R --> Run["runner.run_async(new_message='start')"]
    Run --> Loop{"Event stream"}
    Loop -->|"error_code / error_message"| Fail["Log a warning, return None"]
    Loop -->|"Terminal node output"| Keep["Store in result"]
    Loop -->|"Other node events"| Loop
    Keep --> Loop
    Loop -->|"End of stream"| Out["Return result"]
    Run -.->|"Exception: network · auth · schema error"| Fail
    Out --> Close["finally: runner.close()"]
    Fail --> Close
```

Explanation:

1. **Inputs are passed as session state.** The user message (`"start"`) is only a signal to run; the actual inputs (`name`, `today`) go into the session state and are bound automatically to the function nodes' arguments.
2. **A one-off session is created per request**, so state doesn't leak between requests or accumulate in memory.
3. Of the events the runtime emits, only **the terminal node's `output`** is taken as the result.
4. **No error is ever thrown out; it returns `None` instead.** Saving to-dos (CRUD) must always work even if AI fails.
5. The caller validates the result again with `parse_output(output, Classification | Briefing)`.

### 2-3. Model selection and authentication

```mermaid
flowchart LR
    Start["is_enabled()"] --> Off{"AI_ENABLED=false ?"}
    Off -->|"Yes"| Disabled["AI off"]
    Off -->|"No"| Explicit{"AI_MODEL set ?"}
    Explicit -->|"gemini-*"| GAuth{"GOOGLE_API_KEY(_FILE)<br/>or Vertex AI ?"}
    Explicit -->|"claude-*"| AAuth{"ANTHROPIC_API_KEY(_FILE) ?"}
    Explicit -->|"Not set"| Auto{"Google credentials ?"}
    Auto -->|"Yes"| GDefault["gemini-3.8-flash"]
    Auto -->|"No"| AAuto{"Anthropic key ?"}
    AAuto -->|"Yes"| CDefault["claude-opus-5-5 (LiteLlm)"]
    AAuto -->|"No"| Disabled
    GAuth -->|"Yes"| GModel["The specified Gemini model"]
    GAuth -->|"No"| Disabled
    AAuth -->|"Yes"| CModel["The specified Claude model (LiteLlm)"]
    AAuth -->|"No"| Disabled
```

When AI is off, classification is skipped (the to-do is saved without a classification), and the reclassification and briefing APIs return `503`.

### 2-4. Integrated view of all workflows in the project

The diagram below puts **both workflows in this project (classification and briefing) in one picture**. It shows which client call starts which workflow, that the two workflows **share the same executor (`run_workflow` → ADK `Runner`)**, and the path by which results lead to DB writes and responses back to the client. Details of each workflow are in [Chapter 3](#3-scenario-a-adding-a-to-do--auto-classification-post-apiitems) and [Chapter 4](#4-scenario-b-ai-schedule-briefing-post-apiaibriefing).

```mermaid
flowchart TB
    %% ---------------- Client → routes ----------------
    subgraph CL["Client (React)"]
        direction LR
        UAdd["AddNewItemForm.tsx<br/>Add to-do"]
        UCls["ItemDisplay.tsx<br/>Reclassify"]
        UBrf["DatePanel.tsx<br/>AI briefing"]
    end

    subgraph RT["FastAPI routes (routes/items.py)"]
        direction LR
        RAdd["POST /api/items<br/>add_item"]
        RCls["POST /api/items/{id}/classify<br/>classify_existing_item"]
        RBrf["POST /api/ai/briefing<br/>ai_briefing"]
    end

    UAdd --> RAdd
    UCls --> RCls
    UBrf --> RBrf

    %% ---------------- AI entry points ----------------
    RAdd --> CI["ai.classify_item(name, today)"]
    RCls --> CI
    RBrf --> MB["ai.make_briefing(today)"]
    CI --> GateC{"is_enabled()"}
    MB --> GateB{"is_enabled()"}
    GateC -->|"AI off"| OffC["None: add saves without classification<br/>reclassify returns 503"]
    GateB -->|"AI off"| OffB["503"]

    %% ---------------- Shared executor + two workflows ----------------
    subgraph RUN["Shared executor: agent.run_workflow → ADK Runner (one-off session per request)"]
        direction LR

        subgraph WFC["classify_workflow (classifier.py)"]
            direction TB
            SC(("START"))
            BP["build_prompt<br/>function node"]
            CLS["todo_classifier<br/>LlmAgent · no tools<br/>output_schema = Classification"]
            VS["validate_schedule<br/>function node · terminal"]
            SC --> BP --> CLS -->|"Classification"| VS
        end

        subgraph WFB["briefing_workflow (planner.py)"]
            direction TB
            SB(("START"))
            LS["load_snapshot<br/>function node · reads DB, then branches"]
            PL["todo_planner<br/>LlmAgent + 3 read-only DB tools<br/>output_schema = Briefing"]
            VF["verify_focus<br/>function node · terminal<br/>re-checks recommended items in DB"]
            EB["empty_briefing<br/>function node · terminal<br/>no model call"]
            SB --> LS
            LS -->|"route = plan"| PL
            LS -->|"route = empty"| EB
            PL -->|"Briefing"| VF
        end
    end

    GateC -->|"AI available<br/>state = name, today"| SC
    GateB -->|"AI available<br/>state = today"| SB

    LLM["Model API<br/>Gemini (default) / Claude (LiteLLM)"]
    CLS -->|"1 model call"| LLM
    PL -->|"Model call · tool call loop"| LLM

    %% ---------------- Result handling → response ----------------
    VS -->|"Terminal output"| PC["parse_output → Classification<br/>(None on failure)"]
    VF -->|"Terminal output"| PB["parse_output → Briefing<br/>(None on failure)"]
    EB -->|"Terminal output"| PB

    PC --> SaveAdd["add_item<br/>user-specified schedule takes priority<br/>store_item → INSERT"]
    PC --> SaveCls["classify_existing_item<br/>update_item → UPDATE<br/>(502 if None)"]
    PB --> RespB["ai_briefing<br/>returned without saving<br/>(502 if None)"]
    SaveAdd -->|"Write"| DB[("DB<br/>SQLite / PostgreSQL")]
    SaveCls -->|"Write"| DB

    SaveAdd --> Resp(["JSON response to the client<br/>200 Item / 200 Briefing"])
    SaveCls --> Resp
    RespB --> Resp

    %% ---------------- Styles ----------------
    classDef llm fill:#1E2761,color:#FFFFFF,stroke:#1E2761
    classDef fn fill:#E8ECF7,color:#000000,stroke:#3B5BA9
    classDef term fill:#FFFFFF,color:#000000,stroke:#C2410C,stroke-width:2px
    classDef ext fill:#F1F3F5,color:#000000,stroke:#6B7280
    class CLS,PL llm
    class BP,LS fn
    class VS,VF,EB term
    class LLM,DB,Resp ext
```

How to read it:

| Marker | Meaning |
| :--- | :--- |
| Dark navy node | `LlmAgent` node: the only point that calls an external model API |
| Light blue node | Plain function node (ADK wraps it in a `FunctionNode`) |
| Orange-bordered node | Terminal node: its output is the workflow's final result |
| Solid arrow | Execution order · data passing (the previous node's output is the next node's `node_input`) |
| Cylinder (DB) | Where results are stored. All DB access inside the workflows is **read-only** and is noted in the node descriptions |

Comparing the two workflows:

| Item | Classification workflow `classify_workflow` | Briefing workflow `briefing_workflow` |
| :--- | :--- | :--- |
| APIs that start it | `POST /api/items`, `POST /api/items/{id}/classify` | `POST /api/ai/briefing` |
| Session state input | `name`, `today` | `today` |
| Nodes | `build_prompt` → `todo_classifier` → `validate_schedule` | `load_snapshot` → (`todo_planner` → `verify_focus`) or `empty_briefing` |
| Graph shape | Straight line (no branching) | Branches to `plan` / `empty` with `Event(route=...)` |
| Model calls | Always 1 | Only on the `plan` path, possibly several depending on tool calls · 0 on the `empty` path |
| Tools | None | 3 read-only (`get_schedule`, `search_items`, `get_category_counts`) |
| DB access | None inside the workflow. **The route that receives the result saves it** | **Read-only** inside the workflow (snapshot · tools · verifying recommendations) |
| Terminal node | `validate_schedule` | `verify_focus`, `empty_briefing` (whichever ran) |
| How the result is used | Saved as the `Item`'s `category` · `priority` · schedule | Not saved; returned only as the response |

In common: both workflows **are run by `run_workflow()` with the ADK `Runner` in a one-off session per request**, and the terminal node's output is validated again with `parse_output()`. Whatever step fails, `None` comes back instead of an exception, so the route handles it appropriately: "save without classification" or `502`.

---

## 3. Scenario A: Adding a to-do + auto-classification (`POST /api/items`)

### 3-1. Classification workflow graph

The graph built by `build_workflow()` in [classifier.py](backend/src/ai/classifier.py).

```mermaid
flowchart LR
    START(("START")) --> BP["build_prompt<br/>(function node)<br/>arguments name, today ← session state"]
    BP -->|"String message<br/>today's date + todo tag"| CL["todo_classifier<br/>(LlmAgent node)<br/>no tools, temperature 0<br/>output_schema = Classification"]
    CL -->|"Classification model"| VS["validate_schedule<br/>(function node, terminal)<br/>validates date · time format"]
    VS --> OUT(["Workflow result<br/>category, priority,<br/>due_date, due_time"])
```

| Node | Input | Processing | Output |
| :--- | :--- | :--- | :--- |
| `build_prompt` | `name`, `today` from the session state | Builds the message from `오늘 날짜: …` (today's date) and `<todo>…</todo>` (the system prompt states that the content inside the tag is to be treated only as data) | String |
| `todo_classifier` | The previous node's string (becomes the user message) | The model answers with the category, priority, and schedule as JSON; ADK parses it into `Classification` | `Classification` |
| `validate_schedule` | `Classification` | Discards nonexistent dates and format errors; if there is no date, the time is discarded too | `Classification` (final result) |

### 3-2. From client call to response

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as Client<br/>AddNewItemForm.tsx
    participant F as FastAPI<br/>items.add_item
    participant CI as ai.classify_item
    participant RW as agent.run_workflow
    participant RT as ADK Runner<br/>(Workflow runtime)
    participant BP as build_prompt
    participant LA as todo_classifier<br/>(LlmAgent)
    participant G as Gemini API
    participant VS as validate_schedule
    participant P as persistence
    participant D as DB

    U->>C: Enters "Report by 9 AM tomorrow"
    C->>F: POST /api/items<br/>name, today, (due_date, due_time)
    F->>F: Validate ItemCreate (422 on failure)
    F->>CI: classify_item(name, today)
    CI->>CI: Check is_enabled()

    alt AI off (no key · AI_ENABLED=false)
        CI-->>F: None
    else AI available
        CI->>CI: build_workflow()<br/>create LlmAgent node + build graph
        CI->>RW: run_workflow(workflow, name, today)
        RW->>RT: Create one-off session (state), then run_async
        RT->>BP: Run (name, today ← session state)
        BP-->>RT: Event output = prompt string
        RT->>LA: Run (node_input = prompt)
        LA->>G: generateContent (system prompt + message)
        G-->>LA: JSON response
        LA-->>RT: Event output = Classification
        RT->>VS: Run (node_input = Classification)
        VS-->>RT: Event output = validated Classification
        RT-->>RW: End of event stream
        RW-->>CI: Terminal node output (dict)
        CI->>CI: parse_output → Classification
        CI-->>F: Classification
        Note over RW,G: On a model error · schema mismatch · network error,<br/>run_workflow returns None (no exception propagates)
    end

    F->>F: Use the user-specified schedule if any,<br/>otherwise the schedule extracted by AI
    F->>P: store_item(new_item)
    P->>D: INSERT
    F-->>C: 200 OK, Item JSON<br/>category, priority, due_date, due_time
    C->>U: Show the new item in the list (with category tags · schedule)
```

Step by step:

1. The **client** sends the entered sentence together with today's date in the browser (`today`). This is the reference the AI uses to turn expressions like "tomorrow" or "Saturday" into actual dates.
2. The **route** validates the body with `ItemCreate` and then calls `ai.classify_item()`.
3. The **classification function** checks whether AI is available, builds the graph, and passes it to `run_workflow()`.
4. The **ADK runtime** runs the three nodes in edge order. An event is emitted each time a node finishes, and the previous node's output becomes the next node's input.
5. Only the **LlmAgent node** calls the external model (Gemini). The other two nodes are plain Python functions.
6. **Returning the result**: the output of the terminal node (`validate_schedule`) comes back through `run_workflow()` → `classify_item()` → the route.
7. **Save, then respond**: the route combines the classification result with any user-specified schedule, saves it to the DB, and returns the saved item as JSON. If AI failed, the item is saved with `category` and `priority` as `null`.

### 3-3. Reclassifying an existing item (`POST /api/items/{id}/classify`)

This uses the same classification workflow, but differs in that it reports failures to the client.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client<br/>ItemDisplay.tsx
    participant F as FastAPI<br/>classify_existing_item
    participant P as persistence
    participant CI as ai.classify_item<br/>(classification workflow)

    C->>F: POST /api/items/{id}/classify?today=YYYY-MM-DD
    F->>P: get_item(id)
    alt Item not found
        F-->>C: 404 Item not found
    else AI off
        F-->>C: 503 AI classification is disabled
    else
        F->>CI: classify_item(name, today)
        alt Workflow failed (None)
            F-->>C: 502 AI classification failed
        else Success
            F->>F: Update the schedule only if a new one was found,<br/>otherwise keep the existing schedule
            F->>P: update_item(id, data)
            F->>P: get_item(id)
            F-->>C: 200 OK, updated Item
        end
    end
```

---

## 4. Scenario B: AI schedule briefing (`POST /api/ai/briefing`)

### 4-1. Briefing workflow graph (with conditional branching)

The graph built by `build_workflow()` in [planner.py](backend/src/ai/planner.py).

```mermaid
flowchart LR
    START(("START")) --> LS["load_snapshot<br/>(function node)<br/>argument today ← session state<br/>checks today's schedule · open items in the DB"]
    LS -->|"route = plan<br/>something to brief"| PL["todo_planner<br/>(LlmAgent node)<br/>3 read-only function tools<br/>output_schema = Briefing"]
    LS -->|"route = empty<br/>no schedule · nothing left"| EB["empty_briefing<br/>(function node, terminal)<br/>no model call"]
    PL -->|"Briefing model"| VF["verify_focus<br/>(function node, terminal)<br/>re-checks recommended items in DB"]
    VF --> OUT(["Workflow result<br/>summary, focus,<br/>warnings, tips"])
    EB --> OUT

    subgraph Tools["Tools todo_planner chooses from (FunctionTool)"]
        T1["get_schedule(date)"]
        T2["search_items(query)"]
        T3["get_category_counts()"]
    end
    PL -.->|"Called when needed"| Tools
```

| Node | Processing |
| :--- | :--- |
| `load_snapshot` | Looks up today's schedule and the open items in the DB. If there are neither, it emits `Event(route="empty")`; otherwise it emits `Event(route="plan")` with a message containing the number of items scheduled today, the number overdue, and so on. |
| `todo_planner` | Following the procedure in the system prompt, it picks tools to query the DB further, then returns what to do first today (`focus`), warnings (`warnings`), and tips (`tips`) as a `Briefing`. All tools are read-only. |
| `verify_focus` | Re-checks the item ids the model recommended against the DB, **removing nonexistent items (hallucinations), completed items, and duplicates**, and replaces names with the actual values from the DB. Up to 5. |
| `empty_briefing` | Returns a fixed result when there is nothing to brief. **It doesn't call the model**, so there is no cost or latency. |

### 4-2. From client call to response

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as Client<br/>DatePanel.tsx
    participant F as FastAPI<br/>items.ai_briefing
    participant MB as ai.make_briefing
    participant RW as agent.run_workflow
    participant RT as ADK Runner
    participant LS as load_snapshot
    participant PL as todo_planner<br/>(LlmAgent + tools)
    participant G as Gemini API
    participant VF as verify_focus
    participant EB as empty_briefing
    participant P as persistence / DB

    U->>C: Clicks the "AI Briefing" button
    C->>F: POST /api/ai/briefing, today
    F->>F: Validate BriefingRequest
    alt AI off
        F-->>C: 503 AI is disabled
    end
    F->>MB: make_briefing(today)
    MB->>RW: run_workflow(workflow, today)
    RW->>RT: Create one-off session (state), then run_async
    RT->>LS: Run (today ← session state)
    LS->>P: get_schedule(today), get_items()
    P-->>LS: Schedule · item list

    alt Nothing to brief
        LS-->>RT: Event route = empty
        RT->>EB: Run
        EB-->>RT: Event output = fixed Briefing
    else Something to brief
        LS-->>RT: Event route = plan, output = situation summary message
        RT->>PL: Run (node_input = situation summary message)
        loop Tool calls as many as the model needs
            PL->>G: generateContent (with tool specs)
            G-->>PL: function_call (e.g. get_schedule)
            PL->>P: Run tool (read-only query)
            P-->>PL: Query result (function_response)
        end
        PL->>G: generateContent (with tool results)
        G-->>PL: Final JSON response
        PL-->>RT: Event output = Briefing
        RT->>VF: Run (node_input = Briefing)
        VF->>P: Re-check recommended items with get_item(id)
        VF-->>RT: Event output = validated Briefing
    end

    RT-->>RW: End of event stream
    RW-->>MB: Terminal node output
    MB->>MB: parse_output → Briefing
    alt Failure (None)
        MB-->>F: None
        F-->>C: 502 AI briefing failed
    else Success
        MB-->>F: Briefing
        F-->>C: 200 OK, Briefing JSON
        C->>U: Show summary · priority items · warnings · tips
    end
```

Step by step:

1. The **client** requests a briefing together with today's date.
2. The **route** first checks whether AI is available (`503`) and then calls `make_briefing()`.
3. **`load_snapshot` decides the branch.** This decision is made by Python code (based on the DB query results), not by the model.
4. On the **`plan` path**, `todo_planner` produces the briefing through ADK's tool-call loop (model → run tool → send the result back to the model). ADK handles this loop inside the LlmAgent node.
5. **`verify_focus`** validates the model output once more against the DB and then finalizes the result.
6. **Returning the result**: the output of whichever of the two terminal nodes actually ran goes through `run_workflow()` → `make_briefing()` → the route and returns to the client as JSON.

---

## 5. Error Handling and Response Codes

| Situation | Add to-do `POST /api/items` | Reclassify `POST /api/items/{id}/classify` | Briefing `POST /api/ai/briefing` |
| :--- | :--- | :--- | :--- |
| Invalid request format | `422` | `422` | `422` |
| Item not found | – | `404` | – |
| AI off (no key, `AI_ENABLED=false`) | `200`, saved without classification | `503` | `503` |
| Model · network · authentication error | `200`, saved without classification | `502` | `502` |
| Model response doesn't match the schema | `200`, saved without classification | `502` | `502` |
| Normal | `200`, saved with classification | `200` | `200` |

Principle: **AI is an add-on feature.** Saving to-dos (CRUD) always works regardless of the AI state, and only the APIs that ask for AI itself (reclassification and briefing) report failures through status codes.

---

## 6. Compared with the Previous Approach: What Changed

| Item | Before (code calls the Agent) | Now (ADK 2.x Workflow) |
| :--- | :--- | :--- |
| Flow control | Python code inside `run_structured()` | `Workflow(edges=[...])` graph, run by the ADK runtime |
| Passing inputs | Prompt string assembled and passed by hand | Session state → automatic binding to function node arguments |
| Result validation | Final text parsed as JSON by hand | The `output_schema` result is passed to the next node as a Pydantic model |
| Branching | `if` statements | `Event(route=...)` + routing edges (the briefing's `plan` / `empty`) |
| Post-processing | Mixed into the calling function | Separate nodes (`validate_schedule`, `verify_focus`) |
| Testing | `Runner` replaced with a mock | Graph runs on the real ADK runtime; only the model is replaced with `FakeLlm` |

---

## 7. `models.py` and DB Integration

### 7-1. Key point: no ORM — "Pydantic validates, SQL stores"

The classes in [models.py](backend/src/models.py) are **not ORM models** like SQLAlchemy. They don't know about the DB tables at all; their only role is to **validate and serialize data at the API boundary**.
The actual connection to the DB is split across three layers.

| Layer | File | Data form handled | Role |
| :--- | :--- | :--- | :--- |
| **API boundary** | `models.py` | Pydantic models | Validates request JSON (`ItemCreate`, `ItemUpdate` …), guarantees the shape of response JSON (`Item`, `CategoryCount` …) |
| **Routes** | `routes/items.py` | Pydantic model → `dict` | Takes values from the validated model and assembles a `dict` (id generation, merging existing values, combining AI classification results) |
| **Persistence** | `persistence/sqlite.py`, `postgres.py` | `dict` ↔ SQL row | Stores the `dict` with parameter-bound SQL, and converts queried rows back to a `dict` with `_row_to_item()` |

In other words, **there is always a `dict` between `models.py` and the DB.** The persistence layer doesn't import Pydantic, so changing a model doesn't immediately affect the DB code, and vice versa. In exchange, **a person has to keep the field names and formats on both sides in sync** (the mapping table in 7-3).

```mermaid
flowchart LR
    subgraph In["Write direction (request → DB)"]
        J1["Request JSON"] --> V["ItemCreate / ItemUpdate<br/>models.py<br/>format · length · date validation"]
        V -->|"Validation fails"| E422["422 response"]
        V --> R1["routes/items.py<br/>assemble dict<br/>uuid · merge · AI result"]
        R1 --> W["store_item / update_item<br/>persistence<br/>bool → 0/1, parameter binding"]
        W --> T[("todo_items table")]
    end

    subgraph Out["Read direction (DB → response)"]
        T2[("todo_items table")] --> Q["SELECT id, name, completed,<br/>category, priority, registered,<br/>due_date, due_time"]
        Q --> RI["_row_to_item(row)<br/>0/1 → bool, build dict"]
        RI --> R2["routes/items.py<br/>return the dict as is"]
        R2 --> RM["response_model = Item<br/>models.py<br/>response serialization · validation"]
        RM --> J2["Response JSON"]
    end
```

### 7-2. Order of processing for writes and reads

Taking adding a to-do (`POST /api/items`) and listing to-dos (`GET /api/items`) as examples, each layer passes the data along in the order below.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant FA as FastAPI
    participant M as models.py
    participant R as routes/items.py
    participant P as persistence
    participant D as todo_items

    Note over C,D: Write — POST /api/items
    C->>FA: JSON name, today, due_date, due_time
    FA->>M: ItemCreate(**json)
    M-->>FA: Validated ItemCreate (422 on failure)
    FA->>R: add_item(payload)
    R->>R: Assemble new_item dict<br/>id = uuid4, completed = False,<br/>registered = False, category · priority = AI result
    R->>P: store_item(new_item)
    P->>D: INSERT ... VALUES (?, ?, ...)<br/>completed · registered as 0/1
    R-->>FA: new_item dict
    FA->>M: Serialize with response_model Item
    FA-->>C: 200 OK, Item JSON

    Note over C,D: Read — GET /api/items?q=report
    C->>FA: GET /api/items?q=report
    FA->>M: Validate query parameters<br/>category is the Category Literal
    FA->>R: get_items(q, category, registered)
    R->>P: get_items(q, category, registered)
    P->>D: SELECT ... WHERE name LIKE ? ESCAPE ...<br/>(PostgreSQL: name ILIKE $1 ESCAPE ...)
    D-->>P: Rows
    P->>P: Convert to dict with _row_to_item(row)
    P-->>R: list of dict
    R-->>FA: list of dict
    FA->>M: Validate · serialize with response_model List[Item]
    FA-->>C: 200 OK, Item JSON array
```

### 7-3. Mapping `Item` fields to `todo_items` columns

| `Item` field | Pydantic type · constraints (`models.py`) | SQLite column | PostgreSQL column | Conversion |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `str` (generated by the route with `uuid4()`) | `VARCHAR(36)` | `VARCHAR(36) PRIMARY KEY` | As is |
| `name` | `str`. At least 1 character on create; 1–255 characters with leading/trailing whitespace stripped on update | `VARCHAR(255)` | `VARCHAR(255)` | As is |
| `completed` | `bool` | `BOOLEAN` (actually stored as 0/1) | `BOOLEAN` | `1 if … else 0` on store, `bool(row[...])` on read |
| `category` | `Literal["study", "work", "personal"]` or `None` | `VARCHAR(20)` | `VARCHAR(20)` | As is |
| `priority` | `Literal["high", "medium", "low"]` or `None` | `VARCHAR(10)` | `VARCHAR(10)` | As is |
| `registered` | `bool` (default `False`) | `BOOLEAN DEFAULT 0` | `BOOLEAN NOT NULL DEFAULT FALSE` | Same as `completed` |
| `due_date` | `str` `YYYY-MM-DD` (a date that actually exists) or `None` | `VARCHAR(10)` | `VARCHAR(10)` | As is (string) |
| `due_time` | `str` `HH:MM` 24-hour or `None` | `VARCHAR(5)` | `VARCHAR(5)` | As is (string) |

Points:

- **Dates and times are stored as strings.** For `YYYY-MM-DD` and `HH:MM`, lexicographic order is chronological order, so SQL such as `due_date < ?` (overdue), `due_date BETWEEN` (period lookup), and `ORDER BY due_date, COALESCE(due_time, '99:99')` (items with no time go last that day) works as is. That is why **`valid_date()` · `valid_time()` in `models.py` enforcing the format strictly** directly determines whether DB sorting and lookups are correct.
- **Absorbing the boolean difference**: SQLite has no true boolean type, so values are stored as 0/1. The persistence layer converts to 0/1 on store and back with `bool()` on read, so `Item` looks the same on both DBs.
- **The allowed values of `category` · `priority` are enforced by Pydantic, not the DB.** The DB columns are plain `VARCHAR` with no constraint; the allowed-value checks are done by the `Literal` types (on request) and `response_model=Item` (on response).

### 7-4. Whether each model is linked to the DB

| Model | Where it is used | Relationship to the DB |
| :--- | :--- | :--- |
| `ItemCreate` | Request body of `POST /api/items` | Not stored directly. The route takes `name`, `due_date`, `due_time` to build a `dict`; `today` is used only for AI and is not stored |
| `ItemUpdate` | Request body of `PUT /api/items/{id}` | `None` = keep the existing value, `""` = clear the schedule, value = change. The route merges it with the existing DB row and passes the **full row** to `update_item()` |
| `Item` | `response_model` of most to-do APIs | **Fields match 1:1** with the `dict` built by `_row_to_item()`. FastAPI validates · serializes with this model just before responding |
| `CategoryCount` | Response of `GET /api/categories` | Result of `SELECT category, COUNT(*) … GROUP BY category` |
| `BulkDelete` / `BulkDeleteResult` | `POST /api/items/bulk-delete` | Takes a list of ids (1–1000), runs `DELETE … WHERE id IN (…)`, and returns the number actually deleted |
| `Classification` | `output_schema` of the classification workflow | Not stored. The route copies `category`, `priority`, `due_date`, `due_time` into the `dict` for the `Item` |
| `BriefingRequest` / `Briefing` / `FocusItem` | Briefing API | Not stored. The briefing is built by **only reading** the DB (tools · `load_snapshot` · `verify_focus`), and the result is only returned in the response |
| `GreetingResponse` | `GET /api/greeting` | Unrelated to the DB |

### 7-5. Schema creation · migration and connections

The DB schema is brought up to date **in code at app startup (`lifespan` in `main.py` → `db.init()`)**, without a separate migration tool.

```mermaid
flowchart TB
    Start["FastAPI startup<br/>lifespan → db.init()"] --> Sel{"POSTGRES_HOST<br/>or POSTGRES_HOST_FILE ?"}
    Sel -->|"Not set"| S1["SQLite: aiosqlite.connect<br/>SQLITE_DB_LOCATION<br/>default /etc/todos/todo.db"]
    Sel -->|"Set"| P1["PostgreSQL: asyncpg.create_pool<br/>connection info from environment variables<br/>or *_FILE (Secret mount)<br/>retries every 1 second, up to 30 times, until the DB is up"]
    S1 --> C1["CREATE TABLE IF NOT EXISTS todo_items"]
    P1 --> C2["CREATE TABLE IF NOT EXISTS todo_items<br/>id is the PRIMARY KEY"]
    C1 --> M1["Check existing columns with PRAGMA table_info<br/>ALTER TABLE ADD COLUMN only for missing ones"]
    C2 --> M2["ALTER TABLE ADD COLUMN IF NOT EXISTS"]
    M2 --> IX["CREATE EXTENSION IF NOT EXISTS pg_trgm<br/>+ GIN index idx_todo_items_name_trgm<br/>(skipped without permission; search still works)"]
    M1 --> Ready["Ready to handle requests"]
    IX --> Ready
```

- **Automatic migration**: Even a DB created with an older schema (a table with only `id`, `name`, `completed`) gets the `category`, `priority`, `registered`, `due_date`, and `due_time` columns added automatically at startup (`_NEW_COLUMNS`). So when you add a field to `models.py`, **you must also update the persistence layer's `CREATE TABLE`, `_NEW_COLUMNS`, `COLUMNS`, `_row_to_item()`, and the INSERT · UPDATE statements**.
- **Connections**: SQLite uses one connection per process; PostgreSQL uses a connection pool (`asyncpg`). Both are asynchronous, so they don't block FastAPI's `async` routes.
- **SQL injection prevention**: All values are bound as parameters (SQLite `?`, PostgreSQL `$1, $2 …`). Search terms are bound after escaping the `LIKE` wildcards (`%`, `_`).
- **Search differences**: SQLite uses `LIKE` (ASCII case-insensitive), PostgreSQL uses `ILIKE`, and the `pg_trgm` index speeds up `'%search term%'` searches.
- **Bulk delete differences**: SQLite runs `DELETE … WHERE id IN (…)` in batches of 500 to stay under the bound-variable limit (999), while PostgreSQL handles it in a single `DELETE … WHERE id = ANY($1::text[])`.
- **Handling the Kubernetes port variable**: Even if a Kubernetes Service Link puts a value like `tcp://10.96.x.x:5432` into `POSTGRES_PORT`, `postgres.py` uses only the number after the last `:` as the port, and falls back to `POSTGRES_SERVICE_PORT` or `5432` if it isn't a number.

### 7-6. Things to know

| Item | Details |
| :--- | :--- |
| Different name length checks | `ItemUpdate.name` has a 255-character limit, but **`ItemCreate.name` has no maximum length.** Adding an item with a name longer than 255 characters is stored as is on SQLite (which doesn't enforce length), while on PostgreSQL it violates `VARCHAR(255)`, errors, and results in `500`. For consistency, it is better to add `max_length=255` to `ItemCreate.name` too. |
| Different primary keys | On PostgreSQL `id` is the `PRIMARY KEY`, but the SQLite table has no primary key. The route generates ids with `uuid4()`, so duplicates practically never happen, but only PostgreSQL guarantees it at the DB level. |
| Validation at response time | If a disallowed `category` value gets into the DB (e.g. through direct SQL), it fails `response_model=Item` validation on read and results in `500`. This doesn't happen with data stored through the app. |
