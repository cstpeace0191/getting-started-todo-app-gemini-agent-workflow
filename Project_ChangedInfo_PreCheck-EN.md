# Additional Information: Lab Preparation and Changes from the Original

Original repository: `https://github.com/docker/getting-started-todo-app.git`
Current repository: `https://github.com/cstpeace0191/getting-started-todo-app-gemini-agent-workflow`

Below are the preparation steps for the lab and the changes applied to this repository after `git clone`.

---

## [Overview] Feature and architecture differences between the original 'getting-started-todo-app' and this project

This project (`getting-started-todo-gemini-agent-workflow`) completely redesigns `getting-started-todo-app`, the Node.js-based official Docker tutorial example, as a modern **cloud-native full-stack AI application**, and greatly extends its features.

### 1. Summary of the main differences

| Item | Original `getting-started-todo-app` | This project (`getting-started-todo-gemini-agent-workflow`) |
|---|---|---|
| **Backend framework** | Node.js (Express, JavaScript) | **Python 3.14 + FastAPI** (asynchronous high-performance REST API, Pydantic v2 data validation) |
| **Artificial intelligence (AI) features** | None (plain text CRUD) | **Google ADK (Gemini) integration** (`gemini-3.8-flash` etc., `claude-*` optional)<br>- **Automatic extraction of category/priority/due date and time** through natural-language analysis of the to-do sentence<br>- **AI schedule briefing agent**: queries the DB directly with ADK function tools and provides today's priorities, warnings, and tips<br>- AI status monitoring (`/api/ai/status`) and reclassification of individual items |
| **Database layer** | Node `sqlite3` / old MySQL 5.7 | **PostgreSQL 17** (asynchronous `asyncpg`) as the main store + **SQLite** (`aiosqlite`) fallback for local development |
| **Frontend environment** | React (JavaScript/JSX, old bundler) | **React 19 + TypeScript (TS/TSX) + Vite 6 + Sass**<br>- Strict type safety |
| **UI and feature extensions** | Simple add/check/delete of to-dos | - **Multilingual support (i18n)**: real-time UI switching between Korean / English<br>- **Search and filtering**: keyword search, filters by category / completion status<br>- **Priority and schedule management**: High/Medium/Low badges, due dates<br>- **Bulk actions**: multi-select with checkboxes and bulk delete<br>- **Inline editing**: edit item content and metadata in place |
| **Testing** | Jest (simple unit tests) | **Pytest** (all 15 asynchronous tests pass, AI/DB mocking) + **ESLint/Prettier/TypeCheck** |
| **Container build** | Single-stage Dockerfile | **Multi-stage Dockerfile optimized for production**<br>- Combines the frontend bundle into the backend's static serving path to produce a single lightweight container |
| **Kubernetes & cloud** | None (mostly run on Docker Desktop alone) | - Full support for **KIND (2 workers)** and **Google Cloud GKE**<br>- **Service types**: ClusterIP, NodePort (30080), LoadBalancer<br>- **GKE Ingress**: integration with the GCP HTTP(S) L7 load balancer (`www.ssu-cloud-computing-gke.com`)<br>- **3 Helm 3 charts**: Katenary-based automation and per-environment packaging |
| **Container registry** | Local Docker daemon | Complete 3-tier deployment pipeline: **local Docker / GitHub GHCR / GCP Artifact Registry** |

### 2. Detailed feature extensions

#### 1) Generative AI (Google ADK + Gemini) auto-classification engine and schedule briefing agent
- **Natural-language parsing**: When the user enters *"Submit the Cloud Computing week 10 assignment by 3 PM tomorrow"*, Gemini analyzes the context and extracts structured JSON metadata such as:
  - **Category**: `study` (study/academics)
  - **Priority**: `high`
  - **Due date and time**: `YYYY-MM-DD 15:00`
  and stores it in the database together with the item.
- **Schedule briefing agent**: When `POST /api/ai/briefing` is called, the agent queries the to-do DB with read-only ADK function tools (`get_schedule`, `search_items`, `get_category_counts`) and returns what to do first today (`focus`), warnings (`warnings`), and tips (`tips`) as structured JSON. In the UI it is used through the 'AI Briefing' button in the date search.
- **Graceful fallback**: Even when an AI call fails, the network is down, or no API key is set, the basic to-do CRUD features keep working safely.

