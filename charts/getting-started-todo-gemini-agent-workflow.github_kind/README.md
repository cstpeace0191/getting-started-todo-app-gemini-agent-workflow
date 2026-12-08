# getting-started-todo-gemini-agent-workflow

A Helm chart for getting-started-todo-gemini-agent-workflow (github_kind)

## Installing the Chart

프로젝트 루트에서 실행합니다. release 이름은 `todo-app` 을 예로 듭니다.

GHCR 패키지가 Private 이면 pull secret 을 만들고 `pullSecrets[0].name` 에 지정합니다.

```bash
helm install todo-app charts/getting-started-todo-gemini-agent-workflow.github_kind

# 네임스페이스를 만들어 설치
helm install todo-app charts/getting-started-todo-gemini-agent-workflow.github_kind --namespace todo --create-namespace

# 사용자 values 파일 사용
helm install todo-app charts/getting-started-todo-gemini-agent-workflow.github_kind -f my-github_kind-values.yaml
```

## AI 인증 (선택)

Secret `todo-ai-secret` 이 없어도 AI 기능 없이 동작합니다. Secret 은 설치할 네임스페이스에 만들고, 만든 뒤에는 backend 를 재시작합니다.

```bash
# Gemini
kubectl create secret generic todo-ai-secret --from-literal=GOOGLE_API_KEY=<Gemini API Key>
# Claude
kubectl create secret generic todo-ai-secret --from-literal=ANTHROPIC_API_KEY=<Anthropic API Key> --from-literal=AI_MODEL=claude-opus-5-5

kubectl rollout restart deployment getting-started-todo-gemini-agent-workflow-backend
```

> DB 비밀번호가 ConfigMap 에 평문(`secret`)으로 들어 있는 학습용 구성입니다. 운영 환경에서는 Secret 으로 옮기고 값을 바꾸세요.

## Configuration

| Parameter | Default |
| --- | --- |
| `backend.serviceType` | `LoadBalancer` |
| `backend.servicePort` | `80` |
| `backend.repository.image` | `ghcr.io/cstpeace0191/todo-gemini-agent-workflow` |
| `backend.repository.tag` | `prod` |
| `backend.replicas` | `2` |
| `backend.imagePullPolicy` | `Always` |
| `backend.resources.requests` | `cpu 100m, memory 128Mi` |
| `backend.resources.limits` | `cpu 300m, memory 512Mi` |
| `backend.nodeSelector` | `{}` |
| `backend.serviceAccount` | `""` |
| `postgres.repository.image` | `postgres` |
| `postgres.repository.tag` | `"17"` |
| `postgres.replicas` | `1` |
| `postgres.imagePullPolicy` | `IfNotPresent` |
| `postgres.resources.requests` | `cpu 100m, memory 256Mi` |
| `postgres.resources.limits` | `cpu 500m, memory 1Gi` |
| `postgres.nodeSelector` | `{}` |
| `postgres.serviceAccount` | `""` |
| `postgres.persistence.todo_postgres_data.enabled` | `true` |
| `postgres.persistence.todo_postgres_data.storageClass` | `standard` |
| `postgres.persistence.todo_postgres_data.size` | `1Gi` |
| `postgres.persistence.todo_postgres_data.accessMode` | `[ReadWriteOnce]` |
| `pullSecrets` | `[]` |
