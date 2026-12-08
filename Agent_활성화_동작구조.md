# Backend 동작 구조와 Google ADK 2.x Workflow 처리 흐름

이 문서는 할 일(Todo) 앱 백엔드가 **어떻게 구성되어 있고**, 클라이언트 요청이 **어떤 경로로 처리되어 돌아가는지**를 설명합니다.
특히 AI 기능(자동 분류, 일정 브리핑)이 **Google ADK 2.x 의 그래프 기반 Workflow** 로 어떻게 실행되는지를
클라이언트 호출부터 응답 복귀까지 단계별로 따라갑니다.

| 구분 | 위치 |
| :--- | :--- |
| 백엔드 진입점 | [backend/src/main.py](backend/src/main.py) |
| API 라우트 | [backend/src/routes/items.py](backend/src/routes/items.py), [backend/src/routes/greeting.py](backend/src/routes/greeting.py) |
| 데이터 모델 (Pydantic) | [backend/src/models.py](backend/src/models.py) |
| 영속성 계층 | [backend/src/persistence/](backend/src/persistence/) (`sqlite.py`, `postgres.py`) |
| AI (ADK Workflow) | [backend/src/ai/](backend/src/ai/) (`agent.py`, `classifier.py`, `planner.py`) |
| 클라이언트 (React) | [client/src/components/](client/src/components/) |

---

## 1. Backend 전체 동작 구조

### 1-1. 구성도

```mermaid
flowchart LR
    subgraph Client["클라이언트 (브라우저)"]
        SPA["React SPA<br/>client/src/components"]
    end

    subgraph Edge["진입 경로 (실행 환경별)"]
        Vite["개발: Vite dev server<br/>/api → 127.0.0.1:3000 프록시"]
        Traefik["Docker Compose: Traefik<br/>개발: Host localhost + PathPrefix /api → backend:3000<br/>운영: PathPrefix / → backend:3000 (SPA 포함)"]
        K8s["Kubernetes: Service / Ingress"]
    end

    subgraph Backend["FastAPI 백엔드 (Uvicorn, :3000)"]
        Main["main.py<br/>lifespan: db.init / teardown<br/>CORS 미들웨어"]
        Static["StaticFiles '/'<br/>빌드된 SPA 정적 파일"]
        Greeting["routes/greeting.py<br/>GET /api/greeting"]
        Items["routes/items.py<br/>할 일 CRUD · 일정 · AI API"]
        Models["models.py<br/>Pydantic 요청/응답 검증"]
        Persist["persistence/__init__.py<br/>백엔드 선택"]
        SQLite["sqlite.py<br/>aiosqlite"]
        PG["postgres.py<br/>asyncpg"]
        AI["ai/ 패키지<br/>classify_item · make_briefing"]
    end

    subgraph Data["데이터 저장소"]
        SQLiteDB[("todo.db<br/>SQLite")]
        PGDB[("PostgreSQL 17")]
    end

    subgraph LLM["외부 모델 API"]
        Gemini["Gemini API<br/>(기본, google-genai)"]
        Claude["Anthropic Claude<br/>(선택, LiteLLM 경유)"]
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
    Persist -->|"POSTGRES_HOST 없음"| SQLite
    Persist -->|"POSTGRES_HOST 있음"| PG
    SQLite --> SQLiteDB
    PG --> PGDB
    AI -->|"읽기 전용 도구"| Persist
    AI -->|"AI_MODEL = gemini-*"| Gemini
    AI -->|"AI_MODEL = claude-*"| Claude
```

### 1-2. 구성 요소 설명

