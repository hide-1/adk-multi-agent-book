"""第7章 7.1節『ADK evalで揺れる出力を判定する』

静的ケースを adk eval に渡し、合否と終了コードを比較します。
実行: python -m pytest ch07/s7_1_adk_eval_cli.py
前提: Off
"""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ADK_BIN = Path(sys.executable).parent / "adk"


def _run_adk_eval(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    # 万一環境にキーがあっても「キーなし」を再現する
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"):
        env.pop(key, None)
    return subprocess.run(
        [str(ADK_BIN), "eval", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_adk_eval_completes_without_api_key_on_non_llm_metrics():
    """静的会話ケース＋非LLM評価器なら adk eval がキーなしで完走し PASS する。"""
    result = _run_adk_eval(
        "ch07/helpdesk_app",
        "ch07/eval/helpdesk.evalset.json:shinsei_remote_4days",
        "--config_file_path",
        "ch07/eval/test_config.json",
        "--print_detailed_results",
    )
    assert result.returncode == 0, result.stderr
    assert "Tests passed: 1" in result.stdout
    assert "Tests failed: 0" in result.stdout
    assert "Overall Eval Status: PASSED" in result.stdout
    # 個別指標の判定行（スコアとしきい値）もサマリに出る
    assert (
        "Metric: tool_trajectory_avg_score, Status: PASSED, Score: 1.0, Threshold: 1.0"
        in result.stdout
    )
    assert (
        "Metric: response_match_score, Status: PASSED, Score: 1.0, Threshold: 0.7"
        in result.stdout
    )


def test_adk_eval_auto_discovers_test_config_next_to_evalset():
    """--config_file_path を省くと evalset と同じディレクトリの test_config.json が使われる。"""
    result = _run_adk_eval(
        "ch07/helpdesk_app",
        "ch07/eval/helpdesk.evalset.json:shinsei_remote_4days",
    )
    assert result.returncode == 0, result.stderr
    # test_config.json の response_match_score: 0.7 が反映される
    assert "'response_match_score': 0.7" in result.stdout
    assert "Tests passed: 1" in result.stdout


def _failing_evalset(tmp_path):
    import json

    source = REPO_ROOT / "ch07/eval/helpdesk_static.evalset.json"
    data = json.loads(source.read_text())
    data["eval_cases"][0]["conversation"][0]["intermediate_data"]["tool_uses"][0]["name"] = "wrong_tool"
    path = tmp_path / "failure.evalset.json"
    path.write_text(json.dumps(data, ensure_ascii=False))
    return path


def test_failed_eval_returns_zero_with_and_without_details(tmp_path):
    evalset = _failing_evalset(tmp_path)
    for details in ((), ("--print_detailed_results",)):
        result = _run_adk_eval(
            "ch07/helpdesk_app", str(evalset),
            "--config_file_path", "ch07/eval/test_config.json", *details,
        )
        assert "Tests failed: 1" in result.stdout, result.stdout + result.stderr
        assert result.returncode == 0, result.stderr


def test_ci_summary_gate_handles_pass_failure_and_cli_error(tmp_path):
    evalset = _failing_evalset(tmp_path)
    env = dict(os.environ)
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"):
        env.pop(key, None)
    env["PATH"] = str(ADK_BIN.parent) + os.pathsep + env["PATH"]
    script = '''adk eval ch07/helpdesk_app "$1" \\
  --config_file_path ch07/eval/test_config.json | tee "$2"
grep -qx '  Tests failed: 0' "$2"'''
    cases = [
        ("ch07/eval/helpdesk_static.evalset.json", 0),
        (str(evalset), 1),
        (str(tmp_path / "missing.evalset.json"), 1),
    ]
    for dataset, expected in cases:
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script,
             "bash", dataset, str(tmp_path / "eval.log")],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300,
        )
        assert (result.returncode == 0) == (expected == 0), result.stdout + result.stderr


def test_agent_evaluator_failure_makes_pytest_fail(tmp_path):
    evalset = _failing_evalset(tmp_path)
    test_file = tmp_path / "test_failed_eval.py"
    test_file.write_text(
        "import pytest\n"
        "from google.adk.evaluation import AgentEvaluator\n"
        "@pytest.mark.asyncio\n"
        "async def test_eval():\n"
        "    await AgentEvaluator.evaluate(\n"
        "        agent_module='ch07.helpdesk_app',\n"
        f"        eval_dataset_file_path_or_dir={str(evalset)!r},\n"
        "        num_runs=1)\n"
    )
    env = dict(os.environ)
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"):
        env.pop(key, None)
    pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        os.pathsep.join((str(REPO_ROOT), pythonpath)) if pythonpath else str(REPO_ROOT)
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", str(test_file)],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "AssertionError" in result.stdout
    assert "1 failed" in result.stdout
