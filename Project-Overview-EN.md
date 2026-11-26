# Getting Started Todo App (FastAPI + React + Gemini AI)

This project redesigns the official Docker tutorial example (`getting-started-todo-app`) as a modern **cloud-native full-stack AI application**.
It fully implements production best practices, from Compose files, an optimized multi-stage Dockerfile, CI/CD, Kubernetes (KIND and GKE), and Helm chart orchestration to integration with an AI agent based on Google ADK (Gemini).

---

## 🌟 Feature Highlights

### 1. 🤖 Smart auto-classification and schedule briefing agent powered by generative AI (Google ADK + Gemini)
- **In-depth natural-language parsing**: When the user enters a to-do in everyday language (e.g. *"Submit the Cloud Computing assignment by 3 PM tomorrow"*), the Gemini model (`gemini-3.8-flash` etc.) understands the context and extracts metadata automatically.
  - **Category**: automatically determines `study`, `work`, or `personal`
  - **Priority**: automatically assigns `high`, `medium`, or `low`
  - **Due date & time**: automatically converted into structured `YYYY-MM-DD HH:MM` date-time data
- **Google ADK 2.x graph-based Workflow**: Every AI feature runs as a `Workflow` in `google-adk` (function nodes + `LlmAgent` nodes + edges/branches), and the ADK runtime handles execution and state tracking (Gemini by default, Claude is also available with `AI_MODEL=claude-*`, structured output via `output_schema`).
- **🆕 AI schedule briefing agent**: The agent queries the to-do DB directly with read-only MCP tools (`get_schedule`, `search_items`, `get_category_counts`) and then briefs you on what to do first today, warnings, and tips (`POST /api/ai/briefing`, the **AI Briefing** button in the date search screen).
- **Graceful fallback**: Even without an AI key or when external communication fails, the basic to-do CRUD features always work 100%.
- **AI management features**: Provides APIs to check in real time whether AI is enabled (`/api/ai/status`) and to reclassify individual existing items (`/api/items/{id}/classify`).

### 2. 💻 Modern frontend UX (React 19 + TypeScript + Vite 6)
- **Strict type safety**: All React components were migrated to TypeScript (TS/TSX) to prevent runtime errors.
- **Multilingual support (i18n)**: Switch between Korean (KO) and English (EN) in real time with the language toggle button at the top right of the UI.
- **Smart search & category filters**: Real-time keyword search, filtering by completed/not completed, and count badges per category.
- **Schedule panel**: A calendar dashboard panel for setting due dates and times and seeing everything due today and this week at a glance.
- **Bulk actions**: Multi-select checkboxes and bulk deletion of the selected items (`BulkBar`).
- **Inline editing**: Click an item to edit and save its title, category, priority, and due date and time right away.

### 3. ⚡ High-performance asynchronous backend & enterprise database
- **Python 3.14 + FastAPI**: A high-performance asynchronous RESTful API server on the Uvicorn ASGI server, with strict request/response validation based on Pydantic v2.
- **PostgreSQL 17 (`asyncpg`)**: Highly reliable main database integration using asynchronous pooled connections.
- **Automatic SQLite (`aiosqlite`) fallback**: When the `POSTGRES_HOST` environment variable is absent, it switches automatically, with no configuration, to a local embedded SQLite file (`/etc/todos/todo.db`).
- **K8s network defense logic**: If a Kubernetes Service Link injects a `tcp://...` address into `POSTGRES_PORT`, only the port number (5432) is safely extracted, preventing startup failures at the source.

### 4. ☁️ Cloud-native deployment & orchestration
- **Single lightweight production image**: In the build stage, the Vite bundle output (`dist`) is merged into the FastAPI static directory (`src/static`) and served from a single container.
- **Support for multiple Kubernetes environments**:
  - **Local KIND cluster**: 2 workers, NodePort (30080) port forwarding, `cloud-provider-kind` load balancer support.
  - **Google Cloud GKE**: Deployment on a production GCP VPC and node pool, integrated with an L4 `LoadBalancer` (external IP `34.47.121.94`) and an L7 `Ingress` (`136.82.137.12`, domain `www.ssu-cloud-computing-gke.com`).
- **Helm 3 chart packages (3 charts)**:
  - `charts/getting-started-todo-gemini-agent-workflow.local_kind`: for local KIND development
  - `charts/getting-started-todo-gemini-agent-workflow.github_kind`: for GitHub Packages (GHCR)
  - `charts/getting-started-todo-gemini-agent-workflow.gcp_gke`: for GCP Artifact Registry
- **Automation scripts (`scripts/`)**: A complete pipeline for Katenary-based Helm chart generation (`generate-chart.py`), service type patching (`patch-service-type.py`), and deployment manifest synchronization (`sync_charts.py`).
- **Multi-registry support**: Works with the local Docker daemon, GitHub Container Registry (GHCR), and GCP Artifact Registry.

## Application Architecture

### 1. Development environment (`compose.yaml`)

During development the frontend and backend need different development tools, so they are split into
**separate containers**. The Traefik proxy routes each request to the right service based on its path.

```mermaid
flowchart LR
    Browser["🌐 Browser"]

    subgraph Compose["Docker Compose (development)"]
        Proxy["proxy<br/>Traefik v3.6<br/>:80"]
        Client["client<br/>React + Vite<br/>:5173"]
        Backend["backend<br/>FastAPI + Uvicorn<br/>:3000"]
        PG[("postgres:17<br/>DB: todos")]
        Adminer["adminer<br/>:8080"]
        Vol[("todo-postgres-data<br/>volume")]
    end

    Gemini["☁️ Gemini API<br/>(via Google ADK)"]

    Browser -->|"http://localhost"| Proxy
    Browser -->|"http://db.localhost"| Proxy
    Proxy -->|"Host(localhost)"| Client
    Proxy -->|"Host(localhost) + /api"| Backend
    Proxy -->|"Host(db.localhost)"| Adminer
    Backend -->|"asyncpg"| PG
    Adminer --> PG
    PG --- Vol
    Backend -.->|"Google ADK (classification, briefing)"| Gemini
```

### 2. Production (deployment) environment (`compose-prod-build.yml`, `compose-prod-GitHub.yml`, Kubernetes)

For deployment, the React app is built into static HTML/CSS/JS and **included in the backend image**,
and FastAPI serves it directly as static files. So there is no server-side rendering (SSR).
The containers are simplified to 3: **backend (including the frontend) + postgres + proxy**.

```mermaid
flowchart LR
    Browser["🌐 Browser"]

    subgraph Prod["Docker Compose (production)"]
        Proxy["proxy<br/>Traefik<br/>:80 / :443"]
        subgraph BE["backend container (:3000)"]
            Static["Static files<br/>(React build output<br/>src/static)"]
            API["FastAPI<br/>/api/*"]
        end
        PG[("postgres:17")]
        Vol[("todo-postgres-data")]
    end

    Gemini["☁️ Gemini API<br/>(via Google ADK)"]

    Browser --> Proxy
    Proxy -->|"PathPrefix(/)"| BE
    API -->|"asyncpg"| PG
    PG --- Vol
    API -.->|"classification / briefing requests"| Gemini
```

