"""Google ADK(Agent Development Kit) 2.x 공통 모듈: 모델 선택 + 그래프 워크플로 실행

classifier(할 일 분류)와 planner(일정 브리핑)는 각각 ADK 2.0 의 그래프 기반 Workflow 로
정의된다. 흐름(어떤 순서로, 어떤 조건에서 어느 노드로 갈지)은 Python 제어문이 아니라
노드와 간선으로 선언하고, 실행·상태 기록은 ADK 런타임(Runner)이 맡는다.

  - 노드: 일반 Python 함수(ADK 가 FunctionNode 로 감싼다) 또는 LlmAgent
  - 간선: (START, a, b, c) 는 순차 연결, (a, {"route": b, ...}) 는 Event(route=...) 로 분기
  - 데이터: 앞 노드의 출력이 다음 노드의 node_input 이 되고, 그 밖의 함수 인자는
    세션 상태(ctx.state)에서 이름으로 찾는다. run_workflow() 가 입력값을 세션 상태로 넣어 준다.

이 모듈의 build_agent() 는 워크플로 안에 넣을 LlmAgent 노드를 만들고,
run_workflow() 는 워크플로를 실행해 종단(terminal) 노드의 출력을 돌려준다.

모델 선택 (AI_MODEL 환경변수, 생략 시 자동):
  - gemini-*  : ADK 기본 Gemini 연동. 인증은 아래 중 하나
      · GOOGLE_API_KEY / GOOGLE_API_KEY_FILE (Docker/K8s Secret 마운트용 파일 경로)
      · GOOGLE_GENAI_USE_VERTEXAI=true (Vertex AI, GKE 의 Workload Identity/ADC 사용)
  - claude-*  : LiteLLM 을 통해 Anthropic Claude 사용
      · ANTHROPIC_API_KEY / ANTHROPIC_API_KEY_FILE
  AI_MODEL 이 없으면 Google 인증이 있을 때 Gemini, 아니면 Anthropic 키가 있을 때 Claude 를 쓴다.
사용할 수 있는 인증이 없거나 AI_ENABLED=false (구버전 이름 AI_CLASSIFY_ENABLED 도 인정) 이면
AI 기능은 꺼진다.
"""
import logging
import os
import uuid
from typing import Any, Callable

from google.adk import Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

APP_NAME = "todo_ai"
USER_ID = "todo-user"

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"


def _read_secret(key_env: str, file_env: str) -> str | None:
    """키 파일(file_env)이 있으면 그 내용을, 없으면 환경변수(key_env)를 돌려준다."""
    file_path = os.getenv(file_env)
    if file_path and os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            key = f.read().strip()
            if key:
                return key
    return os.getenv(key_env) or None


def read_api_key() -> str | None:
    """Anthropic API 키 (Claude 모델 사용 시)"""
    return _read_secret("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE")


def read_google_api_key() -> str | None:
    """Google(Gemini) API 키"""
    return _read_secret("GOOGLE_API_KEY", "GOOGLE_API_KEY_FILE")


def _use_vertex() -> bool:
    return os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in ("true", "1", "yes")


def _has_google_auth() -> bool:
    return _use_vertex() or read_google_api_key() is not None


def _is_claude(model: str) -> bool:
    return model.lower().startswith(("claude", "anthropic/"))


def resolve_model() -> str | None:
    """사용할 모델 이름. 쓸 수 있는 인증이 없으면 None."""
    explicit = os.getenv("AI_MODEL")
    if explicit:
        has_auth = read_api_key() is not None if _is_claude(explicit) else _has_google_auth()
        return explicit if has_auth else None
    if _has_google_auth():
        return DEFAULT_GEMINI_MODEL
    if read_api_key() is not None:
        return DEFAULT_CLAUDE_MODEL
    return None


def is_enabled() -> bool:
    for name in ("AI_ENABLED", "AI_CLASSIFY_ENABLED"):
        if os.getenv(name, "true").lower() in ("false", "0", "no"):
            return False
    return resolve_model() is not None


def _build_model(model: str) -> Any:
    """ADK 에 넘길 모델 객체(Gemini 는 문자열, Claude 는 LiteLlm)."""
    if _is_claude(model):
        from google.adk.models.lite_llm import LiteLlm  # litellm 은 Claude 사용 시에만 로드

        name = model if model.startswith("anthropic/") else f"anthropic/{model}"
        return LiteLlm(model=name, api_key=read_api_key())

    # Gemini 클라이언트는 환경변수에서 키를 읽는다. 키 파일로 받은 경우 환경변수로 옮겨 둔다.
    if not _use_vertex() and not os.getenv("GOOGLE_API_KEY"):
        key = read_google_api_key()
        if key:
            os.environ["GOOGLE_API_KEY"] = key
    return model


