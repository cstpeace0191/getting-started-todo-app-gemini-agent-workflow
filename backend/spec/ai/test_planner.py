"""브리핑 워크플로 테스트 — 분기·도구 호출·결과 검증을 실제 ADK 런타임으로 실행 (모델만 FakeLlm)"""
import json
from unittest.mock import AsyncMock, patch

from src.ai import agent, planner
from src.models import Briefing

from .conftest import ToolCall

TODAY = "2026-11-25"
REPORT = {"id": "1", "name": "보고서 제출", "completed": False, "due_date": TODAY}
DONE = {"id": "2", "name": "장보기", "completed": True, "due_date": TODAY}
DB_ITEMS = {"1": REPORT, "2": DONE}

BRIEFING = {
    "summary": "오늘은 보고서 마감이 있습니다.",
    "focus": [
        {"item_id": "1", "name": "보고서", "reason": "오늘 마감"},
        {"item_id": "1", "name": "보고서", "reason": "중복"},          # 중복 → 제거
        {"item_id": "ghost", "name": "없는 일", "reason": "환각"},     # DB 에 없음 → 제거
        {"item_id": "2", "name": "장보기", "reason": "이미 완료"},     # 완료 → 제거
    ],
    "warnings": [],
    "tips": ["오전에 먼저 처리하세요"],
}


def _db(schedule, items):
    """planner 가 쓰는 persistence 함수들을 가짜로 바꾼다."""
    return (
        patch("src.persistence.get_schedule", new_callable=AsyncMock, return_value=schedule),
        patch("src.persistence.get_items", new_callable=AsyncMock, return_value=items),
        patch("src.persistence.get_item", new_callable=AsyncMock,
              side_effect=lambda item_id: DB_ITEMS.get(item_id)),
    )


# --- 그래프 구조 -----------------------------------------------------------------

def test_workflow_graph_branches_on_snapshot():
    wf = planner.build_workflow()

    assert {n.name for n in wf.graph.nodes} == {
        "__START__", "load_snapshot", "todo_planner", "empty_briefing", "verify_focus",
    }
    routes = {(e.from_node.name, e.to_node.name): e.route for e in wf.graph.edges}
    assert routes[("load_snapshot", "todo_planner")] == planner.ROUTE_PLAN
    assert routes[("load_snapshot", "empty_briefing")] == planner.ROUTE_EMPTY
    assert agent.terminal_nodes(wf) == {"empty_briefing", "verify_focus"}

    llm_node = next(n for n in wf.graph.nodes if n.name == "todo_planner")
    assert llm_node.output_schema is Briefing
    assert [t.__name__ for t in llm_node.tools] == planner.TOOL_NAMES


# --- 워크플로 실행 ----------------------------------------------------------------

async def test_plan_route_calls_tools_and_verifies_focus(fake_llm):
    llm = fake_llm(ToolCall("get_schedule", date=TODAY), BRIEFING)
    p_sched, p_items, p_item = _db([REPORT, DONE], [REPORT, DONE])
    with p_sched as m_sched, p_items, p_item:
        result = await planner.make_briefing(TODAY)

    # 플래너 에이전트가 고른 도구가 실제로 실행되었다 (load_snapshot 1회 + 도구 1회)
    assert [c.args for c in m_sched.await_args_list] == [(TODAY,), (TODAY,)]
    assert len(llm.requests) == 2                       # 도구 호출 → 결과 받고 최종 응답
    first = llm.requests[0]
    assert first["tools"] == sorted(planner.TOOL_NAMES)
    assert first["user_texts"][0].startswith(f"오늘 날짜: {TODAY}\n참고: 오늘 일정 2개")

    # verify_focus 노드: 중복·환각·완료 항목 제거, 이름은 DB 값으로
    assert [(f.item_id, f.name) for f in result.focus] == [("1", "보고서 제출")]
    assert result.summary == BRIEFING["summary"]


async def test_empty_route_skips_the_model(fake_llm):
    llm = fake_llm()                                    # 각본 없음: 모델이 불리면 실패
    p_sched, p_items, p_item = _db([], [DONE])          # 남은 일은 완료 항목뿐
    with p_sched, p_items, p_item:
        result = await planner.make_briefing(TODAY)

    assert llm.requests == []
    assert result.summary == planner.EMPTY_SUMMARY
    assert result.focus == []


async def test_make_briefing_returns_none_on_model_error(fake_llm):
    fake_llm(RuntimeError("quota"))
    p_sched, p_items, p_item = _db([REPORT], [REPORT])
    with p_sched, p_items, p_item:
        assert await planner.make_briefing(TODAY) is None


async def test_make_briefing_disabled_without_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY")
    assert await planner.make_briefing() is None


# --- 도구 함수 -------------------------------------------------------------------

async def test_get_schedule_tool_reads_db():
    rows = [{"id": "1", "name": "보고서"}]
    with patch("src.persistence.get_schedule", new_callable=AsyncMock, return_value=rows) as m:
        out = await planner.get_schedule(TODAY)
    m.assert_awaited_once_with(TODAY)
    assert out == {"status": "success", "items": rows}
    json.dumps(out)  # 도구 결과는 JSON 직렬화 가능해야 한다


async def test_get_schedule_tool_rejects_bad_date():
    out = await planner.get_schedule("내일")
    assert out["status"] == "error"


async def test_search_items_tool_hides_completed():
    rows = [{"id": "1", "completed": True}, {"id": "2", "completed": False}]
    with patch("src.persistence.get_items", new_callable=AsyncMock, return_value=rows):
        out = await planner.search_items("")
    assert [i["id"] for i in out["items"]] == ["2"]


async def test_get_category_counts_tool():
    with patch("src.persistence.get_category_counts", new_callable=AsyncMock,
               return_value={"study": 2}):
        out = await planner.get_category_counts()
    assert out == {"status": "success", "counts": {"study": 2}}