> In the Kubernetes (kind) deployment (`kind-deployment-Local.yaml`), the same setup is expressed as
> `Deployment(todo-backend, replicas: 2)` + `Pod/Service(postgres)` + `PVC(todo-postgres-pvc)` +
> `Secret/ConfigMap`, and `kind-service-*.yaml` exposes the service.
> For the deployment steps, see [Kubernetes Deployment](#kubernetes-deployment).

## How It Works

### Request flow (adding a to-do)

When the user enters a to-do, the backend classifies it automatically with Google ADK (Gemini) and then stores it in the DB.
It is designed so that **saving (CRUD) always works even if AI classification fails**.

```mermaid
sequenceDiagram
    actor U as User
    participant C as React (browser)
    participant B as FastAPI (routes/items.py)
    participant A as ai/classifier.py
    participant L as Gemini (Google ADK)
    participant D as DB (PostgreSQL / SQLite)

    U->>C: Enters "Submit algorithms assignment at 3 PM tomorrow"
    C->>B: POST /api/items {name, today}
    B->>A: classify_item(name, today)
    A->>L: query() structured output, no built-in tools (effort: low)
    L-->>A: {category, priority, due_date, due_time}
    A-->>B: Validated Classification (None on failure)
    B->>D: INSERT INTO todo_items (issue uuid)
    D-->>B: OK
    B-->>C: Item (JSON)
    C-->>U: Shown in the list with category/priority/schedule tags
```

- If the user **sets the date directly**, it **takes precedence** over the date extracted by AI.
- Dates/times produced by AI are validated again with `valid_date` and `valid_time`, and if there is no date the time is discarded too.
- If there is no API key or `AI_ENABLED=false` (the old name `AI_CLASSIFY_ENABLED` is also accepted), classification is skipped and the app works as a regular to-do app.

### Backend layers

| Layer | Location | Role |
|------|------|------|
| Entry point | `backend/src/main.py` | Creates the FastAPI app, CORS, registers routers, initializes/cleans up the DB on startup/shutdown, serves the React app if `static/` exists |
| Routes | `backend/src/routes/` | `items.py` (to-do CRUD, search, schedule, bulk delete, reclassification), `greeting.py` (multilingual greeting) |
| Models | `backend/src/models.py` | Pydantic request/response models and date/time validation |
| AI | `backend/src/ai/` | `agent.py` (model selection, `LlmAgent` node creation, runs the graph with `run_workflow()` and handles errors, never lets exceptions escape), `classifier.py` (auto-classification workflow), `planner.py` (schedule briefing workflow with conditional branching + function tools) |
| Persistence | `backend/src/persistence/` | `postgres.py` (asyncpg connection pool), `sqlite.py` (aiosqlite). `__init__.py` selects the implementation based on environment variables |

**DB selection rule**: If the `POSTGRES_HOST` (or `POSTGRES_HOST_FILE`) environment variable is set, PostgreSQL is used;
otherwise SQLite is used (`SQLITE_DB_LOCATION`, default `/etc/todos/todo.db`).

### Frontend structure (`client/src`)

| File/folder | Role |
|-----------|------|
| `App.tsx`, `main.tsx` | App entry point |
| `components/TodoListCard.tsx` | To-do list card (main screen) |
| `components/AddNewItemForm.tsx` | New to-do input (including the schedule) |
| `components/ItemDisplay.tsx`, `ItemEditForm.tsx`, `ItemTags.tsx` | Item display/editing, category/priority tags |
| `components/SearchPanel.tsx`, `DatePanel.tsx`, `DueEditor.tsx` | Search, schedule (date) lookup, due date editing |
| `components/BulkBar.tsx`, `useSelection.ts` | Multi-select and bulk delete |
| `i18n.tsx`, `i18nContext.ts` | Korean/English localization |

### REST API

All endpoints are under `/api`. (`/items` and `/greeting` are aliases kept for backward compatibility and are not shown in the docs.)

| Method | Path | Description |
|--------|------|------|
| GET | `/api/items?q=&category=&registered=` | List items (filter by name search, category, registered state) |
| POST | `/api/items` | Add a to-do + AI auto-classification |
| PUT | `/api/items/{id}` | Partial update (name, completed, category, priority, registered, schedule) |
| DELETE | `/api/items/{id}` | Delete a single item |
| POST | `/api/items/bulk-delete` | Bulk delete multiple items (up to 1000) |
| POST | `/api/items/{id}/classify` | Reclassify an existing item with AI |
| GET | `/api/categories` | Number of items per category |
| GET | `/api/schedule?date=` or `?start=&end=` | Today's schedule (+ overdue incomplete items) or the schedule for a period |
| POST | `/api/ai/briefing` | AI schedule briefing (the agent queries the DB and returns `focus`/`warnings`/`tips`. 503 when AI is off, 502 on failure) |
| GET | `/api/ai/status` | Whether AI classification is available (used to show buttons) |
| GET | `/api/greeting?lang=ko\|en` | Greeting |

The auto-generated API documentation is available at `/docs` (Swagger UI) once the backend is running.

### Docker image build stages (multi-stage `Dockerfile`)

```mermaid
flowchart TB
    base["base<br/>node:22-slim"] --> cb["client-base<br/>npm ci + copy sources"]
    cb --> cd["client-dev<br/>npm run dev (Vite)"]
    cb --> cbuild["client-build<br/>npm run build → dist/"]

    pb["backend-base<br/>python:3.14-slim"] --> deps["backend-deps<br/>pip install -r requirements.txt"]
    deps --> bd["backend-dev<br/>python main.py"]
    bd --> test["test<br/>python -m pytest"]
    deps --> final["final (production image)<br/>uvicorn src.main:app"]
    test -.->|"pytest.ini"| final
    cbuild -.->|"dist → src/static"| final
```

- `client-dev` and `backend-dev` are used by the development Compose file (`compose.yaml`).
- The `test` stage acts as CI: if the tests fail, the image build fails too.
- `final` is the production image that bundles the backend and the React build output together.

## DB Schema

There is **one table, `todo_items`**, and it is created automatically with `CREATE TABLE IF NOT EXISTS` when the server starts.

```mermaid
erDiagram
    todo_items {
        VARCHAR_36 id PK "UUID v4 string"
        VARCHAR_255 name "To-do content"
        BOOLEAN completed "Completed or not"
        VARCHAR_20 category "study / work / personal (AI classification, nullable)"
        VARCHAR_10 priority "high / medium / low (AI classification, nullable)"
        BOOLEAN registered "Registered or not (default FALSE)"
        VARCHAR_10 due_date "Due date YYYY-MM-DD (nullable)"
        VARCHAR_5 due_time "Due time HH:MM 24-hour (nullable)"
    }
```

| Column | Type | Constraint | Description |
|------|------|------|------|
| `id` | VARCHAR(36) | PK (PostgreSQL) | Generated by the server with `uuid4` |
| `name` | VARCHAR(255) | | To-do content (cannot be blank when edited, up to 255 characters) |
| `completed` | BOOLEAN | | Completed or not |
| `category` | VARCHAR(20) | Nullable | `study` / `work` / `personal`. The DB stores English codes; the UI shows localized labels |
| `priority` | VARCHAR(10) | Nullable | `high` / `medium` / `low` |
| `registered` | BOOLEAN | Default FALSE | When TRUE, the item is an archived state: hidden from the task list and becomes a **search target** |
| `due_date` | VARCHAR(10) | Nullable | `YYYY-MM-DD`. Because it is a string, lexicographic comparison = date comparison |
| `due_time` | VARCHAR(5) | Nullable | `HH:MM`. If there is no date, the time is NULL too |

**Design points**

- **Automatic migration**: Even a DB created with the old schema (`id, name, completed`) gets the new columns added automatically with `ALTER TABLE ... ADD COLUMN` on startup.
- **Search index (PostgreSQL)**: A GIN index from the `pg_trgm` extension (`idx_todo_items_name_trgm`) speeds up `ILIKE '%search term%'` searches. Without permission to create the extension, search still works without the index.
- **SQLite**: `id` has no PK constraint, `LIKE ... ESCAPE` searches `%` and `_` literally, and bulk deletes are split into batches of 500 to stay under the bound-variable limit (999).
- **Today's schedule query**: Selects items where `due_date = today` or (`due_date < today` and not completed), sorted by date and time with items that have no time placed last.
- **Data persistence**: PostgreSQL stores data in the `todo-postgres-data` volume (a PVC on K8s), so it survives even if the container is deleted.

## Development

To run the project, install Docker Desktop and then run the following commands.

```
git clone https://github.com/cstpeace0191/getting-started-todo-app-gemini-agent-workflow
cd getting-started-todo-app-gemini-agent-workflow
docker compose up --watch
```

Several container images are downloaded from Docker Hub, and after a moment the application starts.
You don't need to install or configure anything on your computer!

Open [http://localhost](http://localhost) to see the app running.

Changes to the backend or frontend are reflected immediately without rebuilding or restarting
the containers. (The `develop.watch` setting in `compose.yaml`: sources use `sync`, dependency files use `rebuild`.)

### What is the `--watch` setting?

`--watch` turns on the **Docker Compose Watch** feature. While the containers keep running,
it watches the source files on the host, and when it detects a change it **applies it automatically according to the rules
defined in `develop.watch`**. You no longer have to repeat `docker compose down` → `build` → `up` every time you change code.

```
docker compose up --watch     # Run + watch (logs are printed too)
docker compose watch          # Add watching to services that are already running
```

Each service's `develop.watch` entry consists of a `path` (what to watch) and an `action` (what to do on change).

| action | Behavior | Typical use |
|--------|------|---------|
| `sync` | **Immediately copies** the changed files to the `target` path in the container. No restart (Vite HMR and uvicorn auto-reload pick up the change) | Development source code (`backend/src`, `client/src`) |
| `rebuild` | **Rebuilds the image** and replaces the container | Dependency files (`requirements.txt`, `package.json`) |
| `sync+restart` | Copies the files and then restarts only the container | Configuration files |

**How it is applied per file**

| Compose file | Watched paths | action | Description |
|--------------|-----------|--------|------|
| `compose.yaml` (development) | `backend/src`, `client/src` | `sync` | Code changes are applied immediately |
| `compose.yaml` (development) | `requirements.txt`, `package.json` | `rebuild` | The image is rebuilt when packages change |
| `compose-prod-build.yml` (production build) | All of `backend/src`, `client/src`, `requirements.txt`, `package.json` | `rebuild` | The production image contains React built as static files, so `sync` is impossible and it always rebuilds |

To use watch with the production build configuration, run the following. A build happens on every change, so it is slower than the development setup.

```
docker compose -f compose-prod-build.yml up --build --watch
```

> Note: `watch` applies only to services that define `build:`. It has no effect on services that only have `image:` (`proxy`, `postgres`)
> or on `compose-prod-GitHub.yml` (which uses a prebuilt image), because there is no source to watch.

To help you inspect the DB, the development stack also includes Adminer,
available at [http://db.localhost](http://db.localhost)
(most browsers resolve `*.localhost` automatically, so you don't need to edit the hosts file).
Adminer login: System `PostgreSQL`, Server `postgres`, Username `postgres`, Password `secret`, Database `todos`.

### AI feature setup (optional: auto-classification and schedule briefing)

1. Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy `.env.example` to `.env` and fill in the `GOOGLE_API_KEY` value.
3. When you run Compose, the key is passed to the backend container.

| Environment variable | Description |
|----------|------|
| `GOOGLE_API_KEY` | Gemini API key (AI features are disabled without it) |
| `GOOGLE_API_KEY_FILE` | Path to a file containing the key (for Docker/K8s Secret mounts) |
| `GOOGLE_GENAI_USE_VERTEXAI` | If `true`, uses Vertex AI (no key needed, GKE Workload Identity/ADC) |
| `ANTHROPIC_API_KEY` | (Optional) Used only when `AI_MODEL=claude-*` (via ADK `LiteLlm`) |
| `AI_ENABLED` | Set to `false` to turn off AI even if a key exists (the old name `AI_CLASSIFY_ENABLED` is also accepted) |
| `AI_MODEL` | Model to use (default: `gemini-3.8-flash` if Google credentials exist, `claude-opus-5-5` if only an Anthropic key exists) |
| `POSTGRES_HOST` / `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | PostgreSQL connection info (PostgreSQL is used when `POSTGRES_HOST` is set) |
| `SQLITE_DB_LOCATION` | DB file path when using SQLite |

> The `.env` file contains secret keys, so do not commit it to Git.

### Running locally (without Docker)

This is how to run the backend and frontend directly on your PC without Docker. Unless configured otherwise, the DB is
**SQLite**, so you don't need to install PostgreSQL.

**Prerequisites**: Python 3.14 or later, [uv](https://docs.astral.sh/uv/) (recommended) or pip, Node.js 22 or later

**1) Run the backend** (terminal 1, port 3000)

```
cd backend
uv venv                                # Create a virtual environment (.venv)
uv pip install -r requirements.txt     # Install runtime + test packages (with pip: pip install -r requirements.txt)
```

> `uv sync` only looks at `pyproject.toml`, which does not include test packages such as `pytest`, so install with `requirements.txt` if you also want to run tests.

PowerShell:

```
$env:SQLITE_DB_LOCATION = "$PWD\todo.db"       # Required: the default (/etc/todos/todo.db) is a path that does not exist on Windows
$env:GOOGLE_API_KEY = "AIza-xxxxxxxx"     # Optional: without it, only the AI features are turned off
uv run --no-sync python main.py                # With pip: python main.py
```

macOS / Linux / Git Bash:

```
export SQLITE_DB_LOCATION="$PWD/todo.db"
export GOOGLE_API_KEY=AIza-xxxxxxxx
uv run --no-sync python main.py
```

> The backend **does not read the `.env` file automatically**. (`.env` is a file read by `docker compose`.)
> When running locally, set the environment variables directly in your shell as shown above.
> `--no-sync` stops `uv run` from re-syncing the environment to `pyproject.toml` and removing `pytest` and other packages.

If you see `Starting server on http://0.0.0.0:3000`, it is working. You can check the API at [http://localhost:3000/docs](http://localhost:3000/docs).

**2) Run the frontend** (terminal 2, port 5173)

```
cd client
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The Vite development server forwards (proxies) `/api` requests to `http://127.0.0.1:3000`,
so start the backend first. When you change code, it is applied automatically to the frontend (HMR) and the backend (uvicorn `--reload`).

**(Optional) Build the frontend and run everything from the backend alone**

```
cd client
npm run build        # tsc + vite build + copy dist to backend/src/static
```

After that, running only the backend serves both the UI and the API at [http://localhost:3000](http://localhost:3000). (If `src/static` exists, FastAPI serves the React app.)

**Tests and linting**

```
cd backend && uv run --no-sync python -m pytest   # Backend (SQLite + AI mocking, no external DB or API key needed)
cd client  && npm run lint && npm run typecheck && npm run format-check
```

#### Choosing the DB: enabling / disabling PostgreSQL (switching to SQLite)

When the backend starts, `backend/src/persistence/__init__.py` checks the environment variables and picks the DB **once**.

```python
if os.getenv("POSTGRES_HOST") or os.getenv("POSTGRES_HOST_FILE"):
    _backend = postgres
else:
    _backend = sqlite
```

| State | Condition | DB used |
|------|------|---------|
| Enabled | `POSTGRES_HOST` (or `POSTGRES_HOST_FILE`) is set to a non-empty value | PostgreSQL |
| Disabled | Both variables are missing or empty strings | SQLite (`SQLITE_DB_LOCATION`) |

**Enabling PostgreSQL** — PostgreSQL must be running. (e.g. `docker run -d --name todo-pg -p 5432:5432 -e POSTGRES_PASSWORD=secret -e POSTGRES_DB=todos postgres:17`)

```
# PowerShell
$env:POSTGRES_HOST = "localhost"
$env:POSTGRES_USER = "postgres"
$env:POSTGRES_PASSWORD = "secret"
$env:POSTGRES_DB = "todos"
uv run --no-sync python main.py

# macOS / Linux / Git Bash
export POSTGRES_HOST=localhost POSTGRES_USER=postgres POSTGRES_PASSWORD=secret POSTGRES_DB=todos
uv run --no-sync python main.py
```

The default `POSTGRES_PORT` is `5432`. To inject the password and other values from files, you can use the `_FILE` variants, such as `POSTGRES_HOST_FILE` and `POSTGRES_PASSWORD_FILE`.

**Disabling (switching to SQLite)** — Remove the variables and restart the server.

```
# PowerShell
Remove-Item Env:POSTGRES_HOST, Env:POSTGRES_USER, Env:POSTGRES_PASSWORD, Env:POSTGRES_DB -ErrorAction SilentlyContinue

# macOS / Linux / Git Bash
unset POSTGRES_HOST POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
```

**With Docker Compose**: The backend service in `compose.yaml` and `compose-prod-*.yml` already contains `POSTGRES_HOST: postgres`, so it always uses PostgreSQL.
To switch to SQLite, remove the backend's `POSTGRES_*` environment variables and `depends_on: postgres`. (The SQLite file lives inside the container, so without a volume it disappears when the container is deleted.)

> **Caution**
> - The DB is chosen only **once, at server startup**, so restart the server after changing the values.
> - PostgreSQL and SQLite **do not share data**. After switching, your existing to-do list is not shown. (It is not gone; it stays in the other DB.)
> - If you see the log `Using sqlite database at ...` on startup, SQLite is in use.

### Running with the production image

To check the production configuration locally, with the frontend built and included in the backend, run the following.

```
docker compose -f compose-prod-build.yml up --build
```

`compose-prod-build.yml` builds the production image with the name **`todo-gemini-agent-workflow:prod`**.
If you push this image to a registry with the steps below, other computers and Kubernetes (GKE, etc.) can pull and use it.

| Target registry | Full image name | YAML that uses it |
|-----------------|------------------|---------------|
| Local | `todo-gemini-agent-workflow:prod` | `compose-prod-build.yml`, `kind-deployment-Local.yaml` |
| GitHub (ghcr.io) | `ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod` (e.g. `ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod`) | `compose-prod-GitHub.yml`, `GKE-deployment-GitHub.yaml` |
| GCP Artifact Registry | `asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>/todo-gemini-agent-workflow:prod` (e.g. `asia-northeast3-docker.pkg.dev/ssu-agent-vertex-509708/suntaechung-repo/todo-gemini-agent-workflow:prod`) | `compose-prod-GCPRegistry.yml`, `GKE-deployment-GCP.yaml` |

### ⚠️ Prerequisite: Make the GitHub repository and the image registries Public

For this lab, the **GitHub repository**, the **GitHub package (ghcr.io image)**, and the **GCP Artifact Registry repository** must all be set to **Public**.
All three default to **Private** when first created, and while private, the tasks below fail with authentication errors.

| What to make public | Problem if it is not public | How to make it public |
|-----------|-----------------------------|-----------|
| **GitHub repository** (`getting-started-todo-app-gemini-agent-workflow`) | Other people (other computers) cannot `git clone` it, and `raw.githubusercontent.com` links such as the Helm chart `icon` do not open | **(1)** below |
| **GitHub package** (`ghcr.io/<Your registry>/todo-gemini-agent-workflow`) | `ErrImagePull` / `ImagePullBackOff` on `docker pull` or pod creation in kind, GKE, or on other PCs | [4-1) Make the GitHub package Public](#4-1-make-the-github-package-public-recommended) |
| **GCP Artifact Registry repository** (`<Your name-repo>`, e.g. `suntaechung-repo`) | `403 Forbidden` / `denied` on `docker pull` in environments without gcloud authentication (kind, other PCs, GKE in another GCP project) | [6-1) Make the Artifact Registry repository Public](#6-1-make-the-artifact-registry-repository-public) |

> Once public, **anyone can download** the source code and images **without authentication**. First check that no secrets such as API keys or passwords are in the repository or the images.
> (This project does not put `GOOGLE_API_KEY` or `ANTHROPIC_API_KEY` into the image; they are passed at runtime as environment variables / Kubernetes Secrets. Do not commit the `.env` file.)

**(1) Make the GitHub repository Public**

1. Go to the repository page on GitHub (e.g. `https://github.com/cstpeace0191/getting-started-todo-app-gemini-agent-workflow`)
2. Click **Settings** in the top tabs (only visible to the repository owner)
3. Scroll to **Danger Zone** at the bottom of the **General** page
4. Click **Change repository visibility** → **Change visibility**
5. Select **Change to public**, type the confirmation text (the repository name) as instructed, and confirm
6. ✅ Check that the badge next to the repository name has changed to **Public**.

If you use the GitHub CLI (`gh`), you can also change it with a single command.

```
gh repo edit <Your registry>/getting-started-todo-app-gemini-agent-workflow --visibility public --accept-visibility-change-consequences
# Example
gh repo edit cstpeace0191/getting-started-todo-app-gemini-agent-workflow --visibility public --accept-visibility-change-consequences
```

> Even after the repository is Public, **the visibility of the GitHub package (ghcr.io image) must be set separately**. Be sure to complete step 4-1 below.

### Pushing the image to the GitHub registry (ghcr.io)

`<Your registry>` is your GitHub username (or organization name). This document uses `cstpeace0191` as the example.
The registry address and username **must be lowercase**.

**1) Build the image** — If you have already run `docker compose -f compose-prod-build.yml build`, `todo-gemini-agent-workflow:prod` already exists. To build it yourself:

```
docker build --target final -t todo-gemini-agent-workflow:prod .
```

**2) Tag** — Add another name, which includes the registry path, to the local image. (The image is not copied; only a name is added.)

```
docker tag todo-gemini-agent-workflow:prod ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod
# Example
docker tag todo-gemini-agent-workflow:prod ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod
```

**3) Authenticate Docker with GitHub** — You cannot use your GitHub password; a **Personal Access Token (classic)** is required.

1. GitHub → Settings → Developer settings → Personal access tokens → **Tokens (classic)** → *Generate new token (classic)*
2. Select the `write:packages` scope (`read:packages` if you only need to pull images) and copy the token.
3. Put the token in an environment variable and log in. (Use `--password-stdin` so the token does not end up in your shell history.)

PowerShell:

```
$env:GHCR_TOKEN = "ghp_xxxxxxxxxxxxxxxxxxxx"
$env:GHCR_TOKEN | docker login ghcr.io -u <Your registry> --password-stdin
```

macOS / Linux / Git Bash:

```
export GHCR_TOKEN=ghp_xxxxxxxxxxxxxxxxxxxx
echo $GHCR_TOKEN | docker login ghcr.io -u <Your registry> --password-stdin
# Example
echo $GHCR_TOKEN | docker login ghcr.io -u cstpeace0191 --password-stdin

```

When `Login Succeeded` is printed, authentication is complete. (The credentials are stored in Docker's credential store.)

**4) Push to the GitHub repository (Packages)**

```
docker push ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod
# Example
docker push ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod
```

After the push, you can find `todo-gemini-agent-workflow` in the **Packages** tab of your GitHub profile.

#### 4-1) Make the GitHub package Public (recommended)
Images pushed to GitHub Packages (ghcr.io) for the first time are **Private** by default. While private, external clusters (GKE, kind, etc.) get authentication errors (`ErrImagePull`, `ImagePullBackOff`) when pulling the image, so the easiest option is to switch it to **Public** so anyone can pull it:

1. **Go to the GitHub website**, then click the profile icon at the top right → **Your profile**
2. Click **Packages** in the top tabs → click the **`todo-gemini-agent-workflow`** package you just pushed
3. Click **Package settings** at the bottom right
4. Scroll to the **Danger Zone** section at the bottom of the page
5. Click the **Change package visibility** (or Change visibility) button
6. Select **Public**, type the package name (`todo-gemini-agent-workflow`) as instructed, and click the confirm button
7. ✅ The image can now be pulled immediately in any environment, such as GKE or kind, without a separate authentication Secret (`imagePullSecrets`).

> 🔒 **If the package must stay Private**:
> If you need to keep the package Private instead of making it public, register a Secret in the cluster by following the [GHCR authentication section of the GKE deployment guide](#-authentication-when-using-github-ghcrio-images-imagepullsecrets) below.

**5) Verify** — Pull and run it in another environment.

```
docker compose -f compose-prod-GitHub.yml up -d
```

### Pushing the image to GCP Artifact Registry

Values used (notation in this document / example):

| Notation | Meaning | Example |
|------|------|------|
| `<Your GCP Project ID>` | GCP project **ID** (not the name) | `ssu-agent-vertex-509708` |
| `<Your name-repo>` | Artifact Registry repository name | `suntaechung-repo` |
| Region | Seoul | `asia-northeast3` |

Final image name:

```
asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>/todo-gemini-agent-workflow:prod
# Example
asia-northeast3-docker.pkg.dev/ssu-agent-vertex-509708/suntaechung-repo/todo-gemini-agent-workflow:prod
```

**1) Install the gcloud CLI on Windows**

