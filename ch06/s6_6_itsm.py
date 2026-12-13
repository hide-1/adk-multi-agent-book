"""第6章 6.6節『【ハンズオン】ヘルプデスクをシステムに接続する』

FAQ からの起票、申請の承認、番号による状況照会を試す。
実行（Key＋GH）: python -m ch06.s6_6_itsm
"""
from __future__ import annotations

import argparse
import asyncio

from common.harness import has_api_key
from common.runner import Lab, section

from google.adk.agents import LlmAgent, SequentialAgent

from ch06._tickets import approve_ticket, create_ticket, get_ticket, github_token, ticket_repo
from ch06.s6_4_integration import ticket_agent

# ---------------------------------------------------------------- 第4・5章のFAQと規程検索
FAQ_DB: list[dict] = [
    {
        "id": "FAQ-003",
        "q": "有給休暇の申請方法",
        "a": "勤怠システムから3営業日前までに申請する。",
        "keywords": ["有給", "休暇", "申請"],
    },
    {
        "id": "FAQ-005",
        "q": "社内Wi-Fiのパスワード",
        "a": "情報システム部のポータルに掲示。四半期ごとに更新される。",
        "keywords": ["Wi-Fi", "パスワード", "無線"],
    },
]

SEARCH_LOG: list[dict] = []


def search_faq(query: str) -> dict:
    """社内FAQを検索する。キーワードが一致した項目を返す。

    Args:
        query: 検索キーワード。文章ではなく単語で指定するとヒットしやすい。
    """
    hits = [
        {"id": f["id"], "q": f["q"], "a": f["a"]}
        for f in FAQ_DB
        if any(kw in query for kw in f["keywords"])
    ]
    SEARCH_LOG.append({"query": query, "hit_ids": [h["id"] for h in hits]})
    if not hits:
        return {"hits": [], "note": "一致するFAQはありません。別の言い方のキーワードで再検索できます。"}
    return {"hits": hits}


RULE_DB: list[dict] = [
    {
        "id": "RULE-010",
        "title": "リモートワーク規程",
        "body": "リモートワークは週3日を上限とする。上限を超える勤務は部門長の特認と人事部への届け出が必要。",
        "keywords": ["リモートワーク", "テレワーク", "在宅"],
    },
]


def lookup_rules(query: str) -> dict:
    """社内規程を検索する。キーワードが一致した規程の条文を返す。

    Args:
        query: 検索キーワード。文章ではなく単語で指定するとヒットしやすい。
    """
    hits = [
        {"id": r["id"], "title": r["title"], "body": r["body"]}
        for r in RULE_DB
        if any(kw in query for kw in r["keywords"])
    ]
    if not hits:
        return {"hits": [], "note": "一致する規程はありません。別の言い方のキーワードで再検索できます。"}
    return {"hits": hits}


FAQ_INSTRUCTION = """あなたはA社の社内FAQ応答アシスタントです。

手順:
1. ユーザーの質問に答えるため、必ず search_faq ツールで社内FAQを検索する。
2. ヒットが0件だったら、あきらめる前に言い換えたキーワードでもう一度検索する。
   （例: ユーザーが使った言葉が社内用語と違うことがある。同義語・略語・
   カタカナ／漢字の違いを試す。）
3. 検索は最大3回まで。
4. FAQでヒットした内容だけを根拠に回答し、根拠にしたFAQのIDを必ず併記する。
5. 3回検索してもヒットしない場合は、推測で答えてはならない。
   「社内FAQには該当する情報が見つかりませんでした」と正直に伝え、
   総務部（内線3000）への問い合わせを案内する。

回答は簡潔に、5行以内にまとめること。"""

# ---------------------------------------------------------------- (a) 受け皿の起票（6.6.1）
FAQ_INSTRUCTION_V6 = FAQ_INSTRUCTION.replace(
    """5. 3回検索してもヒットしない場合は、推測で答えてはならない。
   「社内FAQには該当する情報が見つかりませんでした」と正直に伝え、
   総務部（内線3000）への問い合わせを案内する。""",
    """5. 3回検索してもヒットしない場合は、推測で答えてはならない。
   「社内FAQには該当する情報が見つかりませんでした」と正直に伝えたうえで、
   create_ticket ツールでヘルプデスクにチケットを起票する。labels は ["helpdesk"]。
   body には元の質問と、FAQを検索して0件だった旨を書く。
   回答ではチケット番号を案内し、担当者からの連絡を待つよう伝える。""",
)

faq_agent = LlmAgent(
    name="faq_agent",
    model="gemini-2.5-flash",
    description="A社の社内規程に関するFAQに答えるエージェント。どの専門担当にも当てはまらない問い合わせの受け皿。",
    instruction=FAQ_INSTRUCTION_V6,
    tools=[search_faq, create_ticket],
    disallow_transfer_to_parent=True,
    disallow_transfer_to_peers=True,
)

# ---------------------------------------------------------------- (b) 承認キューへの起票（6.6.2）
shinsei_extractor = LlmAgent(
    name="shinsei_extractor",
    model="gemini-2.5-flash",
    description="申請内容の要点を抜き出す。",
    instruction="""ユーザーの問い合わせから、何をしたいのか（申請の種類と希望条件)を
2行以内で抜き出してください。判断や回答はしないこと。""",
    output_key="shinsei_summary",
)

