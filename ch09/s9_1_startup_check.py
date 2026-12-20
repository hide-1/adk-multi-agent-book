"""第9章 9.1節『Cloud Run / Agent Runtimeへのデプロイ』

起動時に必須の環境変数、API キーの混入、観測設定の固定値を検査する。
模擬キーで変数の存在を確認する。キー文字列の形式は判定に使わない。

リポジトリのルートで `python -m ch09.s9_1_startup_check --offline` を実行する。
前提は Off（キー不要・通信なし）。
"""
from __future__ import annotations

import os
import sys
from typing import Mapping

REQUIRED = ("GOOGLE_GENAI_USE_ENTERPRISE", "GOOGLE_CLOUD_PROJECT",
            "GOOGLE_CLOUD_LOCATION", "TICKET_API_TOKEN")
# Vertex AI 経路は ADC（サービスアカウント）で認証するため、GOOGLE_API_KEY は本番に存在してはいけない。
# Secret Manager から注入する秘密は、外部チケット API 用の TICKET_API_TOKEN（REQUIRED 側）。
FORBIDDEN = ("GOOGLE_API_KEY",)
PINNED = {  # 観測系の固定値。Vertex AI 経路でだけ検査する
    "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS": "false",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "false",
    "ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN": "1",
}


def is_vertex(env: Mapping[str, str]) -> bool:
    """ADK と同じ判定。GOOGLE_GENAI_USE_ENTERPRISE が 1／true なら Vertex AI 経路。"""
    return env.get("GOOGLE_GENAI_USE_ENTERPRISE", "").lower() in ("1", "true")


def check_env(env: Mapping[str, str]) -> list[str]:
    """必須変数の欠落、Vertex AI 経路での API キー混入と固定値のずれを違反の一覧で返す。"""
    missing = [f"missing={k}" for k in REQUIRED if not env.get(k)]
    leaked = [f"forbidden={k}" for k in FORBIDDEN
              if is_vertex(env) and k in env]
    pinned = [f"pinned={k}" for k, v in PINNED.items()
              if is_vertex(env) and env.get(k, "").lower() != v]
    return missing + leaked + pinned


PROD_OK = {
    "GOOGLE_GENAI_USE_ENTERPRISE": "1",
    "GOOGLE_CLOUD_PROJECT": "my-project",
    "GOOGLE_CLOUD_LOCATION": "asia-northeast1",
    "TICKET_API_TOKEN": "dummy-token",
    "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS": "false",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "false",
    "ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN": "1",
}


def _section(title: str) -> None:
    print(f"\n########## {title} ##########")


def main() -> None:
    _section("(a) 正常: 必須4変数と固定3変数あり・GOOGLE_API_KEY なし")
    ok = check_env(PROD_OK)
    print("violations =", ok)
    assert ok == [], ok

    _section("(b) 欠落: TICKET_API_TOKEN を抜く／GOOGLE_CLOUD_LOCATION を空文字にする")
    missing_one = {k: v for k, v in PROD_OK.items() if k != "TICKET_API_TOKEN"}
    got = check_env(missing_one)
    print("TICKET_API_TOKEN 無し →", got)
    assert got == ["missing=TICKET_API_TOKEN"], got
    empty = dict(PROD_OK, GOOGLE_CLOUD_LOCATION="")
    got = check_env(empty)
    print("GOOGLE_CLOUD_LOCATION='' →", got)
    assert got == ["missing=GOOGLE_CLOUD_LOCATION"], got

    _section("(c) 混入: .env の焼き込みで GOOGLE_API_KEY が残っている")
    leaked = dict(PROD_OK, GOOGLE_API_KEY="dummy-api-key-for-startup-check")
    got = check_env(leaked)
    print("GOOGLE_API_KEY あり →", got)
    assert got == ["forbidden=GOOGLE_API_KEY"], got

    _section("(d) 欠落と混入が同時: 両方を返す")
    both = {k: v for k, v in leaked.items() if k != "GOOGLE_CLOUD_PROJECT"}
    got = check_env(both)
    print("→", got)
    assert got == ["missing=GOOGLE_CLOUD_PROJECT",
                   "forbidden=GOOGLE_API_KEY"], got
    upper = dict(leaked, GOOGLE_GENAI_USE_ENTERPRISE="TRUE")
    got = check_env(upper)
    print("GOOGLE_GENAI_USE_ENTERPRISE=TRUE →", got)
    assert got == ["forbidden=GOOGLE_API_KEY"], got

    _section("(e) AI Studio 経路: GOOGLE_GENAI_USE_ENTERPRISE=0 なら GOOGLE_API_KEY を許す")
    studio = dict(leaked, GOOGLE_GENAI_USE_ENTERPRISE="0")
    got = check_env(studio)
    print("USE_ENTERPRISE=0 + GOOGLE_API_KEY →", got)
    assert got == [], got
    assert not is_vertex(studio) and is_vertex(PROD_OK)
    studio_unpinned = {k: v for k, v in studio.items() if k not in PINNED}
    got = check_env(studio_unpinned)
    print("USE_ENTERPRISE=0 + 固定3変数なし →", got)
    assert got == [], got

    _section("(f) 固定値ずれ: Vertex AI 経路で観測系の値が既定と違う／未設定")
    drifted = dict(PROD_OK, ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS="true")
    got = check_env(drifted)
    print("CAPTURE_MESSAGE_CONTENT_IN_SPANS=true →", got)
    assert got == ["pinned=ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"], got
    unset = {k: v for k, v in PROD_OK.items()
             if k != "ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN"}
    got = check_env(unset)
    print("SCHEMA_VERSION_OPT_IN 未設定 →", got)
    assert got == ["pinned=ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN"], got
    upper_pin = dict(PROD_OK,
                     OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT="FALSE")
    got = check_env(upper_pin)
    print("OTEL_..._CAPTURE_MESSAGE_CONTENT=FALSE →", got)
    assert got == [], got
    worst = {k: v for k, v in drifted.items() if k != "GOOGLE_CLOUD_PROJECT"}
    worst["GOOGLE_API_KEY"] = "dummy-api-key-for-startup-check"
    got = check_env(worst)
    print("欠落+混入+ずれ →", got)
    assert got == ["missing=GOOGLE_CLOUD_PROJECT", "forbidden=GOOGLE_API_KEY",
                   "pinned=ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"], got

    _section("参考: 現在の環境変数に対する検査結果")
    here = check_env(os.environ)
    print("違反", len(here), "件:", here if here else "なし")
    print("この例では検査結果を表示する。デプロイ時は違反があれば起動を中止する。")

    print("\n=== OFFLINE PASS ===")


if __name__ == "__main__":
    if "--offline" in sys.argv:
        print("(このスクリプトは LLM を呼ばない。--offline の有無で挙動は同じ)")
    main()