Method A — Installer: Download and run the *Windows* `GoogleCloudSDKInstaller.exe`
from the [Google Cloud CLI installation docs](https://cloud.google.com/sdk/docs/install).

Method B — winget (PowerShell):

```
winget install -e --id Google.CloudSDK
```

After installing, open a **new PowerShell window** to check it. (PATH must be refreshed.)

```
gcloud --version
```

**2) Log in to gcloud and set the project**

```
gcloud auth login
gcloud config set project <Your GCP Project ID>
# Example
gcloud config set project ssu-agent-vertex-509708
```

Running `gcloud auth login` opens a browser; log in with your GCP account.
You need **Artifact Registry write permission** (`roles/artifactregistry.writer` or higher) on the project to push.

**3) Enable the Artifact Registry API and create a repository**

Turn on the API in the project so gcloud can push to the registry. (Once per project; a billing account must be linked.)

```
gcloud services enable artifactregistry.googleapis.com
```

If there is no repository for Docker images yet, create one.

```
gcloud artifacts repositories create <Your name-repo> --repository-format=docker --location=asia-northeast3 --description="todo-gemini-agent-workflow images"
# Example
gcloud artifacts repositories create suntaechung-repo --repository-format=docker --location=asia-northeast3 --description="todo-gemini-agent-workflow images"
```

