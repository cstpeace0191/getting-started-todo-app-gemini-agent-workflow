"""AI 테스트 공용 도구 — 실제 모델 대신 각본대로 응답하는 가짜 LLM

워크플로(그래프)·노드·도구 호출은 실제 ADK 런타임으로 실행하고, 네트워크로 나가는
LLM 호출만 FakeLlm 으로 바꾼다. 그래서 노드 연결, 분기(route), 상태 바인딩,
output_schema 파싱까지 실제 동작 그대로 검증된다.
"""
import json
from collections.abc import AsyncGenerator
from typing import Any

import pytest
from google.adk.models import BaseLlm, LlmCapabilities
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr

from src.ai import agent

AI_ENV = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE", "GOOGLE_API_KEY", "GOOGLE_API_KEY_FILE",
    "GOOGLE_GENAI_USE_VERTEXAI", "AI_MODEL", "AI_ENABLED", "AI_CLASSIFY_ENABLED",
)


class ToolCall:
    """FakeLlm 각본 항목: 모델이 이 도구를 호출한 것처럼 응답한다."""

    def __init__(self, name: str, **args: Any):
        self.name, self.args = name, args


class FakeLlm(BaseLlm):
    """각본(script)의 응답을 차례로 돌려주고, 받은 요청을 기록하는 가짜 모델.

    각본 항목: dict → JSON 텍스트, str → 텍스트, ToolCall → 함수 호출, Exception → 예외
    """

    model: str = "fake-llm"
    _script: list[Any] = PrivateAttr(default_factory=list)
    _requests: list[dict[str, Any]] = PrivateAttr(default_factory=list)

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=True)

    @property
    def requests(self) -> list[dict[str, Any]]:
        return self._requests

    async def generate_content_async(
        self, llm_request, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self._requests.append({
            "user_texts": [
                p.text
                for c in llm_request.contents if c.role == "user"
                for p in (c.parts or []) if p.text
            ],
            "tools": sorted(llm_request.tools_dict),
            "system": str(llm_request.config.system_instruction or ""),
        })
        if not self._script:
            raise AssertionError("FakeLlm 각본이 끝났는데 모델이 또 호출되었습니다")
        step = self._script.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, ToolCall):
            part = types.Part(function_call=types.FunctionCall(name=step.name, args=step.args))
        else:
            text = json.dumps(step, ensure_ascii=False) if isinstance(step, dict) else step
            part = types.Part.from_text(text=text)
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


@pytest.fixture(autouse=True)
def gemini_key(monkeypatch):
    for n in AI_ENV:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")


@pytest.fixture
def fake_llm(monkeypatch):
    """fake_llm(*script) → 워크플로의 LlmAgent 노드가 쓸 FakeLlm 을 설치하고 돌려준다."""

    def install(*script: Any) -> FakeLlm:
        llm = FakeLlm()
        llm._script.extend(script)
        monkeypatch.setattr(agent, "_build_model", lambda model: llm)
        return llm

    return install
