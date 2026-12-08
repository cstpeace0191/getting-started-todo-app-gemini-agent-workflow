"""Synchronize all 3 Helm charts with kind-deployment-Local.yaml, kind-deployment-GitHub.yaml, and GKE-deployment-GCP.yaml."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHARTS_DIR = ROOT / "charts"

BACKEND_DEPLOYMENT = """apiVersion: apps/v1
kind: Deployment
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: backend
    katenary.v3/component: backend
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-backend'
spec:
  replicas: {{ .Values.backend.replicas }}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 6 }}
      katenary.v3/component: backend
  template:
    metadata:
      labels:
        {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 8 }}
        app: todo-backend
        app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
        app.kubernetes.io/component: backend
        katenary.v3/component: backend
    spec:
      initContainers:
      - name: wait-for-postgres
        image: busybox:1.36
        imagePullPolicy: IfNotPresent
        command:
        - sh
        - -c
        - |-
          echo "Waiting for PostgreSQL service at {{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres:5432..."
          until nc -z -v -w3 {{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres 5432; do
            echo "PostgreSQL is not ready yet, sleeping 2s..."
            sleep 2
          done
          echo "PostgreSQL is available!"
      containers:
      - name: backend
        image: '{{ tpl .Values.backend.repository.image $ }}:{{ tpl .Values.backend.repository.tag $ | default "latest" }}'
        imagePullPolicy: {{ .Values.backend.imagePullPolicy }}
        ports:
        - containerPort: 3000
          name: http
        envFrom:
        - configMapRef:
            name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-backend'
        env:
        - name: GOOGLE_API_KEY
          valueFrom:
            secretKeyRef:
              name: todo-ai-secret
              key: GOOGLE_API_KEY
              optional: true
        - name: ANTHROPIC_API_KEY
          valueFrom:
            secretKeyRef:
              name: todo-ai-secret
              key: ANTHROPIC_API_KEY
              optional: true
        # (선택) 모델 지정. Gemini 키와 Claude 키가 함께 있으면 이 값이 없을 때 Gemini 를 쓴다
        - name: AI_MODEL
          valueFrom:
            secretKeyRef:
              name: todo-ai-secret
              key: AI_MODEL
              optional: true
        resources:
          {{- if .Values.backend.resources }}
          {{- .Values.backend.resources | toYaml | nindent 10 }}
          {{- else }}
          requests:
            cpu: "100m"
            memory: "128Mi"
          limits:
            cpu: "300m"
            memory: "512Mi"
          {{- end }}
        readinessProbe:
          httpGet:
            path: /api/items
            port: 3000
          initialDelaySeconds: 5
          periodSeconds: 5
        # liveness 는 DB 를 조회하지 않는 경로를 쓴다 (DB 장애 때 backend 가 반복 재시작되지 않도록)
        livenessProbe:
          httpGet:
            path: /api/greeting
            port: 3000
          initialDelaySeconds: 15
          periodSeconds: 10
      {{- if .Values.pullSecrets }}
      imagePullSecrets:
      {{- .Values.pullSecrets | toYaml | nindent 6 }}
      {{- end }}
      {{- if .Values.backend.nodeSelector }}
      nodeSelector:
        {{- .Values.backend.nodeSelector | toYaml | nindent 8 }}
      {{- end }}
      {{- if ne (default "" .Values.backend.serviceAccount) "" }}
      serviceAccountName: {{ .Values.backend.serviceAccount | quote }}
      {{- end }}
"""

BACKEND_CONFIGMAP = """apiVersion: v1
kind: ConfigMap
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: backend
    katenary.v3/component: backend
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-backend'
data:
  POSTGRES_HOST: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres'
  POSTGRES_USER: "postgres"
  POSTGRES_DB: "todos"
  POSTGRES_PASSWORD: "secret"
  POSTGRES_PORT: "5432"
  PORT: "3000"
"""

BACKEND_SERVICE = """apiVersion: v1
kind: Service
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: backend
    katenary.v3/component: backend
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-backend'
spec:
  type: {{ .Values.backend.serviceType | default "LoadBalancer" }}
  ports:
  - name: http
    port: {{ .Values.backend.servicePort | default 80 }}
    protocol: TCP
    targetPort: 3000
  selector:
    {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 4 }}
    katenary.v3/component: backend
"""

POSTGRES_DEPLOYMENT = """apiVersion: apps/v1
kind: Deployment
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: database
    katenary.v3/component: postgres
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres'
spec:
  replicas: {{ .Values.postgres.replicas }}
  strategy:
    type: Recreate
  selector:
    matchLabels:
      {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 6 }}
      katenary.v3/component: postgres
  template:
    metadata:
      labels:
        {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 8 }}
        app: postgres
        app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
        app.kubernetes.io/component: database
        katenary.v3/component: postgres
    spec:
      containers:
      - name: postgres
        image: '{{ tpl .Values.postgres.repository.image $ }}:{{ tpl .Values.postgres.repository.tag $ | default "latest" }}'
        imagePullPolicy: {{ .Values.postgres.imagePullPolicy }}
        ports:
        - containerPort: 5432
          name: postgres
        envFrom:
        - configMapRef:
            name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres'
        env:
        - name: PGDATA
          value: /var/lib/postgresql/data/pgdata
        resources:
          {{- if .Values.postgres.resources }}
          {{- .Values.postgres.resources | toYaml | nindent 10 }}
          {{- else }}
          requests:
            cpu: "100m"
            memory: "256Mi"
          limits:
            cpu: "500m"
            memory: "1Gi"
          {{- end }}
        readinessProbe:
          exec:
            command:
            - pg_isready
            - -U
            - postgres
            - -d
            - todos
          initialDelaySeconds: 10
          periodSeconds: 5
          timeoutSeconds: 3
        livenessProbe:
          exec:
            command:
            - pg_isready
            - -U
            - postgres
            - -d
            - todos
          initialDelaySeconds: 30
          periodSeconds: 10
          timeoutSeconds: 3
        {{- if .Values.postgres.persistence.todo_postgres_data.enabled }}
        volumeMounts:
        - mountPath: /var/lib/postgresql/data
          name: todo-postgres-data
        {{- end }}
      {{- if .Values.pullSecrets }}
      imagePullSecrets:
      {{- .Values.pullSecrets | toYaml | nindent 6 }}
      {{- end }}
      {{- if .Values.postgres.nodeSelector }}
      nodeSelector:
        {{- .Values.postgres.nodeSelector | toYaml | nindent 8 }}
      {{- end }}
      {{- if ne (default "" .Values.postgres.serviceAccount) "" }}
      serviceAccountName: {{ .Values.postgres.serviceAccount | quote }}
      {{- end }}
      {{- if .Values.postgres.persistence.todo_postgres_data.enabled }}
      volumes:
      - name: todo-postgres-data
        persistentVolumeClaim:
          claimName: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres-todo-postgres-data'
      {{- end }}