#### 2) Rich frontend user experience (UX)
- **Multilingual (i18n)**: Switch freely between Korean and English with a single language button.
- **Smart search and schedule panel**: Even with many to-dos, you can manage your schedule efficiently with the search box, category tabs, and the calendar panel for items due today / this week.
- **Bulk selection and processing**: Includes a `BulkBar` component for selecting several items at once and deleting them in bulk.

#### 3) Enterprise-grade cloud-native deployment architecture
- Going beyond simply running a local container as in the original, the project provides complete deployment manifests and Helm charts (including the automation pipeline in `scripts/`) for **a local KIND cluster**, **GitHub Packages (GHCR)**, and **Google Kubernetes Engine (GKE)**.

---

## 0. Lab preparation (extracting the archive, setting the LAB environment variable, installing uv)

To run the lab smoothly, complete the following steps before you start.

### 0-1. Extract the lab materials and move into the folder
Extract the distributed `10주차실습자료.zip` (Week 10 lab materials) file and move into that folder in the terminal.

```bash
cd 10주차실습자료
```

### 0-2. Set the LAB environment variable (absolute path of the current folder)
Inside the `10주차실습자료` folder, register the absolute path of the current working directory in the `LAB` environment variable. It is used as the base location when running scripts and resolving relative paths.

* **PowerShell (default Windows terminal)**:
  ```powershell
  # Assign
  $env:LAB = (Get-Location).Path
  # or
  $env:LAB = $PWD.Path

  # Check
  $env:LAB
  ```
* **Git Bash / Linux / macOS**:
  ```bash
  # Basic assignment (POSIX path)
  export LAB=$(pwd)

  # If you need a Windows-style path (D:/...) in Git Bash
  export LAB=$(pwd -W)

  # Check
  echo $LAB
  ```
* **Command Prompt (CMD)**:
  ```cmd
  :: Assign
  set LAB=%CD%

  :: Check
  echo %LAB%
  ```

### 0-3. Install uv (Python virtual environment and very fast package manager)
The `uv` tool is required to install the FastAPI backend's dependencies, synchronize the `.venv` virtual environment, and run the local CI tests.

* **Windows (PowerShell)**:
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
  *(If you already have a Python environment, you can also install it with `pip install uv`.)*
* **Linux / macOS / Git Bash**:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
* **Verify the installation**:
  Restart the terminal or open a new window and check that it is installed correctly.
  ```bash
  uv --version
  ```

### 0-4. Prepare the Kubernetes / GKE / Helm / Katenary tools
Prepare the tools for the local KIND and Google Cloud GKE deployment and Helm chart conversion labs.

* **Kubernetes CLI (`kubectl`)**:
  ```bash
  kubectl version --client
  ```
* **Helm 3**:
  ```bash
  helm version
  ```
* **Katenary (Compose ➔ Helm conversion tool)**:
  - `katenary.exe` is included in the project root and is picked up automatically when `scripts/generate-chart.py` runs.
* **KIND local load balancer controller (`cloud-provider-kind.exe`)**:
  - Included in the project root. Run it in an administrator terminal to assign external IPs to `type: LoadBalancer` services in the KIND environment.
* **Google Cloud SDK (`gcloud`) & GKE auth plugin**:
  ```bash
  gcloud components install kubectl gke-gcloud-auth-plugin
  gcloud auth login
  ```

---

## 1. Replacing and extending the backend folder