def build_agent(
    *,
    name: str,
    instruction: str,
    schema: type[BaseModel],
    tools: list[Callable[..., Any]] | None = None,
) -> LlmAgent | None:
    """워크플로 노드로 쓸 ADK 에이전트. 결과는 schema 로 강제되고, 도구는 넘겨 준 함수만 쓸 수 있다.

    워크플로 안에서는 앞 노드의 출력이 이 에이전트의 사용자 메시지가 되고,
    output_schema 로 검증·파싱된 결과가 다음 노드의 node_input 으로 전달된다.
    """
    model = resolve_model()
    if model is None:
        return None
    return LlmAgent(
        name=name,
        model=_build_model(model),
        # instruction 의 {…} 는 ADK 가 세션 상태 변수로 해석하므로 중괄호를 이스케이프한다
        instruction=instruction.replace("{", "{{").replace("}", "}}"),
        tools=tools or [],
        output_schema=schema,
        # 최신 Claude 모델은 temperature 를 지원하지 않으므로 Gemini 일 때만 지정한다
        generate_content_config=None if _is_claude(model) else types.GenerateContentConfig(temperature=0.0),
    )


def terminal_nodes(workflow: Workflow) -> set[str]:
    """나가는 간선이 없는 노드(=워크플로의 결과를 내는 노드) 이름들."""
    graph = workflow.graph
    if graph is None:
        return set()
    sources = {edge.from_node.name for edge in graph.edges}
    return {n.name for n in graph.nodes} - sources


def _node_name(event: Event) -> str | None:
    """이벤트를 낸 노드 이름. node_info.path 는 'workflow@1/node@1' 형태다."""
    path = event.node_info.path if event.node_info else None
    if not path:
        return None
    return path.rsplit("/", 1)[-1].split("@", 1)[0]


async def run_workflow(workflow: Workflow, state: dict[str, Any]) -> Any | None:
    """ADK 런타임으로 그래프 워크플로를 실행하고, 종단 노드의 출력을 돌려준다. 실패 시 None.

    state 는 세션 상태로 들어가며, 함수 노드의 인자(node_input 제외)는 여기서 이름으로 채워진다.
    할 일 저장(CRUD)은 AI 가 실패해도 항상 동작해야 하므로 예외를 밖으로 던지지 않는다.
    호출마다 일회용 세션을 만들어, 요청 간 상태가 섞이거나 메모리에 쌓이지 않게 한다.
    """
    terminals = terminal_nodes(workflow)
    session_service = InMemorySessionService()
    runner = Runner(app_name=APP_NAME, node=workflow, session_service=session_service)
    session_id = uuid.uuid4().hex
    # 실제 입력은 세션 상태로 넘기므로, 사용자 메시지는 실행 신호일 뿐이다
    message = types.Content(role="user", parts=[types.Part.from_text(text="start")])

    result: Any | None = None
    try:
        await session_service.create_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=session_id, state=state
        )
        async for event in runner.run_async(
            user_id=USER_ID, session_id=session_id, new_message=message
        ):
            if event.error_code or event.error_message:
                logger.warning(
                    "ADK 워크플로 '%s' 노드 오류(%s): %s",
                    _node_name(event), event.error_code, event.error_message,
                )
                return None
            if event.output is not None and _node_name(event) in terminals:
                result = event.output
    except Exception as e:  # noqa: BLE001 - 모델/네트워크/인증 오류도 CRUD 를 막으면 안 된다
        logger.warning("ADK 워크플로 '%s' 실행 실패: %s", workflow.name, e)
        return None
    finally:
        await runner.close()

    if result is None:
        logger.warning("ADK 워크플로 '%s' 가 결과를 돌려주지 않았습니다.", workflow.name)
    return result


def parse_output[T: BaseModel](output: Any, schema: type[T]) -> T | None:
    """워크플로 출력(dict 또는 모델)을 schema 로 검증한다. 맞지 않으면 None."""
    if output is None:
        return None
    try:
        return schema.model_validate(output)
    except ValidationError as e:
        logger.warning("AI 결과가 스키마와 맞지 않습니다: %s", e)
        return None