"""

POSTGRES_CONFIGMAP = """apiVersion: v1
kind: ConfigMap
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: database
    katenary.v3/component: postgres
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres'
data:
  POSTGRES_DB: todos
  POSTGRES_PASSWORD: "secret"
  POSTGRES_USER: "postgres"
"""

POSTGRES_SERVICE = """apiVersion: v1
kind: Service
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: database
    katenary.v3/component: postgres
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres'
spec:
  type: ClusterIP
  ports:
  - name: postgres
    port: 5432
    protocol: TCP
    targetPort: 5432
  selector:
    {{- include "getting-started-todo-gemini-agent-workflow.selectorLabels" . | nindent 4 }}
    katenary.v3/component: postgres
"""

POSTGRES_PVC = """{{- if .Values.postgres.persistence.todo_postgres_data.enabled }}
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  labels:
    {{- include "getting-started-todo-gemini-agent-workflow.labels" . | nindent 4 }}
    app.kubernetes.io/name: getting-started-todo-gemini-agent-workflow
    app.kubernetes.io/component: database
    katenary.v3/component: postgres
  name: '{{ include "getting-started-todo-gemini-agent-workflow.fullname" . }}-postgres-todo-postgres-data'
spec:
  accessModes:
  {{- .Values.postgres.persistence.todo_postgres_data.accessMode | toYaml | nindent 2 }}
  resources:
    requests:
      storage: {{ tpl .Values.postgres.persistence.todo_postgres_data.size $ }}
  {{- if and (ne .Values.postgres.persistence.todo_postgres_data.storageClass "-") (ne .Values.postgres.persistence.todo_postgres_data.storageClass "") }}
  storageClassName: '{{ .Values.postgres.persistence.todo_postgres_data.storageClass }}'
  {{- end }}
{{- end }}
"""

CONFIGS = {
    "getting-started-todo-gemini-agent-workflow.local_kind": {
        "backend_image": "todo-gemini-agent-workflow",
        "backend_tag": "prod",
        "backend_pull_policy": "IfNotPresent",
        "storage_class": "standard",
        "storage_size": "1Gi",
    },
    "getting-started-todo-gemini-agent-workflow.github_kind": {
        "backend_image": "ghcr.io/cstpeace0191/todo-gemini-agent-workflow",
        "backend_tag": "prod",
        "backend_pull_policy": "Always",
        "storage_class": "standard",
        "storage_size": "1Gi",
    },
    "getting-started-todo-gemini-agent-workflow.gcp_gke": {
        "backend_image": "asia-northeast3-docker.pkg.dev/ssu-agent-vertex-12345/suntaechung-repo/todo-gemini-agent-workflow",
        "backend_tag": "prod",
        "backend_pull_policy": "Always",
        "storage_class": "standard-rwo",
        "storage_size": "10Gi",
    },
}

def make_values_yaml(cfg):
    return f"""# Values for {cfg['backend_image']}
