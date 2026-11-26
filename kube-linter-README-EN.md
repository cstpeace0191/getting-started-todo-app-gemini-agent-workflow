# KubeLinter Guide (English)

This hands-on guide covers **KubeLinter**, a static analysis tool for Kubernetes manifests: **how to install it on Windows**, its core concepts, and the full list of subcommands and how to use them.

---

## 1. Installing KubeLinter on Windows

There are three ways to install and set up `kube-linter.exe` on Windows. For the lab project, **Method 1 (download the binary directly)** is the most recommended.

### Method 1: Download the binary from the official GitHub release (recommended)

You can download a prebuilt Windows binary from the Release page of the GitHub repository and run it right away.

1. **One-step download and extraction in PowerShell**:
   Open a PowerShell terminal and run the commands below in your working directory.
   ```powershell
   # 1. Download the Windows x86_64 binary archive (latest version)
   Invoke-WebRequest -Uri "https://github.com/stackrox/kube-linter/releases/latest/download/kube-linter-windows.zip" -OutFile "kube-linter-windows.zip"

   # 2. Extract into the current directory (creates kube-linter.exe)
   Expand-Archive -Path "kube-linter-windows.zip" -DestinationPath "." -Force

   # 3. Clean up the downloaded temporary zip file (optional)
   Remove-Item "kube-linter-windows.zip"
   ```

2. **Verify the installation**:
   ```powershell
   .\kube-linter.exe version
   # Example output: KubeLinter 0.8.3 (or the latest version)
   ```

---

### Method 2: Use a Windows package manager (Winget / Chocolatey / Scoop)

If a Windows package manager is installed, you can install KubeLinter globally with a single command.

* **With Winget**:
  ```powershell
  winget install -e --id stackrox.kube-linter
  ```

* **With Chocolatey**:
  ```powershell
  choco install kube-linter
  ```

* **With Scoop**:
  ```powershell
  scoop install kube-linter
  ```

---

### Method 3: Use the Go toolchain (`go install`)

If Go (Go 1.20+) is installed on your local system, you can build and install KubeLinter with the Go toolchain.
```powershell
go install golang.stackrox.io/kube-linter/cmd/kube-linter@latest
```

---

### [Tip] Registering the command globally (PATH)
To run `kube-linter` from any folder, not just the current working directory, add the directory that contains `kube-linter.exe` to the `PATH` environment variable:

```powershell
# Permanently add the current directory to the user Path environment variable (no administrator rights needed)
[Environment]::SetEnvironmentVariable("Path", $env:Path + ";" + (Get-Location).Path, [EnvironmentVariableTarget]::User)
```

---

## 2. What is KubeLinter?

**KubeLinter** is an open-source **static analysis (linter) tool for Kubernetes manifests** developed by Red Hat (formerly StackRox).

It analyzes Kubernetes YAML files and Helm charts before they are deployed to a real cluster, and automatically checks whether they follow **security best practices** and **production readiness** practices.

### Key features
* **Prevention up front (Shift-Left Security)**: Detects security vulnerabilities and misconfigurations before cluster deployment (during development or in the CI/CD pipeline).
* **More than 50 built-in check rules**: By default it checks for things such as preventing containers from running as root, setting resource requests/limits, blocking sensitive host path mounts, and avoiding the `latest` image tag.
* **Supports many targets**: Analyzes a single YAML file, multiple files, entire directories, and Helm charts.
* **CI/CD friendly**: Supports several output formats such as JSON, SARIF, and plain text, so it integrates easily with GitHub Actions, GitLab CI, and similar tools.

---

## 3. KubeLinter subcommands

This is the full list of subcommands provided by the KubeLinter CLI.

### 3.1 Subcommand summary

| Subcommand | Description | Typical usage |
| :--- | :--- | :--- |
| **`lint`** | Checks Kubernetes YAML files, directories, or Helm charts. | `./kube-linter lint GKE-gateway-nip.yaml` |
| **`checks`** | Shows the list of check rules built into KubeLinter and their details. | `./kube-linter checks list` |
| **`templates`** | Shows the list of check templates you can use to create custom check rules. | `./kube-linter templates list` |
| **`version`** | Prints the version of the installed KubeLinter. | `./kube-linter version` |
| **`completion`** | Generates a shell autocompletion script (bash, zsh, fish, powershell). | `./kube-linter completion powershell` |
| **`help`** | Prints help for a specific command or for all commands. | `./kube-linter help lint` |

---

### 3.2 Subcommand details and main options

#### 1) `lint`
The core KubeLinter command. It statically checks the target manifest files or Helm charts.

* **Basic usage**:
  ```bash
  # Check a single YAML file
  ./kube-linter lint manifest.yaml

  # Check all manifests in a directory
  ./kube-linter lint ./k8s-manifests/

  # Check a Helm chart
  ./kube-linter lint ./my-helm-chart/
  ```

* **Main flags**:
  * `--format <format>`: Sets the output format (`plain`, `json`, `sarif`).
    ```bash
    ./kube-linter lint --format json manifest.yaml
    ```
  * `--config <path>`: Specifies a configuration file (`.kube-linter.yaml`) to enable/disable specific rules or apply custom rules.
    ```bash
    ./kube-linter lint --config .kube-linter.yaml manifest.yaml
    ```
  * `--include-check <checks>`: Additionally enables check rules that are disabled by default.
  * `--exclude-check <checks>`: Excludes specific check rules from the check.
  * `--do-not-auto-add-defaults`: Does not automatically enable the built-in default rules; only the rules you specify are checked.

---

#### 2) `checks`
Lists the built-in checks that ship with KubeLinter, with a detailed description and remediation for each rule.

* **Subcommands**:
  * `checks list`: Prints all built-in check rules.
* **Example**:
  ```bash
  ./kube-linter checks list
  ```
  The output includes the check name (`Name`), description (`Description`), remediation guidance (`Remediation`), and whether it is enabled by default (`Enabled by default`).

---

#### 3) `templates`
Lists the check templates that serve as the basis for creating custom checks.

* **Subcommands**:
  * `templates list`: Prints all supported check templates.
* **Example**:
  ```bash
  ./kube-linter templates list
  ```

---

#### 4) `version`
Shows the version of the KubeLinter binary currently in use.

* **Example**:
  ```bash
  ./kube-linter version
  ```

---

#### 5) `completion`
Generates a script that enables autocompletion in various shells.

* **Supported shells**: `bash`, `zsh`, `fish`, `powershell`
* **PowerShell example**:
  ```powershell
  ./kube-linter completion powershell | Out-String | Invoke-Expression
  ```

---

#### 6) `help`
Use it to see how to use a command and the options of each subcommand.

* **Example**:
  ```bash
  ./kube-linter help
  ./kube-linter help lint
  ```
