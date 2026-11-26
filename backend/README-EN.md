# Getting Started Todo App - FastAPI Backend

An asynchronous Python Todo App backend server built on FastAPI and Uvicorn.  
It works asynchronously with SQLite and PostgreSQL databases and provides automatic to-do classification and schedule briefings with Google ADK 2.x graph Workflows.
In development it runs in a separate container from the React frontend (`client`) and receives `/api` requests behind the Traefik proxy;
in the production image it also serves the built React static files (`src/static`).

> For the request processing flow and the detailed structure of the AI Workflows, see [Agent_Workflow-EN.md](../Agent_Workflow-EN.md).

---

## 🛠️ Tech Stack

- **Language and runtime**: Python 3.14+ (`requires-python = ">=3.14"` in `pyproject.toml`)
- **Web framework**: [FastAPI](https://fastapi.tiangolo.com/)
- **ASGI server**: [Uvicorn](https://www.uvicorn.org/)
- **Data validation/serialization**: [Pydantic v2](https://docs.pydantic.dev/)
- **Asynchronous DB clients**: 
  - [aiosqlite](https://github.com/omnilib/aiosqlite) (SQLite)
  - [asyncpg](https://github.com/MagicStack/asyncpg) (PostgreSQL)
- **AI**: [Google ADK](https://google.github.io/adk-docs/) 2.x (`google-adk>=2.0.0`, Gemini by default / Claude via `litellm`)
- **Testing · linting**: [pytest](https://docs.pytest.org/), `pytest-asyncio`, `httpx`, `pytest-cov`, `ruff`

---

## 📁 Project Structure

```text
backend/
├── src/
│   ├── main.py              # FastAPI main app, lifespan, CORS, static file (static/) mount
│   ├── models.py            # Pydantic data models (Item, ItemCreate, ItemUpdate, Classification, Briefing, etc.)
│   ├── ai/                  # AI features based on Google ADK 2.x graph Workflows
│   │   ├── __init__.py      # Exposes classify_item, make_briefing, is_enabled
│   │   ├── agent.py         # Model selection · authentication, LlmAgent node creation, run_workflow() execution · error handling
│   │   ├── classifier.py    # To-do auto-classification workflow
│   │   └── planner.py       # Schedule briefing workflow (conditional branching + read-only ADK function tools)
│   ├── persistence/         # Asynchronous database layer
│   │   ├── __init__.py      # Automatic DB engine selection (SQLite / PostgreSQL)
│   │   ├── sqlite.py        # SQLite implementation based on aiosqlite
│   │   └── postgres.py      # PostgreSQL connection pool implementation based on asyncpg
│   └── routes/              # API routers
│       ├── __init__.py
│       ├── greeting.py      # /api/greeting route
│       └── items.py         # /api/items CRUD, schedule, bulk delete, reclassification, AI briefing routes
├── spec/                    # Asynchronous unit/integration tests with pytest
│   ├── ai/                  # conftest.py (FakeLlm), test_classifier.py, test_planner.py
│   ├── persistence/         # test_sqlite.py
│   └── routes/              # test_addItem, test_updateItem, test_classifyItem, test_schedule, etc.
├── main.py                  # Entry point script (runs uvicorn, uses reload)
├── pyproject.toml           # Project metadata (Python 3.14+, runtime dependencies only)
├── uv.lock                  # uv lock file
├── pytest.ini               # pytest configuration file
├── requirements.txt         # Full list of runtime + test/development dependencies
└── README-KR.md             # Backend documentation (Korean; this file is the English version)
```

> The container build file is not in `backend/` but in the **`Dockerfile` at the repository root** (multi-stage: `backend-dev`, `test`, `final`, etc.).

---

## 🚀 Getting Started

### 0. Prerequisite: install `uv`

This project uses [`uv`](https://docs.astral.sh/uv/) for fast and efficient Python package and virtual environment management. Install `uv` first for your operating system.

#### Windows
On Windows you can install it easily with **`winget`** (the Windows package manager):
```cmd
winget install --id=astral-sh.uv -e
```
> **Note**: After installing, restart any open terminal (PowerShell or CMD) so the `uv` command is picked up from the environment variables.  
> (If winget is not available, install it in PowerShell: `irm https://astral.sh/uv/install.ps1 | iex`)

#### macOS
Use Homebrew or run the official standalone install script:
```bash
# With Homebrew
brew install uv

# Or with the official install script
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### Linux
Install it by running the official standalone install script:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### Verify the installation
Run the command below in a terminal to check the installation:
```bash
uv --version
```

---

### 1. Create the virtual environment (venv) and install packages

The same commands work on every OS. If Python 3.14 is not installed, `uv` downloads it automatically.

```bash
cd backend
uv venv                                # Create the virtual environment (.venv)
uv pip install -r requirements.txt     # Install runtime + test/development packages
```

> **Why not `uv sync`**: `uv sync` installs only the runtime dependencies in `pyproject.toml` and removes any other packages.
> Test packages such as `pytest` are only in `requirements.txt`, so install with `requirements.txt` as above if you also want to run tests.
> For the same reason, add `--no-sync` when using `uv run` so the environment is not re-synced.

---

### 2. Set environment variables

The backend **does not read the `.env` file automatically** (`.env` is a file read by `docker compose`). When running locally, set the variables directly in your shell.

#### Windows (PowerShell)
```powershell
$env:SQLITE_DB_LOCATION = "$PWD\todo.db"   # Required: the default (/etc/todos/todo.db) is a path that does not exist on Windows
$env:GOOGLE_API_KEY = "<your-key>"         # Optional: without it, only the AI features are turned off
```

#### macOS / Linux / Git Bash
```bash
export SQLITE_DB_LOCATION="$PWD/todo.db"
export GOOGLE_API_KEY=<your-key>
```

---

### 3. Run the server

The server starts on the default port **`3000`**. (It can be changed with the `PORT` and `HOST` environment variables.)

#### Method A: Run with `uv run` (recommended)
Even without activating the virtual environment manually, `uv` automatically uses the `.venv` in the directory:

```bash
cd backend

# Option 1: Run main.py (restarts automatically on code changes)
uv run --no-sync python main.py

# Option 2: Run uvicorn directly
uv run --no-sync uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload
```

#### Method B: Activate the virtual environment, then run

1. **Move to the `backend` directory**:
   ```bash
   cd backend
   ```

2. **Activate the virtual environment**:
   - **Windows (Git Bash)**:
     ```bash
     source .venv/Scripts/activate
     ```
     > In Git Bash, the backslash (`\`) is treated as an escape character, so write the path with `/`.
   - **Windows (PowerShell)**:
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (CMD)**:
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS / Linux**:
     ```bash
     source .venv/bin/activate
     ```

3. **Run the server**:
   ```bash
   python main.py
   # or
   uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload
   ```

If you see `Starting server on http://0.0.0.0:3000`, it is working.

- Server address: `http://localhost:3000`
- **Swagger UI (interactive API docs)**: `http://localhost:3000/docs`
- **Redoc docs**: `http://localhost:3000/redoc`
- If `src/static/` exists (created by running `npm run build` in `client`), the React UI is also served at `http://localhost:3000`.

---

## 🗄️ Database Configuration

At startup, the backend looks at the environment variables and picks the DB **once** (`src/persistence/__init__.py`). Restart the server after changing the values.

### SQLite (default)
SQLite is used when neither `POSTGRES_HOST` nor `POSTGRES_HOST_FILE` is set.

- `SQLITE_DB_LOCATION`: Path to the SQLite database file (default: `/etc/todos/todo.db`; the folder is created automatically if it doesn't exist)
- `Using sqlite database at ...` is printed in the startup log.

### PostgreSQL
If the `POSTGRES_HOST` or `POSTGRES_HOST_FILE` environment variable is set, it switches automatically to asynchronous PostgreSQL mode.

| Environment variable | Docker/K8s Secret file variable | Default | Description |
| :--- | :--- | :--- | :--- |
| `POSTGRES_HOST` | `POSTGRES_HOST_FILE` | `localhost` | PostgreSQL server hostname or IP |
| `POSTGRES_USER` | `POSTGRES_USER_FILE` | `postgres` | PostgreSQL username |
| `POSTGRES_PASSWORD` | `POSTGRES_PASSWORD_FILE` | `""` | PostgreSQL password |
| `POSTGRES_DB` | `POSTGRES_DB_FILE` | `todos` | Database name |
| `POSTGRES_PORT` | `POSTGRES_PORT_FILE` | `5432` | Port |

- If the file that a `*_FILE` variable points to exists, it takes precedence over the environment variable.
- Even if a Kubernetes Service Link puts a value like `tcp://10.96.x.x:5432` into `POSTGRES_PORT`, only the number after the last `:` is used as the port (if it isn't a number, `POSTGRES_SERVICE_PORT` or `5432` is used).
- If the DB is not ready yet, the connection is retried every second, up to 30 times.
- At startup it creates the `pg_trgm` extension and a GIN index on `todo_items.name` to speed up search (without permission, search still works without the index).

### Automatic migration
The table is created at startup with `CREATE TABLE IF NOT EXISTS todo_items`. If it has an old schema (a table with only `id`, `name`, `completed`),
the `category`, `priority`, `registered`, `due_date`, and `due_time` columns are added automatically (on both SQLite and PostgreSQL).

---

## 📡 API Specification

| Method | Endpoint | Description | Request Body | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/greeting?lang=en\|ko` | Get a greeting (default `en`) | - | `{"greeting": "Hello world!"}` |
| `GET` | `/api/items` | List to-dos. Optional parameters: `q` (partial name match, case-insensitive), `category` (`study`/`work`/`personal`), `registered` (`true` = registered, `false` = in progress) | - | `[{"id": "...", "name": "...", "completed": false, "category": "study", "priority": "high", "registered": false, "due_date": "2026-11-25", "due_time": "09:00"}, ...]` |
| `GET` | `/api/categories?registered=true` | Number of items per category (for the category picker, `registered` optional) | - | `[{"category": "work", "count": 2}]` |
| `GET` | `/api/schedule?date=YYYY-MM-DD` | Today's schedule: items on `date` + overdue incomplete items (regardless of registration, sorted by date and time). If `date` is omitted, the server's today | - | Array of items (invalid date: 422) |
| `GET` | `/api/schedule?start=YYYY-MM-DD&end=YYYY-MM-DD` | Period schedule: items due between `start` and `end` (inclusive). Used for weekly, monthly, yearly, and calendar searches. `start`/`end` must be given together and cannot be combined with `date` | - | Array of items (`start` > `end`, only one given, invalid date: 422) |
| `POST` | `/api/items` | Add a new to-do (AI auto-classification + schedule extraction) | `{"name": "to-do text", "today": "YYYY-MM-DD", "due_date": "YYYY-MM-DD", "due_time": "HH:MM"}` (all optional except `name`. If `due_*` is given, it takes precedence over the AI-extracted values) | The full created item (`id`, `name`, `completed`, `category`, `priority`, `registered`, `due_date`, `due_time`). If AI fails, `category` · `priority` are `null` |
| `PUT` | `/api/items/{id}` | Update a to-do (the category can be changed manually) | `{"name": "new name", "completed": true, "category": "work", "priority": "low"}` (all optional). **Register** with `{"registered": true}`, change the schedule with `due_date`/`due_time` (`""` clears it; clearing the date also clears the time) | The updated item (unknown id: 404) |
| `POST` | `/api/items/{id}/classify?today=YYYY-MM-DD` | Reclassify with AI (also re-extracts the schedule from the sentence; keeps the existing schedule if none is found) | - | The classified item (unknown id: 404, AI off: 503, failure: 502) |
| `DELETE` | `/api/items/{id}` | Delete a to-do | - | `HTTP 200 OK` |
| `POST` | `/api/items/bulk-delete` | Delete several items at once (duplicate ids counted once, unknown ids ignored) | `{"ids": ["id1", "id2"]}` (1–1000) | `{"deleted": 2}` |
| `POST` | `/api/ai/briefing` | AI schedule briefing (the agent queries the DB) | `{"today": "YYYY-MM-DD"}` (optional; server's today if omitted) | `{"summary": "...", "focus": [{"item_id", "name", "reason"}], "warnings": [], "tips": []}` (AI off: 503, failure: 502) |
| `GET` | `/api/ai/status` | Whether the AI features are available | - | `{"enabled": true}` |

> `GET/POST /items`, `PUT/DELETE /items/{id}`, and `GET /greeting` are backward-compatible aliases that work without `/api` (not shown in the API docs).
> Every API returns `422` if the request format is invalid.

---

## 🤖 AI Features (Google ADK 2.x Graph-based Workflows)

All AI features run as **graph-based `Workflow`s** in **Google ADK 2.x** (`google-adk>=2.0`). The flow (order and branching) is declared as **nodes and edges** instead of Python control statements, and the ADK runtime (`Runner`) handles execution and state tracking.

- **Nodes**: plain Python functions (ADK wraps them in a `FunctionNode`) or an `LlmAgent`
- **Edges**: `(START, a, b, c)` is a sequential chain; `(a, {"route": b, ...})` branches along the edge the node picks with `yield Event(route=...)`
- **Data**: the previous node's output becomes the next node's `node_input` (the result of an `LlmAgent`'s `output_schema` is parsed into a Pydantic model and passed on), and other function arguments are filled by name from the session state (`ctx.state`).

The shared code is in `src/ai/agent.py`. `build_agent()` creates the `LlmAgent` node to put in a workflow (`temperature=0`, `output_schema` enforced), and `run_workflow()` puts the input values into the session state, runs the workflow with `Runner(node=workflow)`, and returns the output of the terminal node. Whatever error occurs, it returns `None` instead of throwing an exception, so saving to-dos (CRUD) always works.

The model can be changed with `AI_MODEL` (if omitted: `gemini-3.8-flash` when Google credentials exist, otherwise `claude-opus-5-5` when an Anthropic key exists). To turn off AI entirely, set `AI_ENABLED=false` (the old name `AI_CLASSIFY_ENABLED` is also accepted).

### 1) Auto-classification workflow — `src/ai/classifier.py`

```
START ─▶ build_prompt ─▶ todo_classifier ─▶ validate_schedule
         (function node)   (LlmAgent node)    (function node, terminal)
```

When a to-do is added, `build_prompt` builds the message from `name` and `today` in the session state, a single-turn `LlmAgent` with no tools returns the category, priority, and schedule as structured output, and `validate_schedule` validates the dates and times produced by the AI.

| Field | Value | Shown in the UI as |
| :--- | :--- | :--- |
| `category` | `study` / `work` / `personal` | Study / Work / Personal |
| `priority` | `high` / `medium` / `low` | High / Medium / Low |

- **Structured output**: `LlmAgent(output_schema=Classification)` enforces a JSON response. ADK parses it into a Pydantic model and passes it to the next node (`validate_schedule(node_input: Classification)`); if it doesn't match the schema, the node fails and the result is `None`.
- **Lower cost and latency**: Because this is simple classification, it uses a lightweight model (`gemini-3.8-flash`) and `temperature=0`. The model API is called directly inside the server process, without a separate subprocess.
- **Isolation**: The agent sees only the function tools passed in by the code (the classifier has `tools=[]`), and a one-off `InMemorySessionService` session is created for each call so conversations don't mix between requests. The system prompt states that the to-do sentence, wrapped in `<todo>` tags, is to be treated only as data.
- **Failure isolation**: If there is no key or the API call fails, the item is saved with an empty classification (`null`) and CRUD keeps working.
- **Schedule extraction**: Using today's date sent by the client (`today`) as the reference, expressions like "9 AM tomorrow" are converted into `due_date`/`due_time`. Values returned by the AI are checked for format and validity and discarded if wrong; if there is no date, the time is discarded too. A schedule set directly by the user takes precedence.

### 2) Schedule briefing workflow — `src/ai/planner.py`

```
                         ┌─ "plan"  ─▶ todo_planner ─▶ verify_focus
START ─▶ load_snapshot ──┤             (LlmAgent+tools)  (function node, terminal)
         (function node)  └─ "empty" ─▶ empty_briefing
                                       (function node, terminal — no LLM call)
```

`POST /api/ai/briefing` (`{"today": "YYYY-MM-DD"}`, optional).

- **`load_snapshot`**: First checks today's schedule and the open items in the DB, then branches with `Event(route=...)`. If there is nothing to brief, it goes to `"empty"` and **does not call the model** (saving cost and latency).
- **`todo_planner`**: **Queries the to-do DB directly** with the ADK function tools `get_schedule` / `search_items` / `get_category_counts` (async functions in the app registered automatically as `FunctionTool`s), then returns a briefing with what to do first today (`focus`), warnings (`warnings`), and tips (`tips`). The tools are read-only, and no other tools are available.
- **`verify_focus`**: Re-checks the item ids the model recommended against the DB, filters out nonexistent items (hallucinations), completed items, and duplicates, and replaces names with the actual values from the DB (up to 5).

AI off: 503, failure: 502. In the UI it is called with the **AI Briefing** button in the date search.

### API key settings

| Environment variable | Description |
| :--- | :--- |
| `GOOGLE_API_KEY` | Gemini API key ([Google AI Studio](https://aistudio.google.com/apikey)) |
| `GOOGLE_API_KEY_FILE` | Path to a file containing the Gemini key (for Docker/K8s Secret mounts, takes precedence) |
| `GOOGLE_GENAI_USE_VERTEXAI` | If `true`, uses Vertex AI (GKE Workload Identity/ADC authentication, no key needed. Requires `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`) |
| `ANTHROPIC_API_KEY` | Claude API key used when `AI_MODEL=claude-*` (called through ADK's `LiteLlm`) |
| `ANTHROPIC_API_KEY_FILE` | Path to the Anthropic key file (for Docker/K8s Secret mounts, takes precedence) |
| `AI_ENABLED` | Set to `false` to disable all AI features even if a key exists (the old name `AI_CLASSIFY_ENABLED` is also accepted) |
| `AI_MODEL` | Model to use. `gemini-*` uses ADK's built-in integration, `claude-*` goes through LiteLLM. If omitted, it is chosen automatically based on the available keys |

```powershell
# Local run (PowerShell)
$env:GOOGLE_API_KEY = "<your-key>"   # or $env:ANTHROPIC_API_KEY + $env:AI_MODEL="claude-opus-5-5"
uv run --no-sync python main.py
```

**Docker Compose** (`compose.yaml`, `compose-prod-*.yml`) passes the host's `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, and `AI_MODEL` environment variables to the backend container. You can also put them in the `.env` file at the repository root (see `.env.example`; do not commit `.env`).

On **Kubernetes**, if you create the `todo-ai-secret` Secret as below, the `todo-backend` Deployment reads the `GOOGLE_API_KEY` (and optionally `ANTHROPIC_API_KEY`) key from it. Even without the Secret, the Pod starts normally; only the AI features are turned off.

```bash
kubectl create secret generic todo-ai-secret --from-literal=GOOGLE_API_KEY=<your-key>
kubectl rollout restart deployment/todo-backend
```

---

## 🧪 Running Tests

Use `pytest` to run the asynchronous tests (105) for the persistence layer, the AI workflows, and the API routes. No external DB or real model API is needed.

```bash
cd backend

# Run all tests
uv run --no-sync python -m pytest

# Run with verbose output
uv run --no-sync python -m pytest -v

# Lint
uv run --no-sync ruff check .
```

> The AI tests (`spec/ai`) **run the workflow graphs on the real ADK runtime** and replace only the outgoing model calls with a fake model that answers from a script (`FakeLlm` in `spec/ai/conftest.py`). That way they verify node wiring, branching, state binding, and tool calls without calling the real API and at no cost. The route tests replace `classify_item`/`make_briefing` and the `persistence` functions with mocks, and the persistence tests (`spec/persistence/test_sqlite.py`) create and then delete a real SQLite file (`SQLITE_DB_LOCATION`).

To run them with Docker, build the `test` stage from the repository root (the build fails if a test fails):

```bash
docker build --target test .
```

---

## 🐳 Building and Running the Docker Container

The Dockerfile is at the **repository root**, and the backend images are built from the following stages.

| Stage | Contents | Used by |
| :--- | :--- | :--- |
| `backend-dev` | `python:3.14-slim` + dependencies + source, `python main.py` (reload) | Development `compose.yaml` |
| `test` | Runs `python -m pytest` on top of `backend-dev` | CI / `docker build --target test` |
| `final` | Backend + React build output (`src/static`), `uvicorn src.main:app --port 3000`, `/api/greeting` HEALTHCHECK | Production (`compose-prod-*.yml`, Kubernetes) |

```bash
# Build the production image from the repository root
docker build --target final -t todo-gemini-agent-workflow:prod .

# Run the container in SQLite mode (UI + API at http://localhost:3000)
docker run -dp 3000:3000 todo-gemini-agent-workflow:prod

# Pass the key to use the AI features as well
docker run -dp 3000:3000 -e GOOGLE_API_KEY=<your-key> todo-gemini-agent-workflow:prod
```
