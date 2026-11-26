# Getting Started Todo App - FastAPI Backend

FastAPI 및 Uvicorn 기반의 비동기(Async) Python Todo App 백엔드 서버입니다.  
SQLite 및 PostgreSQL 데이터베이스와 비동기로 연동하고, Google ADK 2.x 그래프 Workflow 로 할 일 자동 분류와 일정 브리핑을 제공합니다.
개발 환경에서는 React 프론트엔드(`client`)와 별도 컨테이너로 실행되어 Traefik 프록시 뒤에서 `/api` 요청을 받고,
운영 이미지에서는 빌드된 React 정적 파일(`src/static`)까지 함께 서빙합니다.

> 요청 처리 흐름과 AI Workflow 의 상세 구조는 [Agent_Workflow-KR.md](../Agent_Workflow-KR.md) 를 참고하세요.

---

## 🛠️ 기술 스택 (Tech Stack)

- **언어 및 런타임**: Python 3.14+ (`pyproject.toml` 의 `requires-python = ">=3.14"`)
- **웹 프레임워크**: [FastAPI](https://fastapi.tiangolo.com/)
- **ASGI 서버**: [Uvicorn](https://www.uvicorn.org/)
- **데이터 검증/직렬화**: [Pydantic v2](https://docs.pydantic.dev/)
- **비동기 DB 클라이언트**: 
  - [aiosqlite](https://github.com/omnilib/aiosqlite) (SQLite)
  - [asyncpg](https://github.com/MagicStack/asyncpg) (PostgreSQL)
- **AI**: [Google ADK](https://google.github.io/adk-docs/) 2.x (`google-adk>=2.0.0`, Gemini 기본 / Claude 는 `litellm` 경유)
- **테스트 · 린트**: [pytest](https://docs.pytest.org/), `pytest-asyncio`, `httpx`, `pytest-cov`, `ruff`

---

## 📁 디렉토리 구조 (Project Structure)

```text
backend/
├── src/
│   ├── main.py              # FastAPI 메인 앱, 라이프사이클(Lifespan), CORS, 정적 파일(static/) 마운트
│   ├── models.py            # Pydantic 데이터 모델 (Item, ItemCreate, ItemUpdate, Classification, Briefing 등)
│   ├── ai/                  # Google ADK 2.x 그래프 Workflow 기반 AI 기능
│   │   ├── __init__.py      # classify_item, make_briefing, is_enabled 공개
│   │   ├── agent.py         # 모델 선택·인증, LlmAgent 노드 생성, run_workflow() 실행·오류 처리
│   │   ├── classifier.py    # 할 일 자동 분류 워크플로
│   │   └── planner.py       # 일정 브리핑 워크플로 (조건 분기 + 읽기 전용 ADK 함수 도구)
│   ├── persistence/         # 비동기 데이터베이스 계층
│   │   ├── __init__.py      # DB 엔진 자동 선택 (SQLite / PostgreSQL)
│   │   ├── sqlite.py        # aiosqlite 기반 SQLite 구현
│   │   └── postgres.py      # asyncpg 기반 PostgreSQL 커넥션 풀 구현
│   └── routes/              # API 라우터
│       ├── __init__.py
│       ├── greeting.py      # /api/greeting 라우트
│       └── items.py         # /api/items CRUD, 일정, 일괄 삭제, 재분류, AI 브리핑 라우트
├── spec/                    # pytest 기반 비동기 단위/통합 테스트
│   ├── ai/                  # conftest.py(FakeLlm), test_classifier.py, test_planner.py
│   ├── persistence/         # test_sqlite.py
│   └── routes/              # test_addItem, test_updateItem, test_classifyItem, test_schedule 등
├── main.py                  # 진입점 스크립트 (uvicorn 실행, reload 사용)
├── pyproject.toml           # 프로젝트 메타데이터 (Python 3.14+, 런타임 의존성만)
├── uv.lock                  # uv 잠금 파일
├── pytest.ini               # pytest 설정 파일
├── requirements.txt         # 런타임 + 테스트/개발 의존성 전체 목록
└── README-KR.md             # 백엔드 설명 문서
```

> 컨테이너 빌드 파일은 `backend/` 가 아니라 **저장소 루트의 `Dockerfile`** 에 있습니다 (멀티스테이지: `backend-dev`, `test`, `final` 등).

---

## 🚀 설치 및 로컬 실행 방법 (Getting Started)

### 0. 사전 작업: `uv` 설치

이 프로젝트는 빠르고 효율적인 Python 패키지 및 가상환경 관리를 위해 [`uv`](https://docs.astral.sh/uv/)를 사용합니다. 각 운영체제(OS) 환경에 맞추어 `uv`를 먼저 설치해 주세요.

#### Windows
Windows에서는 **`winget`**(Windows 패키지 관리자)을 이용하여 간편하게 설치할 수 있습니다:
```cmd
winget install --id=astral-sh.uv -e
```
> **참고**: 설치 완료 후 열려 있는 터미널(PowerShell 또는 CMD)을 다시 시작해야 `uv` 명령어가 환경 변수에 반영됩니다.  
> (winget 미지원 환경일 경우 PowerShell에서 설치: `irm https://astral.sh/uv/install.ps1 | iex`)

#### macOS
Homebrew를 사용하거나 공식 독립 설치 스크립트를 실행합니다:
```bash
# Homebrew 사용 시
brew install uv

# 또는 공식 설치 스크립트 사용 시
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### Linux
공식 독립형 설치 스크립트를 실행하여 설치합니다:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### 설치 확인
터미널에서 아래 명령어를 실행하여 설치를 확인합니다:
```bash
uv --version
```

---

### 1. 가상환경(venv) 생성 및 패키지 설치

모든 OS 에서 같은 명령을 씁니다. Python 3.14 가 없으면 `uv` 가 자동으로 내려받습니다.

```bash
cd backend
uv venv                                # 가상환경(.venv) 생성
uv pip install -r requirements.txt     # 실행 + 테스트/개발 패키지 설치
```

> **`uv sync` 를 쓰지 않는 이유**: `uv sync` 는 `pyproject.toml` 의 런타임 의존성만 설치하고 그 밖의 패키지는 지웁니다.
> `pytest` 등 테스트 패키지는 `requirements.txt` 에만 있으므로, 테스트까지 하려면 위처럼 `requirements.txt` 로 설치하세요.
> 같은 이유로 `uv run` 을 쓸 때는 `--no-sync` 를 붙여 환경이 다시 맞춰지지 않게 합니다.

---

### 2. 환경 변수 설정

백엔드는 `.env` 파일을 **자동으로 읽지 않습니다** (`.env` 는 `docker compose` 가 읽는 파일입니다). 로컬 실행 시에는 셸에서 직접 설정하세요.

#### Windows (PowerShell)
```powershell
$env:SQLITE_DB_LOCATION = "$PWD\todo.db"   # 필수: 기본값(/etc/todos/todo.db)은 Windows 에 없는 경로
$env:GOOGLE_API_KEY = "<your-key>"         # 선택: 없으면 AI 기능만 꺼짐
```

#### macOS / Linux / Git Bash
```bash
export SQLITE_DB_LOCATION="$PWD/todo.db"
export GOOGLE_API_KEY=<your-key>
```

---

### 3. 서버 실행

기본 포트인 **`3000`** 번 포트로 서버가 기동됩니다. (`PORT`, `HOST` 환경 변수로 변경 가능)

#### 방법 A: `uv run` 으로 실행 (권장)
가상환경을 수동으로 활성화(`activate`)하지 않아도, `uv`가 디렉토리 내 `.venv`를 자동으로 사용합니다:

```bash
cd backend

# 방법 1: main.py 실행 (코드 변경 시 자동 재시작)
uv run --no-sync python main.py

# 방법 2: uvicorn 직접 실행
uv run --no-sync uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload
```

#### 방법 B: 가상환경 활성화 후 실행

1. **`backend` 디렉토리로 이동**:
   ```bash
   cd backend
   ```

2. **가상환경 활성화**:
   - **Windows (Git Bash)**:
     ```bash
     source .venv/Scripts/activate
     ```
     > Git Bash 에서는 역슬래시(`\`)가 이스케이프 문자로 처리되므로 경로를 `/` 로 써야 합니다.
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

3. **서버 실행**:
   ```bash
   python main.py
   # 또는
   uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload
   ```

`Starting server on http://0.0.0.0:3000` 이 보이면 정상입니다.

- 서버 주소: `http://localhost:3000`
- **Swagger UI (대화형 API 문서)**: `http://localhost:3000/docs`
- **Redoc 문서**: `http://localhost:3000/redoc`
- `src/static/` 이 있으면 (`client` 에서 `npm run build` 실행 시 생성) `http://localhost:3000` 에서 React 화면도 함께 제공됩니다.

---

## 🗄️ 데이터베이스 설정 (Database Configuration)

백엔드는 시작할 때 환경 변수를 보고 DB 를 **한 번** 고릅니다 (`src/persistence/__init__.py`). 값을 바꾼 뒤에는 서버를 재시작하세요.

### SQLite (기본값)
`POSTGRES_HOST` 와 `POSTGRES_HOST_FILE` 이 모두 설정되지 않은 경우 SQLite를 사용합니다.

- `SQLITE_DB_LOCATION`: SQLite 데이터베이스 파일 경로 (기본값: `/etc/todos/todo.db`, 폴더가 없으면 자동 생성)
- 시작 로그에 `Using sqlite database at ...` 가 출력됩니다.

### PostgreSQL
`POSTGRES_HOST` 또는 `POSTGRES_HOST_FILE` 환경변수가 설정되어 있으면 자동으로 PostgreSQL 비동기 모드로 전환됩니다.

| 환경변수명 | Docker/K8s Secret 파일 변수명 | 기본값 | 설명 |
| :--- | :--- | :--- | :--- |
| `POSTGRES_HOST` | `POSTGRES_HOST_FILE` | `localhost` | PostgreSQL 서버 호스트명 또는 IP |
| `POSTGRES_USER` | `POSTGRES_USER_FILE` | `postgres` | PostgreSQL 사용자명 |
| `POSTGRES_PASSWORD` | `POSTGRES_PASSWORD_FILE` | `""` | PostgreSQL 비밀번호 |
| `POSTGRES_DB` | `POSTGRES_DB_FILE` | `todos` | 데이터베이스 이름 |
| `POSTGRES_PORT` | `POSTGRES_PORT_FILE` | `5432` | 포트 |

- `*_FILE` 변수가 가리키는 파일이 있으면 환경 변수보다 우선합니다.
- 쿠버네티스 Service Link 때문에 `POSTGRES_PORT` 에 `tcp://10.96.x.x:5432` 같은 값이 들어와도 마지막 `:` 뒤의 숫자만 포트로 씁니다 (숫자가 아니면 `POSTGRES_SERVICE_PORT` 또는 `5432`).
- DB 가 아직 준비되지 않았으면 1초 간격으로 최대 30번 연결을 재시도합니다.
- 시작 시 `pg_trgm` 확장과 `todo_items.name` GIN 인덱스를 만들어 검색 속도를 높입니다 (권한이 없으면 인덱스 없이 검색만 동작).

### 자동 마이그레이션
테이블은 시작 시 `CREATE TABLE IF NOT EXISTS todo_items` 로 만들어집니다. 예전 스키마(`id`, `name`, `completed` 만 있는 테이블)라면
`category`, `priority`, `registered`, `due_date`, `due_time` 컬럼을 자동으로 추가합니다 (SQLite/PostgreSQL 모두).

---

## 📡 API 엔드포인트 명세 (API Specification)

| Method | Endpoint | Description | Request Body | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/greeting?lang=en\|ko` | 인사말 조회 (기본 `en`) | - | `{"greeting": "Hello world!"}` |
| `GET` | `/api/items` | Todo 목록 조회. 선택 파라미터: `q`(이름 부분 일치, 대소문자 무시), `category`(`study`/`work`/`personal`), `registered`(`true`=등록됨, `false`=작업 중) | - | `[{"id": "...", "name": "...", "completed": false, "category": "study", "priority": "high", "registered": false, "due_date": "2026-11-25", "due_time": "09:00"}, ...]` |
| `GET` | `/api/categories?registered=true` | 분류별 항목 개수 (분류 선택 목록용, `registered` 선택) | - | `[{"category": "work", "count": 2}]` |
| `GET` | `/api/schedule?date=YYYY-MM-DD` | 오늘 일정: `date` 의 항목 + 기한이 지난 미완료 항목 (등록 여부 무관, 날짜·시간순). `date` 생략 시 서버 오늘 | - | 항목 배열 (잘못된 날짜: 422) |
| `GET` | `/api/schedule?start=YYYY-MM-DD&end=YYYY-MM-DD` | 기간 일정: 기한이 `start`~`end`(양끝 포함) 사이인 항목. 주간·월간·연간·캘린더 검색에 사용. `start`/`end` 는 함께 줘야 하고 `date` 와 같이 쓸 수 없음 | - | 항목 배열 (`start` > `end`, 한쪽만 지정, 잘못된 날짜: 422) |
| `POST` | `/api/items` | 새 Todo 항목 추가 (AI 자동 분류 + 일정 추출) | `{"name": "할 일 내용", "today": "YYYY-MM-DD", "due_date": "YYYY-MM-DD", "due_time": "HH:MM"}` (`name` 외 선택. `due_*` 를 주면 AI 추출값보다 우선) | 생성된 항목 전체 (`id`, `name`, `completed`, `category`, `priority`, `registered`, `due_date`, `due_time`). AI 실패 시 `category`·`priority` 는 `null` |
| `PUT` | `/api/items/{id}` | Todo 항목 수정 (분류 수동 변경 가능) | `{"name": "수정 이름", "completed": true, "category": "work", "priority": "low"}` (모두 선택). `{"registered": true}` 로 **등록(Register)**, `due_date`/`due_time` 으로 일정 변경 (`""` 이면 삭제, 날짜 삭제 시 시간도 삭제) | 수정된 항목 (없는 id: 404) |
| `POST` | `/api/items/{id}/classify?today=YYYY-MM-DD` | AI 로 다시 분류 (문장에서 일정도 다시 추출, 못 찾으면 기존 일정 유지) | - | 분류된 항목 (없는 id: 404, AI 꺼짐: 503, 실패: 502) |
| `DELETE` | `/api/items/{id}` | Todo 항목 삭제 | - | `HTTP 200 OK` |
| `POST` | `/api/items/bulk-delete` | 여러 항목 일괄 삭제 (중복 id 는 한 번만, 없는 id 는 무시) | `{"ids": ["id1", "id2"]}` (1~1000개) | `{"deleted": 2}` |
| `POST` | `/api/ai/briefing` | AI 일정 브리핑 (에이전트가 DB 를 조회) | `{"today": "YYYY-MM-DD"}` (선택, 없으면 서버 오늘) | `{"summary": "...", "focus": [{"item_id", "name", "reason"}], "warnings": [], "tips": []}` (AI 꺼짐: 503, 실패: 502) |
| `GET` | `/api/ai/status` | AI 기능 사용 가능 여부 | - | `{"enabled": true}` |

> `GET/POST /items`, `PUT/DELETE /items/{id}`, `GET /greeting` 은 `/api` 없이도 동작하는 하위 호환용 별칭입니다 (API 문서에는 표시되지 않음).
> 요청 형식이 틀리면 모든 API 가 `422` 를 돌려줍니다.

---

## 🤖 AI 기능 (Google ADK 2.x 그래프 기반 Workflow)

AI 기능은 모두 **Google ADK 2.x**(`google-adk>=2.0`)의 **그래프 기반 `Workflow`** 로 동작합니다. 흐름(순서·분기)을 Python 제어문이 아니라 **노드와 간선**으로 선언하고, 실행과 상태 기록은 ADK 런타임(`Runner`)이 맡습니다.

- **노드**: 일반 Python 함수(ADK 가 `FunctionNode` 로 감쌈) 또는 `LlmAgent`
- **간선**: `(START, a, b, c)` 는 순차 연결, `(a, {"route": b, ...})` 는 노드가 `yield Event(route=...)` 로 고른 간선으로 분기
- **데이터**: 앞 노드의 출력이 다음 노드의 `node_input` 이 되고(`LlmAgent` 의 `output_schema` 결과는 Pydantic 모델로 파싱되어 전달), 그 밖의 함수 인자는 세션 상태(`ctx.state`)에서 이름으로 채워집니다.

공통 코드는 `src/ai/agent.py` 에 있습니다. `build_agent()` 는 워크플로에 넣을 `LlmAgent` 노드를 만들고(`temperature=0`, `output_schema` 강제), `run_workflow()` 는 입력값을 세션 상태로 넣어 `Runner(node=workflow)` 로 실행한 뒤 종단(terminal) 노드의 출력을 돌려줍니다. 어떤 오류가 나도 예외를 던지지 않고 `None` 을 돌려주므로 할 일 저장(CRUD)은 항상 동작합니다.

모델은 `AI_MODEL` 로 바꿀 수 있습니다(생략하면 Google 인증이 있을 때 `gemini-3.8-flash`, 없고 Anthropic 키가 있으면 `claude-opus-5-5`). AI 전체를 끄려면 `AI_ENABLED=false` (구 이름 `AI_CLASSIFY_ENABLED` 도 인정).

### 1) 자동 분류 워크플로 — `src/ai/classifier.py`

```
START ─▶ build_prompt ─▶ todo_classifier ─▶ validate_schedule
         (함수 노드)       (LlmAgent 노드)     (함수 노드, 종단)
```

할 일을 추가하면 `build_prompt` 가 세션 상태의 `name`, `today` 로 메시지를 만들고, 도구 없는 단일 턴 `LlmAgent` 가 카테고리·우선순위·일정을 구조화 출력으로 돌려주며, `validate_schedule` 이 AI 가 만든 날짜·시간을 검증합니다.

| 필드 | 값 | 화면 표시 |
| :--- | :--- | :--- |
| `category` | `study` / `work` / `personal` | 학업 / 업무 / 개인 |
| `priority` | `high` / `medium` / `low` | 높음 / 보통 / 낮음 |

- **구조화 출력**: `LlmAgent(output_schema=Classification)` 으로 JSON 응답을 강제합니다. ADK 가 이를 Pydantic 모델로 파싱해 다음 노드(`validate_schedule(node_input: Classification)`)로 넘기고, 스키마에 맞지 않으면 노드가 실패해 결과는 `None` 이 됩니다.
- **비용·지연 절감**: 단순 분류이므로 가벼운 모델(`gemini-3.8-flash`)과 `temperature=0` 을 사용합니다. 별도 하위 프로세스 없이 서버 프로세스 안에서 모델 API 를 직접 호출합니다.
- **격리**: 에이전트에는 코드에서 넘겨 준 함수 도구만 노출되고(분류기는 `tools=[]`), 호출마다 일회용 `InMemorySessionService` 세션을 만들어 요청 간 대화가 섞이지 않습니다. 할 일 문장은 `<todo>` 태그로 감싸 데이터로만 취급하도록 시스템 프롬프트에 명시합니다.
- **장애 격리**: 키가 없거나 API 호출이 실패하면 분류만 비어 있는 상태(`null`)로 저장되고, CRUD 는 그대로 동작합니다.
- **일정 추출**: 클라이언트가 보낸 오늘 날짜(`today`)를 기준으로 "내일 오전 9시" 같은 표현을 `due_date`/`due_time` 으로 변환합니다. AI 가 돌려준 값은 형식·존재 여부를 검증하고 틀리면 버리며, 날짜가 없으면 시간도 버립니다. 사용자가 직접 지정한 일정이 있으면 그것이 우선합니다.

### 2) 일정 브리핑 워크플로 — `src/ai/planner.py`

```
                         ┌─ "plan"  ─▶ todo_planner ─▶ verify_focus
START ─▶ load_snapshot ──┤             (LlmAgent+도구)   (함수 노드, 종단)
         (함수 노드)      └─ "empty" ─▶ empty_briefing
                                       (함수 노드, 종단 — LLM 호출 없음)
```

`POST /api/ai/briefing` (`{"today": "YYYY-MM-DD"}`, 선택).

- **`load_snapshot`**: DB 에서 오늘 일정과 미완료 항목을 먼저 확인하고 `Event(route=...)` 로 분기합니다. 브리핑할 일이 없으면 `"empty"` 로 보내 **모델을 호출하지 않습니다**(비용·지연 절약).
- **`todo_planner`**: ADK 함수 도구(앱 내 비동기 함수가 자동으로 `FunctionTool` 로 등록됨) `get_schedule` / `search_items` / `get_category_counts` 로 **할 일 DB 를 직접 조회**한 뒤, 오늘 먼저 할 일(`focus`), 주의사항(`warnings`), 조언(`tips`)을 담은 브리핑을 돌려줍니다. 도구는 읽기 전용이며 그 밖의 도구는 쓸 수 없습니다.
- **`verify_focus`**: 모델이 추천한 항목 id 를 DB 로 다시 확인해 없는 항목(환각)·완료한 항목·중복을 걸러 내고, 이름은 DB 의 실제 값으로 바꿉니다 (최대 5개).

AI 꺼짐: 503, 실패: 502. 화면에서는 날짜별 검색의 **AI 브리핑** 버튼으로 호출합니다.

### API 키 설정

| 환경 변수 | 설명 |
| :--- | :--- |
| `GOOGLE_API_KEY` | Gemini API 키 ([Google AI Studio](https://aistudio.google.com/apikey)) |
| `GOOGLE_API_KEY_FILE` | Gemini 키가 들어 있는 파일 경로 (Docker/K8s Secret 마운트용, 우선 적용) |
| `GOOGLE_GENAI_USE_VERTEXAI` | `true` 면 Vertex AI 사용 (GKE Workload Identity/ADC 인증, 키 불필요. `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` 필요) |
| `ANTHROPIC_API_KEY` | `AI_MODEL=claude-*` 일 때 쓰는 Claude API 키 (ADK 의 `LiteLlm` 으로 호출) |
| `ANTHROPIC_API_KEY_FILE` | Anthropic 키 파일 경로 (Docker/K8s Secret 마운트용, 우선 적용) |
| `AI_ENABLED` | `false` 로 두면 키가 있어도 AI 기능 전체 비활성화 (구 이름 `AI_CLASSIFY_ENABLED` 도 인정) |
| `AI_MODEL` | 사용할 모델. `gemini-*` 는 ADK 기본 연동, `claude-*` 는 LiteLLM 경유. 생략하면 가진 키에 맞춰 자동 선택 |

```powershell
# 로컬 실행 (PowerShell)
$env:GOOGLE_API_KEY = "<your-key>"   # 또는 $env:ANTHROPIC_API_KEY + $env:AI_MODEL="claude-opus-5-5"
uv run --no-sync python main.py
```

**Docker Compose** (`compose.yaml`, `compose-prod-*.yml`)는 호스트의 `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, `AI_MODEL` 환경 변수를 백엔드 컨테이너로 전달합니다. 저장소 루트의 `.env` 에 적어 두어도 됩니다 (`.env.example` 참고, `.env` 는 커밋하지 마세요).

**Kubernetes** 에서는 아래처럼 `todo-ai-secret` Secret 을 만들면 `todo-backend` Deployment 가 `GOOGLE_API_KEY`(와 선택적으로 `ANTHROPIC_API_KEY`) 키를 읽어 갑니다. Secret 이 없어도 Pod 는 정상 기동하며 AI 기능만 꺼집니다.

```bash
kubectl create secret generic todo-ai-secret --from-literal=GOOGLE_API_KEY=<your-key>
kubectl rollout restart deployment/todo-backend
```

---

## 🧪 테스트 실행 (Running Tests)

`pytest`로 영속성 계층, AI 워크플로, API 라우트에 대한 비동기 테스트(105개)를 실행합니다. 외부 DB 나 실제 모델 API 는 필요 없습니다.

```bash
cd backend

# 전체 테스트 실행
uv run --no-sync python -m pytest

# 상세 출력 모드로 실행
uv run --no-sync python -m pytest -v

# 린트
uv run --no-sync ruff check .
```

> AI 테스트(`spec/ai`)는 워크플로 그래프를 **실제 ADK 런타임으로 실행**하고, 네트워크로 나가는 모델 호출만 각본대로 응답하는 가짜 모델(`spec/ai/conftest.py` 의 `FakeLlm`)로 바꿉니다. 그래서 노드 연결·분기·상태 바인딩·도구 호출까지 검증하면서도 실제 API 는 호출하지 않고 비용도 들지 않습니다. 라우트 테스트는 `classify_item`/`make_briefing` 과 `persistence` 함수를 mock 으로 대체하고, 영속성 테스트(`spec/persistence/test_sqlite.py`)는 실제 SQLite 파일(`SQLITE_DB_LOCATION`)을 만들었다가 지웁니다.

Docker 로 실행하려면 저장소 루트에서 `test` 스테이지를 빌드합니다 (테스트가 실패하면 빌드도 실패):

```bash
docker build --target test .
```

---

## 🐳 Docker 컨테이너 빌드 및 실행

Dockerfile 은 **저장소 루트**에 있으며, 백엔드 이미지는 다음 스테이지로 만들어집니다.

| 스테이지 | 내용 | 쓰는 곳 |
| :--- | :--- | :--- |
| `backend-dev` | `python:3.14-slim` + 의존성 + 소스, `python main.py` (reload) | 개발용 `compose.yaml` |
| `test` | `backend-dev` 위에서 `python -m pytest` | CI / `docker build --target test` |
| `final` | 백엔드 + React 빌드 결과(`src/static`), `uvicorn src.main:app --port 3000`, `/api/greeting` HEALTHCHECK | 운영 (`compose-prod-*.yml`, Kubernetes) |

```bash
# 저장소 루트에서 운영 이미지 빌드
docker build --target final -t todo-gemini-agent-workflow:prod .

# SQLite 모드로 컨테이너 실행 (http://localhost:3000 에서 화면 + API)
docker run -dp 3000:3000 todo-gemini-agent-workflow:prod

# AI 기능까지 쓰려면 키 전달
docker run -dp 3000:3000 -e GOOGLE_API_KEY=<your-key> todo-gemini-agent-workflow:prod
```
