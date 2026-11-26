"""분류 워크플로 테스트 — 그래프는 실제 ADK 런타임으로 실행하고, 모델만 FakeLlm 으로 바꾼다"""
import pytest
from google.adk import Workflow

from src.ai import agent, classifier
from src.models import Classification

# --- 그래프 구조 -----------------------------------------------------------------

def test_workflow_graph_is_prompt_agent_validate():
    wf = classifier.build_workflow()

    assert isinstance(wf, Workflow)
    assert [n.name for n in wf.graph.nodes] == [
        "__START__", "build_prompt", "todo_classifier", "validate_schedule",
    ]
    assert agent.terminal_nodes(wf) == {"validate_schedule"}
    llm_node = wf.graph.nodes[2]
    assert llm_node.model == "gemini-3.8-flash"
    assert llm_node.tools == []                      # 도구 없음
    assert llm_node.output_schema is Classification


def test_workflow_is_none_without_model(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert classifier.build_workflow() is None


# --- 노드 단위 -------------------------------------------------------------------

def test_build_prompt_node():
    assert classifier.build_prompt("보고서") == "<todo>보고서</todo>"
    assert classifier.build_prompt("보고서", "2026-11-25") == "오늘 날짜: 2026-11-25\n<todo>보고서</todo>"


@pytest.mark.parametrize(
    "due_date,due_time,expected",
    [
        ("2026-11-26", "09:00", ("2026-11-26", "09:00")),
        ("2026-02-31", "09:00", (None, None)),        # 존재하지 않는 날짜 → 일정 버림
        ("tomorrow", "09:00", (None, None)),          # 형식 오류
        ("2026-11-26", "9am", ("2026-11-26", None)),  # 시간만 잘못 → 시간만 버림
        (None, "09:00", (None, None)),                # 날짜 없이 시간만 → 버림
    ],
)
def test_validate_schedule_node(due_date, due_time, expected):
    c = Classification(category="work", priority="low", due_date=due_date, due_time=due_time)
    out = classifier.validate_schedule(c)
    assert (out.due_date, out.due_time) == expected


# --- 워크플로 실행 (ADK Runner) ----------------------------------------------------

async def test_it_returns_parsed_classification(fake_llm):
    llm = fake_llm({"category": "study", "priority": "high", "due_date": None, "due_time": None})
    result = await classifier.classify_item("내일까지 클라우드 과제 제출")

    assert result == Classification(category="study", priority="high")
    req = llm.requests[0]
    # 분류 에이전트는 build_prompt 노드의 출력만 사용자 메시지로 받는다
    assert req["user_texts"] == ["<todo>내일까지 클라우드 과제 제출</todo>"]
    assert req["tools"] == []
    assert "분류기" in req["system"]


async def test_it_sends_today_and_returns_due_date(fake_llm):
    llm = fake_llm({"category": "work", "priority": "high",
                    "due_date": "2026-11-26", "due_time": "09:00"})
    result = await classifier.classify_item("내일 오전 9시까지 보고서", "2026-11-25")

    assert llm.requests[0]["user_texts"] == ["오늘 날짜: 2026-11-25\n<todo>내일 오전 9시까지 보고서</todo>"]
    assert (result.due_date, result.due_time) == ("2026-11-26", "09:00")


async def test_invalid_today_is_not_sent(fake_llm):
    llm = fake_llm({"category": "work", "priority": "high"})
    await classifier.classify_item("보고서", "not-a-date")
    assert "오늘 날짜" not in llm.requests[0]["user_texts"][0]


async def test_validate_node_runs_inside_workflow(fake_llm):
    fake_llm({"category": "work", "priority": "low", "due_date": "2026-02-31", "due_time": "09:00"})
    result = await classifier.classify_item("x", "2026-11-25")
    assert (result.due_date, result.due_time) == (None, None)


async def test_it_returns_none_on_model_error(fake_llm):
    fake_llm(RuntimeError("boom"))
    assert await classifier.classify_item("회의 준비") is None


async def test_it_returns_none_on_schema_mismatch(fake_llm):
    fake_llm({"category": "nonsense", "priority": "high"})
    assert await classifier.classify_item("무언가") is None


async def test_it_returns_none_on_non_json_text(fake_llm):
    fake_llm("분류 불가")
    assert await classifier.classify_item("무언가") is None


async def test_it_is_disabled_without_any_key(monkeypatch, fake_llm):
    monkeypatch.delenv("GOOGLE_API_KEY")
    llm = fake_llm()
    assert await classifier.classify_item("장보기") is None
    assert llm.requests == []
    assert classifier.is_enabled() is False


# --- 모델·키 설정 -----------------------------------------------------------------

@pytest.mark.parametrize("name", ["AI_ENABLED", "AI_CLASSIFY_ENABLED"])
def test_it_can_be_disabled_by_env(monkeypatch, name):
    monkeypatch.setenv(name, "false")
    assert classifier.is_enabled() is False


def test_it_reads_google_key_from_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GOOGLE_API_KEY")
    key_file = tmp_path / "google_api_key"
    key_file.write_text("file-key\n", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_API_KEY_FILE", str(key_file))

    assert agent.read_google_api_key() == "file-key"
    assert classifier.is_enabled() is True


def test_it_is_enabled_with_vertex_ai(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    assert classifier.is_enabled() is True


def test_it_falls_back_to_claude_with_anthropic_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    assert agent.resolve_model() == "claude-opus-5-5"
    a = agent.build_agent(name="t", instruction="x", schema=Classification)
    assert a.model.model == "anthropic/claude-opus-5-5"  # LiteLlm 으로 연결


def test_explicit_claude_model_needs_anthropic_key(monkeypatch):
    monkeypatch.setenv("AI_MODEL", "claude-sonnet-5-5")   # Google 키만 있는 상태
    assert agent.resolve_model() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    assert agent.resolve_model() == "claude-sonnet-5-5"
