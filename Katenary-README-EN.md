<div style="text-align:center; margin: auto 0 4em 0" align="center">
<img src="https://repo.katenary.io/Katenary/katenary/raw/branch/master/doc/docs/statics/logo-vertical.svg" alt="Katenary Logo" style="max-width: 90%" align="center"/>
</div>

<div style="text-align:center; margin: auto 0 4em 0" align="center">

[![Documentation Status](https://readthedocs.org/projects/katenary/badge/?version=latest)](https://katenary.readthedocs.io/latest/?badge=latest)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=katenary_katenary&metric=coverage)](https://sonarcloud.io/summary/new_code?id=katenary_katenary)
[![Security Rating](https://sonarcloud.io/api/project_badges/measure?project=katenary_katenary&metric=security_rating)](https://sonarcloud.io/summary/new_code?id=katenary_katenary)
[![Vulnerabilities](https://sonarcloud.io/api/project_badges/measure?project=katenary_katenary&metric=vulnerabilities)](https://sonarcloud.io/summary/new_code?id=katenary_katenary)

</div>

<div style="text-align:center; margin: auto 0 4em 0" align="center">
<h3>🚀 Maximize your productivity with Katenary! 🚀</h3>
</div>

Tired of converting things by hand? Katenary uses the labels in your "`compose`" file to generate a complete Helm chart with ease, saving you time and energy.

🛠️ Simple automation CLI: Katenary handles the tedious, repetitive work and generates everything you need for smooth service binding and Helm chart creation.

💡 Effortless efficiency: You only need to add labels when you need detailed configuration.
Then run `katenary convert` and the magic happens.

---

## What is Katenary?

Katenary is a tool that helps you convert `compose` files (`docker compose`, `podman compose`, `nerdctl compose`, and so on) into Helm charts that work on Kubernetes.

The project is currently developed partly in collaboration with [Klee Group](https://www.kleegroup.com). Katenary **will remain an open-source and free (as in freedom) project**, because we are convinced that sharing with the community is the best way to improve it.

The main developer is [Patrice FERLET](https://repo.katenary.io/metal3d).

---

## 📌 How Katenary is used and configured in this project (`getting-started-todo-gemini-agent-workflow`)

This project uses Katenary to automatically convert the environment-specific Docker Compose files into standard Kubernetes Helm charts and deploy them.

### Project files and chart mapping per environment

| Environment | Source Compose file | Generated Helm chart path | Target cluster and container image | Chart README |
|---|---|---|---|---|
| **Local KIND** | `compose-prod-build.yml` | `charts/getting-started-todo-gemini-agent-workflow.local_kind` | Local KIND (`todo-gemini-agent-workflow:prod`) | [README.md](charts/getting-started-todo-gemini-agent-workflow.local_kind/README.md) |
| **GitHub Packages (GHCR)** | `compose-prod-GitHub.yml` | `charts/getting-started-todo-gemini-agent-workflow.github_kind` | KIND / remote GHCR (`ghcr.io/cstpeace0191/todo-gemini-agent-workflow:prod`) | [README.md](charts/getting-started-todo-gemini-agent-workflow.github_kind/README.md) |
| **GCP Artifact Registry / GKE** | `compose-prod-GCPRegistry.yml` | `charts/getting-started-todo-gemini-agent-workflow.gcp_gke` | GKE / GCP Artifact Registry (`asia-northeast3-docker.pkg.dev/.../todo-gemini-agent-workflow:prod`) | [README.md](charts/getting-started-todo-gemini-agent-workflow.gcp_gke/README.md) |

### Commands to generate the Helm charts in this project

Run the generation script from the project root directory:

```bash
# Generate the charts for all 3 environments (default: all)
python scripts/generate-chart.py

# Generate the chart for one environment only
python scripts/generate-chart.py local_kind
python scripts/generate-chart.py github_kind
python scripts/generate-chart.py gcp_gke

# (Optional) Set the app/chart versions
python scripts/generate-chart.py all -a 1.0.0 -v 0.1.0
```

Do not run `katenary convert -c compose-prod-build.yml ...` directly from the repository root. Katenary always reads `compose.yaml` in the working directory as the base file and treats `-c` files only as overrides, and this repository's `compose.yaml` is for local development (`develop: watch`). That is why [scripts/generate-chart.py](scripts/generate-chart.py) works in this order:

1. It creates a `getting-started-todo-gemini-agent-workflow` folder inside a temporary directory and copies the environment's Compose file into it as `compose.yaml`. The chart name (`name` in `Chart.yaml`) comes from this folder name.
2. In that folder it runs `katenary convert -o charts/getting-started-todo-gemini-agent-workflow.<environment> -a 1.0.0 -v 0.1.0 -i <icon> -f`.
3. [scripts/patch-service-type.py](scripts/patch-service-type.py) patches the service type (LoadBalancer, 80 → 3000), probes, PGDATA, AI API keys, and so on.
4. [scripts/sync_charts.py](scripts/sync_charts.py) aligns the templates and `values.yaml` of the 3 charts, and the `my-*-values.yaml` files in the root, with the deployment manifests (`kind-deployment-*.yaml`, `GKE-deployment-*.yaml`).

- **Katenary options**:
  - `-o <dir>`: Output directory path of the generated Helm chart
  - `-a 1.0.0`: `appVersion` in `Chart.yaml` (application release version)
  - `-v 0.1.0`: `version` in `Chart.yaml` (version of the Helm chart itself)
  - `-i <url>`: `icon` URL in `Chart.yaml`
  - `-f`: Force-overwrite an existing output directory without asking for confirmation

### Example of the actual Compose configuration in this project (`compose-prod-build.yml`, abridged)

This is the Compose configuration actually used in this project, with the Katenary labels applied (Traefik routing labels and the `develop: watch` settings are omitted):

```yaml
services:
  # 1) Local proxy (Traefik): excluded from the Kubernetes chart
  proxy:
    image: traefik:v3.6
    labels:
      katenary.v3/ignore: "true"   # Katenary excludes this service entirely during conversion

  # 2) Backend production service: FastAPI (Gemini Agent) API + React static bundle
  backend:
    image: todo-gemini-agent-workflow:prod
    build:
      context: ./
      target: final                # Final production build stage of the multi-stage Dockerfile
    ports:
      - 3000:3000                  # Katenary uses this to generate the Kubernetes Service automatically
    expose:
      - 3000
    environment:
      POSTGRES_HOST: postgres
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: secret
      POSTGRES_DB: todos
      GOOGLE_API_KEY: ${GOOGLE_API_KEY:-}
      ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}
      AI_MODEL: ${AI_MODEL:-}
    depends_on:
      postgres:
        condition: service_healthy # Katenary automatically generates an InitContainer that waits for PostgreSQL
    labels:
      # [Dynamic Kubernetes service DNS binding]
      # Maps the PostgreSQL service name, which changes with the Helm release name, so it is referenced dynamically
      katenary.v3/map-env: |-
        POSTGRES_HOST: '{{ include "__APP__.fullname" . }}-postgres'

  # 3) PostgreSQL database service
  postgres:
    image: postgres:17
    ports:
      - 5432:5432
    expose:
      - 5432
    volumes:
      - todo-postgres-data:/var/lib/postgresql/data # Katenary automatically generates a PersistentVolumeClaim (PVC)
    environment:
      POSTGRES_PASSWORD: secret
      POSTGRES_DB: todos
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres -d todos"]
      interval: 5s
      timeout: 5s
      retries: 5
```

### Structure of the generated Helm chart directory

This is the actual structure generated for the local KIND chart (`charts/getting-started-todo-gemini-agent-workflow.local_kind/`):

```text
charts/getting-started-todo-gemini-agent-workflow.local_kind/
├── Chart.yaml              # Chart metadata (name: getting-started-todo-gemini-agent-workflow, version: 0.1.0, appVersion: 1.0.0)
├── README.md               # Chart installation guide and values list generated by Katenary
├── values.yaml             # Default configuration values per service (replicas, image tags, resources, persistent volumes, etc.)
└── templates/              # Rendered Kubernetes resource manifest templates
    ├── NOTES.txt           # Message printed after helm install
    ├── _helpers.tpl        # Common naming helper templates for names and labels
    ├── backend/            # Manifests for the FastAPI + frontend bundle service
    │   ├── configmap.yaml
    │   ├── deployment.yaml
    │   └── service.yaml
    └── postgres/           # PostgreSQL database manifests
        ├── configmap.yaml
        ├── deployment.yaml
        ├── service.yaml
        └── todo_postgres_data.volumeclaim.yaml
```

---

## Installation

### Run it right away in this project workspace (Windows)

The root directory of this project already contains `katenary.exe`, a single executable binary!

You can run it immediately in PowerShell:
```powershell
.\katenary.exe version
```

To use it like a command by adding it to the `Path` environment variable of the current terminal session:
```powershell
$env:Path += ";$pwd"
katenary version
```

### Repository packages and Windows installer (official distribution)

Linux package repositories and the Windows installer are available on the [packages page](https://repo.katenary.io/Katenary/katenary/packages).

> Note for Fedora >= 42 users: the repository instructions may be out of date, so use the following commands:
>
> ```bash
> dnf config-manager addrepo \
>   --from-repofile https://repo.katenary.io/Katenary/katenary/fedora/katenary.repo
> dnf install katenary
> ```

- **Windows users**: Download and install the `setup.exe` file from the "generic" package page.
- **macOS users**: Use the "`darwin`" binary. (An experimental package is in preparation.)
- **FreeBSD users**: Use the "`freebsd`" package from the "generic" package page.

### Installing the binary

You can download the binary from the [Releases](https://repo.katenary.io/Katenary/katenary/releases) section. Copy the binary, rename it to `katenary`, and put it in a directory on your `PATH`.

On Linux, you can use the repository's `install.sh` script to install it directly into `$HOME/.local/bin`:

```bash
sh <(curl -sSL https://repo.katenary.io/Katenary/katenary/raw/branch/master/install.sh)
```

If Go is installed, you can install it with the following command:

```bash
go install -u katenary.io/cmd@latest
# Or use a specific release version
go install -u katenary.io/cmd@v3.0.0
```

### Building from source

If `podman` or `docker` is installed:

```bash
make build
make install
```

This installs the binary into the `bin` directory using the default PREFIX (`~/.local/`). To change the installation path:

```bash
sudo make install PREFIX=/usr/local
```

You can also build with your local Go compiler:

```bash
make build GO=local

# To force a specific OS or architecture
make build GO=local GOOS=linux GOARCH=arm64
```

---

## Shell Completion Tips

Adding completion to your shell profile file (`.bashrc`, `.zshrc`, etc.) makes Katenary easier to use:

```bash
# bash (~/.bashrc)
source <(katenary completion bash)
# If completion breaks because of the descriptions:
source <(katenary completion bash --no-description)

# zsh (~/.zshrc)
source <(katenary completion zsh)

# fish (~/.config/fish/config.fish)
katenary completion fish | source
```

---

## General Usage

```text
Katenary is a tool to convert compose files to Helm Charts.

Each [command] and subcommand has got a "help" and "--help" flag to show more information.

Usage:
  katenary [command]

Examples:
  katenary convert -c docker-compose.yml -o ./charts

Available Commands:
  completion        Generates completion scripts
  convert           Converts a docker-compose file to a Helm Chart
  hash-composefiles Print the hash of the composefiles
  help              Help about any command
  help-labels       Print the labels help for all or a specific label
  schema            Print the schema of the katenary file
  version           Print the version number of Katenary

Flags:
  -h, --help      help for katenary
  -v, --version   version for katenary

Use "katenary [command] --help" for more information about a command.
```

---

## Labels Reference

This is the full list of labels you can view with the `katenary help-labels` command. Set them under `labels` of a service in the Docker Compose file:

```text
To get more information about a label, use `katenary help-label <name_without_prefix>
e.g. katenary help-label dependencies

katenary.v3/configmap-files:   []string                        Inject files as Configmap.
katenary.v3/cronjob:           object                          Create a cronjob from the service.
katenary.v3/dependencies:      []object                        Add Helm dependencies to the service.
katenary.v3/description:       string                          Description of the service
katenary.v3/env-from:          []string                        Add environment variables from another service.
katenary.v3/exchange-volumes:  []object                        Add exchange volumes (empty directory on the node) to share data
katenary.v3/health-check:      object                          Health check to be added to the deployment.
katenary.v3/ignore:            bool                            Ignore the service
katenary.v3/ingress:           object                          Ingress rules to be added to the service.
katenary.v3/main-app:          bool                            Mark the service as the main app.
katenary.v3/map-env:           map[string]string               Map env vars from the service to the deployment.
katenary.v3/ports:             []uint32                        Ports to be added to the service.
katenary.v3/same-pod:          string                          Move the same-pod deployment to the target deployment.
katenary.v3/secrets:           []string                        Env vars to be set as secrets.
katenary.v3/values:            []string or map[string]string   Environment variables to be added to the values.yaml
katenary.v3/values-from:       map[string]string               Add values from another service.
```

---

## The Katenary.yaml file and schema validation

Instead of writing labels directly in the Compose file, you can also keep the label settings in a separate `katenary.yaml` file:

```yaml
web:
  ingress:
    hostname: myapp.example.com
    port: 80
```

To validate the schema of the `katenary.yaml` file, use the official JSON schema:
`https://repo.katenary.io/Katenary/katenary/raw/branch/master/katenary.json`

### VSCode configuration

Add the following setting to your VSCode `settings.json`:

```json
{
  "yaml.schemas": {
    "https://repo.katenary.io/Katenary/katenary/raw/branch/master/katenary.json": "katenary.yaml"
  }
}
```

### LazyVim / Neovim configuration (`nvim-lspconfig`)

```lua
-- yaml.lua
return {
  {
    "neovim/nvim-lspconfig",
    opts = {
      servers = {
        yamlls = {
          settings = {
            yaml = {
              schemas = {
                ["https://repo.katenary.io/Katenary/katenary/raw/branch/master/katenary.json"] = "katenary.yaml",
              },
            },
          },
        },
      },
    },
  },
}
```

---

## What a name…

The stylized name of the Katenary project comes from the English word "catenary".

A catenary is the curve formed by a string, rope, or chain hanging freely between two points that are not on the same vertical line. One example is the curve of the anchor chain between a ship and its anchor.

This gentle connecting curve symbolizes what Katenary aims to be: a flexible and solid link from `docker-compose` to a `helm chart`.

---

## Related project documents

- [Project main README](Project-Overview-EN.md)
- [Detailed Helm chart deployment guide](README(HelmChart)-EN.md)
- [Local KIND chart README](charts/getting-started-todo-gemini-agent-workflow.local_kind/README.md)
- [GitHub Packages (GHCR) chart README](charts/getting-started-todo-gemini-agent-workflow.github_kind/README.md)
- [GCP GKE chart README](charts/getting-started-todo-gemini-agent-workflow.gcp_gke/README.md)