- The original Node.js (Express) `backend/` was replaced with the `backend/` folder from `getting-started-todo-app-FastAPI` in **Week 2 Assignment 3**, and then Gemini AI features and PostgreSQL support were added.
- Current structure
  - FastAPI app: `backend/main.py`, `backend/src/` (`main.py`, `models.py`, `routes/`, `persistence/`, `ai/`)
  - Storage layer: **SQLite** (`sqlite.py`), **PostgreSQL** (`postgres.py`). The original MySQL (`mysql.py`) was removed. If `POSTGRES_HOST` or `POSTGRES_HOST_FILE` is set, PostgreSQL is used; otherwise SQLite is used (`persistence/__init__.py`).
  - AI module: `backend/src/ai/` (**Google ADK 2.x graph-based `Workflow`** + `LlmAgent` nodes, default model `gemini-3.8-flash`, changeable with `AI_MODEL`, `claude-*` goes through LiteLLM)
    - `agent.py`: model selection, `LlmAgent` node creation (structured output with `output_schema`), `run_workflow()` (runs the graph with `Runner(node=workflow)`), and error handling
    - `classifier.py`: classification workflow (`build_prompt` → `todo_classifier` → `validate_schedule`). Extracts the category (study/work/personal), priority (high/medium/low), and date/time from the to-do sentence
    - `planner.py`: briefing workflow (`load_snapshot` branches → `todo_planner` → `verify_focus`; `empty_briefing` if there are no to-dos). The planner uses ADK function tools (`get_schedule`, `search_items`, `get_category_counts`)
    - If there is no key or `AI_ENABLED=false` (the old name `AI_CLASSIFY_ENABLED` is also accepted), AI is skipped, and AI failures never block saving (CRUD).
  - Tests: `backend/spec/` (pytest) — `routes/`, `persistence/`, `ai/`
  - Dependencies/settings: `pyproject.toml` (Python 3.14 or later), `requirements.txt`, `uv.lock`, `pytest.ini`
- API endpoints (`/api/*`)

  | Method | Path | Description |
  |---|---|---|
  | GET | `/api/greeting` | Greeting (`lang=en|ko`) |
  | GET | `/api/items` | To-do list (search/filter) |
  | POST | `/api/items` | Add a to-do (includes AI auto-classification) |
  | PUT | `/api/items/{id}` | Update a to-do |
  | DELETE | `/api/items/{id}` | Delete a to-do |
  | POST | `/api/items/bulk-delete` | Bulk delete |
  | POST | `/api/items/{id}/classify` | Reclassify an existing item |
  | POST | `/api/ai/briefing` | AI schedule briefing (Google ADK + function tools) |
  | GET | `/api/categories` | Count per category |
  | GET | `/api/schedule` | Schedule lookup |
  | GET | `/api/ai/status` | Whether AI features are enabled |

- Environment variables
  - `GOOGLE_API_KEY` or `GOOGLE_API_KEY_FILE` (for Docker/K8s Secret mounts), `GOOGLE_GENAI_USE_VERTEXAI` for Vertex AI, `ANTHROPIC_API_KEY` for Claude, `AI_ENABLED` (formerly `AI_CLASSIFY_ENABLED`), `AI_MODEL`
  - `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` (each supports a `_FILE` variant)
  - **Defense against Kubernetes environment variable conflicts (`postgres.py`)**:
    - In Kubernetes, if the service is named `postgres`, the K8s Service Link can automatically inject a string like `tcp://10.96.x.x:5432` into the `POSTGRES_PORT` environment variable.
    - Converting that with `int()` as-is crashes with `ValueError: invalid literal for int()`. So `postgres.py` contains defensive code that, when the value includes a `tcp://` prefix or a `:` port separator, safely extracts only the last numeric port (e.g. 5432), and falls back to the default `5432` if it is invalid. The ConfigMap and Helm values were also unified to inject `POSTGRES_PORT: "5432"` explicitly.
  - `SQLITE_DB_LOCATION` (default `/etc/todos/todo.db`)
  - When running locally, copy `.env.example` to `.env` and fill in `GOOGLE_API_KEY`. Do not commit `.env`.

## 2. client: converting from JavaScript (JS/JSX) to TypeScript (TS/TSX)

- The `.js`/`.jsx` files in `client/src/` were changed to `.ts`/`.tsx`.
  - `App.tsx`, `main.tsx`, `components/AddNewItemForm.tsx`, `components/Greeting.tsx`, `components/ItemDisplay.tsx`, `components/TodoListCard.tsx`
  - Files added by the feature extensions: `dates.ts`, `i18n.tsx`, `i18nContext.ts` (Korean/English UI), `components/BulkBar.tsx`, `DatePanel.tsx`, `DueEditor.tsx`, `ItemEditForm.tsx`, `ItemTags.tsx`, `SearchPanel.tsx`, `categories.ts`, `useSelection.ts`
  - Styles: `components/ItemDisplay.scss`, `index.scss`
  - Type declarations: `src/vite-env.d.ts`
