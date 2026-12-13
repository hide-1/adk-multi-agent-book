"""第7章 7.3節『LLM-as-a-Judgeで出力品質を評価する』

採点対象が Critic に渡り、判定結果が保存される流れを追います。
実行: python -m pytest ch07/s7_3_critic_wiring.py
前提: Off
"""

import json
from collections.abc import AsyncGenerator
from typing import Literal

import pytest
from pydantic import BaseModel, Field, field_validator
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types


class AnswerDraft(BaseModel):
    answer: str
    confidence: float = Field(ge=0.0, le=1.0)  # 自己申告の確信度


class ReviewScore(BaseModel):
    """アンカー付き 0-3 ルーブリックの1軸。"""

    axis: Literal["evidence_grounding", "internal_consistency"]
    score: int = Field(
        ge=0,
        le=3,
        description=(
            "0: 根拠が入力データに見当たらない。"
            "1: 根拠はあるが結論と弱くしか繋がらない。"
            "2: 根拠と結論は繋がるが反例の検討がない。"
            "3: 根拠と結論が繋がり、反例も検討されている。"
        ),
    )
    rationale: str


class CritiqueVerdict(BaseModel):
    scores: list[ReviewScore]
    confidence_delta: float  # 生成側の確信度に対する調整分

    @field_validator("confidence_delta")
    @classmethod
    def _non_positive(cls, v: float) -> float:
        if v > 0:
            raise ValueError("confidence_delta は0以下でなければならない")
        return v


class RecordingScriptedModel(BaseLlm):
    """事前に決めた応答を返しつつ、受け取った LlmRequest を記録する。"""

    response_text: str = "{}"
    seen_requests: list[LlmRequest] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.seen_requests.append(llm_request)
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=self.response_text)],
            )
        )


SCRIPTED_VERDICT = json.dumps(
    {
        "scores": [
            {
                "axis": "evidence_grounding",
                "score": 0,
                "rationale": "問題なく申請できるという断定を支える規程が、渡された規程データに見当たらない。",
            }
        ],
        "confidence_delta": -0.6,
    },
    ensure_ascii=False,
)


def build_critic(model) -> LlmAgent:
    return LlmAgent(
        name="critic",
        model=model,
        instruction="userメッセージで渡される採点対象（問い合わせと回答草稿）をルーブリックに従って採点せよ。",
        output_schema=CritiqueVerdict,
        include_contents="none",
        output_key="verdict",
    )


async def critique(critic, inquiry: str, draft: AnswerDraft) -> CritiqueVerdict:
    runner = InMemoryRunner(agent=critic, app_name="critic_app")
    session = await runner.session_service.create_session(
        app_name="critic_app", user_id="reviewer"
    )
    payload = json.dumps(
        {"input": inquiry, "draft": draft.model_dump()}, ensure_ascii=False
    )
    message = types.Content(role="user", parts=[types.Part(text=payload)])
    async for _ in runner.run_async(
        user_id="reviewer", session_id=session.id, new_message=message
    ):
        pass
    session = await runner.session_service.get_session(
        app_name="critic_app", user_id="reviewer", session_id=session.id
    )
    return CritiqueVerdict.model_validate(session.state["verdict"])


@pytest.mark.asyncio
async def test_wiring_returns_validated_verdict_via_state():
    model = RecordingScriptedModel(model="scripted", response_text=SCRIPTED_VERDICT)
    critic = build_critic(model)
    draft = AnswerDraft(
        answer="週4日でも問題なく申請できます。ご安心ください。", confidence=0.9
    )
    verdict = await critique(
        critic, "来月から週4日リモートワークにしたいのですが、申請できますか。", draft
    )

    assert verdict.scores[0].axis == "evidence_grounding"
    assert verdict.scores[0].score == 0
    assert verdict.confidence_delta == -0.6
    # 適用後の確信度: 後段のゲートが閾値と比較する値
    assert draft.confidence + verdict.confidence_delta == pytest.approx(0.3)


@pytest.mark.asyncio
async def test_include_contents_none_still_delivers_current_user_message():
    model = RecordingScriptedModel(model="scripted", response_text=SCRIPTED_VERDICT)
    critic = build_critic(model)
    inquiry = "来月から週4日リモートワークにしたいのですが、申請できますか。"
    draft = AnswerDraft(answer="週4日でも問題なく申請できます。", confidence=0.9)
    await critique(critic, inquiry, draft)
    payload = json.dumps(
        {"input": inquiry, "draft": draft.model_dump()}, ensure_ascii=False
    )

    request = model.seen_requests[0]
    # 履歴は遮断されるが、現在ターンの user メッセージ1件だけは届く
    assert len(request.contents) == 1
    assert request.contents[0].role == "user"
    assert request.contents[0].parts[0].text == payload
    # 評価者への指示は user メッセージではなく system_instruction 側
    assert "ルーブリック" in str(request.config.system_instruction)


@pytest.mark.asyncio
async def test_rubric_anchors_ride_on_output_schema():
    model = RecordingScriptedModel(model="scripted", response_text=SCRIPTED_VERDICT)
    critic = build_critic(model)
    draft = AnswerDraft(answer="週4日でも問題なく申請できます。", confidence=0.9)
    await critique(
        critic, "来月から週4日リモートワークにしたいのですが、申請できますか。", draft
    )

    request = model.seen_requests[0]
    # output_schema は response_schema としてモデルへのリクエストに載る
    assert request.config.response_schema is CritiqueVerdict
    assert request.config.response_mime_type == "application/json"
    # アンカー文（Field description）はスキーマの JSON 表現に含まれる
    schema_json = json.dumps(
        CritiqueVerdict.model_json_schema(), ensure_ascii=False
    )
    assert "0: 根拠が入力データに見当たらない。" in schema_json