shinsei_checker = LlmAgent(
    name="shinsei_checker",
    model="gemini-2.5-flash",
    description="申請内容に関わる規程を照会する。",
    instruction="""申請内容「{shinsei_summary}」に関わる規程を、必ず lookup_rules ツールで調べてください。
ヒットした規程のIDと、申請内容に関わる条文の要点だけを出力すること。
ツールが status: error を返すか0件のままなら「規程照会不可」とだけ出力する。""",
    include_contents="none",
    tools=[lookup_rules],
    output_key="shinsei_rules",
)

shinsei_writer = LlmAgent(
    name="shinsei_writer",
    model="gemini-2.5-flash",
    description="申請可否の回答を作る。",
    instruction="""申請内容と規程照会の結果から、申請者向けの回答を作ってください。

申請内容: {shinsei_summary}
規程照会の結果: {shinsei_rules}

- 可否と、必要な手続きを具体的に示す。根拠にした規程IDを必ず併記する。
- 規程照会の結果が「規程照会不可」の場合は、可否の判断をせず総務部（内線3000）を案内する。
- 5行以内。""",
    include_contents="none",
    output_key="shinsei_answer",  # 4段目が読むため出力に名前を付ける
)

DISPATCHER_INSTRUCTION = """回答「{shinsei_answer}」を確認してください。

- 規程上、上長や他部門の承認・特認・届け出が必要とされている場合は、create_ticket ツールで
  承認依頼チケットを起票する。labels は ["needs-approval"] とする。
  title は「[承認依頼] 申請の種類」、body には申請内容・根拠の規程ID・
  承認後に必要な手続きを書く。
- 承認が不要なら、起票せず回答をそのまま出力する。
- 起票したら、回答に続けてチケット番号を示し、承認され次第連絡する旨を1行で足す。"""

shinsei_dispatcher = LlmAgent(
    name="shinsei_dispatcher",
    model="gemini-2.5-flash",
    description="人の承認が必要な申請を承認キューへ起票する。",
    instruction=DISPATCHER_INSTRUCTION,
    include_contents="none",
    tools=[create_ticket],
)

# (f) チケット本文の書式を指定する例。「承認対象」と「承認後に残る手続き」を分けて書かせる。
DISPATCHER_INSTRUCTION_V2 = DISPATCHER_INSTRUCTION.replace(
    """  title は「[承認依頼] 申請の種類」、body には申請内容・根拠の規程ID・
  承認後に必要な手続きを書く。""",
    """  title は「[承認依頼] 申請の種類」、body は次の3点を見出し付きで分けて書く。
  - 申請内容（希望条件と根拠の規程ID）
  - 承認を求める事項（このチケットの承認で何が認められるのか）
  - 承認後に残る手続き（承認とは別に申請者側で必要な手続き）""",
)

shinsei_flow = SequentialAgent(
    name="shinsei_flow",
    description="契約・申請の可否照会を、内容抽出 → 規程照会 → 回答生成 → 承認起票の4段で処理する。",
    sub_agents=[shinsei_extractor, shinsei_checker, shinsei_writer, shinsei_dispatcher],
)


def make_shinsei_flow_v2() -> SequentialAgent:
    """dispatcher の body 指示を直した4段構成。

    sub_agents は親を1つしか持てず、実行済みエージェントの model_copy(deep=True) は
    内部の client（_thread.lock）を含むため pickle できない。各段を新規に構築する。
    """
    return SequentialAgent(
        name="shinsei_flow",
        description=shinsei_flow.description,
        sub_agents=[
            LlmAgent(
                name="shinsei_extractor",
                model="gemini-2.5-flash",
                description=shinsei_extractor.description,
                instruction=shinsei_extractor.instruction,
                output_key="shinsei_summary",
            ),
            LlmAgent(
                name="shinsei_checker",
                model="gemini-2.5-flash",
                description=shinsei_checker.description,
                instruction=shinsei_checker.instruction,
                include_contents="none",
                tools=[lookup_rules],
                output_key="shinsei_rules",
            ),
            LlmAgent(
                name="shinsei_writer",
                model="gemini-2.5-flash",
                description=shinsei_writer.description,
                instruction=shinsei_writer.instruction,
                include_contents="none",
                output_key="shinsei_answer",
            ),
            LlmAgent(
                name="shinsei_dispatcher",
                model="gemini-2.5-flash",
                description=shinsei_dispatcher.description,
                instruction=DISPATCHER_INSTRUCTION_V2,
                include_contents="none",
                tools=[create_ticket],
            ),
        ],
    )


