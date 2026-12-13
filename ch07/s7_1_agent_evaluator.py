"""第7章 7.1節『ADK evalで揺れる出力を判定する』

AgentEvaluator の既定値と静的ケースの評価結果を確認します。
実行: python -m pytest ch07/s7_1_agent_evaluator.py
前提: Off
"""

import inspect

import pytest
from google.adk.evaluation import AgentEvaluator


def test_evaluate_signature_matches_documented_form():
    sig = inspect.signature(AgentEvaluator.evaluate)
    params = sig.parameters
    # 必須は agent_module と eval_dataset_file_path_or_dir の 2 つ
    required = [
        n
        for n, p in params.items()
        if p.default is inspect.Parameter.empty
    ]
    assert required == ["agent_module", "eval_dataset_file_path_or_dir"]
    # 既定実行回数は 2
    assert params["num_runs"].default == 2
    assert params["print_detailed_results"].default is True
    assert inspect.iscoroutinefunction(AgentEvaluator.evaluate)


@pytest.mark.asyncio
async def test_agent_evaluator_runs_without_api_key():
    """非LLM評価器のみなら AgentEvaluator.evaluate もキーなしで完走する。

    失敗時は内部の assert がメッセージ付き AssertionError を送出するため、
    正常リターン＝全指標がしきい値を満たしたことを意味する。
    """
    await AgentEvaluator.evaluate(
        agent_module="ch07.helpdesk_app",
        eval_dataset_file_path_or_dir="ch07/eval/helpdesk_static.evalset.json",
        num_runs=1,
    )