| 구성 요소 | 역할 |
| :--- | :--- |
| **main.py** | FastAPI 앱을 만들고, 시작 시 `db.init()` 으로 DB 연결·테이블 생성(마이그레이션 포함), 종료 시 `db.teardown()` 을 호출합니다. CORS 를 허용하고, 라우터를 등록한 뒤 `/` 에 빌드된 React 정적 파일을 마운트합니다. |
| **routes/greeting.py** | `GET /api/greeting?lang=ko` 인사말. DB·AI 를 쓰지 않는 가장 단순한 API 입니다. |
| **routes/items.py** | 할 일 CRUD, 일정 조회, 일괄 삭제, AI 분류·브리핑 API 를 모두 담당합니다. AI 가 필요한 경우 `ai` 패키지를 호출합니다. |
| **models.py** | 요청 본문과 응답을 Pydantic 모델로 검증합니다. 날짜(`YYYY-MM-DD`)·시간(`HH:MM`) 형식 검사, AI 구조화 출력 스키마(`Classification`, `Briefing`)도 여기에 있습니다. DB 와 어떻게 연결되는지는 [7장](#7-modelspy-와-db-연동-구조)에서 설명합니다. |
| **persistence/** | `POSTGRES_HOST`(또는 `POSTGRES_HOST_FILE`) 환경 변수가 있으면 PostgreSQL(`asyncpg`), 없으면 SQLite(`aiosqlite`)를 선택합니다. 두 모듈은 같은 함수 이름(`get_items`, `store_item` …)을 제공하므로 라우트 코드는 어느 DB 인지 몰라도 됩니다. |
| **ai/** | ADK 2.x 그래프 Workflow 로 구현한 AI 기능. 모델·인증 선택과 워크플로 실행은 `agent.py`, 분류 그래프는 `classifier.py`, 브리핑 그래프는 `planner.py` 에 있습니다. |

### 1-3. API 목록과 내부 처리 경로

| 메서드 · 경로 | 호출하는 클라이언트 컴포넌트 | 백엔드 처리 | AI 사용 |
| :--- | :--- | :--- | :---: |
| `GET /api/greeting` | `Greeting.tsx` | 상수 인사말 반환 | – |
| `GET /api/items` | `TodoListCard.tsx`, `SearchPanel.tsx` | `db.get_items(q, category, registered)` | – |
| `POST /api/items` | `AddNewItemForm.tsx` | **분류 워크플로** → `db.store_item()` | ✅ |
| `PUT /api/items/{id}` | `ItemDisplay.tsx`, `ItemEditForm.tsx`, `DueEditor.tsx` | `db.get_item()` → 병합 → `db.update_item()` | – |
| `POST /api/items/{id}/classify` | `ItemDisplay.tsx` | **분류 워크플로** → `db.update_item()` | ✅ |
| `DELETE /api/items/{id}` | `ItemDisplay.tsx`, `SearchPanel.tsx` | `db.remove_item()` | – |
| `POST /api/items/bulk-delete` | `BulkBar.tsx` | 중복 id 제거 → `db.remove_items(ids)` (1~1000개, 삭제된 개수 반환) | – |
| `GET /api/categories` | `SearchPanel.tsx` | `db.get_category_counts(registered)` | – |
| `GET /api/schedule` | `DatePanel.tsx` | `?date=`(기본 서버 오늘): `db.get_schedule()` / `?start=&end=`: `db.get_schedule_range()` | – |
| `GET /api/ai/status` | `TodoListCard.tsx`, `DatePanel.tsx` | `ai.is_enabled()` (모델·키 확인만), `{"enabled": bool}` 반환 | – |
| `POST /api/ai/briefing` | `DatePanel.tsx` | **브리핑 워크플로** | ✅ |

> `GET/POST /items`, `PUT/DELETE /items/{id}`, `GET /greeting` 은 `/api` 없이도 호출되는 하위 호환용 별칭입니다. 같은 함수가 처리하며 API 문서(`/docs`)에는 표시되지 않습니다(`include_in_schema=False`).

### 1-4. 일반 요청의 공통 처리 흐름 (AI 없음)

AI 를 쓰지 않는 요청은 모두 아래와 같은 단순한 경로를 따릅니다. 예시는 할 일 수정(`PUT /api/items/{id}`)입니다.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (React)
    participant F as FastAPI (items.py)
    participant M as models.py (Pydantic)
    participant P as persistence
    participant D as DB (SQLite / PostgreSQL)

    C->>F: PUT /api/items/{id} (JSON)
    F->>M: ItemUpdate 로 본문 검증
    alt 검증 실패 (빈 이름, 잘못된 날짜 등)
        M-->>C: 422 Unprocessable Entity
    end
    F->>P: get_item(id)
    P->>D: SELECT
    D-->>P: row
    alt 항목 없음
        F-->>C: 404 Item not found
    end
    F->>F: None 은 유지, "" 은 삭제 규칙으로 값 병합<br/>(날짜를 지우면 시간도 삭제)
    F->>P: update_item(id, data)
    P->>D: UPDATE
    F->>P: get_item(id)
    P-->>F: 갱신된 항목
    F-->>C: 200 OK, Item JSON
```

---

## 2. Google ADK 2.x Workflow 동작 구조

### 2-1. 핵심 개념

기존 방식에서는 Python 코드가 흐름을 쥐고 ADK Agent 를 함수처럼 호출했습니다. 이 프로젝트는 ADK 2.x 의 **그래프 기반 `Workflow`** 를 사용하므로, 흐름을 **노드와 간선으로 선언**하고 실행·상태 기록은 **ADK 런타임(`Runner`)** 이 맡습니다.

| 개념 | 이 프로젝트에서의 의미 |
| :--- | :--- |
| **노드 (Node)** | 일반 Python 함수(ADK 가 `FunctionNode` 로 감쌈) 또는 `LlmAgent` |
| **간선 (Edge)** | `(START, a, b, c)` 는 순차 연결, `(a, {"plan": b, "empty": c})` 는 노드가 `yield Event(route=...)` 로 고른 간선으로 분기 |
| **node_input** | 앞 노드의 출력. `LlmAgent` 의 `output_schema` 결과는 Pydantic 모델로 파싱되어 다음 노드에 전달 |
| **세션 상태 (ctx.state)** | `run_workflow()` 가 넣어 주는 입력값(`name`, `today`). 함수 노드의 인자는 이름으로 여기서 채워짐 |
| **이벤트 (Event)** | 노드가 끝날 때마다 런타임이 내보내는 결과. `event.output`, `event.node_info.path`, `event.error_code` 등을 담음 |
| **종단 노드** | 나가는 간선이 없는 노드. 이 노드의 출력이 워크플로의 최종 결과 |

### 2-2. 공통 실행기 `run_workflow()` 내부 구조

[agent.py](backend/src/ai/agent.py) 의 `run_workflow()` 는 두 AI 기능이 함께 쓰는 실행기입니다.

```mermaid
flowchart TB
    In["run_workflow(workflow, state)<br/>state 예: name, today"] --> T["terminal_nodes(workflow)<br/>나가는 간선이 없는 노드 이름 계산"]
    T --> S["InMemorySessionService<br/>요청마다 일회용 세션 생성<br/>create_session(state=state)"]
    S --> R["Runner(app_name, node=workflow)"]
    R --> Run["runner.run_async(new_message='start')"]
    Run --> Loop{"이벤트 스트림"}
    Loop -->|"error_code / error_message"| Fail["경고 로그 후 None 반환"]
    Loop -->|"종단 노드의 output"| Keep["result 에 저장"]
    Loop -->|"그 밖의 노드 이벤트"| Loop
    Keep --> Loop
    Loop -->|"스트림 종료"| Out["result 반환"]
    Run -.->|"예외: 네트워크 · 인증 · 스키마 오류"| Fail
    Out --> Close["finally: runner.close()"]
    Fail --> Close
```

설명:

1. **입력은 세션 상태로 전달**합니다. 사용자 메시지(`"start"`)는 실행 신호일 뿐이고, 실제 입력(`name`, `today`)은 세션 상태에 들어가 함수 노드의 인자로 자동 바인딩됩니다.
2. **요청마다 일회용 세션**을 만들어 요청 간에 상태가 섞이거나 메모리에 쌓이지 않습니다.
3. 런타임이 내보내는 이벤트 중 **종단 노드의 `output`** 만 결과로 취합니다.
4. **어떤 오류도 밖으로 던지지 않고 `None`** 을 돌려줍니다. AI 가 실패해도 할 일 저장(CRUD)은 항상 동작해야 하기 때문입니다.
5. 호출한 쪽은 `parse_output(output, Classification | Briefing)` 으로 결과를 다시 검증합니다.

### 2-3. 모델 선택과 인증

```mermaid
flowchart LR
    Start["is_enabled()"] --> Off{"AI_ENABLED=false ?"}
    Off -->|"예"| Disabled["AI 꺼짐"]
    Off -->|"아니오"| Explicit{"AI_MODEL 지정 ?"}
    Explicit -->|"gemini-*"| GAuth{"GOOGLE_API_KEY(_FILE)<br/>또는 Vertex AI ?"}
    Explicit -->|"claude-*"| AAuth{"ANTHROPIC_API_KEY(_FILE) ?"}
    Explicit -->|"없음"| Auto{"Google 인증 있음 ?"}
    Auto -->|"예"| GDefault["gemini-3.8-flash"]
    Auto -->|"아니오"| AAuto{"Anthropic 키 있음 ?"}
    AAuto -->|"예"| CDefault["claude-opus-5-5 (LiteLlm)"]
    AAuto -->|"아니오"| Disabled
    GAuth -->|"예"| GModel["지정한 Gemini 모델"]
    GAuth -->|"아니오"| Disabled
    AAuth -->|"예"| CModel["지정한 Claude 모델 (LiteLlm)"]
    AAuth -->|"아니오"| Disabled
```

AI 가 꺼져 있으면 분류는 건너뛰고(할 일은 분류 없이 저장), 재분류·브리핑 API 는 `503` 을 돌려줍니다.
Kubernetes 에서 AI 를 켜는 절차는 [8장](#8-kuberneteskind-에서-ai-모델-활성화하기)을 참고하세요.

### 2-4. 프로젝트 전체 Workflow 통합도

아래 그림은 이 프로젝트의 **두 워크플로(분류 · 브리핑)를 한 장에** 모은 것입니다. 어떤 클라이언트 호출이 어떤 워크플로를 시작하는지, 두 워크플로가 **같은 실행기(`run_workflow` → ADK `Runner`)** 를 공유한다는 점, 그리고 결과가 DB 저장과 응답으로 이어져 클라이언트로 돌아가는 경로까지 보여 줍니다. 각 워크플로의 상세는 [3장](#3-시나리오-a-할-일-추가--자동-분류-post-apiitems)과 [4장](#4-시나리오-b-ai-일정-브리핑-post-apiaibriefing)에 있습니다.

```mermaid
flowchart TB
    %% ---------------- 클라이언트 → 라우트 ----------------
    subgraph CL["클라이언트 (React)"]
        direction LR
        UAdd["AddNewItemForm.tsx<br/>할 일 추가"]
        UCls["ItemDisplay.tsx<br/>다시 분류"]
        UBrf["DatePanel.tsx<br/>AI 브리핑"]
    end

    subgraph RT["FastAPI 라우트 (routes/items.py)"]
        direction LR
        RAdd["POST /api/items<br/>add_item"]
        RCls["POST /api/items/{id}/classify<br/>classify_existing_item"]
        RBrf["POST /api/ai/briefing<br/>ai_briefing"]
    end

    UAdd --> RAdd
    UCls --> RCls
    UBrf --> RBrf

    %% ---------------- AI 진입점 ----------------
    RAdd --> CI["ai.classify_item(name, today)"]
    RCls --> CI
    RBrf --> MB["ai.make_briefing(today)"]
    CI --> GateC{"is_enabled()"}
    MB --> GateB{"is_enabled()"}
    GateC -->|"AI 꺼짐"| OffC["None: 추가는 분류 없이 저장<br/>재분류는 503"]
    GateB -->|"AI 꺼짐"| OffB["503"]

    %% ---------------- 공통 실행기 + 두 워크플로 ----------------
    subgraph RUN["공통 실행기: agent.run_workflow → ADK Runner (요청마다 일회용 세션)"]
        direction LR

        subgraph WFC["classify_workflow (classifier.py)"]
            direction TB
            SC(("START"))
            BP["build_prompt<br/>함수 노드"]
            CLS["todo_classifier<br/>LlmAgent · 도구 없음<br/>output_schema = Classification"]
            VS["validate_schedule<br/>함수 노드 · 종단"]
            SC --> BP --> CLS -->|"Classification"| VS
        end

        subgraph WFB["briefing_workflow (planner.py)"]
            direction TB
            SB(("START"))
            LS["load_snapshot<br/>함수 노드 · DB 읽기 후 분기"]
            PL["todo_planner<br/>LlmAgent + 읽기 전용 DB 도구 3개<br/>output_schema = Briefing"]
            VF["verify_focus<br/>함수 노드 · 종단<br/>추천 항목 DB 재확인"]
            EB["empty_briefing<br/>함수 노드 · 종단<br/>모델 호출 없음"]
            SB --> LS
            LS -->|"route = plan"| PL
            LS -->|"route = empty"| EB
            PL -->|"Briefing"| VF
        end
    end

    GateC -->|"AI 사용 가능<br/>state = name, today"| SC
    GateB -->|"AI 사용 가능<br/>state = today"| SB

    LLM["모델 API<br/>Gemini (기본) / Claude (LiteLLM)"]
    CLS -->|"모델 호출 1회"| LLM
    PL -->|"모델 호출 · 도구 호출 루프"| LLM

    %% ---------------- 결과 처리 → 응답 ----------------
    VS -->|"종단 출력"| PC["parse_output → Classification<br/>(실패 시 None)"]
    VF -->|"종단 출력"| PB["parse_output → Briefing<br/>(실패 시 None)"]
    EB -->|"종단 출력"| PB

    PC --> SaveAdd["add_item<br/>사용자 지정 일정 우선 병합<br/>store_item → INSERT"]
    PC --> SaveCls["classify_existing_item<br/>update_item → UPDATE<br/>(None 이면 502)"]
    PB --> RespB["ai_briefing<br/>저장 없이 반환<br/>(None 이면 502)"]
    SaveAdd -->|"쓰기"| DB[("DB<br/>SQLite / PostgreSQL")]
    SaveCls -->|"쓰기"| DB

    SaveAdd --> Resp(["클라이언트로 JSON 응답<br/>200 Item / 200 Briefing"])
    SaveCls --> Resp
    RespB --> Resp

    %% ---------------- 스타일 ----------------
    classDef llm fill:#1E2761,color:#FFFFFF,stroke:#1E2761
    classDef fn fill:#E8ECF7,color:#000000,stroke:#3B5BA9
    classDef term fill:#FFFFFF,color:#000000,stroke:#C2410C,stroke-width:2px
    classDef ext fill:#F1F3F5,color:#000000,stroke:#6B7280
    class CLS,PL llm
    class BP,LS fn
    class VS,VF,EB term
    class LLM,DB,Resp ext
```

읽는 법:

| 표시 | 의미 |
| :--- | :--- |
| 진한 남색 노드 | `LlmAgent` 노드: 외부 모델 API 를 호출하는 유일한 지점 |
| 연한 파란 노드 | 일반 함수 노드 (ADK 가 `FunctionNode` 로 감쌈) |
| 주황 테두리 노드 | 종단 노드: 이 노드의 출력이 워크플로의 최종 결과 |
| 실선 화살표 | 실행 순서 · 데이터 전달 (앞 노드의 출력이 다음 노드의 `node_input`) |
| 원통 (DB) | 결과 저장. 워크플로 안의 DB 접근은 모두 **읽기**이며 노드 설명에 표시 |

두 워크플로 비교:

| 항목 | 분류 워크플로 `classify_workflow` | 브리핑 워크플로 `briefing_workflow` |
| :--- | :--- | :--- |
| 시작하는 API | `POST /api/items`, `POST /api/items/{id}/classify` | `POST /api/ai/briefing` |
| 세션 상태 입력 | `name`, `today` | `today` |
| 노드 | `build_prompt` → `todo_classifier` → `validate_schedule` | `load_snapshot` → (`todo_planner` → `verify_focus`) 또는 `empty_briefing` |
| 그래프 모양 | 일직선 (분기 없음) | `Event(route=...)` 로 `plan` / `empty` 분기 |
| 모델 호출 | 항상 1회 | `plan` 경로에서만, 도구 호출 수에 따라 여러 번 · `empty` 경로는 0회 |
| 도구 | 없음 | 읽기 전용 3개 (`get_schedule`, `search_items`, `get_category_counts`) |
| DB 접근 | 워크플로 안에서는 없음. 결과를 받은 **라우트가 저장** | 워크플로 안에서 **읽기만** (스냅샷 · 도구 · 추천 검증) |
| 종단 노드 | `validate_schedule` | `verify_focus`, `empty_briefing` (실행된 쪽 하나) |
| 결과의 쓰임 | `Item` 의 `category` · `priority` · 일정으로 저장 | 저장하지 않고 응답으로만 반환 |

공통점: 두 워크플로 모두 **`run_workflow()` 가 요청마다 일회용 세션을 만들어 ADK `Runner` 로 실행**하고, 종단 노드의 출력을 `parse_output()` 으로 다시 검증합니다. 어느 단계에서 실패하든 예외 대신 `None` 이 돌아오므로, 라우트가 상황에 맞게 "분류 없이 저장" 또는 `502` 로 처리합니다.

---

## 3. 시나리오 A: 할 일 추가 + 자동 분류 (`POST /api/items`)

### 3-1. 분류 워크플로 그래프

[classifier.py](backend/src/ai/classifier.py) 의 `build_workflow()` 가 만드는 그래프입니다.

```mermaid
flowchart LR
    START(("START")) --> BP["build_prompt<br/>(함수 노드)<br/>인자 name, today ← 세션 상태"]
    BP -->|"문자열 메시지<br/>오늘 날짜 + todo 태그"| CL["todo_classifier<br/>(LlmAgent 노드)<br/>tools 없음, temperature 0<br/>output_schema = Classification"]
    CL -->|"Classification 모델"| VS["validate_schedule<br/>(함수 노드, 종단)<br/>날짜 · 시간 형식 검증"]
    VS --> OUT(["워크플로 결과<br/>category, priority,<br/>due_date, due_time"])
```

| 노드 | 입력 | 처리 | 출력 |
| :--- | :--- | :--- | :--- |
| `build_prompt` | 세션 상태의 `name`, `today` | `오늘 날짜: …` 와 `<todo>…</todo>` 로 메시지 구성 (태그 안 내용은 데이터로만 취급하도록 시스템 프롬프트에 명시) | 문자열 |
| `todo_classifier` | 앞 노드의 문자열 (사용자 메시지가 됨) | 모델이 카테고리·우선순위·일정을 JSON 으로 응답, ADK 가 `Classification` 으로 파싱 | `Classification` |
| `validate_schedule` | `Classification` | 존재하지 않는 날짜·형식 오류는 버리고, 날짜가 없으면 시간도 버림 | `Classification` (최종 결과) |

### 3-2. 클라이언트 호출부터 응답까지

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant C as Client<br/>AddNewItemForm.tsx
    participant F as FastAPI<br/>items.add_item
    participant CI as ai.classify_item
    participant RW as agent.run_workflow
    participant RT as ADK Runner<br/>(Workflow 런타임)
    participant BP as build_prompt
    participant LA as todo_classifier<br/>(LlmAgent)
    participant G as Gemini API
    participant VS as validate_schedule
    participant P as persistence
    participant D as DB

    U->>C: "내일 오전 9시까지 보고서" 입력
    C->>F: POST /api/items<br/>name, today, (due_date, due_time)
    F->>F: ItemCreate 검증 (실패 시 422)
    F->>CI: classify_item(name, today)
    CI->>CI: is_enabled() 확인

    alt AI 꺼짐 (키 없음 · AI_ENABLED=false)
        CI-->>F: None
    else AI 사용 가능
        CI->>CI: build_workflow()<br/>LlmAgent 노드 생성 + 그래프 구성
        CI->>RW: run_workflow(workflow, name, today)
        RW->>RT: 일회용 세션(state) 생성 후 run_async
        RT->>BP: 실행 (name, today ← 세션 상태)
        BP-->>RT: Event output = 프롬프트 문자열
        RT->>LA: 실행 (node_input = 프롬프트)
        LA->>G: generateContent (시스템 프롬프트 + 메시지)
        G-->>LA: JSON 응답
        LA-->>RT: Event output = Classification
        RT->>VS: 실행 (node_input = Classification)
        VS-->>RT: Event output = 검증된 Classification
        RT-->>RW: 이벤트 스트림 종료
        RW-->>CI: 종단 노드 출력 (dict)
        CI->>CI: parse_output → Classification
        CI-->>F: Classification
        Note over RW,G: 모델 오류 · 스키마 불일치 · 네트워크 오류가 나면<br/>run_workflow 가 None 을 반환 (예외 전파 없음)
    end

    F->>F: 사용자가 지정한 일정이 있으면 우선,<br/>없으면 AI 가 추출한 일정 사용
    F->>P: store_item(new_item)
    P->>D: INSERT
    F-->>C: 200 OK, Item JSON<br/>category, priority, due_date, due_time
    C->>U: 목록에 새 항목 표시 (분류 태그 · 일정 포함)
```

단계별 설명:

1. **클라이언트**는 입력한 문장과 함께 브라우저 기준 오늘 날짜(`today`)를 보냅니다. AI 가 "내일", "토요일" 같은 표현을 실제 날짜로 바꾸는 기준이 됩니다.
2. **라우트**는 `ItemCreate` 로 본문을 검증한 뒤 `ai.classify_item()` 을 호출합니다.
3. **분류 함수**는 AI 사용 가능 여부를 확인하고, 그래프를 구성해 `run_workflow()` 에 넘깁니다.
4. **ADK 런타임**이 간선 순서대로 세 노드를 실행합니다. 노드가 끝날 때마다 이벤트가 나오고, 앞 노드의 출력이 다음 노드의 입력이 됩니다.
5. **LlmAgent 노드**만 외부 모델(Gemini)을 호출합니다. 나머지 두 노드는 일반 Python 함수입니다.
6. **결과 복귀**: 종단 노드(`validate_schedule`)의 출력이 `run_workflow()` → `classify_item()` → 라우트로 돌아옵니다.
7. **저장 후 응답**: 라우트가 분류 결과와 사용자 지정 일정을 합쳐 DB 에 저장하고, 저장된 항목을 JSON 으로 돌려줍니다. AI 가 실패했다면 `category`, `priority` 가 `null` 인 채로 저장됩니다.

### 3-3. 기존 항목 재분류 (`POST /api/items/{id}/classify`)

같은 분류 워크플로를 사용하지만, 실패를 클라이언트에 알린다는 점이 다릅니다.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client<br/>ItemDisplay.tsx
    participant F as FastAPI<br/>classify_existing_item
    participant P as persistence
    participant CI as ai.classify_item<br/>(분류 워크플로)

    C->>F: POST /api/items/{id}/classify?today=YYYY-MM-DD
    F->>P: get_item(id)
    alt 항목 없음
        F-->>C: 404 Item not found
    else AI 꺼짐
        F-->>C: 503 AI classification is disabled
    else
        F->>CI: classify_item(name, today)
        alt 워크플로 실패 (None)
            F-->>C: 502 AI classification failed
        else 성공
            F->>F: 새 일정을 찾았을 때만 일정 갱신,<br/>못 찾으면 기존 일정 유지
            F->>P: update_item(id, data)
            F->>P: get_item(id)
            F-->>C: 200 OK, 갱신된 Item
        end
    end
```

---

## 4. 시나리오 B: AI 일정 브리핑 (`POST /api/ai/briefing`)

### 4-1. 브리핑 워크플로 그래프 (조건 분기 포함)

[planner.py](backend/src/ai/planner.py) 의 `build_workflow()` 가 만드는 그래프입니다.

```mermaid
flowchart LR
    START(("START")) --> LS["load_snapshot<br/>(함수 노드)<br/>인자 today ← 세션 상태<br/>DB 에서 오늘 일정 · 미완료 항목 확인"]
    LS -->|"route = plan<br/>브리핑할 일 있음"| PL["todo_planner<br/>(LlmAgent 노드)<br/>읽기 전용 함수 도구 3개<br/>output_schema = Briefing"]
    LS -->|"route = empty<br/>일정 · 남은 일 없음"| EB["empty_briefing<br/>(함수 노드, 종단)<br/>모델 호출 없음"]
    PL -->|"Briefing 모델"| VF["verify_focus<br/>(함수 노드, 종단)<br/>추천 항목 DB 재확인"]
    VF --> OUT(["워크플로 결과<br/>summary, focus,<br/>warnings, tips"])
    EB --> OUT

    subgraph Tools["todo_planner 가 고르는 도구 (FunctionTool)"]
        T1["get_schedule(date)"]
        T2["search_items(query)"]
        T3["get_category_counts()"]
    end
    PL -.->|"필요할 때 호출"| Tools
```

| 노드 | 처리 |
| :--- | :--- |
| `load_snapshot` | DB 에서 오늘 일정과 미완료 항목을 조회합니다. 둘 다 없으면 `Event(route="empty")`, 있으면 오늘 일정 수·기한 초과 수 등을 담은 메시지와 함께 `Event(route="plan")` 을 내보냅니다. |
| `todo_planner` | 시스템 프롬프트의 절차대로 도구를 골라 DB 를 더 조회한 뒤, 오늘 먼저 할 일(`focus`)·주의사항(`warnings`)·조언(`tips`)을 `Briefing` 으로 돌려줍니다. 도구는 모두 읽기 전용입니다. |
| `verify_focus` | 모델이 추천한 항목 id 를 DB 로 다시 확인해 **없는 항목(환각)·완료한 항목·중복을 제거**하고, 이름은 DB 의 실제 값으로 바꿉니다. 최대 5개. |
| `empty_briefing` | 브리핑할 일이 없을 때의 고정 결과를 돌려줍니다. **모델을 호출하지 않으므로** 비용과 지연이 없습니다. |

### 4-2. 클라이언트 호출부터 응답까지

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant C as Client<br/>DatePanel.tsx
    participant F as FastAPI<br/>items.ai_briefing
    participant MB as ai.make_briefing
    participant RW as agent.run_workflow
    participant RT as ADK Runner
    participant LS as load_snapshot
    participant PL as todo_planner<br/>(LlmAgent + 도구)
    participant G as Gemini API
    participant VF as verify_focus
    participant EB as empty_briefing
    participant P as persistence / DB

    U->>C: "AI 브리핑" 버튼 클릭
    C->>F: POST /api/ai/briefing, today
    F->>F: BriefingRequest 검증
    alt AI 꺼짐
        F-->>C: 503 AI is disabled
    end
    F->>MB: make_briefing(today)
    MB->>RW: run_workflow(workflow, today)
    RW->>RT: 일회용 세션(state) 생성 후 run_async
    RT->>LS: 실행 (today ← 세션 상태)
    LS->>P: get_schedule(today), get_items()
    P-->>LS: 일정 · 항목 목록

    alt 브리핑할 일 없음
        LS-->>RT: Event route = empty
        RT->>EB: 실행
        EB-->>RT: Event output = 고정 Briefing
    else 브리핑할 일 있음
        LS-->>RT: Event route = plan, output = 상황 요약 메시지
        RT->>PL: 실행 (node_input = 상황 요약 메시지)
        loop 모델이 필요한 만큼 도구 호출
            PL->>G: generateContent (도구 명세 포함)
            G-->>PL: function_call (예: get_schedule)
            PL->>P: 도구 실행 (읽기 전용 조회)
            P-->>PL: 조회 결과 (function_response)
        end
        PL->>G: generateContent (도구 결과 포함)
        G-->>PL: 최종 JSON 응답
        PL-->>RT: Event output = Briefing
        RT->>VF: 실행 (node_input = Briefing)
        VF->>P: get_item(id) 로 추천 항목 재확인
        VF-->>RT: Event output = 검증된 Briefing
    end

    RT-->>RW: 이벤트 스트림 종료
    RW-->>MB: 종단 노드 출력
    MB->>MB: parse_output → Briefing
    alt 실패 (None)
        MB-->>F: None
        F-->>C: 502 AI briefing failed
    else 성공
        MB-->>F: Briefing
        F-->>C: 200 OK, Briefing JSON
        C->>U: 요약 · 우선 처리 항목 · 주의사항 · 조언 표시
    end
```

단계별 설명:

1. **클라이언트**가 오늘 날짜와 함께 브리핑을 요청합니다.
2. **라우트**는 AI 사용 가능 여부를 먼저 확인하고(`503`), `make_briefing()` 을 호출합니다.
3. **`load_snapshot` 이 분기를 결정**합니다. 이 판단은 모델이 아니라 Python 코드(DB 조회 결과)로 내립니다.
4. **`plan` 경로**에서는 `todo_planner` 가 ADK 의 도구 호출 루프(모델 → 도구 실행 → 결과를 모델에 다시 전달)를 거쳐 브리핑을 만듭니다. 이 루프는 LlmAgent 노드 내부에서 ADK 가 처리합니다.
5. **`verify_focus`** 가 모델 출력을 DB 기준으로 한 번 더 검증한 뒤 결과를 확정합니다.
6. **결과 복귀**: 두 종단 노드 중 실제로 실행된 쪽의 출력이 `run_workflow()` → `make_briefing()` → 라우트를 거쳐 JSON 으로 클라이언트에 돌아갑니다.

---

## 5. 오류 처리와 응답 코드 정리

| 상황 | 할 일 추가 `POST /api/items` | 재분류 `POST /api/items/{id}/classify` | 브리핑 `POST /api/ai/briefing` |
| :--- | :--- | :--- | :--- |
| 요청 형식 오류 | `422` | `422` | `422` |
| 항목 없음 | – | `404` | – |
| AI 꺼짐 (키 없음, `AI_ENABLED=false`) | `200`, 분류 없이 저장 | `503` | `503` |
| 모델 · 네트워크 · 인증 오류 | `200`, 분류 없이 저장 | `502` | `502` |
| 모델 응답이 스키마와 불일치 | `200`, 분류 없이 저장 | `502` | `502` |
| 정상 | `200`, 분류 포함 저장 | `200` | `200` |

원칙: **AI 는 부가 기능**입니다. 할 일 저장(CRUD)은 AI 상태와 무관하게 항상 동작하고, AI 자체를 요청한 API(재분류·브리핑)만 실패를 상태 코드로 알립니다.

---

## 6. 기존 방식과 비교: 무엇이 달라졌나

| 항목 | 이전 (코드가 Agent 호출) | 현재 (ADK 2.x Workflow) |
| :--- | :--- | :--- |
| 흐름 제어 | `run_structured()` 안의 Python 코드 | `Workflow(edges=[...])` 그래프, ADK 런타임이 실행 |
| 입력 전달 | 프롬프트 문자열을 직접 조립해 전달 | 세션 상태 → 함수 노드 인자 자동 바인딩 |
| 결과 검증 | 최종 텍스트를 직접 JSON 파싱 | `output_schema` 결과가 Pydantic 모델로 다음 노드에 전달 |
| 분기 | `if` 문 | `Event(route=...)` + 라우팅 간선 (브리핑의 `plan` / `empty`) |
| 후처리 | 호출 함수 안에 섞여 있음 | 별도 노드 (`validate_schedule`, `verify_focus`) |
| 테스트 | `Runner` 를 mock 으로 대체 | 실제 ADK 런타임으로 그래프 실행, 모델만 `FakeLlm` 으로 대체 |

---

## 7. `models.py` 와 DB 연동 구조

### 7-1. 핵심: ORM 없이 "검증은 Pydantic, 저장은 SQL"

[models.py](backend/src/models.py) 의 클래스들은 SQLAlchemy 같은 **ORM 모델이 아닙니다**. DB 테이블을 직접 알지 못하고, 오직 **API 경계에서 데이터를 검증하고 직렬화**하는 역할만 합니다.
실제 DB 와의 연결은 세 계층이 나눠 맡습니다.

| 계층 | 파일 | 다루는 데이터 형태 | 역할 |
| :--- | :--- | :--- | :--- |
| **API 경계** | `models.py` | Pydantic 모델 | 요청 JSON 검증(`ItemCreate`, `ItemUpdate` …), 응답 JSON 형태 보장(`Item`, `CategoryCount` …) |
| **라우트** | `routes/items.py` | Pydantic 모델 → `dict` | 검증된 모델에서 값을 꺼내 `dict` 를 조립 (id 생성, 기존 값 병합, AI 분류 결과 합치기) |
| **영속성** | `persistence/sqlite.py`, `postgres.py` | `dict` ↔ SQL 행 | `dict` 를 파라미터 바인딩 SQL 로 저장, 조회한 행을 `_row_to_item()` 으로 다시 `dict` 로 변환 |

즉 **`models.py` 와 DB 사이에는 항상 `dict` 가 있습니다.** 영속성 계층은 Pydantic 을 import 하지 않으므로, 모델을 바꿔도 DB 코드에 바로 영향이 가지 않고 반대도 마찬가지입니다. 그 대신 **두 쪽의 필드 이름과 형식을 사람이 맞춰 두어야** 합니다(7-3 의 매핑표).

```mermaid
flowchart LR
    subgraph In["쓰기 방향 (요청 → DB)"]
        J1["요청 JSON"] --> V["ItemCreate / ItemUpdate<br/>models.py<br/>형식 · 길이 · 날짜 검증"]
        V -->|"검증 실패"| E422["422 응답"]
        V --> R1["routes/items.py<br/>dict 조립<br/>uuid · 병합 · AI 결과"]
        R1 --> W["store_item / update_item<br/>persistence<br/>bool → 0/1, 파라미터 바인딩"]
        W --> T[("todo_items 테이블")]
    end

    subgraph Out["읽기 방향 (DB → 응답)"]
        T2[("todo_items 테이블")] --> Q["SELECT id, name, completed,<br/>category, priority, registered,<br/>due_date, due_time"]
        Q --> RI["_row_to_item(row)<br/>0/1 → bool, dict 생성"]
        RI --> R2["routes/items.py<br/>dict 그대로 반환"]
        R2 --> RM["response_model = Item<br/>models.py<br/>응답 직렬화 · 검증"]
        RM --> J2["응답 JSON"]
    end
```

### 7-2. 쓰기와 읽기의 처리 순서

할 일 추가(`POST /api/items`)와 목록 조회(`GET /api/items`)를 예로 들면, 각 계층이 데이터를 아래 순서로 넘깁니다.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant FA as FastAPI
    participant M as models.py
    participant R as routes/items.py
    participant P as persistence
    participant D as todo_items

    Note over C,D: 쓰기 — POST /api/items
    C->>FA: JSON name, today, due_date, due_time
    FA->>M: ItemCreate(**json)
    M-->>FA: 검증된 ItemCreate (실패 시 422)
    FA->>R: add_item(payload)
    R->>R: new_item dict 조립<br/>id = uuid4, completed = False,<br/>registered = False, category · priority = AI 결과
    R->>P: store_item(new_item)
    P->>D: INSERT ... VALUES (?, ?, ...)<br/>completed · registered 는 0/1
    R-->>FA: new_item dict
    FA->>M: response_model Item 으로 직렬화
    FA-->>C: 200 OK, Item JSON

    Note over C,D: 읽기 — GET /api/items?q=보고서
    C->>FA: GET /api/items?q=보고서
    FA->>M: 쿼리 파라미터 검증<br/>category 는 Category Literal
    FA->>R: get_items(q, category, registered)
    R->>P: get_items(q, category, registered)
    P->>D: SELECT ... WHERE name LIKE ? ESCAPE ...<br/>(PostgreSQL 은 name ILIKE $1 ESCAPE ...)
    D-->>P: 행 목록
    P->>P: _row_to_item(row) 로 dict 변환
    P-->>R: list of dict
    R-->>FA: list of dict
    FA->>M: response_model List[Item] 으로 검증 · 직렬화
    FA-->>C: 200 OK, Item JSON 배열
```

### 7-3. `Item` 필드와 `todo_items` 컬럼 매핑

| `Item` 필드 | Pydantic 타입 · 제약 (`models.py`) | SQLite 컬럼 | PostgreSQL 컬럼 | 변환 |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `str` (라우트에서 `uuid4()` 생성) | `VARCHAR(36)` | `VARCHAR(36) PRIMARY KEY` | 그대로 |
| `name` | `str`. 생성 시 1자 이상, 수정 시 1~255자 · 앞뒤 공백 제거 | `VARCHAR(255)` | `VARCHAR(255)` | 그대로 |
| `completed` | `bool` | `BOOLEAN` (실제 저장값 0/1) | `BOOLEAN` | 저장 시 `1 if … else 0`, 조회 시 `bool(row[...])` |
| `category` | `Literal["study", "work", "personal"]` 또는 `None` | `VARCHAR(20)` | `VARCHAR(20)` | 그대로 |
| `priority` | `Literal["high", "medium", "low"]` 또는 `None` | `VARCHAR(10)` | `VARCHAR(10)` | 그대로 |
| `registered` | `bool` (기본 `False`) | `BOOLEAN DEFAULT 0` | `BOOLEAN NOT NULL DEFAULT FALSE` | `completed` 와 같음 |
| `due_date` | `str` `YYYY-MM-DD` (실제 존재하는 날짜) 또는 `None` | `VARCHAR(10)` | `VARCHAR(10)` | 그대로 (문자열) |
| `due_time` | `str` `HH:MM` 24시간 또는 `None` | `VARCHAR(5)` | `VARCHAR(5)` | 그대로 (문자열) |

포인트:

- **날짜 · 시간을 문자열로 저장**합니다. `YYYY-MM-DD` 와 `HH:MM` 은 사전순 비교가 곧 시간순 비교이므로, `due_date < ?`(기한 초과), `due_date BETWEEN`(기간 조회), `ORDER BY due_date, COALESCE(due_time, '99:99')`(시간 없는 일정은 그날 맨 뒤) 같은 SQL 이 그대로 동작합니다. 그래서 `models.py` 의 `valid_date()` · `valid_time()` 이 **형식을 엄격하게 지키는 것**이 DB 정렬·조회의 정확성과 직결됩니다.
- **불리언 차이 흡수**: SQLite 에는 진짜 불리언 타입이 없어 0/1 로 저장됩니다. 영속성 계층이 저장 시 0/1 로, 조회 시 `bool()` 로 바꿔 주므로 `Item` 은 두 DB 에서 같은 모습이 됩니다.
- **`category` · `priority` 의 허용 값은 DB 가 아니라 Pydantic 이 지킵니다.** DB 컬럼은 단순 `VARCHAR` 라서 제약이 없고, 허용 값 검사는 `Literal` 타입(요청 시)과 `response_model=Item`(응답 시)이 맡습니다.

### 7-4. 모델별 DB 연동 여부

| 모델 | 쓰이는 곳 | DB 와의 관계 |
| :--- | :--- | :--- |
| `ItemCreate` | `POST /api/items` 요청 본문 | 직접 저장되지 않음. 라우트가 `name`, `due_date`, `due_time` 을 꺼내 `dict` 를 만들고, `today` 는 AI 에만 쓰고 저장하지 않음 |
| `ItemUpdate` | `PUT /api/items/{id}` 요청 본문 | `None` = 기존 값 유지, `""` = 일정 삭제, 값 = 변경. 라우트가 DB 의 기존 행과 병합한 **전체 행**을 `update_item()` 에 넘김 |
| `Item` | 대부분의 할 일 API 의 `response_model` | `_row_to_item()` 이 만드는 `dict` 와 **필드가 1:1 로 같음**. 응답 직전에 FastAPI 가 이 모델로 검증 · 직렬화 |
| `CategoryCount` | `GET /api/categories` 응답 | `SELECT category, COUNT(*) … GROUP BY category` 결과 |
| `BulkDelete` / `BulkDeleteResult` | `POST /api/items/bulk-delete` | id 목록(1~1000개)을 받아 `DELETE … WHERE id IN (…)`, 실제 삭제 개수를 돌려줌 |
| `Classification` | 분류 워크플로의 `output_schema` | 저장되지 않음. 라우트가 `category`, `priority`, `due_date`, `due_time` 을 `Item` 용 `dict` 에 옮겨 담음 |
| `BriefingRequest` / `Briefing` / `FocusItem` | 브리핑 API | 저장되지 않음. 브리핑은 DB 를 **읽기만** 해서 만들고(도구 · `load_snapshot` · `verify_focus`), 결과는 응답으로만 돌려줌 |
| `GreetingResponse` | `GET /api/greeting` | DB 와 무관 |

### 7-5. 스키마 생성 · 마이그레이션과 연결 방식

DB 스키마는 별도 마이그레이션 도구 없이 **앱 시작 시(`main.py` 의 `lifespan` → `db.init()`) 코드로 맞춥니다.**

```mermaid
flowchart TB
    Start["FastAPI 시작<br/>lifespan → db.init()"] --> Sel{"POSTGRES_HOST<br/>또는 POSTGRES_HOST_FILE ?"}
    Sel -->|"없음"| S1["SQLite: aiosqlite.connect<br/>SQLITE_DB_LOCATION<br/>기본 /etc/todos/todo.db"]
    Sel -->|"있음"| P1["PostgreSQL: asyncpg.create_pool<br/>접속 정보는 환경 변수<br/>또는 *_FILE (Secret 마운트)<br/>DB 가 뜰 때까지 1초 간격 최대 30회 재시도"]
    S1 --> C1["CREATE TABLE IF NOT EXISTS todo_items"]
    P1 --> C2["CREATE TABLE IF NOT EXISTS todo_items<br/>id 는 PRIMARY KEY"]
    C1 --> M1["PRAGMA table_info 로 기존 컬럼 확인<br/>없는 컬럼만 ALTER TABLE ADD COLUMN"]
    C2 --> M2["ALTER TABLE ADD COLUMN IF NOT EXISTS"]
    M2 --> IX["CREATE EXTENSION IF NOT EXISTS pg_trgm<br/>+ GIN 인덱스 idx_todo_items_name_trgm<br/>(권한이 없으면 건너뜀, 검색은 그대로 동작)"]
    M1 --> Ready["요청 처리 준비 완료"]
    IX --> Ready
```

- **자동 마이그레이션**: 예전 버전 스키마(`id`, `name`, `completed` 만 있던 테이블)로 만든 DB 라도, 시작할 때 `category`, `priority`, `registered`, `due_date`, `due_time` 컬럼을 자동으로 추가합니다(`_NEW_COLUMNS`). 그래서 `models.py` 에 필드를 추가할 때는 **영속성 계층의 `CREATE TABLE`, `_NEW_COLUMNS`, `COLUMNS`, `_row_to_item()`, INSERT · UPDATE 문을 함께 고쳐야** 합니다.
- **연결 방식**: SQLite 는 프로세스 하나에 연결 하나, PostgreSQL 은 커넥션 풀(`asyncpg`)을 씁니다. 둘 다 비동기라 FastAPI 의 `async` 라우트를 막지 않습니다.
- **SQL 인젝션 방지**: 값은 모두 파라미터로 바인딩합니다(SQLite `?`, PostgreSQL `$1, $2 …`). 검색어는 `LIKE` 와일드카드(`%`, `_`)를 이스케이프한 뒤 바인딩합니다.
- **검색 방식 차이**: SQLite 는 `LIKE`(ASCII 대소문자 무시), PostgreSQL 은 `ILIKE` 를 쓰며 `pg_trgm` 인덱스로 `'%검색어%'` 검색을 가속합니다.
- **일괄 삭제 방식 차이**: SQLite 는 바인딩 변수 제한(999)을 넘지 않도록 500개씩 나눠 `DELETE … WHERE id IN (…)` 을 실행하고, PostgreSQL 은 `DELETE … WHERE id = ANY($1::text[])` 한 번으로 처리합니다.
- **Kubernetes 포트 변수 대응**: 쿠버네티스 Service Link 때문에 `POSTGRES_PORT` 에 `tcp://10.96.x.x:5432` 같은 값이 들어와도, `postgres.py` 가 마지막 `:` 뒤의 숫자만 포트로 쓰고 숫자가 아니면 `POSTGRES_SERVICE_PORT` 또는 `5432` 로 대체합니다.

### 7-6. 알아 둘 점

| 항목 | 내용 |
| :--- | :--- |
| 이름 길이 검사 차이 | `ItemUpdate.name` 은 255자 제한이 있지만 **`ItemCreate.name` 에는 최대 길이 제한이 없습니다.** 255자를 넘는 이름으로 추가하면 SQLite 는 그대로 저장하고(길이를 강제하지 않음), PostgreSQL 은 `VARCHAR(255)` 위반으로 오류가 나 `500` 이 됩니다. 일관성을 원하면 `ItemCreate.name` 에도 `max_length=255` 를 두는 것이 좋습니다. |
| 기본 키 차이 | PostgreSQL 은 `id` 가 `PRIMARY KEY` 지만 SQLite 테이블에는 기본 키가 없습니다. id 는 라우트가 `uuid4()` 로 만들어 중복될 일이 사실상 없지만, DB 차원의 보장은 PostgreSQL 에만 있습니다. |
| 응답 시점 검증 | DB 에 허용되지 않은 `category` 값이 (직접 SQL 등으로) 들어가 있으면, 조회 시 `response_model=Item` 검증에 걸려 `500` 이 됩니다. 앱을 거쳐 저장된 데이터에서는 일어나지 않습니다. |

---

## 8. Kubernetes(kind) 에서 AI 모델 활성화하기

백엔드 Deployment 는 `todo-ai-secret` 이라는 Secret 에서 `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, `AI_MODEL` 을 읽습니다. 모두 `optional: true` 이므로 **Secret 이 없어도 Pod 는 정상으로 뜨고, AI 기능만 꺼진 일반 Todo 앱**으로 동작합니다. Pod 가 `Running` 이고 화면이 열린다고 AI 가 연결된 것은 아닙니다.

```mermaid
flowchart LR
    S["Secret<br/>todo-ai-secret"] -->|"secretKeyRef (optional)"| E["backend 환경 변수"]
    E -->|"Pod 시작 시 읽음"| C{"is_enabled()"}
    C -->|"모델에 맞는 키 있음"| On["enabled: true"]
    C -->|"키 없음"| Off["enabled: false"]
```

### 8-1. 현재 상태 확인

포트포워딩을 켠 상태에서 **다른 터미널**로 확인합니다. (Windows PowerShell 에서는 `curl` 대신 `curl.exe` 를 씁니다.)

```bash
kubectl port-forward svc/todo-backend-cip 8080:80
```

```bash
curl http://localhost:8080/api/ai/status
kubectl get secret todo-ai-secret
```

| 결과 | 의미 |
| :--- | :--- |
| `{"enabled":false}`, Secret `NotFound` | 키가 설정되지 않아 AI 가 꺼져 있음 → 8-2 진행 |
| `{"enabled":false}`, Secret 있음 | Pod 를 재시작하지 않았거나, `AI_MODEL` 과 키 종류가 맞지 않음 |
| `{"enabled":true}` | 키가 설정됨 → 8-4 로 실제 호출 확인 |

### 8-2. Secret 생성

`<...>` 부분을 본인의 API 키로 바꿉니다. 둘 중 하나를 선택합니다.

**Gemini 사용 (기본)**

```bash
kubectl create secret generic todo-ai-secret --from-literal=GOOGLE_API_KEY="<Gemini API 키>"
```

**Claude 사용**

```bash
kubectl create secret generic todo-ai-secret --from-literal=ANTHROPIC_API_KEY="<Anthropic API 키>" --from-literal=AI_MODEL=claude-opus-5-5
```

- Secret 이 이미 있으면 `kubectl delete secret todo-ai-secret` 후 다시 만듭니다.
- `AI_MODEL` 을 지정할 때는 모델 이름의 철자를 확인하세요. 모델 계열(`gemini-*` / `claude-*`)에 맞는 키가 있어야 켜집니다.
- API 키는 Git 에 커밋하는 YAML · 문서나 채팅창에 붙여넣지 않습니다.

### 8-3. 백엔드 재시작

환경 변수는 Pod 가 시작할 때만 읽으므로, Secret 을 만들거나 바꾼 뒤에는 재시작해야 합니다.

```bash
kubectl rollout restart deploy/todo-backend
kubectl rollout status deploy/todo-backend
```

재시작하면 기존 포트포워딩이 끊길 수 있으니 `Ctrl+C` 후 다시 실행합니다.

### 8-4. 동작 확인

1. `curl http://localhost:8080/api/ai/status` 결과가 `{"enabled":true}` 인지 확인합니다.
2. 브라우저(`http://localhost:8080`)에서 "내일 오전 9시까지 보고서" 같은 할 일을 추가해 **분류 태그와 일정이 붙는지** 확인합니다.

`enabled: true` 는 **키가 설정되었다는 뜻일 뿐, 키가 유효하거나 모델 호출이 성공한다는 뜻은 아닙니다.** 호출에 실패해도 할 일은 분류 없이 저장되므로([5장](#5-오류-처리와-응답-코드-정리)), 분류가 붙지 않으면 로그를 확인합니다.

```bash
kubectl logs -l app=todo-backend -c backend --tail=50 --prefix
```
