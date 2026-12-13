"""第7章 7.3節『LLM-as-a-Judgeで出力品質を評価する』

採点結果がスキーマに違反したときの例外と状態を確認します。
実行: python -m pytest ch07/s7_3_schema_violation.py
前提: Off
"""

import json
from collections.abc import AsyncGenerator
from typing import Literal

import pytest
from pydantic import BaseModel, Field, ValidationError, field_validator
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types


class ReviewScore(BaseModel):
    """アンカー付き 0-3 ルーブリックの1軸。"""

    axis: Literal["evidence_grounding", "internal_consistency"]
    score: int = Field(ge=0, le=3)
    rationale: str


class CritiqueVerdict(BaseModel):
    scores: list[ReviewScore]
    confidence_delta: float

    @field_validator("confidence_delta")
    @classmethod
    def _non_positive(cls, v: float) -> float:
        if v > 0:
            raise ValueError("confidence_delta は0以下でなければならない")
        return v


class ScriptedModel(BaseLlm):
    """事前に決めた応答を返すだけのテスト用モデル（7.2 と同じ枠）。"""

    response_text: str = "{}"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=self.response_text)],
            )
        )


def _verdict_json(score: int = 0, delta: float = -0.2) -> str:
    return json.dumps(
        {
            "scores": [
                {"axis": "evidence_grounding", "score": score, "rationale": "x"}
            ],
            "confidence_delta": delta,
        },
        ensure_ascii=False,
    )


async def _prepare(response_text: str):
    critic = LlmAgent(
        name="critic",
        model=ScriptedModel(model="scripted", response_text=response_text),
        instruction="採点せよ。",
        output_schema=CritiqueVerdict,
        include_contents="none",
        output_key="verdict",
    )
    runner = InMemoryRunner(agent=critic, app_name="critic_app")
    session = await runner.session_service.create_session(
        app_name="critic_app", user_id="reviewer"
    )
    return runner, session


async def _drive(runner: InMemoryRunner, session_id: str):
    async for _ in runner.run_async(
        user_id="reviewer",
        session_id=session_id,
        new_message=types.Content(role="user", parts=[types.Part(text="採点対象")]),
    ):
        pass


async def _state(runner: InMemoryRunner, session_id: str) -> dict:
    session = await runner.session_service.get_session(
        app_name="critic_app", user_id="reviewer", session_id=session_id
    )
    return session.state


@pytest.mark.asyncio
async def test_out_of_range_score_stops_run_with_validation_error():
    runner, session = await _prepare(_verdict_json(score=7))
    # リトライやエラーイベントへの変換はなく、例外が呼び出し側へ届く
    with pytest.raises(ValidationError) as excinfo:
        await _drive(runner, session.id)
    assert excinfo.value.errors()[0]["loc"] == ("scores", 0, "score")
    # 不正な verdict は state に残らない
    assert "verdict" not in await _state(runner, session.id)


@pytest.mark.asyncio
async def test_positive_delta_is_rejected_at_runtime_too():
    runner, session = await _prepare(_verdict_json(delta=0.4))
    # 一方向制約 validator も同じ保存経路で強制される
    with pytest.raises(ValidationError) as excinfo:
        await _drive(runner, session.id)
    assert "confidence_delta" in str(excinfo.value)


@pytest.mark.asyncio
async def test_valid_verdict_is_saved_to_state():
    # 対照: 値域内なら verdict が state に入る
    runner, session = await _prepare(_verdict_json(score=2, delta=-0.1))
    await _drive(runner, session.id)
    state = await _state(runner, session.id)
    assert state["verdict"]["confidence_delta"] == -0.1
