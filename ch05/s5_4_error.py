"""第5章 5.4節「エラーハンドリングとフォールバック」

担当の失敗時のフォールバック、再試行、部分障害、タイムアウトを試します。

実行（リポジトリルート）
    python -m ch05.s5_4_error
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent
from google.adk.apps import App
from google.adk.plugins import ReflectAndRetryToolPlugin
from google.adk.runners import Runner
from google.genai import types

from common.runner import Lab, section

# ---------------------------------------------------------------- (a-1) 代替経路
def lookup_contract_db(query: str) -> dict:
    """契約規程データベースを検索する。

    Args:
        query: 検索キーワード。
    """
    # 検証用: 規程DBの一時障害を固定で再現する
    return {
        "status": "error",
        "error_message": "規程DBに接続できませんでした（タイムアウト）。",
    }


def make_fallback_pair() -> tuple[LlmAgent, LlmAgent]:
    contract_desk = LlmAgent(
        name="contract_desk",
        model="gemini-2.5-flash",
        description="契約・規程の問い合わせを担当。",
        instruction="""契約・規程の担当です。必ず lookup_contract_db ツールで規程を調べてから答えてください。
ツールが status: error を返したら、自分では答えず transfer_to_agent で general_desk へ引き継ぐこと。""",
        tools=[lookup_contract_db],
    )
    general_desk = LlmAgent(
        name="general_desk",
        model="gemini-2.5-flash",
        description="どの担当にも当てはまらない、または担当が対応できない問い合わせの受け皿。",
        instruction="""汎用の受け皿担当です。専門の担当が使うシステムに障害が起きている可能性があります。
規程の内容は答えず、「現在システムの問題で規程を確認できない」ことを伝え、
総務部（内線3000）への問い合わせを案内してください。冒頭に「[汎用]」と付けること。""",
    )
    return contract_desk, general_desk


async def scenario_a1() -> None:
    contract_desk, general_desk = make_fallback_pair()
    router = LlmAgent(
        name="router",
        model="gemini-2.5-flash",
        description="問い合わせの一次受付。",
        instruction="契約・規程の質問は contract_desk へ委譲する。自分では答えない。",
        sub_agents=[contract_desk, general_desk],
    )
    lab = Lab(app_name="ch05_s5_4_a1")
    section("(a-1) ツール失敗 → 汎用担当への代替経路（ピアへのtransfer）")
    await lab.create_session("employee", "s-a1")
    log = await lab.send(router, "employee", "s-a1", "業務委託契約の押印ルールを教えてください。")
    print("--- 観察 ---")
    print("function_calls:", log.function_calls)
    print("テキストを出したauthor:", [a for a, _ in log.texts])


# ---------------------------------------------------------------- (a-2) App単位のリトライ
FLAKY_CALLS: list[int] = []


def lookup_inventory(item: str) -> dict:
    """備品の在庫を調べる。1回目は必ず失敗し、2回目から成功する（検証用）。

    Args:
        item: 備品名。
    """
    FLAKY_CALLS.append(1)
    if len(FLAKY_CALLS) == 1:
        raise ConnectionError("在庫システムに接続できません（一時障害の再現）")
    return {"status": "ok", "item": item, "stock": 3}


async def scenario_a2() -> None:
    FLAKY_CALLS.clear()
    inventory_desk = LlmAgent(
        name="inventory_desk",
        model="gemini-2.5-flash",
        description="備品の在庫照会を担当。",
        instruction="lookup_inventory ツールで在庫を調べて答える。冒頭に「[在庫]」と付ける。",
        tools=[lookup_inventory],
    )
    router = LlmAgent(
        name="router2",
        model="gemini-2.5-flash",
        description="問い合わせの一次受付。",
        instruction="備品在庫の質問は inventory_desk へ委譲する。自分では答えない。",
        sub_agents=[inventory_desk],
    )
    app = App(
        name="ch05_s5_4_a2",
        root_agent=router,
        plugins=[ReflectAndRetryToolPlugin(max_retries=2)],
    )
    lab = Lab(app_name="ch05_s5_4_a2")
    section("(a-2) App単位の ReflectAndRetryToolPlugin がサブエージェントのツールにも効くか")
    await lab.create_session("employee", "s-a2")
    log = await lab.send(router, "employee", "s-a2", "モニターの在庫はありますか。", app=app)
    print("--- 観察 ---")
    print("lookup_inventory の実呼び出し回数:", len(FLAKY_CALLS))
    print("最終応答の冒頭:", log.final_text[:80])


# ---------------------------------------------------------------- (b) 失敗の伝搬と局所化
def check_rule_raise(topic: str) -> dict:
    """規程を照会する（検証用: 必ず例外を投げる）。

    Args:
        topic: 照会する話題。
    """
    raise ConnectionError("規程DBに接続できません")


def check_rule_dict(topic: str) -> dict:
    """規程を照会する（検証用: 必ず error dict を返す）。

    Args:
        topic: 照会する話題。
    """
    return {"status": "error", "error_message": "規程DBに接続できません"}


def make_pipeline(rule_tool) -> SequentialAgent:
    extractor = LlmAgent(
        name="extractor",
        model="gemini-2.5-flash",
        description="申請内容の要点を抜き出す。",
        instruction="ユーザーの申請内容から、何の申請かを1行で抜き出してください。",
        output_key="request_summary",
    )
    rule_checker = LlmAgent(
        name="rule_checker",
        model="gemini-2.5-flash",
        description="規程を照会する。",
        instruction="""申請「{request_summary}」について、ツールで規程を照会してください。