- TypeScript configuration files
  - `tsconfig.json`, `tsconfig.app.json` (for the source), `tsconfig.node.json` (for the Vite config)
  - `vite.config.ts` (replaces the old `vite.config.js`. To remove the 311 Dart Sass deprecation warnings caused by Bootstrap's use of `@import`, `api: 'modern-compiler'`, `quietDeps: true`, and `silenceDeprecations: ['import', 'legacy-js-api']` are set in `css.preprocessorOptions.scss`)

## 3. Changes to client/package.json

| Item | Before | After | Reason |
|---|---|---|---|
| `scripts.lint` | `eslint . --ext js,jsx,ts,tsx ...` | `cross-env ESLINT_USE_FLAT_CONFIG=false eslint . --ext ts,tsx ...` | Targets TS files only. The environment variable is pinned to stop an `eslint.config.js` outside the project from forcing flat mode |
| `scripts.typecheck` | (none) | `tsc -b` | Runs type checking on its own |
| `scripts.format` | `prettier --write "**/*.{jsx,tsx}"` | `prettier --write "**/*.{ts,tsx}"` | Targets TS files |
| `scripts.format-check` | `prettier --check "**/*.{js,jsx,ts,tsx}"` | `prettier --check "**/*.{ts,tsx}"` | Targets TS files |
| devDependencies added | (none) | `@typescript-eslint/parser`, `@typescript-eslint/eslint-plugin` (`^8.0.0`) | Lets ESLint parse TS syntax |
| devDependencies added | (none) | `cross-env` (`^10.1.0`) | Allows setting environment variables on both Windows and Linux |
| devDependencies changed | `eslint` `^8.55.0` | `eslint` `^8.57.0` | Minimum version required by typescript-eslint v8 |
| devDependencies reference | - | `typescript` `^5.9.3`, `vite` `^6.3.5`, `react` `^19.1.0` | As of the current `client/package.json` |
| Dependency moved | `sass` `^1.70.0` in `dependencies` | `sass` `^1.108.2` in `devDependencies` | Only used at build time, so moved to a development dependency. Fixes a security vulnerability |

## 4. ESLint/Prettier configuration

- `client/.eslintrc.cjs`
  - Added `parser: '@typescript-eslint/parser'`
  - Added `plugin:@typescript-eslint/recommended`
- `src/vite-env.d.ts`, `vite.config.ts`: Only blank lines were cleaned up to match the Prettier rules

## 5. Fixing npm security vulnerabilities

Right after `npm install`, `npm audit` reported 21 issues (19 high, 1 moderate, 1 low).

- With `npm audit fix` (fixes within the semver range) and the `sass` upgrade (1.70.0 → 1.108.2), **production dependency vulnerabilities dropped to 0**.
- The remaining **10 (high)** are `picomatch` (4.0.7 and below) vulnerabilities in the development toolchain (`vite`, `tinyglobby`, `fdir`, `@typescript-eslint/*`). They cannot be fixed because no patched `picomatch` version exists yet. They are not included in the deployed artifacts or runtime dependencies.
- `npm audit fix --force` was not used because it bumps major versions.

## 6. Dockerfile changes

### 6-1. client stage

- The `client-base` stage was copying `client/vite.config.js`, which no longer exists after the TS conversion, so the build failed.
- It was changed to copy the following:
  - `client/vite.config.ts`
  - `client/tsconfig.json`, `client/tsconfig.app.json`, `client/tsconfig.node.json`
  - `client/copy-build.js` (used in the last step of `npm run build`)

### 6-2. backend stages (rewritten for FastAPI)

The old Node.js stages were replaced with Python/FastAPI stages.

| Stage | Before (Node) | After (FastAPI) |
|---|---|---|
| `sqlite3-build` | Native build of sqlite3 with `node-gyp` | **Removed**. aiosqlite uses Python's standard library `sqlite3`, so no compilation is needed |
| `backend-base` (new) | (none) | Based on `python:3.14-slim`. This version is used because `pyproject.toml` requires Python 3.14 or later |
| `backend-deps` (new) | (none) | Installs packages from `backend/requirements.txt`. Common base for `backend-dev` and `final` |
| `backend-dev` | `npm ci`, then `npm run dev` | Copies `main.py`, `pytest.ini`, `spec/`, `src/` on top of `backend-deps` and runs `python main.py` (uvicorn `--reload`) |
| `test` | `npm run test` | `python -m pytest` |
| `final` | `npm ci --production`, `node src/index.js` | Copies `src/` and the client build output (`src/static`) on top of `backend-deps` and runs `uvicorn src.main:app --host 0.0.0.0 --port 3000` (no reload). Copies `pytest.ini` from the `test` stage so the tests must pass first. Includes a `HEALTHCHECK` based on `/api/greeting` |

### 6-3. Fixing base image vulnerabilities

The IDE showed vulnerability warnings for `node:22` and `python:3.14-slim`, so the causes were analyzed with Docker Scout and fixed.

| Base | Before (Scout, fixable critical/high) | After | What was done |
|---|---|---|---|
| `node:22` | 42H | Changed to `node:22-slim` | The PostgreSQL 15 libraries in the full image (32 High, fixed versions available) are gone |
| node npm | brace-expansion, pacote, sigstore, picomatch, ip-address (High) | `npm install -g npm@latest` | Updated the subpackages of the npm bundled in the image to the latest versions |
| `python:3.14-slim` | 8H (msgpack, zlib, urllib3, setuptools, ...) | `apt-get upgrade` + `pip install --upgrade pip setuptools` | Updated the OS packages and the packages bundled with pip to the latest versions |

After the fixes, the **fixable critical/high vulnerabilities** in the base images (`todo-base`, `todo-backend-base`) are:

- `todo-base` (node): 0
- `todo-backend-base` (python): 1 (reported as setuptools 70.3.0). However, the version actually installed is 84.2.1, and the same report appears even after removing setuptools, so it appears to come from the base image's SBOM metadata.

Related file changes

- `compose.yaml`: Development environment. Consists of the `proxy` (Traefik v3.6), `backend`, `client`, `postgres:17`, and `adminer` services. The backend's watch targets are `backend/src` (sync) and `backend/requirements.txt` (rebuild), and `ANTHROPIC_API_KEY` is passed from the host environment variable. "Node.js server" in the comments was also corrected to "FastAPI server".
- `compose-prod-build.yml`, `compose-prod-GitHub.yml`, `compose-prod-GCPRegistry.yml`: Production configurations. They use a local build, the GHCR image, and the GCP Artifact Registry image respectively (the old `compose-prod-gh.yml` was removed). The following settings were added for automatic Helm chart generation with Katenary and K8s interoperability:
  - `proxy` service: added the `katenary.v3/ignore: "true"` label (excluded because it is replaced by a K8s Service/Ingress)
  - `backend` service: set `ports: ["3000:3000"]` explicitly and added the `katenary.v3/map-env: "POSTGRES_HOST=postgres.{{ .Release.Namespace }}.svc.cluster.local"` label (automatic connection through K8s CoreDNS service discovery)
  - `postgres` service: set `ports: ["5432:5432"]` explicitly
- `backend/requirements.txt`: Runtime packages and test/development packages were merged into one file (`fastapi`, `uvicorn`, `pydantic`, `aiosqlite`, `asyncpg`, `python-dotenv`, `google-adk`, `litellm`, `cryptography`, `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `pytest-cov`). The separate `requirements-dev.txt` was removed, so the production image also contains the test packages.
- `.dockerignore`: Excludes `node_modules`, `**/__pycache__`, `**/.pytest_cache`, `backend/.venv`, and `backend/src/static`. This keeps `backend/src/static`, a leftover from local builds, out of the image.
- `.env.example` (new): Example `GOOGLE_API_KEY` setting

### 6-4. Kubernetes manifests, Helm charts, and scripts

The `app.kubernetes.io/name` label of every Kubernetes resource was standardized to `getting-started-todo-gemini-agent-workflow`.

#### 1) Kubernetes manifest files (`*.yaml`)

| File | Purpose and characteristics |
|---|---|
| `kind-config-2workers.yaml`, `kind-storageclass.yaml` | KIND local cluster (2 workers, port forwarding for 80/443/30080) and StorageClass settings |
| `kind-deployment-Local.yaml` | All-in-one manifest for KIND. Uses the locally built image `todo-gemini-agent-workflow:prod` |
| `kind-deployment-GitHub.yaml` | All-in-one manifest for KIND. Uses the GHCR image `ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod` (`imagePullSecrets: ghcr-secret`) |
| `kind-service-cip.yaml`, `kind-service-lb.yaml`, `kind-service-np.yaml`, `kind-ingress.yaml` | Individual Services for KIND (ClusterIP / LoadBalancer / NodePort 30080) and Ingress (ingress-nginx) |
| `GKE-deployment-GitHub.yaml` | All-in-one manifest for GKE. Uses the GHCR image |
| `GKE-deployment-GCP.yaml` | All-in-one manifest for GKE. Uses the GCP Artifact Registry image `asia-northeast3-docker.pkg.dev/suntaechung-repo/todo-gemini-agent-workflow:prod` |
| `GKE-service-cip.yaml`, `GKE-service-lb.yaml`, `GKE-service-np.yaml`, `GKE-ingress.yaml` | Individual Services for GKE and a GKE-specific Ingress (`kubernetes.io/ingress.class: "gce"`) |

* Each deployment file fully contains the **Secret (Google API key), ConfigMap (DB connection info), PVC, PostgreSQL Pod/Deployment, Service, and Backend Deployment** resources, so it can run on its own.

#### 2) Helm chart packages (`charts/`)

| Chart directory | Target environment | Image repository | Storage and network characteristics |
|---|---|---|---|
| `charts/getting-started-todo-gemini-agent-workflow.local_kind` | Local KIND | `todo-gemini-agent-workflow:prod` (local) | StorageClass: `standard`, Service: NodePort (30080), Ingress: NGINX |
| `charts/getting-started-todo-gemini-agent-workflow.github_kind` | Local KIND | `ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod` | `imagePullSecrets: [ghcr-secret]`, StorageClass: `standard` |
| `charts/getting-started-todo-gemini-agent-workflow.gcp_gke` | GKE cloud | `asia-northeast3-docker.pkg.dev/suntaechung-repo/todo-gemini-agent-workflow:prod` | StorageClass: `standard-rwo`, Ingress Class: `gce`, Service: LoadBalancer / NodePort |

* All chart templates have completely removed the old MySQL configuration and were fully refactored into `templates/postgres-*.yaml` and `templates/backend-*.yaml` to match the current **PostgreSQL 17** and **FastAPI + Gemini AI** structure.

#### 3) Automation and synchronization scripts (`scripts/`)

| Script | Language | Description |
|---|---|---|
| `scripts/generate-chart.py` | Python 3 | Converts `compose-prod-build.yml` and the other Compose files with the Katenary CLI to generate the base Helm charts automatically |
| `scripts/generate-local_kind-chart.py` | Python 3 | Helm chart generation pipeline dedicated to local KIND development |
| `scripts/patch-service-type.py` | Python 3 | Automatically patches the Service type of the generated Helm charts, e.g. to NodePort (30080) |
| `scripts/sync_charts.py` | Python 3 | Automation script that synchronizes the verified PostgreSQL and backend templates (ConfigMap, Secret, PVC, Pod, Service, Deployment) from `kind-deployment-*.yaml` and `GKE-deployment-*.yaml` into all 3 Helm charts |

#### 4) Main deployment configuration and network measures

- **Setting a PostgreSQL `PGDATA` subdirectory (`/var/lib/postgresql/data/pgdata`)**:
  - When a Kubernetes PVC is mounted, the ext4 file system creates a `lost+found` system directory.
  - If the volume is mounted at PostgreSQL's default data directory (`/var/lib/postgresql/data`), `initdb` decides the directory is not empty and fails, and the container falls into CrashLoopBackOff.
  - To prevent this, `PGDATA: /var/lib/postgresql/data/pgdata` is set in the container environment so the data is stored in a subfolder of the mount root.
- **GKE Ingress annotation and default backend**:
  - The `kubernetes.io/ingress.class: "gce"` annotation was added so the GKE Ingress controller provisions an HTTP(S) load balancer.
  - `defaultBackend: todo-backend-np` was set so that requests with a mismatched host header still get a reliable response, and it was confirmed to work with the actual external IP `136.82.137.12` and the domain `www.ssu-cloud-computing-gke.com`.
- **GKE VPC firewall rule (`allow-todo-nodeport`)**:
  - Accessing NodePort (30080) directly through the external IP of a GKE cluster node pool is blocked by the default GCP firewall (Connection Timed Out).
  - The following gcloud command adds an inbound firewall rule that allows TCP 30080 and enables the traffic.
    ```bash
    gcloud compute firewall-rules create allow-todo-nodeport --allow tcp:30080 --target-tags <gke-node-tag> --description "Allow Todo App NodePort"
    ```
- **GKE LoadBalancer access protocol (HTTP vs HTTPS)**:
  - The GKE LoadBalancer Service (`GKE-service-lb.yaml`, external IP `34.47.121.94`) is configured to forward only the HTTP (80) port.
  - Trying `https://34.47.121.94` in the browser address bar results in `ERR_CONNECTION_TIMED_OUT` because the TLS handshake port (443) is closed, so you must use `http://34.47.121.94/`.
- **GitHub Container Registry (GHCR) image pull authentication and switching to Public**:
  - **When using a private registry**: Issue a GitHub Personal Access Token (classic, `read:packages` scope), create a Kubernetes secret, and register it in `imagePullSecrets` in the manifest.
    ```bash
    kubectl create secret docker-registry ghcr-secret \
      --docker-server=ghcr.io \
      --docker-username=<GITHUB_USERNAME> \
      --docker-password=<GITHUB_PAT_TOKEN> \
      --docker-email=<GITHUB_EMAIL>
    ```
  - **When switching to a public registry**: Go to your GitHub profile ➔ `Packages` ➔ select `todo-gemini-agent-workflow` ➔ `Package settings` ➔ `Danger Zone` ➔ `Change package visibility` and change it to **Public**. Anyone can then pull it directly in KIND/GKE without an authentication secret.

---

## 7. Verification results

### 7-1. Local verification (client)

| Command | Result | Notes |
|---|---|---|
| `npm run lint` | Pass | 0 warnings |
| `npm run typecheck` | Pass | TypeScript type check passes |
| `npm run format-check` | Pass | Matches the Prettier format |
| `npm run build` | Pass | The 311 Dart Sass deprecation warnings were **completely eliminated (0)**, JS 270.24 kB, CSS 231.07 kB |
| `npm audit --omit=dev` | Pass | 0 production vulnerabilities |

### 7-2. Docker container build & test verification

| Stage | Result | Notes |
|---|---|---|
| `client-build` | Pass | TypeScript compile + Vite bundling + static asset copy succeeded |
| `test` | Pass | pytest **15 passed** (all SQLite and AI-mocking tests pass) |
| `backend-dev` | Pass | FastAPI Uvicorn reloader starts and `/api/greeting` returns 200 OK |
| `final` | Pass | Single integrated production container image built successfully (static frontend and API CRUD confirmed working with `docker run -p 3100:3000`) |

### 7-3. Helm chart verification (`helm lint`)

Syntax and template validation was completed for the 3 Helm charts in the project.

```bash
helm lint charts/getting-started-todo-gemini-agent-workflow.local_kind
# ==> 1 chart(s) linted, 0 chart(s) failed

helm lint charts/getting-started-todo-gemini-agent-workflow.github_kind
# ==> 1 chart(s) linted, 0 chart(s) failed

helm lint charts/getting-started-todo-gemini-agent-workflow.gcp_gke
# ==> 1 chart(s) linted, 0 chart(s) failed
```

### 7-4. Kubernetes and GKE deployment verification

1. **GKE Ingress (`GKE-ingress.yaml`)**:
   - External IP `136.82.137.12` provisioned
   - HTTP 200 OK confirmed when accessing the domain `www.ssu-cloud-computing-gke.com` after mapping it in the local hosts file
2. **GKE LoadBalancer Service (`GKE-service-lb.yaml`)**:
   - External IP `34.47.121.94` assigned, HTTP 200 OK confirmed when accessing `http://34.47.121.94/`
3. **GKE NodePort Service (`GKE-service-np.yaml`)**:
   - Correct response confirmed when accessing `<Node-IP>:30080` after applying the GCP firewall rule `allow-todo-nodeport`
4. **Local KIND cluster**:
   - Browser access to `http://localhost:30080/` through NodePort 30080 port forwarding and correct to-do CRUD behavior confirmed

---

## 8. Troubleshooting history and fixes

| Symptom | Root cause | Fix |
|---|---|---|
| `ValueError: invalid literal for int() with base 10: 'tcp://...'` | The K8s `postgres` Service Link automatically injects a URL-style address string into `POSTGRES_PORT` | Added safe port extraction/parsing logic to `postgres.py` and set `"5432"` explicitly in the ConfigMap |
| 311 deprecation warnings during the Dart Sass build | Recent Dart Sass no longer recommends Bootstrap 5's old `@import` syntax | Applied `quietDeps: true` and `silenceDeprecations` in the `scss` preprocessor settings of `client/vite.config.ts` |
| `lost+found is not empty` CrashLoopBackOff when the PostgreSQL Pod starts | PostgreSQL treats the `lost+found` folder created when mounting an ext4 PVC volume as a non-empty folder | Set the `PGDATA: /var/lib/postgresql/data/pgdata` environment variable in the Deployment and Pod manifests |
| `Connection Timed Out` when accessing the GKE NodePort externally | TCP port 30080 is blocked by the default GCP VPC firewall rules | Created the inbound firewall rule `allow-todo-nodeport` allowing TCP 30080 with a gcloud command |
| GKE Ingress Address stays empty for a long time | Ingress class not specified and the GCE Ingress controller's default backend missing | Added the `kubernetes.io/ingress.class: "gce"` annotation and the `defaultBackend` setting |
| `INSTALLATION FAILED: must either provide a name...` error on `helm install` | Helm 3 requires either a release name or the `--generate-name` flag | Standardized the command as `helm install my-todo charts/getting-started-todo-gemini-agent-workflow.local_kind` |
| Parsing error for the proxy Docker socket mount when running Katenary | The `/var/run/docker.sock` mount of the Traefik proxy service is not something to convert to K8s | Added the `katenary.v3/ignore: "true"` label to the proxy service in `compose-prod-*.yml` |

---

## 9. Known limitations and notes

- `google-adk` and `litellm` have large dependency trees, which increases the image size. (`uv.lock` must be refreshed with `uv lock`.)
- Upgrading the OS and bundled packages of the base images (`node:22-slim`, `python:3.14-slim`) greatly reduced the production vulnerabilities. However, vulnerabilities for which upstream (Debian/npm) has not yet released a patched version (not fixed) must wait for releases from the package ecosystem.
- The 10 `picomatch` vulnerabilities in the development toolchain are devDependency issues that are not included in the runtime image.
- When using a private GHCR image on GKE, you must either create `ghcr-secret` beforehand or set the package visibility to Public to prevent Pod startup failures (`ErrImagePull`).
- The backend container currently runs as the root user. For stronger security, specifying a non-root user (`USER appuser`) in the Dockerfile can be considered later.

---

## 10. Backend test dependencies

- `pytest>=8.0.0`, `pytest-asyncio>=0.23.0`, `httpx>=0.27.0`, `pytest-cov>=6.0.0`, and the linter `ruff==0.17.5`, which the backend tests need, are all in `backend/requirements.txt`.
- The tests can run independently without an external DB or real Gemini/Claude API calls, using an in-memory/temporary SQLite DB and AI mocking (the workflows run on the real ADK runtime, and only the model is replaced with a fake `FakeLlm`) (`docker build --target test .` or `python -m pytest` in `backend/`).
