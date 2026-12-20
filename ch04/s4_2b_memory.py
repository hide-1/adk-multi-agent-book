"""第4章 4.2.4節「Memory ― セッション横断の永続記憶」

記憶の登録、load_memory と preload_memory による検索、日本語の単語分割の影響を比べます。

実行（リポジトリルート）
    python -m ch04.s4_2b_memory
前提 Key（GOOGLE_API_KEY を設定）。メモリサービスへの直接検索は Off（モデル呼び出しなし）です。
"""
from __future__ import annotations

import asyncio
import re

from google.adk.agents import LlmAgent
from google.adk.memory import InMemoryMemoryService
from google.adk.tools import load_memory, preload_memory

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL

USER = "memory-user"

# load_memory を持つエージェント。
recall_agent = LlmAgent(
    name="recall_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "あなたはユーザーの過去の会話を覚えているアシスタントです。"
        "過去の会話に関する質問をされたら、必ず load_memory ツールで検索してから答えてください。"
        "検索しても分からなければ「記憶にありません」と正直に答えてください。"
    ),
    tools=[load_memory],
)

# preload_memory を持つエージェント（比較用）。
preload_agent = LlmAgent(
    name="preload_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "あなたはユーザーの過去の会話を覚えているアシスタントです。"
        "与えられた過去の会話から分かることだけを答え、分からなければ「記憶にありません」と答えてください。"
    ),
    tools=[preload_memory],
)

plain_agent = LlmAgent(
    name="plain_agent",
    model=DEFAULT_MODEL,
    instruction="簡潔に答えてください。",
)


async def _seed_past_session(lab: Lab, session_id: str, utterance: str) -> None:
    """過去のセッションを1つ作り、そこで1ターン会話する。"""
    await lab.create_session(USER, session_id)
    await lab.send(plain_agent, USER, session_id, utterance)


async def check_a_load_memory(lab: Lab) -> None:
    section("(a) add_session_to_memory + load_memory でセッション横断の参照ができるか")
    # 過去のセッション。英語混じりで書くのは (d) の伏線（日本語だけだと検索に当たらない）。
    await _seed_past_session(
        lab,
        "past-1",
        "私のプロジェクトのコードネームは Pufferfish です。覚えておいてください。",
    )
    past = await lab.get_session(USER, "past-1")
    print("過去セッションの events 件数:", len(past.events))

    # ★ 明示的に記憶させる。ADKはこれを自動ではやらない。
    await lab.memory_service.add_session_to_memory(past)
    print("add_session_to_memory を実行した")

    # 別セッションから参照する。
    await lab.create_session(USER, "new-1")
    log = await lab.send(
        recall_agent, USER, "new-1", "私のプロジェクトの Pufferfish について教えて。"
    )
    print("呼ばれたツール:", log.called_tool_names)
    print("最終応答:", repr(log.final_text))
    print("load_memory が呼ばれた:", "load_memory" in log.called_tool_names)
    print("過去セッションの内容を参照できた:", "Pufferfish" in log.final_text)


async def check_b_forgot_to_add(lab: Lab) -> None:
    section("(b) add_session_to_memory を呼び忘れた場合")
    await _seed_past_session(
        lab, "past-2", "私の座席番号は Zone Q の 42 番です。覚えておいてください。"
    )
    # ここでは add_session_to_memory を呼ばない。
    await lab.create_session(USER, "new-2")
    log = await lab.send(recall_agent, USER, "new-2", "私の Zone の座席番号は何番でしたか。")
    print("呼ばれたツール:", log.called_tool_names)
    print("function_response:", log.function_responses)
    print("最終応答:", repr(log.final_text))
    print(
        "判定: load_memory は呼ばれるが memories は空、"
        "エージェントは「記憶にありません」相当の応答になるはず →",
        "42" not in log.final_text,
    )


