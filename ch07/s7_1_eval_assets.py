"""第7章 7.1節『ADK evalで揺れる出力を判定する』

評価データの形式、しきい値、独自評価器の登録を確認します。
実行: python -m pytest ch07/s7_1_eval_assets.py
前提: Off
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from google.adk.evaluation.agent_evaluator import AgentEvaluator
from google.adk.evaluation.eval_case import EvalCase
from google.adk.evaluation.eval_config import (
    EvalConfig,
    get_evaluation_criteria_or_default,
)
from google.adk.evaluation.eval_metrics import (
    EvalMetric,
    Interval,
    MetricInfo,
    MetricValueInfo,
)
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.evaluator import EvaluationResult, Evaluator
from google.adk.evaluation.metric_evaluator_registry import (
    DEFAULT_METRIC_EVALUATOR_REGISTRY,
    MetricEvaluatorRegistry,
)

EVAL_DIR = Path(__file__).parent / "eval"


def _load_evalset_dict() -> dict:
    return json.loads((EVAL_DIR / "helpdesk.evalset.json").read_text(encoding="utf-8"))


# ---- 評価データセット（7.1.1 評価データセットを定義する） ----


def test_evalset_matches_2_7_0_schema():
    """eval/helpdesk.evalset.json が EvalSet.model_validate を通る。"""
    eval_set = EvalSet.model_validate(_load_evalset_dict())
    assert eval_set.eval_set_id == "helpdesk_eval_set"
    assert len(eval_set.eval_cases) == 2

    # 静的な会話の内容を確認する
    case = eval_set.eval_cases[0]
    assert case.eval_id == "shinsei_remote_4days"
    inv = case.conversation[0]
    assert inv.invocation_id == "inv-1"
    assert inv.user_content.parts[0].text == "来月から週4日リモートワークにしたいのですが、申請できますか。"
    assert inv.final_response.parts[0].text == (
        "規程（RULE-010）では週3日を上限としています。そのため、現状では承認できません。"
    )
    tool_use = inv.intermediate_data.tool_uses[0]
    assert tool_use.name == "lookup_rules"
    assert tool_use.args == {"query": "リモートワーク 週4日"}
    assert case.session_input.app_name == "helpdesk_app"
    assert case.session_input.state == {"REHEARSAL": {"as_of_date": "2026-08-14"}}

    # シナリオ駆動データセット（実走は要APIキーのためスキーマ適合のみ確認）
    scenario_case = eval_set.eval_cases[1]
    assert scenario_case.conversation is None
    assert scenario_case.conversation_scenario.starting_prompt
    # user_persona の文字列は既定レジストリの ID（EXPERT/NOVICE/EVALUATOR）に
    # 限られ、検証時に UserPersona オブジェクトへ解決される
    assert scenario_case.conversation_scenario.user_persona.id == "NOVICE"


def test_free_text_user_persona_is_rejected():
    """自由記述のペルソナ文字列は既定レジストリに無いため NotFoundError。"""
    from google.adk.errors.not_found_error import NotFoundError
    from google.adk.evaluation.conversation_scenarios import ConversationScenario

    with pytest.raises(NotFoundError):
        ConversationScenario.model_validate(
            {
                "starting_prompt": "来月の海外出張のことで相談したいです。",
                "conversation_plan": "回答が出たら終える。",
                "user_persona": "出張準備に不慣れな社員",
            }
        )


# ---- EvalConfig（7.1.3 評価設定と反復実行：test_config.json 自動探索） ----


def test_eval_config_loaded_from_test_config_json():
    """pytest 経路の自動探索と同じ経路で eval/test_config.json が読める。

    find_config_for_test_file はテストファイルと同じディレクトリの
    test_config.json を探す。既定基準は response_match_score=0.8 のため、
    0.7 が得られればファイルが実際に読まれたと確定できる。
    """
    dummy_test_file = str(EVAL_DIR / "helpdesk.evalset.json")
    config = AgentEvaluator.find_config_for_test_file(dummy_test_file)
    assert isinstance(config, EvalConfig)
    assert config.criteria["tool_trajectory_avg_score"] == 1.0
    assert config.criteria["response_match_score"] == 0.7


def test_eval_config_default_when_file_absent():
    """設定ファイルが無ければ既定の EvalConfig が返る（既定基準の確認）。"""
    config = get_evaluation_criteria_or_default(None)
    assert config.criteria == {
        "tool_trajectory_avg_score": 1.0,
        "response_match_score": 0.8,
    }


# ---- conversation / conversation_scenario の排他（7.1.1 評価データセットを定義する） ----


def _static_case_dict() -> dict:
    return _load_evalset_dict()["eval_cases"][0]


def test_conversation_and_scenario_are_mutually_exclusive():
    """両方指定すると model_validator が ValidationError を出す。"""
    both = _static_case_dict()
    both["conversation_scenario"] = {
        "starting_prompt": "来月の海外出張のことで相談したいです。",
        "conversation_plan": "回答が出たら終える。",
    }
    with pytest.raises(ValidationError):
        EvalCase.model_validate(both)


def test_neither_conversation_nor_scenario_is_rejected():
    """どちらも指定しない場合も ValidationError（ちょうど一方が必須）。"""
    neither = _static_case_dict()
    del neither["conversation"]
    with pytest.raises(ValidationError):
        EvalCase.model_validate(neither)


# ---- 評価器レジストリ（7.1.2 三層の評価器／7.1.5 ドメイン固有の評価器） ----


def test_default_registry_has_local_metrics():
    """既定登録メトリクス名が取得でき、ローカル完結の2指標を含む。"""
    names = [
        info.metric_name
        for info in DEFAULT_METRIC_EVALUATOR_REGISTRY.get_registered_metrics()
    ]
    assert "tool_trajectory_avg_score" in names
    assert "response_match_score" in names


class _AlwaysOneEvaluator(Evaluator):
    """登録経路の確認用の最小カスタム評価器（判定ロジックは持たない）。"""

    def __init__(self, eval_metric: EvalMetric):
        self._eval_metric = eval_metric

    def evaluate_invocations(self, actual_invocations, expected_invocations):
        return EvaluationResult()


def test_register_custom_evaluator():
    """MetricEvaluatorRegistry.register_evaluator で登録し取り出せる。"""
    registry = MetricEvaluatorRegistry()
    metric_info = MetricInfo(
        metric_name="domain_sla_within_deadline",
        description="SLA期限の超過を検出するカスタムメトリクス（登録経路の検証用）",
        metric_value_info=MetricValueInfo(
            interval=Interval(min_value=0.0, max_value=1.0)
        ),
    )
    registry.register_evaluator(metric_info, _AlwaysOneEvaluator)

    evaluator = registry.get_evaluator(
        EvalMetric(metric_name="domain_sla_within_deadline", threshold=1.0)
    )
    assert isinstance(evaluator, _AlwaysOneEvaluator)
    names = [info.metric_name for info in registry.get_registered_metrics()]
    assert "domain_sla_within_deadline" in names


# ---- 繰り返し実行の既定回数（7.1.3 評価設定と反復実行：num_runs 既定値 2） ----


def test_default_num_runs_is_two():
    sig = inspect.signature(AgentEvaluator.evaluate)
    assert sig.parameters["num_runs"].default == 2
