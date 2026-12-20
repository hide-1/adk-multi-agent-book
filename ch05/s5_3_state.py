"""第5章 5.3節「状態管理とコンテキスト伝搬の実装」

親子間の state の共有、include_contents の違い、メモリでの情報検索を確認します。

実行（リポジトリルート）
    python -m ch05.s5_3_state
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.memory import InMemoryMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import ToolContext, preload_memory
from google.genai import types

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL


# ---------------------------------------------------------------- (a) 書き込み3経路
def record_ticket(category: str, tool_context: ToolContext) -> dict:
    """問い合わせのカテゴリを受け付け、チケット番号を発行して state に記録する。

    Args:
        category: 問い合わせのカテゴリ名。
    """
    ticket_id = f"TCK-{len(tool_context.state.to_dict()) + 100}"
    tool_context.state["ticket_id"] = ticket_id
    tool_context.state["category"] = category
    return {"status": "ok", "ticket_id": ticket_id}


receptionist = LlmAgent(
    name="receptionist",
    model=DEFAULT_MODEL,
    description="問い合わせを受け付けてチケットを発行する。",
    instruction="""問い合わせのカテゴリを1語で判断し、record_ticket ツールで受け付けてください。
受付が済んだら「受け付けました」とだけ出力すること。""",
    tools=[record_ticket],
)

confirmer = LlmAgent(
    name="confirmer",
    model=DEFAULT_MODEL,
    description="受付内容の確認文を作る。",
    instruction="""次の受付内容から、{user_name}さん宛の確認文を2行以内で作ってください。

チケット番号: {ticket_id}
カテゴリ: {category}""",
    include_contents="none",
    output_key="confirmation",
)

reception_flow = SequentialAgent(name="reception_flow", sub_agents=[receptionist, confirmer])


async def scenario_a() -> None:
    lab = Lab(app_name="ch05_s5_3_a")
    session_id = "s-a"
    # 経路1: 初期値。アプリ側が知っている情報はセッション作成時に入れる。
    await lab.create_session("employee", session_id, state={"user_name": "佐藤"})
    section("(a) 初期値・ツール書き込み・output_key の3経路と {var} 読み出し")
    log = await lab.send(
        reception_flow, "employee", session_id, "VPNがつながりません。調べてもらえますか。"
    )
    print("--- 観察 ---")
    session = await lab.get_session("employee", session_id)
    print("実行後の state:", dict(session.state))
    # state_delta の観測: どのイベントがどのキーを書いたか
    for ev in session.events:
        delta = ev.actions.state_delta if ev.actions else None
        if delta:
            print(f"state_delta by {ev.author}: {dict(delta)}")


# ---------------------------------------------------------------- (b) transferをまたぐ共有
def save_pc_model(pc_model: str, tool_context: ToolContext) -> dict:
    """ユーザーの使っているPCの機種名を記録する。

    Args:
        pc_model: PCの機種名。
    """
    tool_context.state["pc_model"] = pc_model
    return {"status": "ok"}


def make_it_desk() -> LlmAgent:
    return LlmAgent(
        name="it_desk",
        model=DEFAULT_MODEL,
        description="PCなどIT機器の問い合わせを担当。",
        instruction="""IT機器の問い合わせ担当です。
ユーザーがPCの機種名を伝えてきたら、必ず save_pc_model ツールで記録してから答えてください。
冒頭に「[IT]」と付けること。""",
        tools=[save_pc_model],
    )


def make_buppin_desk() -> LlmAgent:
    return LlmAgent(
        name="buppin_desk",
        model=DEFAULT_MODEL,
        description="備品・周辺機器の購入申請を担当。",
        instruction="""備品購入の担当です。ユーザーのPC機種は {pc_model?} です。