async def check_c_preload_memory(lab: Lab) -> None:
    section("(c) preload_memory ツールでの参照")
    # preload_memory は「ユーザーの発話テキストそのもの」を検索クエリにして
    # 毎リクエスト自動で検索し、ヒットしたものを <PAST_CONVERSATIONS> として注入する。
    # モデルは呼び出しを選べない（function_call として現れない）。
    # c-1: 発話が純日本語 → キーワード一致が効かず、何も注入されない。
    await lab.create_session(USER, "new-3a")
    log1 = await lab.send(preload_agent, USER, "new-3a", "私のプロジェクトのコードネームは何ですか。")
    print("[c-1 純日本語の発話] 呼ばれたツール:", log1.called_tool_names)
    print("[c-1] 最終応答:", repr(log1.final_text))
    print("[c-1] 記憶を引けなかった:", "記憶にありません" in log1.final_text)

    # c-2: 発話に記憶側と一致する単語（Pufferfish）が含まれる → 注入される。
    await lab.create_session(USER, "new-3b")
    log2 = await lab.send(
        preload_agent, USER, "new-3b", "Pufferfish について私が以前言ったことを教えて。"
    )
    print("[c-2 一致語を含む発話] 呼ばれたツール:", log2.called_tool_names)
    print("[c-2] 最終応答:", repr(log2.final_text))
    print("[c-2] 記憶を引けた:", "記憶にありません" not in log2.final_text)
    print(
        "preload_memory は function_call として現れない（毎リクエストにADKが自動注入するため）:",
        log1.called_tool_names == [] and log2.called_tool_names == [],
    )


async def check_d_keyword_matching(lab: Lab) -> None:
    section("(d) InMemoryMemoryService の検索はキーワード一致 ― 日本語での落とし穴")
    # まず、サービスの検索実装が使っている単語分割をそのまま再現して見せる。
    # google/adk/memory/in_memory_memory_service.py の _extract_words_lower は
    # re.findall(r'\w+', text, re.UNICODE) で単語を切り出し、
    # クエリ側の単語がイベント側の単語集合に「完全一致で」含まれるかを見ている。
    ja = "私のプロジェクトのコードネームはPufferfishです"
    en = "My project codename is Pufferfish"
    print("日本語文の単語分割:", re.findall(r"\w+", ja, re.UNICODE))
    print("英語文の単語分割:", re.findall(r"\w+", en, re.UNICODE))
    print(
        "→ 日本語は空白で区切られないため、文がまるごと1単語になる。"
        "クエリ側も文単位でしか一致しないので、実質ヒットしない。"
    )

    # 日本語だけのセッションを保存し、日本語の検索語で見つかるかを確認する。
    await _seed_past_session(lab, "past-4", "私の好きな飲み物は麦茶です。覚えておいてください。")
    past4 = await lab.get_session(USER, "past-4")
    await lab.memory_service.add_session_to_memory(past4)

    direct = await lab.memory_service.search_memory(
        app_name=lab.app_name, user_id=USER, query="好きな飲み物"
    )
    print("search_memory('好きな飲み物') のヒット件数:", len(direct.memories))
    direct2 = await lab.memory_service.search_memory(
        app_name=lab.app_name, user_id=USER, query="麦茶"
    )
    print("search_memory('麦茶') のヒット件数:", len(direct2.memories))
    direct3 = await lab.memory_service.search_memory(
        app_name=lab.app_name, user_id=USER, query="Pufferfish"
    )
    print("search_memory('Pufferfish') のヒット件数:", len(direct3.memories))

    await lab.create_session(USER, "new-4")
    log = await lab.send(recall_agent, USER, "new-4", "私の好きな飲み物は何でしたか。")
    print("呼ばれたツール:", log.called_tool_names)
    print("最終応答:", repr(log.final_text))
    print("日本語だけの記憶を引けた:", "麦茶" in log.final_text)


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_2b", memory_service=InMemoryMemoryService())
    await check_a_load_memory(lab)
    await check_b_forgot_to_add(lab)
    await check_c_preload_memory(lab)
    await check_d_keyword_matching(lab)


if __name__ == "__main__":
    asyncio.run(_main())