ツールが status: error を返したら、「規程照会不可: 」に続けてエラー内容を1行で出力すること。""",
        include_contents="none",
        tools=[rule_tool],
        output_key="rule_result",
    )
    answerer = LlmAgent(
        name="answerer",
        model="gemini-2.5-flash",
        description="回答を作る。",
        instruction="""申請「{request_summary}」への回答を作ってください。規程照会の結果は「{rule_result}」です。
照会結果が「規程照会不可」で始まる場合は、規程の内容には触れず、
確認でき次第折り返す旨と総務部（内線3000）の案内だけを2行で出力すること。""",
        include_contents="none",
        output_key="final_answer",
    )
    return SequentialAgent(name="apply_pipeline", sub_agents=[extractor, rule_checker, answerer])


async def scenario_b() -> None:
    lab = Lab(app_name="ch05_s5_4_b")

    section("(b-1) 段の中でツールが例外を投げる → 後段は実行されるか")
    await lab.create_session("employee", "s-b1")
    try:
        await lab.send(
            make_pipeline(check_rule_raise), "employee", "s-b1", "私物モニターの持ち込み申請をしたいです。"
        )
    except Exception as e:  # noqa: BLE001
        print(f"例外で停止: {type(e).__name__}: {e}")
    session = await lab.get_session("employee", "s-b1")
    print("実行が届いた段（stateのキー）:", sorted(session.state.keys()))

    section("(b-2) 同じ失敗を error dict に畳む → 後段まで届いて縮退出力になるか")
    await lab.create_session("employee", "s-b2")
    log = await lab.send(
        make_pipeline(check_rule_dict), "employee", "s-b2", "私物モニターの持ち込み申請をしたいです。"
    )
    session = await lab.get_session("employee", "s-b2")
    print("--- 観察 ---")
    print("実行が届いた段（stateのキー）:", sorted(session.state.keys()))
    print("最終回答:", log.final_text.strip()[:120])


# ---------------------------------------------------------------- (b-3) 並列の部分失敗
def search_rules(query: str) -> dict:
    """規程ナレッジを検索する（検証用: 必ず失敗する）。

    Args:
        query: 検索キーワード。
    """
    return {"status": "error", "error_message": "規程ナレッジに接続できません"}


def search_faq(query: str) -> dict:
    """FAQナレッジを検索する（検証用: 固定のヒットを返す）。

    Args:
        query: 検索キーワード。
    """
    return {"status": "ok", "hits": ["FAQ-002: リモートワークは週3日まで。前営業日17時までに勤怠システムから申請。"]}


def search_tickets(query: str) -> dict:
    """過去チケットを検索する（検証用: 固定のヒットを返す）。

    Args:
        query: 検索キーワード。
    """
    return {"status": "ok", "hits": ["TCK-88: 海外からのリモートワーク可否は情シスとの事前確認が必要だった。"]}


def make_source_agent(name: str, desc: str, tool, key: str) -> LlmAgent:
    return LlmAgent(
        name=name,
        model="gemini-2.5-flash",
        description=desc,
        instruction=f"""あなたは情報源の照会係です。質問に自分で答えてはいけません。
