"""第7章 7.3節『LLM-as-a-Judgeで出力品質を評価する』

採点結果の型と値の範囲を検査します。
実行: python -m pytest ch07/s7_3_critic_schema.py
前提: Off
"""

from typing import Literal

import pytest
from pydantic import BaseModel, Field, ValidationError, field_validator
from google.adk.agents import LlmAgent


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


@pytest.mark.parametrize("bad_confidence", [-0.1, 1.1])
def test_answer_draft_confidence_range_is_enforced(bad_confidence):
    with pytest.raises(ValidationError):
        AnswerDraft(answer="回答", confidence=bad_confidence)


def _score(axis="evidence_grounding", score=2):
    return {"axis": axis, "score": score, "rationale": "根拠と結論は繋がる。"}


def test_valid_verdict_is_accepted():
    verdict = CritiqueVerdict(
        scores=[
            _score("evidence_grounding", 2),
            _score("internal_consistency", 3),
        ],
        confidence_delta=-0.1,
    )
    assert len(verdict.scores) == 2
    assert verdict.confidence_delta == -0.1


@pytest.mark.parametrize("bad_score", [-1, 4])
def test_score_range_is_enforced(bad_score):
    with pytest.raises(ValidationError):
        ReviewScore(**_score(score=bad_score))


def test_axis_is_restricted_to_declared_literals():
    with pytest.raises(ValidationError):
        ReviewScore(**_score(axis="verbosity"))


def test_one_way_constraint_rejects_positive_delta():
    # 一方向制約: 確信度を上げる方向（正の delta）は構造的に弾かれる
    with pytest.raises(ValidationError):
        CritiqueVerdict(scores=[_score()], confidence_delta=0.5)


@pytest.mark.parametrize("delta", [0.0, -1.0])
def test_one_way_constraint_allows_non_positive_delta(delta):
    verdict = CritiqueVerdict(scores=[_score()], confidence_delta=delta)
    assert verdict.confidence_delta == delta


def test_critic_llm_agent_builds_with_output_schema():
    critic = LlmAgent(
        name="critic",
        model="gemini-2.5-flash",
        instruction="userメッセージで渡される採点対象（問い合わせと回答草稿）をルーブリックに従って採点せよ。",
        output_schema=CritiqueVerdict,
        include_contents="none",
        output_key="verdict",
    )
    assert critic.name == "critic"
    assert critic.output_schema is CritiqueVerdict
    assert critic.include_contents == "none"
    assert critic.output_key == "verdict"