# ---------------------------------------------------------------- (e) 一次受付への組み込み
def make_helpdesk() -> LlmAgent:
    """ticket_agent を足した一次受付（受け皿と2体だけで組む）。"""
    return LlmAgent(
        name="helpdesk_agent",
        model="gemini-2.5-flash",
        description="社内ヘルプデスクの一次受付。問い合わせを分類し、担当へ委譲する。",
        instruction="""あなたはA社・社内ヘルプデスクの一次受付です。
問い合わせを分類し、担当エージェントへ委譲してください。自分では回答しないこと。

分類基準:
- チケット番号を含む、起票済みチケットの状況確認 → ticket_agent
- 上記に当てはまらない、または判断に迷う問い合わせ → faq_agent
""",
        sub_agents=[
            LlmAgent(
                name="ticket_agent",
                model="gemini-2.5-flash",
                description=ticket_agent.description,
                instruction=ticket_agent.instruction,
                tools=[get_ticket],
            ),
            LlmAgent(
                name="faq_agent",
                model="gemini-2.5-flash",
                description=faq_agent.description,
                instruction=FAQ_INSTRUCTION_V6,
                tools=[search_faq, create_ticket],
                disallow_transfer_to_parent=True,
                disallow_transfer_to_peers=True,
            ),
        ],
    )


# ---------------------------------------------------------------- 実行例
def _created_numbers(log) -> list[int]:
    return [
        resp["number"]
        for name, resp in log.function_responses
        if name == "create_ticket" and isinstance(resp, dict) and resp.get("status") == "ok"
    ]


def confirm_approval(numbers: list[int], *, auto_approve: bool = False) -> int:
    if len(numbers) != 1:
        raise SystemExit("承認依頼が1件に定まりません。起票結果を確認してください。")
    number = numbers[0]
    section(f"部門長役が #{number} を承認（needs-approval → approved）")
    if auto_approve:
        approve_ticket(number)
    else:
        print(f"https://github.com/{ticket_repo()}/issues/{number}")
        try:
            input("申請を確認し、GitHub で needs-approval を外して approved を付けたら Enter を押してください。")
        except EOFError:
            raise SystemExit("承認の確認を中止しました。対話できる端末で実行してください。") from None
    ticket = get_ticket(number)
    if ticket["status"] != "ok":
        raise SystemExit(ticket["message"])
    if "needs-approval" in ticket["labels"] or "approved" not in ticket["labels"]:
        raise SystemExit(f"#{number} の承認を確認できません。GitHub のラベルを確認してください。")
    return number


async def _main(*, auto_approve: bool = False) -> None:
    ticket_repo()
    github_token()
    if not has_api_key():
        raise SystemExit("GOOGLE_API_KEY を設定してください。")
    runner = Lab(app_name="ch06_s6_6")

    section("(a) 受け皿で解決できない問い合わせが起票されるか: 社員食堂のメニュー")
    SEARCH_LOG.clear()
    await runner.create_session("employee", "s-fallback")
    log = await runner.send(faq_agent, "employee", "s-fallback", "社員食堂の今日のランチメニューを教えてください。")
    print("--- 観察 ---")
    for i, rec in enumerate(SEARCH_LOG):
        print(f"  FAQ検索{i + 1}回目: query={rec['query']!r} → {rec['hit_ids']}")
    print("起票されたチケット:", _created_numbers(log))

    section("(b) 特認が必要な申請が承認キューに載るか: 週4日リモートワーク")
    await runner.create_session("employee", "s-shinsei")
    log = await runner.send(
        shinsei_flow, "employee", "s-shinsei",
        "来月から週4日リモートワークにしたいのですが、申請できますか。",
    )
    print("--- 観察 ---")
    numbers = _created_numbers(log)
    print("起票されたチケット:", numbers)
    approval_no = confirm_approval(numbers, auto_approve=auto_approve)

    section(f"(d) 承認後の照会: チケット #{approval_no}")
    await runner.create_session("employee", "s-status")
    log = await runner.send(ticket_agent, "employee", "s-status", f"チケット {approval_no} の状況を教えてください。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)

    section(f"(e) 一次受付に ticket_agent を足す: 番号入り問い合わせの委譲先")
    helpdesk = make_helpdesk()
    await runner.create_session("employee", "s-routing")
    log = await runner.send(helpdesk, "employee", "s-routing", f"先日起票したチケット {approval_no} はどうなりましたか。")
    print("--- 観察 ---")
    transfers = [args.get("agent_name") for name, args in log.function_calls if name == "transfer_to_agent"]
    print("委譲先:", transfers)

    section("(f) body指示を3点に分けた改良版で (b)〜(d) を再実行")
    await runner.create_session("employee", "s-shinsei2")
    log = await runner.send(
        make_shinsei_flow_v2(), "employee", "s-shinsei2",
        "来月から週4日リモートワークにしたいのですが、申請できますか。",
    )
    numbers = _created_numbers(log)
    print("起票されたチケット:", numbers)
    approval_no2 = confirm_approval(numbers, auto_approve=auto_approve)
    await runner.create_session("employee", "s-status2")
    log = await runner.send(ticket_agent, "employee", "s-status2", f"チケット {approval_no2} の状況を教えてください。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ヘルプデスクの起票と承認を試します。")
    parser.add_argument("--auto-approve", action="store_true", help="デモ用に承認ラベルを自動で付け替える")
    asyncio.run(_main(auto_approve=parser.parse_args().auto_approve))