Check:

```
gcloud services list --enabled --filter="name:artifactregistry.googleapis.com"
gcloud artifacts repositories list --location=asia-northeast3
```

**4) Authenticate Docker with the GCP registry**

Run this once so gcloud is registered as Docker's credential helper.
(The host is added to `~/.docker/config.json` (Windows: `%USERPROFILE%\.docker\config.json`).)

```
gcloud auth configure-docker asia-northeast3-docker.pkg.dev
```

Answer `Y` to the confirmation prompt (`Do you want to continue (Y/n)?`).

**5) Tag**

```
docker tag todo-gemini-agent-workflow:prod asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>/todo-gemini-agent-workflow:prod
# Example
docker tag todo-gemini-agent-workflow:prod asia-northeast3-docker.pkg.dev/ssu-agent-vertex-509708/suntaechung-repo/todo-gemini-agent-workflow:prod
```

**6) Push to GCP Artifact Registry**

```
docker push asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>/todo-gemini-agent-workflow:prod
# Example
docker push asia-northeast3-docker.pkg.dev/ssu-agent-vertex-509708/suntaechung-repo/todo-gemini-agent-workflow:prod
```

Check the push:

```
gcloud artifacts docker images list asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>
```

#### 6-1) Make the Artifact Registry repository Public

Artifact Registry repositories are **private** by default, so pulling an image requires authenticating with an account that has permissions in that GCP project.
To let environments without gcloud authentication (a kind cluster, other PCs, GKE in another project) pull the image too,
add **`allUsers` (every user on the internet)** to the repository with the **`Artifact Registry Reader` (`roles/artifactregistry.reader`)** role.
This role is **read-only (pull)**, so other people cannot push or delete images.

