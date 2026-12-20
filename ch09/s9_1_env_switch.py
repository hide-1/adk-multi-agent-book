"""第9章 9.1節『Cloud Run / Agent Runtimeへのデプロイ』

環境変数で Gemini API と Vertex AI を切り替え、ヘルプデスクの構成木を比較する。
模擬環境でクライアントの経路判定と、現行・旧環境変数の優先順位を確認する。

リポジトリのルートで `python -m ch09.s9_1_env_switch --offline` を実行する。
前提は Off（キー不要・通信なし）。
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from unittest.mock import patch

from google.adk.models.google_llm import Gemini
from google.adk.utils.variant_utils import GoogleLLMVariant, get_google_llm_variant

from ch09._helpdesk import build_helpdesk, describe_tree, section
from common.harness import DEFAULT_MODEL

ENV_AI_STUDIO = {"GOOGLE_GENAI_USE_ENTERPRISE": "0", "GOOGLE_API_KEY": "dummy-for-construction"}
ENV_VERTEX = {
    "GOOGLE_GENAI_USE_ENTERPRISE": "1",
    "GOOGLE_CLOUD_PROJECT": "demo-project",
    "GOOGLE_CLOUD_LOCATION": "asia-northeast1",
}
# Cloud Run に注入する3変数。Vertex AI の認証は ADC（Cloud Run のサービスアカウント）で行い、
# GOOGLE_API_KEY は使わない。Secret Manager から別途注入するのは TICKET_API_TOKEN など外部チケット API 用の秘密。
VERTEX_SWITCH_KEYS = ("GOOGLE_GENAI_USE_ENTERPRISE", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")


def _with_env(env: dict[str, str], drop: tuple[str, ...] = ()):
    """環境変数を差し替えたコンテキスト。drop は明示的に消す変数。"""
    ctx = patch.dict(os.environ, env, clear=False)
    ctx.start()
    for key in drop:
        os.environ.pop(key, None)
    return ctx


def snapshot_under(env: dict[str, str], drop: tuple[str, ...] = ()) -> tuple[list[dict], str, bool]:
    """env のもとでヘルプデスクを組み、構成木・ADK の経路判定・genai Client の判定を返す。"""
    ctx = _with_env(env, drop)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # Sequential/Loop/Parallel の DeprecationWarning は s9_4 で扱う
            agent = build_helpdesk()
        tree = describe_tree(agent)
        variant = get_google_llm_variant().value
        # Client の生成は cached_property なので、ここで初めて環境変数が読まれる。
        # Vertex 側でも ADC は Client 生成時点では要求されない（最初のリクエスト時に解決される）。
        vertexai = bool(Gemini(model=DEFAULT_MODEL).api_client.vertexai)
        return tree, variant, vertexai
    finally:
        ctx.stop()


def main() -> None:
    section("(a) 2つの環境変数セットで組んだ構成木の差分")
    tree_studio, variant_studio, vertex_studio = snapshot_under(ENV_AI_STUDIO)
    # Vertex AI の経路判定では旧変数を外し、現行の変数だけを使う。
    tree_vertex, variant_vertex, vertex_vertex = snapshot_under(ENV_VERTEX, drop=("GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"))
    for row in tree_studio:
        indent = "  " * row["depth"]
        extra = f" model={row['model']}" if row["model"] else ""
        extra += f" tools={row['tools']}" if row["tools"] else ""
        extra += f" max_iterations={row['max_iterations']}" if row["max_iterations"] else ""
        print(f"{indent}{row['name']} ({row['class']}){extra}")
    diff = [(a, b) for a, b in zip(tree_studio, tree_vertex) if a != b]
    print("行数:", len(tree_studio), "/", len(tree_vertex), " 差分行:", len(diff))
    assert tree_studio == tree_vertex, diff
    assert len(tree_studio) == 15, len(tree_studio)  # LlmAgent 11 + Sequential 2 + Loop 1 + Parallel 1

    section("(b) 経路の判定は構築時ではなく Client 生成時")
    print(f"AI Studio 環境: get_google_llm_variant={variant_studio}  Client.vertexai={vertex_studio}")
    print(f"Vertex 環境   : get_google_llm_variant={variant_vertex}  Client.vertexai={vertex_vertex}")
    assert variant_studio == GoogleLLMVariant.GEMINI_API.value and vertex_studio is False
    assert variant_vertex == GoogleLLMVariant.VERTEX_AI.value and vertex_vertex is True
    print("切り替えに使った変数:", json.dumps(VERTEX_SWITCH_KEYS, ensure_ascii=False))

    section("(c) 旧名 GOOGLE_GENAI_USE_VERTEXAI の扱い")
    ctx = _with_env({"GOOGLE_GENAI_USE_VERTEXAI": "1"}, drop=("GOOGLE_GENAI_USE_ENTERPRISE",))
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            variant_old = get_google_llm_variant().value
        msgs = [f"{w.category.__name__}: {w.message}" for w in caught]
        print("旧名のみ:", variant_old, msgs)
        assert variant_old == GoogleLLMVariant.VERTEX_AI.value
        assert any(w.category is DeprecationWarning for w in caught), msgs
    finally:
        ctx.stop()
    ctx = _with_env({"GOOGLE_GENAI_USE_VERTEXAI": "1", "GOOGLE_GENAI_USE_ENTERPRISE": "0", "GOOGLE_API_KEY": "dummy"})
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            vertexai = bool(Gemini(model=DEFAULT_MODEL).api_client.vertexai)
        msgs = [f"{w.category.__name__}: {str(w.message)[:80]}" for w in caught]
        print("新旧が食い違い（新=0, 旧=1）→ Client.vertexai =", vertexai, msgs)
        assert vertexai is False  # 新名が勝つ
        assert any("GOOGLE_GENAI_USE_ENTERPRISE will be used" in str(w.message) for w in caught), msgs
    finally:
        ctx.stop()

    print("\n=== OFFLINE PASS ===")


if __name__ == "__main__":
    if "--offline" in sys.argv:
        print("(このスクリプトは LLM を呼ばない。--offline の有無で挙動は同じ)")
    main()
