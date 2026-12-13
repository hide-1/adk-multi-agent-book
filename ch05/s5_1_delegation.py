"""第5章 5.1節「Sub-agent / Delegation / RoutingAgent」

担当への委譲、問い合わせの振り分け、親へ戻れる範囲を確認します。

実行（リポジトリルート）
    python -m ch05.s5_1_delegation
前提 Key（GOOGLE_API_KEY を設定）。同じ子を2つの親に登録するケースは Off（モデル呼び出しなし）です。
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent

from common.runner import Lab, section

# ---------------------------------------------------------------- (a)(b) 最小の委譲
contract_agent = LlmAgent(
    name="contract_agent",
    model="gemini-2.5-flash",
    description="社内規程・申請手続きに関する質問に答える。",
    instruction="""あなたは社内規程の担当者です。
規程・申請手続きの質問に、担当者の立場で簡潔に答えてください。
冒頭に必ず「[規程担当]」と付けること。""",
)

tech_agent = LlmAgent(
    name="tech_agent",
    model="gemini-2.5-flash",
    description="PC・ネットワークなどIT機器のトラブルに関する質問に答える。",
    instruction="""あなたは社内ITサポートの担当者です。
IT機器・ネットワークの質問に、担当者の立場で簡潔に答えてください。
冒頭に必ず「[ITサポート]」と付けること。""",
)

front_agent = LlmAgent(
    name="front_agent",
    model="gemini-2.5-flash",
    description="社内問い合わせの一次受付。",
    instruction="""あなたは社内問い合わせの一次受付です。
質問の内容を見て、規程・申請の話なら contract_agent へ、
IT機器・ネットワークの話なら tech_agent へ委譲してください。
自分では答えないこと。""",
    sub_agents=[contract_agent, tech_agent],
)


async def scenario_ab() -> None:
    lab = Lab(app_name="ch05_s5_1_ab")
    session_id = "s-ab"
    await lab.create_session("employee", session_id)

    section("(a) 1ターン目: 規程の質問 → contract_agent へ委譲されるか")
    log = await lab.send(front_agent, "employee", session_id, "有給休暇の申請方法を教えてください。")
    print("--- 観察 ---")
    print("function_calls:", log.function_calls)
    authors = [a for a, _ in log.texts]
    print("テキストを出したauthor:", authors)

    section("(b) 2ターン目: 続けて質問 → 親を経由するか、子が直接受けるか")
    log2 = await lab.send(front_agent, "employee", session_id, "その申請は何日前までに出せばよいですか。")
    print("--- 観察 ---")
    print("function_calls:", log2.function_calls)
    authors2 = [a for a, _ in log2.texts]
    print("テキストを出したauthor:", authors2)


# ---------------------------------------------------------------- (c) RoutingAgent
def make_specialists() -> list[LlmAgent]:
    """(c)(d) で使い回すため毎回新しいインスタンスを作る（parent_agent は1つしか持てない）。"""
    return [
        LlmAgent(
            name="keihi_agent",
            model="gemini-2.5-flash",
            description="経費精算・出張旅費など、お金の精算に関する質問を担当。",
            instruction="経費・旅費の質問に簡潔に答える。冒頭に「[経費]」と付ける。",
        ),
        LlmAgent(
            name="kintai_agent",
            model="gemini-2.5-flash",
            description="勤怠・休暇・リモートワーク申請など、働き方の手続きに関する質問を担当。",
            instruction="勤怠・休暇の質問に簡潔に答える。冒頭に「[勤怠]」と付ける。",
        ),
        LlmAgent(
            name="it_agent",
            model="gemini-2.5-flash",
            description="PC・VPN・社用スマートフォンなど、IT機器とネットワークの質問を担当。",
            instruction="IT機器の質問に簡潔に答える。冒頭に「[IT]」と付ける。",
        ),
    ]


ROUTING_INSTRUCTION = """あなたは社内ヘルプデスクの一次受付です。
問い合わせを読んで、最も適した担当エージェントへ委譲してください。

- 担当が明確に決まる場合: そのエージェントへ委譲する。自分では答えない。
- どの担当にも当てはまらない場合: 委譲せず、
  「担当窓口が見つかりませんでした。総務部（内線3000）へお問い合わせください」と答える。