回答できるかどうかの判断もしないこと。やることは次の2つだけです。
1. 質問から検索キーワードを作り、必ず {tool.__name__} ツールで1回検索する。
2. ツールの結果の要点を2行以内で出力する。
   status: error の場合は「取得不可: 」に続けてエラー内容を1行で出力する。""",
        tools=[tool],
        output_key=key,
    )


async def scenario_b3() -> None:
    fanout = ParallelAgent(
        name="source_fanout",
        sub_agents=[
            make_source_agent("rules_source", "規程ナレッジ検索。", search_rules, "rules_hits"),
            make_source_agent("faq_source", "FAQ検索。", search_faq, "faq_hits"),
            make_source_agent("tickets_source", "過去チケット検索。", search_tickets, "ticket_hits"),
        ],
    )
    reporter = LlmAgent(
        name="reporter",
        model="gemini-2.5-flash",
        description="検索結果を統合して回答を作る。",
        instruction="""3つの情報源の結果からユーザーへの回答を作ってください。
「取得不可」の情報源があれば、その内容は推測で補わず、
回答の末尾に「※規程は現在確認できないため、確定前に総務部へ確認してください」の形で欠損を明示すること。

規程: {rules_hits}
FAQ: {faq_hits}
過去チケット: {ticket_hits}""",
        include_contents="none",
    )
    gather = SequentialAgent(name="gather_and_report", sub_agents=[fanout, reporter])
    lab = Lab(app_name="ch05_s5_4_b3")
    section("(b-3) 並列3ソースのうち1本失敗 → 欠損として通す統合")
    await lab.create_session("employee", "s-b3")
    log = await lab.send(gather, "employee", "s-b3", "来月、海外からリモートワークしてもいいですか。")
    print("--- 観察 ---")
    session = await lab.get_session("employee", "s-b3")
    for key in ("rules_hits", "faq_hits", "ticket_hits"):
        print(f"state[{key!r}] = {str(session.state.get(key))[:60]!r}")
    print("最終回答:", log.final_text.strip()[:200])


# ---------------------------------------------------------------- (c) タイムアウト
async def scenario_c() -> None:
    slow_stage = LlmAgent(
        name="slow_stage",
        model="gemini-2.5-flash",
        description="時間のかかる段（検証用にタイムアウトを極端に短くする）。",
        instruction="ユーザーの依頼内容を要約してください。",
        output_key="slow_summary",
        timeout=0.05,
    )
    next_stage = LlmAgent(
        name="next_stage",
        model="gemini-2.5-flash",
        description="後段。",
        instruction="「{slow_summary}」に一言添えてください。",
        include_contents="none",
    )
    pipeline = SequentialAgent(name="timeout_pipeline", sub_agents=[slow_stage, next_stage])
    lab = Lab(app_name="ch05_s5_4_c")
    section("(c-1) LlmAgent(timeout=0.05) を段に置くと何が起きるか")
    await lab.create_session("employee", "s-c")
    try:
        await lab.send(pipeline, "employee", "s-c", "経費精算の締切を教えてください。")
    except Exception as e:  # noqa: BLE001
        print(f"例外で停止: {type(e).__name__}: {str(e)[:120]}")
    session = await lab.get_session("employee", "s-c")
    print("実行が届いた段（stateのキー）:", sorted(session.state.keys()))

    # (c-2) 従来経路の実行時間上限はアプリ側で張る
    pipeline2 = make_pipeline(check_rule_dict)
    lab2 = Lab(app_name="ch05_s5_4_c2")
    section("(c-2) asyncio.wait_for で実行全体に3秒の上限を張る")
    await lab2.create_session("employee", "s-c2")
    runner = Runner(
        agent=pipeline2, app_name="ch05_s5_4_c2", session_service=lab2.session_service
    )
    message = types.Content(role="user", parts=[types.Part(text="私物モニターの持ち込み申請をしたいです。")])

    async def run_with_deadline() -> None:
        async def run_all() -> None:
            async for _ in runner.run_async(
                user_id="employee", session_id="s-c2", new_message=message
            ):
                pass

        try:
            await asyncio.wait_for(run_all(), timeout=3.0)
            print("3秒以内に完走した")
        except asyncio.TimeoutError:
            print("asyncio.TimeoutError で中断")

    await run_with_deadline()
    session2 = await lab2.get_session("employee", "s-c2")
    print("中断時点までに確定した state のキー:", sorted(session2.state.keys()))


async def _main() -> None:
    await scenario_a1()
    await scenario_a2()
    await scenario_b()
    await scenario_b3()
    await scenario_c()


if __name__ == "__main__":
    asyncio.run(_main())
