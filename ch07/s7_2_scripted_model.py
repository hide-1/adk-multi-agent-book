"""第7章 7.2節『単体テスト・統合テスト・E2Eテスト』

固定応答からセッションの状態に優先度が伝わることを確認します。
実行: python -m pytest ch07/s7_2_scripted_model.py
前提: Off
"""

from collections.abc import AsyncGenerator

import pytest
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types


class ScriptedModel(BaseLlm):
    """事前に決めた応答をシナリオごとに返すだけのテスト用モデル。"""

    response_text: str = "高"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=self.response_text)],
            )
        )


@pytest.mark.asyncio
async def test_classifier_writes_scripted_priority_to_state():
    classifier = LlmAgent(
        name="classifier",
        model=ScriptedModel(model="scripted", response_text="高"),
        description="要点を緊急度で分類する。",
        instruction="""次の要点を「高」「中」「低」のどれかの緊急度に分類し、
緊急度と理由を1行で出力してください。

要点: {summary}""",
        include_contents="none",
        output_key="priority",
    )
    runner = InMemoryRunner(agent=classifier, app_name="test_app")
    session = await runner.session_service.create_session(
        app_name="test_app",
        user_id="u1",
        state={"summary": "対象物：貸与PC、困りごと：起動しない"},
    )
    async for _ in runner.run_async(
        user_id="u1",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text="分類して")]),
    ):
        pass

    updated = await runner.session_service.get_session(
        app_name="test_app", user_id="u1", session_id=session.id
    )
    assert updated.state["priority"] == "高"
