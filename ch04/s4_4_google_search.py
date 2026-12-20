"""第4章 4.4節「Agentic Search」

組み込みの Google Search を使い、回答に付く grounding の引用元を確認します。

実行（リポジトリルート）
    python -m ch04.s4_4_google_search
前提 Key + Srch（GOOGLE_API_KEY を設定し、Google Search を使用）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent
from google.adk.tools import google_search

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL

# tools に google_search を1つだけ渡す。
search_agent = LlmAgent(
    name="search_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "あなたは調査アシスタントです。事実を問われたら必ず google_search で調べ、"
        "分かったことを3行以内で答えてください。"
    ),
    tools=[google_search],
)


def dump_grounding(log) -> None:
    if not log.grounding:
        print("⚠️ grounding_metadata を持つイベントが1つもなかった")
        return
    for i, gm in enumerate(log.grounding):
        print(f"--- grounding_metadata[{i}] ---")
        print("  web_search_queries:", getattr(gm, "web_search_queries", None))
        chunks = getattr(gm, "grounding_chunks", None) or []
        print("  grounding_chunks 件数:", len(chunks))
        for j, ch in enumerate(chunks[:5]):
            web = getattr(ch, "web", None)
            if web is not None:
                print(f"    [{j}] title={getattr(web, 'title', None)!r} uri={getattr(web, 'uri', None)}")
        supports = getattr(gm, "grounding_supports", None) or []
        print("  grounding_supports 件数:", len(supports))
        if supports:
            s = supports[0]
            seg = getattr(s, "segment", None)
            print(
                "    [0] segment.text=",
                repr(getattr(seg, "text", None)),
                " chunk_indices=",
                getattr(s, "grounding_chunk_indices", None),
            )
        sep = getattr(gm, "search_entry_point", None)
        print(
            "  search_entry_point:",
            "あり（rendered_content のHTMLが入る。表示要件はGoogleの利用規約を参照）"
            if sep is not None
            else "なし",
        )


async def check_a_b_runs(lab: Lab) -> None:
    section("(a)(b) AI Studio 経路で google_search が動くか / イベントの見え方")
    await lab.create_session("u", "s-1")
    try:
        log = await lab.send(
            search_agent,
            "u",
            "s-1",
            "Google の Agent Development Kit (ADK) の最新の安定版バージョンは何ですか。",
        )
    except Exception as exc:  # noqa: BLE001  失敗内容そのものが検証結果
        print(f"⚠️ 実行が例外で停止した: {type(exc).__name__}: {exc}")
        return
    print("最終応答:", repr(log.final_text))
    print("function_calls（関数ツールとしての呼び出し）:", log.function_calls)
    print(
        "判定: google_search はモデル内蔵ツールなので function_call には現れない →",
        log.function_calls == [],
    )
    section("(c) グラウンディング情報の中身")
    dump_grounding(log)


async def check_d_multi_query(lab: Lab) -> None:
    section("(d) 複数クエリ（クエリ→評価→再クエリ）が観測できるか")
    await lab.create_session("u", "s-2")
    try:
        log = await lab.send(
            search_agent,
            "u",
            "s-2",
            "Google ADK の Workflow API と、従来の SequentialAgent の違いを調べて、"
            "それぞれの現在の推奨状況もあわせて教えてください。",
        )
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ 実行が例外で停止した: {type(exc).__name__}: {exc}")
        return
    print("最終応答:", repr(log.final_text[:400]))
    queries = []
    for gm in log.grounding:
        queries.extend(getattr(gm, "web_search_queries", None) or [])
    print("モデルが実際に投げた検索クエリ:", queries)
    print("クエリ本数:", len(queries))


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_4")
    await check_a_b_runs(lab)
    await check_d_multi_query(lab)


if __name__ == "__main__":
    asyncio.run(_main())