> Changing this setting requires IAM admin permission on the repository (e.g. `Artifact Registry Administrator` (`roles/artifactregistry.admin`) or project `Owner`).

**Method A — Make it public in the GCP Console (web)**

1. Log in to the [GCP Console](https://console.cloud.google.com/) and select the project (e.g. `ssu-agent-vertex-509708`) in the project selector at the top.
2. Go to **Artifact Registry** → **Repositories** from the left menu (☰) or the search bar at the top.
3. In the repository list, **select the checkbox to the left of** the repository to make public (e.g. `suntaechung-repo`, location `asia-northeast3`). (Do not click the name to open it.)
4. Open the **Permissions** tab in the **Info panel** on the right. If the panel is not visible, click **Show info panel** at the top.
5. Click **Add principal**.
6. Enter `allUsers` in **New principals**.
7. In **Select a role**, choose **Artifact Registry** → **Artifact Registry Reader**.
8. Click **Save**, and when the "Allow public access" confirmation dialog appears, click **Allow public access**.
9. ✅ Check that `allUsers` — `Artifact Registry Reader` has been added to the permissions list.

**Method B — Make it public with a gcloud command**

```
gcloud artifacts repositories add-iam-policy-binding <Your name-repo> --project=<Your GCP Project ID> --location=asia-northeast3 --member=allUsers --role=roles/artifactregistry.reader
# Example
gcloud artifacts repositories add-iam-policy-binding suntaechung-repo --project=ssu-agent-vertex-509708 --location=asia-northeast3 --member=allUsers --role=roles/artifactregistry.reader
```

| Option | Meaning |
|------|------|
| `suntaechung-repo` | Name of the Artifact Registry repository to make public (`<Your name-repo>`) |
| `--project=ssu-agent-vertex-509708` | ID of the GCP project that contains the repository (`<Your GCP Project ID>`) |
| `--location=asia-northeast3` | Repository region (Seoul) |
| `--member=allUsers` | Who receives the permission: **every user on the internet**, including users who are not logged in |
| `--role=roles/artifactregistry.reader` | Role to grant: listing images and **pull (download) only** |

When the command succeeds, the updated IAM policy is printed, and it contains `members: - allUsers` / `role: roles/artifactregistry.reader`.

**Check the public setting**

```
# Check the repository's IAM policy (allUsers must be present)
gcloud artifacts repositories get-iam-policy suntaechung-repo --project=ssu-agent-vertex-509708 --location=asia-northeast3

# Check that pulling works without authentication (run on another PC or kind node that is not logged in to gcloud)
docker pull asia-northeast3-docker.pkg.dev/ssu-agent-vertex-509708/suntaechung-repo/todo-gemini-agent-workflow:prod
```

> ⚠️ **Caution**
> - **Cost**: **Network transfer (egress) costs incurred when other people download images from a public repository are billed to the project that owns the repository.** Remove public access with the command below when the lab is over.
> - **Organization policy**: For projects that belong to a school or company organization, adding `allUsers` may be rejected because of an organization policy (`constraints/iam.allowedPolicyMemberDomains`, domain restricted sharing). In that case, ask the organization administrator, or instead of making it public, set up authentication (service account key + `imagePullSecrets`) on the side that pulls the image.
>
> **Removing public access (switching back to private)** — Delete `allUsers` in the Console's Permissions tab, or run the following command:
>
> ```
> gcloud artifacts repositories remove-iam-policy-binding suntaechung-repo --project=ssu-agent-vertex-509708 --location=asia-northeast3 --member=allUsers --role=roles/artifactregistry.reader
> ```

**7) Pull and run**

