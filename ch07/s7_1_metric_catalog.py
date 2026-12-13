"""第7章 7.1節『ADK evalで揺れる出力を判定する』

評価指標と評価器の対応、日本語の ROUGE スコアを確認します。
実行: python -m pytest ch07/s7_1_metric_catalog.py
前提: Off
"""

import pytest
from google.adk.evaluation.eval_case import Invocation
from google.adk.evaluation.eval_metrics import (
    EvalMetric,
    JudgeModelOptions,
    LlmAsAJudgeCriterion,
    PrebuiltMetrics,
)
from google.adk.evaluation.evaluator import EvalStatus
from google.adk.evaluation.final_response_match_v1 import RougeEvaluator
from google.adk.evaluation.llm_as_judge import LlmAsJudge
from google.adk.evaluation.metric_evaluator_registry import (
    DEFAULT_METRIC_EVALUATOR_REGISTRY,
)
from google.genai import types


def test_judge_model_options_fields_and_defaults():
    fields = JudgeModelOptions.model_fields
    assert set(fields) == {"judge_model", "judge_model_config", "num_samples"}
    assert fields["judge_model"].default == "gemini-2.5-flash"
    assert fields["num_samples"].default == 5


def test_prebuilt_metric_names_exact_strings():
    assert {m.value for m in PrebuiltMetrics} == {
        "tool_trajectory_avg_score",
        "response_evaluation_score",
        "response_match_score",
        "safety_v1",
        "final_response_match_v2",
        "rubric_based_final_response_quality_v1",
        "hallucinations_v1",
        "rubric_based_tool_use_quality_v1",
        "per_turn_user_simulator_quality_v1",
        "multi_turn_task_success_v1",
        "multi_turn_trajectory_quality_v1",
        "multi_turn_tool_use_quality_v1",
        "rubric_based_multi_turn_trajectory_quality_v1",
    }


def _invocation(final_text: str) -> Invocation:
    return Invocation(
        invocation_id="inv-1",
        user_content=types.Content(
            role="user",
            parts=[types.Part(text="来月から週4日リモートワークにしたいのですが、申請できますか。")],
        ),
        final_response=types.Content(
            role="model", parts=[types.Part(text=final_text)]
        ),
    )


def test_response_match_score_computes_rouge1_on_japanese_text():
    """日本語2文で response_match_score（ROUGE-1）を実計算する。

    漢字やかなを文字単位で比較することを確認する。
    期待文「規程では週3日を上限としています。」と応答文
    「リモートワークの上限は週3日です。」は、文字単位トークンで各16トークン、
    共有は 週/3/日/上/限/は/で/す の8トークン。precision = recall = 8/16 で
    ROUGE-1 F値は 0.5 になる。完全一致なら 1.0。
    """
    evaluator = RougeEvaluator(
        EvalMetric(metric_name="response_match_score", threshold=0.5)
    )
    result = evaluator.evaluate_invocations(
        actual_invocations=[_invocation("リモートワークの上限は週3日です。")],
        expected_invocations=[_invocation("規程では週3日を上限としています。")],
    )
    assert result.overall_score == pytest.approx(0.5)
    assert result.overall_eval_status == EvalStatus.PASSED

    identical = evaluator.evaluate_invocations(
        actual_invocations=[_invocation("規程では週3日を上限としています。")],
        expected_invocations=[_invocation("規程では週3日を上限としています。")],
    )
    assert identical.overall_score == pytest.approx(1.0)


def test_non_llm_metrics_resolve_to_local_evaluators():
    reg = DEFAULT_METRIC_EVALUATOR_REGISTRY
    e1 = reg.get_evaluator(
        EvalMetric(metric_name="tool_trajectory_avg_score", threshold=1.0)
    )
    assert type(e1).__name__ == "TrajectoryEvaluator"
    assert not isinstance(e1, LlmAsJudge)

    # response_match_score は ResponseEvaluator 経由で内部的に
    # RougeEvaluator（ROUGE-1、CJK 対応トークナイザ）へ委譲される
    e2 = reg.get_evaluator(
        EvalMetric(metric_name="response_match_score", threshold=0.7)
    )
    assert type(e2).__name__ == "ResponseEvaluator"
    assert not isinstance(e2, LlmAsJudge)


def test_llm_judge_metric_requires_criterion_and_is_llm_as_judge():
    reg = DEFAULT_METRIC_EVALUATOR_REGISTRY
    # criterion なしでは型を指定したエラーになる（＝しきい値だけでは構成できない）
    with pytest.raises(ValueError, match="LlmAsAJudgeCriterion"):
        reg.get_evaluator(
            EvalMetric(metric_name="final_response_match_v2", threshold=0.5)
        )
    # LlmAsAJudgeCriterion を与えると LlmAsJudge 系評価器になる（＝要 judge LLM）
    evaluator = reg.get_evaluator(
        EvalMetric(
            metric_name="final_response_match_v2",
            threshold=0.5,
            criterion=LlmAsAJudgeCriterion(threshold=0.5),
        )
    )
    assert type(evaluator).__name__ == "FinalResponseMatchV2Evaluator"
    assert isinstance(evaluator, LlmAsJudge)
