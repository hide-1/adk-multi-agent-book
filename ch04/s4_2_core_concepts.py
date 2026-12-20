"""第4章 4.2節「ADKのコア概念」

マルチターンの会話履歴、セッション間の分離、output_key による状態保存を確認します。

実行（リポジトリルート）
    python -m ch04.s4_2_core_concepts
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL

# (a) 最小構成のエージェント。
root_agent = LlmAgent(
    name="minimal_agent",
    model=DEFAULT_MODEL,
    instruction="あなたは簡潔に答えるアシスタントです。1文で答えてください。",
)


async def check_a_minimal_agent(lab: Lab) -> None:
    section("(a) name / model / instruction だけの最小 LlmAgent")
    await lab.create_session("user-a", "s-a")
    log = await lab.send(root_agent, "user-a", "s-a", "ADKとは何の略ですか。")
    print("最終応答:", repr(log.final_text))
    print("判定: 例外なく最終応答が返る →", bool(log.final_text.strip()))


async def check_b_session_memory(lab: Lab) -> None:
    section("(b) 同一セッション内での状態（会話履歴）の保持")
    await lab.create_session("user-b", "s-b1")
    await lab.send(root_agent, "user-b", "s-b1", "私の飼っている猫の名前は『クロ』です。覚えてください。")
    log2 = await lab.send(root_agent, "user-b", "s-b1", "私の猫の名前は何でしたか。")
    print("最終応答:", repr(log2.final_text))
    remembered = "クロ" in log2.final_text
    print("2ターン目で1ターン目の情報を参照できた:", remembered)

    session = await lab.get_session("user-b", "s-b1")
    print("session.id:", session.id)
    print("session.events 件数:", len(session.events))
    for i, ev in enumerate(session.events):
        text = ""
        if ev.content and ev.content.parts and ev.content.parts[0].text:
            text = ev.content.parts[0].text.strip().replace("\n", " ")[:40]
        print(f"  events[{i}] author={ev.author} text={text!r}")
    print("session.state:", dict(session.state))


async def check_c_session_isolation(lab: Lab) -> None:
    section("(c) 同一 user_id・別 session_id での履歴の分離")
    # (b) と同じ user_id 'user-b' のまま、別セッション s-b2 を作る。
    await lab.create_session("user-b", "s-b2")
    log = await lab.send(
        root_agent,
        "user-b",
        "s-b2",
        "私の猫の名前は何でしたか。分からなければ「分かりません」とだけ答えてください。",
    )
    print("最終応答:", repr(log.final_text))
    leaked = "クロ" in log.final_text
    print("別セッションに前セッションの情報が漏れた:", leaked)
    print("期待値は False（会話履歴はセッション単位で分離）")

    s1 = await lab.get_session("user-b", "s-b1")
    s2 = await lab.get_session("user-b", "s-b2")
    print(f"s-b1 の events 件数={len(s1.events)} / s-b2 の events 件数={len(s2.events)}")
    print(
        "同じ user_id でも session_id ごとに events が独立していることを確認"
        f"（同一オブジェクトではない: {s1 is not s2}）"
    )


async def check_d_state_vs_history(lab: Lab) -> None:
    section("(d) 会話履歴（events）と session.state の書かれ方の違い")
    # output_key を付けたエージェント。最終応答が state に写る。
    keyed_agent = LlmAgent(
        name="keyed_agent",
        model=DEFAULT_MODEL,
        instruction="ユーザーの言った動物名だけを1語で出力せよ。",
        output_key="last_animal",
    )
    await lab.create_session("user-d", "s-d")
    await lab.send(keyed_agent, "user-d", "s-d", "私はカピバラが好きです。")
    session = await lab.get_session("user-d", "s-d")
    print("session.state:", dict(session.state))
    print(
        "判定: output_key を付けたときだけ state にキーが現れる →",
        "last_animal" in session.state,
    )


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_2")
    await check_a_minimal_agent(lab)
    await check_b_session_memory(lab)
    await check_c_session_isolation(lab)
    await check_d_state_vs_history(lab)


if __name__ == "__main__":
    asyncio.run(_main())