```
docker compose -f compose-prod-GCPRegistry.yml up -d
```

On GKE, the `image:` in `GKE-deployment-GCP.yaml` points to the image above. GKE nodes in the same project
can read the same project's Artifact Registry with the default service account. (If it is a different project, grant
`roles/artifactregistry.reader` to that service account.) To pull from environments without GCP authentication, such as a kind cluster or another PC,
first complete [6-1) Make the Artifact Registry repository Public](#6-1-make-the-artifact-registry-repository-public) above.

> **Editing the YAML files**: In your own environment, replace `cstpeace0191` in `compose-prod-GitHub.yml` and `GKE-deployment-GitHub.yaml`,
> and `ssu-agent-vertex-509708` / `suntaechung-repo` in `compose-prod-GCPRegistry.yml` and `GKE-deployment-GCP.yaml`,
> with your own `<Your registry>`, `<Your GCP Project ID>`, and `<Your name-repo>` values.

### Tests

The backend tests are under `backend/spec/` (`routes`, `persistence`, `ai`).

```
docker build --target test .
```

### Cleaning up

When you are done, remove the containers with the following command.

```
docker compose down
```

To delete the database volume as well, use `docker compose down -v`.

## Kubernetes Deployment

There are two ways to deploy the production image (`todo-gemini-agent-workflow:prod`) to Kubernetes.
All Deployment manifests have **the same structure** (Secret + ConfigMap + PVC + `postgres` Pod/Service + `todo-backend` Deployment);
only the image location and the storage class differ.

| Manifest | Target | Image | PVC storage class |
|------------|------|--------|---------------------|
| `kind-deployment-Local.yaml` | kind | `todo-gemini-agent-workflow:prod` (local build, loaded with `kind load`) | `standard` (1Gi) |
| `kind-deployment-GitHub.yaml` | kind | `ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod` | `standard` (1Gi) |
| `GKE-deployment-GitHub.yaml` | GKE | `ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod` | `standard-rwo` (10Gi) |
| `GKE-deployment-GCP.yaml` | GKE | `asia-northeast3-docker.pkg.dev/<Your GCP Project ID>/<Your name-repo>/todo-gemini-agent-workflow:prod` | `standard-rwo` (10Gi) |

Common points:

- The DB connection info is injected through `todo-config` (ConfigMap: `POSTGRES_HOST=postgres`, `POSTGRES_USER`, `POSTGRES_DB`) and
  `todo-db-secret` (Secret: `POSTGRES_PASSWORD`). Be sure to change the lab password `secret` in production.
- The initContainer of `todo-backend` (replicas 2) waits until `postgres:5432` is open, and then the app starts.
  **Both replicas share the same PostgreSQL**, so you see the same data whichever Pod you reach.
- The health check is `GET /api/items`.
- (Optional) To use the AI features (classification, briefing), create the key Secret. Without it, the app still works normally as a regular to-do app.
  If you create the Secret after applying the Deployment, restart the Pods with `kubectl rollout restart deployment/todo-backend`.

  ```
  kubectl create secret generic todo-ai-secret --from-literal=GOOGLE_API_KEY=AIza-xxxxxxxx
  ```

- `postgres` is a single Pod (no replicas). This is a lab setup; for production, a StatefulSet or a managed DB (Cloud SQL, etc.) is recommended.

### Service types (`kind-service-*.yaml`, `GKE-service-*.yaml`)

| File | Service name | Type | How to access |
|------|-------------|------|-----------|
| `*-service-cip.yaml` | `todo-backend-cip` | ClusterIP (80 → 3000) | Cluster-internal only. `kubectl port-forward` or as an Ingress backend |
| `*-service-np.yaml` | `todo-backend-np` | NodePort (`30080`) | `<node IP>:30080` |
| `*-service-lb.yaml` | `todo-backend-lb` | LoadBalancer (80 → 3000) | `http://<EXTERNAL-IP>` via the external IP (created automatically on GKE) |

> All three services point to the same Pods (`app: todo-backend`), so apply only the ones you need; applying them together causes no conflict.

---

### A. Deploying to kind

kind (Kubernetes IN Docker) is a local cluster that uses Docker containers as nodes. Docker Desktop must be running.

**1) Install kind and kubectl**

Windows (PowerShell):

```
winget install Kubernetes.kind
winget install Kubernetes.kubectl
```

macOS: `brew install kind kubectl` / Linux: see the [kind installation docs](https://kind.sigs.k8s.io/docs/user/quick-start/#installation).
Open a new terminal and check.

```
kind version
kubectl version --client
```

**2) Create the kind cluster (`kind-config-2workers.yaml`)**

The config file creates a cluster with **1 control-plane + 2 workers** and maps the control-plane's ports 80/443/30080 to the host (localhost).
(80/443 are for Ingress, 30080 is for the NodePort service.)

```
kind create cluster --name my-k8s --config kind-config-2workers.yaml
```

> Creation fails if another program (e.g. Traefik from the development `docker compose up`) is using host ports 80/443/30080. Run `docker compose down` first.

**3) Point kubectl at the kind cluster**

When kind creates a cluster, it automatically adds a `kind-<cluster name>` context to `~/.kube/config` and switches to it as the current context.

```
kubectl config get-contexts                      # List contexts (* marks the current one)
kubectl config use-context kind-todo-cluster     # Switch if you were looking at another cluster (GKE, etc.)
kubectl cluster-info --context kind-todo-cluster
kubectl get nodes                                # Check that all 3 nodes (1 control-plane + 2 workers) are Ready
```

> The error `The connection to the server localhost:8080 was refused` means there is no current context.
> You can regenerate the kubeconfig with `kind export kubeconfig --name todo-cluster`.

**4) Load the image into the kind nodes (`kind load docker-image`)**

kind nodes are **separate** from the host's Docker image store, so you must load the locally built `todo-gemini-agent-workflow:prod` into the nodes directly.
(`kind-deployment-Local.yaml` uses this image with `imagePullPolicy: IfNotPresent`.)

```
docker build --target final -t todo-gemini-agent-workflow:prod .
kind load docker-image todo-gemini-agent-workflow:prod --name my-k8s
```

> After rebuilding the image, run `kind load` again and apply it with `kubectl rollout restart deployment/todo-backend`.
> This step is not needed if you use the GHCR image (`kind-deployment-GitHub.yaml`). (`imagePullSecrets` is needed if the image is private.)