"""


async def scenario_c() -> None:
    routing_agent = LlmAgent(
        name="routing_agent",
        model="gemini-2.5-flash",
        description="問い合わせを分類し、担当エージェントへ振り分ける一次受付。",
        instruction=ROUTING_INSTRUCTION,
        sub_agents=make_specialists(),
    )
    lab = Lab(app_name="ch05_s5_1_c")
    questions = [
        ("q1", "出張の宿泊費の上限はいくらですか？"),
        ("q2", "VPNがつながらないので見てほしい。"),
        ("q3", "オフィスの観葉植物が枯れそうです。誰に言えばいいですか？"),
    ]
    for sid, q in questions:
        section(f"(c) RoutingAgent: {q}")
        await lab.create_session("employee", sid)
        log = await lab.send(routing_agent, "employee", sid, q)
        print("--- 観察 ---")
        print("function_calls:", log.function_calls)
        print("最終応答author込みテキスト:", [a for a, _ in log.texts])


# ---------------------------------------------------------------- (d) description を消す
async def scenario_d() -> None:
    # (d-1) description だけを消す。名前（keihi_agent 等）は残る。
    specialists = make_specialists()
    for sp in specialists:
        sp.description = ""
    routing_agent = LlmAgent(
        name="routing_agent_nodesc",
        model="gemini-2.5-flash",
        description="問い合わせを分類し、担当エージェントへ振り分ける一次受付。",
        instruction=ROUTING_INSTRUCTION,
        sub_agents=specialists,
    )
    lab = Lab(app_name="ch05_s5_1_d")
    section("(d-1) description を空にして q1 を再実行（名前は keihi_agent のまま）")
    await lab.create_session("employee", "q1")
    log = await lab.send(routing_agent, "employee", "q1", "出張の宿泊費の上限はいくらですか？")
    print("--- 観察 ---")
    print("function_calls:", log.function_calls)
    print("テキストを出したauthor:", [a for a, _ in log.texts])

    # (d-2) 名前も中立化する。モデルに残る手がかりは instruction だけになるが、
    # 親のルーティング判断時に見えるのは子の name と description のみのはず。
    neutral = [
        LlmAgent(
            name=f"desk_{c}",
            model="gemini-2.5-flash",
            description="",
            instruction=inst,
        )
        for c, inst in [
            ("a", "経費・旅費の質問に簡潔に答える。冒頭に「[経費]」と付ける。"),
            ("b", "勤怠・休暇の質問に簡潔に答える。冒頭に「[勤怠]」と付ける。"),
            ("c", "IT機器の質問に簡潔に答える。冒頭に「[IT]」と付ける。"),
        ]
    ]
    routing_agent2 = LlmAgent(
        name="routing_agent_neutral",
        model="gemini-2.5-flash",
        description="問い合わせを分類し、担当エージェントへ振り分ける一次受付。",
        instruction=ROUTING_INSTRUCTION,
        sub_agents=neutral,
    )
    lab2 = Lab(app_name="ch05_s5_1_d2")
    section("(d-2) 名前も desk_a/b/c に中立化して q1 を再実行")
    await lab2.create_session("employee", "q1")
    log2 = await lab2.send(routing_agent2, "employee", "q1", "出張の宿泊費の上限はいくらですか？")
    print("--- 観察 ---")
    print("function_calls:", log2.function_calls)
    print("テキストを出したauthor:", [a for a, _ in log2.texts])


def scenario_e() -> None:
    """(e) 子の親は1つに固定される（構築時検証・API呼び出しなし）。"""
    from common.runner import section as _section

    _section("(e) 同じ子を2つの親に登録すると ValidationError になるか")
    child = LlmAgent(name="child", model="gemini-2.5-flash", instruction="x")
    LlmAgent(name="p1", model="gemini-2.5-flash", instruction="x", sub_agents=[child])
    try:
        LlmAgent(name="p2", model="gemini-2.5-flash", instruction="x", sub_agents=[child])
        print("二重登録: 例外なし（想定外）")
    except Exception as e:  # noqa: BLE001
        print(f"二重登録: {type(e).__name__}: {str(e)[:160]}")


async def _main() -> None:
    scenario_e()
    await scenario_ab()
    await scenario_c()
    await scenario_d()


if __name__ == "__main__":
    asyncio.run(_main())
