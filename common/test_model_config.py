"""モデル指定の集約が壊れていないことを確かめる（Off: キー不要・通信なし）。

環境変数 GEMINI_MODEL / GEMINI_LIGHT_MODEL（旧名 LAB_MODEL）の差し替えが全章に届くこと、
実行コードにモデル名の直書きが残っていないことを検査する。
実行例: python -m pytest common/test_model_config.py
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHAPTERS = ["ch02", "ch04", "ch05", "ch06", "ch08", "ch09"]
CONFIG_ENV = ("GEMINI_MODEL", "LAB_MODEL", "GEMINI_LIGHT_MODEL")


def _run(code: str, **env: str) -> str:
    """別プロセスで code を実行し stdout を返す。モデル関連の環境変数は env だけにそろえる。"""
    full = {k: v for k, v in os.environ.items() if k not in CONFIG_ENV}
    full.update(env)
    full["PYTHON_DOTENV_DISABLED"] = "1"  # 手元の .env が結果に混ざらないようにする
    full["PYTHONPATH"] = os.pathsep.join([str(ROOT / "scripts"), str(ROOT)])
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=full, capture_output=True, text=True, timeout=300
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    return proc.stdout.strip().splitlines()[-1]


def _models(**env: str) -> list[str]:
    out = _run("from common.harness import DEFAULT_MODEL, LIGHT_MODEL; print(DEFAULT_MODEL, LIGHT_MODEL)", **env)
    return out.split(" ")


@pytest.mark.parametrize(
    "env, expected",
    [
        ({}, ["gemini-3.6-flash", "gemini-3.5-flash-lite"]),
        ({"GEMINI_MODEL": "m-main", "GEMINI_LIGHT_MODEL": "m-light"}, ["m-main", "m-light"]),
        ({"LAB_MODEL": "m-legacy"}, ["m-legacy", "gemini-3.5-flash-lite"]),
        ({"GEMINI_MODEL": "m-new", "LAB_MODEL": "m-legacy"}, ["m-new", "gemini-3.5-flash-lite"]),
        ({"GEMINI_MODEL": "", "LAB_MODEL": "m-legacy"}, ["m-legacy", "gemini-3.5-flash-lite"]),
        ({"GEMINI_MODEL": "  ", "LAB_MODEL": "", "GEMINI_LIGHT_MODEL": " "}, ["gemini-3.6-flash", "gemini-3.5-flash-lite"]),
        ({"GEMINI_MODEL": " m-trim "}, ["m-trim", "gemini-3.5-flash-lite"]),
    ],
)
def test_env_resolution(env, expected):
    assert _models(**env) == expected


_COLLECT = """
import importlib, json
from google.adk.agents import BaseAgent, LlmAgent

def walk(a):
    if isinstance(a, LlmAgent):
        yield a
    for s in a.sub_agents:
        yield from walk(s)

mods = {
    "ch02": ["s2_3_sequential", "s2_4_parallel", "s2_5_loop", "s2_6_coordinator", "s2_7_hierarchical", "s2_8_review_critique", "s2_9_swarm"],
    "ch04": ["s4_2_core_concepts", "s4_3_function_tool", "s4_4b_mixed_tools", "s4_5_faq_agent"],
    "ch05": ["s5_1_delegation", "s5_2_workflow", "s5_3_state", "s5_5_helpdesk"],
    "ch06": ["s6_4_integration", "s6_6_itsm"],
}
out = {}
for ch, names in mods.items():
    models = set()
    for n in names:
        m = importlib.import_module(f"{ch}.{n}")
        for v in vars(m).values():
            if isinstance(v, BaseAgent):
                models.update(a.model for a in walk(v) if isinstance(a.model, str))
    out[ch] = sorted(models)

from ch09._helpdesk import build_helpdesk
out["ch09"] = sorted({a.model for a in walk(build_helpdesk())})
print(json.dumps(out))
"""


def test_custom_model_reaches_every_chapter():
    out = json.loads(_run(_COLLECT, GEMINI_MODEL="custom-main"))
    for chapter in ("ch02", "ch04", "ch05", "ch06", "ch09"):
        assert out[chapter] == ["custom-main"], (chapter, out[chapter])


def test_legacy_lab_model_reaches_chapters():
    out = json.loads(_run(_COLLECT, LAB_MODEL="legacy-main"))
    assert all(v == ["legacy-main"] for v in out.values()), out


@pytest.mark.parametrize(
    "env",
    [
        {"GEMINI_MODEL": "custom-main", "GEMINI_LIGHT_MODEL": "custom-light"},
        {"GEMINI_MODEL": "same-model", "GEMINI_LIGHT_MODEL": "same-model"},  # 同一 ID でも壊れない
        {},
    ],
)
def test_model_routing_offline_with_custom_models(env):
    code = (
        "import ch09.s9_4_model_routing as r; r.offline();"
        "from ch09._helpdesk import build_helpdesk, model_table;"
        "t = model_table(build_helpdesk(r.ROUTING));"
        "print(sorted(set(t.values())))"
    )
    out = _run(code, **env)
    light = env.get("GEMINI_LIGHT_MODEL", "gemini-3.5-flash-lite")
    heavy = env.get("GEMINI_MODEL", "gemini-3.6-flash")
    assert out == str(sorted({light, heavy}))


def _py_files() -> list[Path]:
    return [p for ch in CHAPTERS for p in sorted((ROOT / ch).rglob("*.py"))]


def test_no_raw_gemini_2_5_literals_in_code():
    """ch07 はオフライン固定の検査（ADK 本体の既定値の確認など）なので対象外。"""
    pat = re.compile(r"gemini-2\.5-flash(-lite)?")
    bad = []
    for p in _py_files():
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and pat.search(node.value):
                bad.append(f"{p.relative_to(ROOT)}:{node.lineno}")
    assert not bad, bad


def test_model_keyword_never_a_string_literal():
    bad = []
    for p in _py_files():
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.keyword) and node.arg == "model" and (
                isinstance(node.value, ast.Constant) and str(node.value.value).startswith("gemini")
            ):  # FakeModel(model="fake") などオフライン用の偽モデルは対象外
                bad.append(f"{p.relative_to(ROOT)}:{node.value.lineno}")
    assert not bad, bad


def test_no_gemini3_incompatible_sampling_params():
    """Gemini 3 系は temperature / top_p / top_k の指定を勧めない。サンプルコードに残さない。"""
    pat = re.compile(r"\b(temperature|top_p|top_k)\b")
    bad = [str(p.relative_to(ROOT)) for p in _py_files() if pat.search(p.read_text())]
    assert not bad, bad