**5) Apply the manifest (`kind-deployment-Local.yaml`)**

```
kubectl apply -f kind-deployment-Local.yaml
kubectl get pods -w                  # Check postgres Running(1/1) → 2 todo-backend Running(1/1) (exit with Ctrl+C)
kubectl get pvc                      # Check that todo-postgres-pvc is Bound
```

If you see `ErrImagePull`/`ImagePullBackOff`, you either skipped `kind load` in step 4) or used a different cluster name (`--name`).
Find the cause with `kubectl describe pod <name>` and `kubectl logs deploy/todo-backend`.

**6) Apply the Services and connect (`kind-service-*.yaml`)**

```
kubectl apply -f kind-service-cip.yaml
kubectl apply -f kind-service-np.yaml
kubectl apply -f kind-service-lb.yaml     # (Optional) see the table below
kubectl get svc
```

| Service | How to connect |
|--------|-----------|
| ClusterIP (`todo-backend-cip`) | `kubectl port-forward svc/todo-backend-cip 8080:80`, then [http://localhost:8080](http://localhost:8080) |
| NodePort (`todo-backend-np`) | [http://localhost:30080](http://localhost:30080), thanks to the port mapping in `kind-config-2workers.yaml` |
| LoadBalancer (`todo-backend-lb`) | kind has no load balancer, so `EXTERNAL-IP` stays `<pending>`. An IP is assigned only if you run [cloud-provider-kind](https://github.com/kubernetes-sigs/cloud-provider-kind) separately. |

**7) (Optional) Connect through Ingress (`kind-ingress.yaml`)**

Install the NGINX Ingress Controller and then apply it. (The `ingress-ready=true` label and the 80/443 port mappings in the config file are there for this.)

```
kubectl apply -f https://kind.sigs.k8s.io/examples/ingress/deploy-ingress-nginx.yaml
kubectl wait --namespace ingress-nginx --for=condition=ready pod  \                      --selector=app.kubernetes.io/component=controller --timeout=180s
kubectl apply -f kind-service-cip.yaml      # Backend service of the Ingress
kubectl apply -f kind-ingress.yaml
```

Open [http://localhost](http://localhost). (To connect with the `www.ssu-cloud-computing-local.com` host, add `127.0.0.1 www.ssu-cloud-computing-local.com` to the hosts file.)

**8) Clean up**

```
kubectl delete -f kind-ingress.yaml -f kind-service-cip.yaml -f kind-service-np.yaml -f kind-service-lb.yaml --ignore-not-found
kubectl delete -f kind-deployment-Local.yaml      # The PVC is deleted too, so the DB data is lost
kind delete cluster --name todo-cluster           # Delete the whole cluster
```

---

### B. Deploying to GKE (Google Kubernetes Engine)

Prerequisites: a GCP project (with a billing account linked), the gcloud CLI (see steps 1)–2) of [the installation instructions](#pushing-the-image-to-gcp-artifact-registry)), and an image pushed to a registry
(GHCR must be **Public**. GKE nodes in the same project can read GCP Artifact Registry with the default permissions).

The examples below use `<Your GCP Project ID>` = `ssu-agent-vertex-509708`, cluster name `suntaechung-k8s-cluster`, and zone `asia-northeast3-a`.

**1) Log in to gcloud and set the project**

```
gcloud auth login
gcloud config set project <Your GCP Project ID>
#Example
gcloud config set project ssu-agent-vertex-509708

gcloud config set compute/zone asia-northeast3-a
```

**2) Enable the GKE-related APIs** (once per project)

```
gcloud services enable container.googleapis.com compute.googleapis.com
# If you use Artifact Registry images (skip if already done)
gcloud services enable artifactregistry.googleapis.com
```

**3) Install the GKE auth plugin for kubectl**

Recent versions of kubectl need `gke-gcloud-auth-plugin` for GKE authentication. (Without it you get the error `executable gke-gcloud-auth-plugin not found`.)

```
gcloud components install kubectl gke-gcloud-auth-plugin
gke-gcloud-auth-plugin --version
```

> If you installed gcloud with a package manager (apt, winget, etc.), `gcloud components` may be blocked.
> In that case, install it as a separate package (`google-cloud-cli-gke-gcloud-auth-plugin`).

**4) Create the GKE cluster (2 worker nodes)**

```
gcloud container clusters create suntaechung-k8s-cluster --zone asia-northeast3-a --num-nodes 2 --machine-type e2-medium --disk-size 30
```

- When you create a single-zone cluster with `--zone`, `--num-nodes 2` means **2 nodes**. (Be careful: with `--region`, 2 nodes are created in each zone.)
- Two `e2-medium` nodes (2 vCPU, 4GB) are enough for this app (2 backend + 1 postgres). Creation takes a few minutes.
- The default is a VPC-native cluster, and Ingress uses container-native load balancing (NEG).
- This is **Standard** mode, not Autopilot. To avoid charges, be sure to delete the cluster after the lab.

**5) Point kubectl at the GKE cluster**

`clusters create` adds a context to the kubeconfig automatically. To reconnect later or use it from another PC, run the following.

```
## gcloud container clusters get-credentials suntaechung-k8s-cluster --zone asia-northeast3-a --project <Your GCP Project ID>
##  Example
gcloud container clusters get-credentials suntaechung-k8s-cluster --zone asia-northeast3-a --project ssu-agent-vertex-509708
```

The context name has the format `gke_<project ID>_<zone>_<cluster name>`.

```
kubectl config get-contexts                                  # List contexts
kubectl config current-context                               # Current context
kubectl config use-context gke_<project ID>_<zone>_<cluster name>   # Switch between kind and GKE
## Example
kubectl config use-context gke_ssu-agent-vertex-509708_asia-northeast3-a_suntaechung-k8s-cluster   

kubectl get nodes                                            # Check that the 2 nodes are Ready
```

> **Caution**: The same PC has both kind and GKE contexts, so before `kubectl apply`, always check with `kubectl config current-context`
> that you are on the intended cluster.
> Authentication uses the account from `gcloud auth login`. If the token expires and you get an `Unauthorized`/`reauthentication` error, run `gcloud auth login` again.

**6) Apply the manifest**

GCP Artifact Registry image:

```
kubectl apply -f GKE-deployment-GCP.yaml
```

GitHub (ghcr.io) image:

```bash
kubectl apply -f GKE-deployment-GitHub.yaml
```

##### 💡 Authentication when using GitHub (ghcr.io) images (imagePullSecrets)

- **Case 1) The GitHub package is Public (recommended)**:
  - If you switched the package to Public in step 4-1 above, you can pull the image right away without any authentication setup.
- **Case 2) The GitHub package is Private (authentication required)**:
  - Deploying without authentication causes an `ErrImagePull` or `ImagePullBackOff` error.
  - Create and register a Secret in GKE in the following order:

  1. **Prepare a GitHub PAT (Personal Access Token)**:
     - GitHub → Settings → Developer settings → Personal access tokens (classic) → create a token with the `read:packages` scope
  2. **Create a Docker registry Secret in GKE**:
     ```bash
     kubectl create secret docker-registry ghcr-secret \
       --docker-server=ghcr.io \
       --docker-username=<GitHub-username> \
       --docker-password=<GitHub-PAT-token> \
       --docker-email=<GitHub-email>
     ```
  3. **Link the Secret (choose 1 of 2 methods)**:
     - **Method A (specify it in `GKE-deployment-GitHub.yaml`)**:
       Add `imagePullSecrets` under `spec.template.spec`:
       ```yaml
       spec:
         template:
           spec:
             imagePullSecrets:
               - name: ghcr-secret
             containers:
               - name: backend
                 image: ghcr.io/<Your registry>/todo-gemini-agent-workflow:prod
       ```
     - **Method B (attach it to the default ServiceAccount automatically - no YAML changes needed, recommended)**:
       Patching the secret into the namespace's default account makes every pod use the authentication automatically:
       ```bash
       kubectl patch serviceaccount default -p '{"imagePullSecrets": [{"name": "ghcr-secret"}]}'
       ```