機種が分かっている場合は、聞き返さずにその機種を前提に答えてください。
冒頭に「[備品]」と付けること。""",
    )


async def scenario_b() -> None:
    router = LlmAgent(
        name="desk_router",
        model=DEFAULT_MODEL,
        description="問い合わせを分類し、担当へ振り分ける。",
        instruction="IT機器のトラブルは it_desk へ、備品購入は buppin_desk へ委譲してください。自分では答えないこと。",
        sub_agents=[make_it_desk(), make_buppin_desk()],
    )
    lab = Lab(app_name="ch05_s5_3_b")
    session_id = "s-b"
    await lab.create_session("employee", session_id)

    section("(b-1) 1ターン目: it_desk がツールで pc_model を state に書く")
    await lab.send(
        router, "employee", session_id,
        "PCの調子が悪いです。機種はThinkPad X1 Carbonです。再起動したら直りましたが報告しておきます。",
    )
    session = await lab.get_session("employee", session_id)
    print("--- 観察 ---")
    print("state['pc_model'] =", session.state.get("pc_model"))

    section("(b-2) 2ターン目: buppin_desk が {pc_model?} を読んで答えるか")
    log2 = await lab.send(
        router, "employee", session_id,
        "このPCに合う外付けドックを購入申請したいです。どれを選べばいいですか。",
    )
    print("--- 観察 ---")
    print("function_calls:", log2.function_calls)
    print("最終応答に機種名が含まれるか:", "X1" in log2.final_text or "ThinkPad" in log2.final_text)


# ---------------------------------------------------------------- (c) Session → Memory
async def scenario_c() -> None:
    memory_service = InMemoryMemoryService()
    session_service = InMemorySessionService()
    app_name = "ch05_s5_3_c"

    helpdesk = LlmAgent(
        name="helpdesk",
        model=DEFAULT_MODEL,
        description="社内ヘルプデスク。",
        instruction="""社内ヘルプデスクです。過去の問い合わせが記憶にあれば、それを踏まえて答えてください。
記憶に無いことは正直に「初めての問い合わせですね」と言うこと。""",
        tools=[preload_memory],
    )
    runner = Runner(
        agent=helpdesk,
        app_name=app_name,
        session_service=session_service,
        memory_service=memory_service,
    )

    async def send(session_id: str, text: str) -> str:
        message = types.Content(role="user", parts=[types.Part(text=text)])
        final = ""
        async for ev in runner.run_async(user_id="employee", session_id=session_id, new_message=message):
            if ev.is_final_response() and ev.content and ev.content.parts:
                final = ev.content.parts[0].text or ""
        return final

    async def promote_to_memory(session_id: str) -> None:
        """会話の区切りで呼び、セッションを長期記憶へ昇格させる。"""
        session = await session_service.get_session(
            app_name=app_name, user_id="employee", session_id=session_id
        )
        await memory_service.add_session_to_memory(session)

    section("(c) セッション1で相談 → Memoryへ昇格 → 新セッションで参照")
    await session_service.create_session(app_name=app_name, user_id="employee", session_id="day1")
    r1 = await send("day1", "VPN error 619 が出て接続できません。")
    print("[day1 応答]", r1[:100])

    # 昇格は自動では起きない。アプリ側で明示的に呼ぶ。
    await promote_to_memory("day1")

    # (c-1) 自然な日本語で聞く。「VPN」が日本語文に埋め込まれているため、
    # 空白区切りのキーワード一致では検索語として切り出されない想定。
    await session_service.create_session(app_name=app_name, user_id="employee", session_id="day2a")
    r2a = await send("day2a", "先日のVPNの件、また同じエラーが出ました。")
    print("[day2a 応答]", r2a[:120])
    print("--- 観察 (c-1) 自然文クエリで過去の問い合わせ（619）に触れたか:", "619" in r2a)

    # (c-2) 空白で区切られた語（VPN / error / 619）を含む聞き方。
    await session_service.create_session(app_name=app_name, user_id="employee", session_id="day2b")
    r2b = await send("day2b", "VPN error 619 がまた出ました。前回と同じ対処でよいですか。")
    print("[day2b 応答]", r2b[:200])
    print("--- 観察 (c-2) キーワード形クエリで過去の問い合わせに触れたか:", "619" in r2b and ("前回" in r2b or "以前" in r2b or "過去" in r2b))


async def _main() -> None:
    await scenario_a()
    await scenario_b()
    await scenario_c()


if __name__ == "__main__":
    asyncio.run(_main())