backend:
  serviceType: LoadBalancer
  servicePort: 80
  repository:
    image: {cfg['backend_image']}
    tag: {cfg['backend_tag']}
  replicas: 2
  nodeSelector: {{}}
  resources:
    requests:
      cpu: "100m"
      memory: "128Mi"
    limits:
      cpu: "300m"
      memory: "512Mi"
  imagePullPolicy: {cfg['backend_pull_policy']}
  serviceAccount: ""

postgres:
  repository:
    image: postgres
    tag: "17"
  persistence:
    todo_postgres_data:
      storageClass: {cfg['storage_class']}
      size: {cfg['storage_size']}
      accessMode:
        - ReadWriteOnce
      enabled: true
  replicas: 1
  nodeSelector: {{}}
  resources:
    requests:
      cpu: "100m"
      memory: "256Mi"
    limits:
      cpu: "500m"
      memory: "1Gi"
  imagePullPolicy: IfNotPresent
  serviceAccount: ""

pullSecrets: []
"""

# 리소스 이름에는 Helm 릴리스 이름을 붙이지 않는다 (<chart>-backend, <chart>-postgres).
# Service 이름은 63자 제한이 있어 "-postgres"(9자)를 뺀 54자로 자른다.
FULLNAME_BODY = '''{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 54 | trimSuffix "-" -}}
{{- else -}}
{{- default .Chart.Name .Values.nameOverride | trunc 54 | trimSuffix "-" -}}
{{- end -}}
'''


def patch_helpers(chart_dir):
    """Replace the fullname helper body so resource names omit the release name."""
    helpers = chart_dir / "templates" / "_helpers.tpl"
    if not helpers.is_file():
        return
    text = helpers.read_text(encoding="utf-8")
    text, count = re.subn(
        r'(\.fullname" -\}\}\n).*?(\{\{- end -\}\}\n\n)',
        lambda m: m[1] + FULLNAME_BODY + m[2],
        text, count=1, flags=re.S,
    )
    if not count:
        print(f"[warn] fullname helper not found in {helpers}")
        return
    helpers.write_text(text, encoding="utf-8")


def sync():
    for chart_name, cfg in CONFIGS.items():
        chart_dir = CHARTS_DIR / chart_name
        templates_dir = chart_dir / "templates"
        backend_dir = templates_dir / "backend"
        postgres_dir = templates_dir / "postgres"
        
        backend_dir.mkdir(parents=True, exist_ok=True)
        postgres_dir.mkdir(parents=True, exist_ok=True)
        
        # Remove old mysql directory if it exists
        old_mysql = templates_dir / "mysql"
        if old_mysql.exists():
            import shutil
            shutil.rmtree(old_mysql)
            print(f"Removed deprecated {old_mysql}")
            
        (backend_dir / "deployment.yaml").write_text(BACKEND_DEPLOYMENT, encoding="utf-8")
        (backend_dir / "configmap.yaml").write_text(BACKEND_CONFIGMAP, encoding="utf-8")
        (backend_dir / "service.yaml").write_text(BACKEND_SERVICE, encoding="utf-8")
        
        (postgres_dir / "deployment.yaml").write_text(POSTGRES_DEPLOYMENT, encoding="utf-8")
        (postgres_dir / "configmap.yaml").write_text(POSTGRES_CONFIGMAP, encoding="utf-8")
        (postgres_dir / "service.yaml").write_text(POSTGRES_SERVICE, encoding="utf-8")
        (postgres_dir / "todo_postgres_data.volumeclaim.yaml").write_text(POSTGRES_PVC, encoding="utf-8")
        
        patch_helpers(chart_dir)

        values_content = make_values_yaml(cfg)
        (chart_dir / "values.yaml").write_text(values_content, encoding="utf-8")
        print(f"[ok] Synced {chart_name}")

    # Also update root my-*.yaml files
    (ROOT / "my-local_kind-values.yaml").write_text(make_values_yaml(CONFIGS["getting-started-todo-gemini-agent-workflow.local_kind"]), encoding="utf-8")
    (ROOT / "my-github_kind-values.yaml").write_text(make_values_yaml(CONFIGS["getting-started-todo-gemini-agent-workflow.github_kind"]), encoding="utf-8")
    (ROOT / "my-gcp_gke-values.yaml").write_text(make_values_yaml(CONFIGS["getting-started-todo-gemini-agent-workflow.gcp_gke"]), encoding="utf-8")
    print("[ok] Synced root my-*.yaml files")

if __name__ == "__main__":
    sync()