> Both manifests create resources with the same names, so apply **only one of them**. You must change `image:` to your own registry value.

```
kubectl get pods -w          # Until 1 postgres + 2 todo-backend are Running(1/1)
kubectl get pvc              # todo-postgres-pvc → Bound (a GCP Persistent Disk is created automatically)
kubectl logs deploy/todo-backend
```

**7) Apply the Services and connect (`GKE-service-*.yaml`)**

```
kubectl apply -f GKE-service-cip.yaml
kubectl apply -f GKE-service-np.yaml
kubectl apply -f GKE-service-lb.yaml
kubectl get svc -w           # Wait until the EXTERNAL-IP of todo-backend-lb changes from <pending> to an IP
```

| Service | How to connect |
|--------|-----------|
| LoadBalancer (`todo-backend-lb`) | `http://<EXTERNAL-IP>` once `EXTERNAL-IP` is assigned (the simplest way to connect externally) |
| NodePort (`todo-backend-np`) | `http://<node external IP>:30080` (the NodePort firewall setting below is required) |
| ClusterIP (`todo-backend-cip`) | Cluster-internal only. `kubectl port-forward svc/todo-backend-cip 8080:80` |

#### Connecting through NodePort (`todo-backend-np`) in detail

After applying `kubectl apply -f GKE-service-np.yaml`, follow these steps to connect through a node's external IP:

1. **Check the external IP of the GCP VM instances**:
   - **GCP web console**: In *Compute Engine* → *VM instances*, check the **External IP** of the cluster node VMs (e.g. `gke-suntaechung-k8s-clus-default-pool-...`).
   - Or with the CLI: check the `EXTERNAL-IP` column of `kubectl get nodes -o wide`

2. **Allow port 30080 in the GCP firewall (required for NodePort access)**:
   - GKE's VPC network blocks incoming traffic from outside to port 30080 on the nodes by default, so unless you open the firewall you get `ERR_CONNECTION_TIMED_OUT`.
   - Run the following command in the terminal to open port 30080 to the outside:

   ```bash
   gcloud compute firewall-rules create allow-todo-nodeport --allow tcp:30080
   ```

3. **Connect from the browser**:
   - Once the firewall rule has been created (about 5–10 seconds), connecting to a node's external IP on port 30080 in the browser opens the app immediately:
     - Node 1 example: [http://34.64.185.174:30080/](http://34.64.185.174:30080/)
     - Node 2 example: [http://34.64.210.32:30080/](http://34.64.210.32:30080/)

   *(Whichever node's external IP you use, the NodePort service routes the traffic to the pods automatically.)*

**8) (Optional) Connect through Ingress (`GKE-ingress.yaml`)**

The GKE `gce` Ingress provisions a real Google Cloud **external HTTP(S) load balancer (L7 Load Balancer)** and needs a **NodePort (or NEG)** service as its backend.
That is why this file points to `todo-backend-np`. (You must apply `GKE-service-np.yaml` first.)

```bash
kubectl apply -f GKE-service-np.yaml
kubectl apply -f GKE-ingress.yaml
```

#### Step 1: Check that an external IP is assigned (takes about 5–15 minutes)

Check the Ingress status in the terminal with the following command:

```bash
kubectl get ingress
```

In the background, the GKE Ingress controller automatically provisions a Google Cloud external L7 load balancer (Load Balancer, Forwarding Rule, URL Map, Backend Service, health checks, etc.). This takes about 5–15 minutes, so at first the `ADDRESS` column is empty as shown below:

```text
NAME                   CLASS   HOSTS                             ADDRESS   PORTS   AGE
todo-backend-ingress   gce     www.ssu-cloud-computing-gke.com             80      16m
```

When the load balancer has been created, a unique public IP is assigned to `ADDRESS` (add the `-w` option to watch for changes in real time):

```bash
kubectl get ingress -w
```

Example after assignment:
```text
NAME                   CLASS   HOSTS                             ADDRESS         PORTS   AGE
todo-backend-ingress   gce     www.ssu-cloud-computing-gke.com   136.82.137.12   80      29m
```

*(Once the IP appears, exit with `Ctrl + C`.)*

#### Step 2: How to connect through the Ingress (3 ways)

`GKE-ingress.yaml` defines a host rule (`host: www.ssu-cloud-computing-gke.com`), so connect in one of the following 3 ways:

##### Method A. Register it in the Windows hosts file and connect from the browser (recommended)
1. **Run** Notepad (or another text editor) **as administrator**.
2. Open `C:\Windows\System32\drivers\etc\hosts` and add the following line at the bottom:
   ```text
   <assigned-INGRESS-IP>  www.ssu-cloud-computing-gke.com
   ```
   *(Actual example: `136.82.137.12  www.ssu-cloud-computing-gke.com`)*
3. Open the domain in the browser:
   👉 **[http://www.ssu-cloud-computing-gke.com](http://www.ssu-cloud-computing-gke.com)**

##### Method B. Test immediately with curl
Send the `Host` header from the terminal to check that it works:
```bash
curl -i -H "Host: www.ssu-cloud-computing-gke.com" http://<assigned-INGRESS-IP>/
# Actual example:
curl -i -H "Host: www.ssu-cloud-computing-gke.com" http://136.82.137.12/
```

##### Method C. When you want to connect by IP in the browser without a domain
The current `GKE-ingress.yaml` specifies a `defaultBackend`, so you can also connect directly in the browser without a domain at **`http://<assigned-INGRESS-IP>/`** (e.g. `http://136.82.137.12/`).
If you want to remove the host restriction entirely, delete or comment out the `host: www.ssu-cloud-computing-gke.com` line in `GKE-ingress.yaml` and apply it again:
```yaml
spec:
  ingressClassName: gce
  rules:
  - http:                          # host: line removed
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: todo-backend-np
            port:
              number: 80
```
After applying it (`kubectl apply -f GKE-ingress.yaml`), you can connect directly in the browser at **`http://<assigned-INGRESS-IP>/`**.

> 💡 **About the initial 502 error**:
> For about 1–2 minutes right after the IP is created, the GCP load balancer is still sending health check probes to the backend pods to confirm they are healthy, so you may see `502 Bad Gateway`. After a short while, the normal (200 OK) page appears automatically.
> 
> When you use Ingress, the Ingress handles external access, so you don't need to apply `todo-backend-lb`. (Saves cost.)

**9) Clean up (avoid charges)**

```
kubectl delete -f GKE-ingress.yaml -f GKE-service-lb.yaml -f GKE-service-np.yaml -f GKE-service-cip.yaml --ignore-not-found
kubectl delete -f GKE-deployment-GCP.yaml          # Or GKE-deployment-GitHub.yaml. Deleting the PVC also deletes the disk
gcloud container clusters delete suntaechung-k8s-cluster --zone asia-northeast3-a
gcloud compute firewall-rules delete allow-todo-nodeport    # Only if you created it
```

> If you delete only the cluster without deleting the LoadBalancer/Ingress, load balancers, disks, and other resources may remain and keep incurring charges, so clean up in the order above.
