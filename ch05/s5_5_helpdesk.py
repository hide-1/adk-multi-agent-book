"""第5章 5.5節「【ハンズオン】社内ヘルプデスクエージェント」

一次受付から申請・IT・複合質問・FAQの担当へ委譲し、分類指示の改善例も試します。

実行（リポジトリルート）
    python -m ch05.s5_5_helpdesk
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.tools import exit_loop

from ch04.s4_5_faq_agent import FAQ_DB, SEARCH_LOG, search_faq
from common.runner import Lab, section

# ---------------------------------------------------------------- モックナレッジ
RULE_DB: list[dict] = [
    {
        "id": "RULE-010",
        "title": "リモートワーク規程",
        "body": "リモートワークは週3日を上限とする。上限を超える勤務は部門長の特認と人事部への届け出が必要。",
        "keywords": ["リモートワーク", "テレワーク", "在宅"],
    },
    {
        "id": "RULE-021",
        "title": "情報機器持ち出し規程",
        "body": "貸与PCの海外持ち出しは、渡航7営業日前までに情報システム部の承認を得ること。私物PCの業務利用は禁止。",
        "keywords": ["持ち出し", "海外", "PC", "私物"],
    },
    {
        "id": "RULE-034",
        "title": "経費精算規程",
        "body": "経費精算は月末締め・翌月5営業日以内に登録。1件5万円を超える支出は事前申請が必要。",
        "keywords": ["経費", "精算", "支出"],
    },
]

IT_KB: list[dict] = [
    {
        "id": "KB-101",
        "title": "VPN error 619",
        "body": "error 619 はVPNサーバーへの到達失敗。社外Wi-Fiのポート制限が主因。スマートフォンのテザリングで再試行し、切り分ける。",
        "keywords": ["VPN", "619", "接続"],
    },
    {
        "id": "KB-102",
        "title": "VPN error 691",
        "body": "error 691 は認証失敗。ワンタイムパスワードの期限切れが主因。認証アプリの時刻同期を確認する。",
        "keywords": ["VPN", "691", "認証"],
    },
    {
        "id": "KB-201",
        "title": "貸与PCが起動しない",
        "body": "電源ランプが点滅する場合はバッテリー異常。放電後に再試行し、改善しなければヘルプデスク（内線4000）で代替機を手配する。",
        "keywords": ["起動", "電源", "PC"],
    },
]

TICKET_DB: list[dict] = [
    {
        "id": "TCK-88",
        "body": "海外滞在中のリモートワーク可否の問い合わせ。時差勤務の扱いとあわせて情報システム部と人事部の両方の確認が必要だった。",
        "keywords": ["海外", "リモートワーク"],
    },
    {
        "id": "TCK-93",
        "body": "出張先ホテルのWi-FiからVPNに接続できない事例。テザリングへの切り替えで解消。",
        "keywords": ["出張", "VPN", "Wi-Fi"],
    },
]


def _keyword_search(db: list[dict], query: str) -> list[dict]:
    return [item for item in db if any(kw in query for kw in item["keywords"])]


def lookup_rules(query: str) -> dict:
    """社内規程を検索する。キーワードが一致した規程の条文を返す。

    Args:
        query: 検索キーワード。文章ではなく単語で指定するとヒットしやすい。
    """
    hits = [
        {"id": r["id"], "title": r["title"], "body": r["body"]}
        for r in _keyword_search(RULE_DB, query)
    ]
    if not hits:
        return {"hits": [], "note": "一致する規程はありません。別の言い方のキーワードで再検索できます。"}
    return {"hits": hits}


KB_SEARCH_LOG: list[dict] = []


def search_it_kb(query: str) -> dict:
    """IT部門のナレッジベースを検索する。キーワードが一致した記事を返す。

    Args:
        query: 検索キーワード。エラーコードがあれば必ず含めること。
    """
    hits = [
        {"id": k["id"], "title": k["title"], "body": k["body"]}
        for k in _keyword_search(IT_KB, query)
    ]
    KB_SEARCH_LOG.append({"query": query, "hit_ids": [h["id"] for h in hits]})
    if not hits:
        return {"hits": [], "note": "一致する記事はありません。別の言い方のキーワードで再検索できます。"}
    return {"hits": hits}


def search_tickets(query: str) -> dict:
    """過去の問い合わせチケットを検索する。キーワードが一致したチケットを返す。

    Args:
        query: 検索キーワード。
    """
    hits = [{"id": t["id"], "body": t["body"]} for t in _keyword_search(TICKET_DB, query)]
    if not hits:
        return {"hits": []}
    return {"hits": hits}


# ---------------------------------------------------------------- 担当1: 契約・申請（Sequential）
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
)

shinsei_flow = SequentialAgent(
    name="shinsei_flow",
    description="契約・申請の可否照会を、内容抽出 → 規程照会 → 回答生成の3段で処理する。",
    sub_agents=[shinsei_extractor, shinsei_checker, shinsei_writer],
)

# ---------------------------------------------------------------- 担当2: IT技術質問（Loop）
it_diagnoser = LlmAgent(
    name="it_diagnoser",
    model="gemini-2.5-flash",
    description="ITトラブルの原因と対処の仮説を立てる。",
    instruction="""ITトラブルの診断係です。search_it_kb ツールでナレッジを検索し、
原因の仮説と対処手順をまとめてください。

- 前回の診断への指摘が「{it_gap?}」にあれば、それを解消するよう検索し直すこと。
- 検索が0件なら、エラーコードだけ・症状の言い換えなど、別のキーワードを試すこと。
- 出力は「原因仮説」「対処手順」「根拠にしたKB ID」の3点。根拠が無い推測は書かない。""",
    include_contents="none",
    tools=[search_it_kb],
    output_key="it_diagnosis",
)

it_checker = LlmAgent(
    name="it_checker",
    model="gemini-2.5-flash",
    description="診断が回答として十分かを判定する。",
    instruction="""次の診断が、ユーザーへの回答として十分かを判定してください。

診断: {it_diagnosis}

合格基準: 根拠のKB IDが引用されており、原因仮説と対処手順の両方が具体的であること。
- 合格なら exit_loop ツールを呼ぶ。それ以外の出力はしない。
- 不合格なら、何が足りないかを1行で出力する。""",
    include_contents="none",
    tools=[exit_loop],
    output_key="it_gap",
)

it_troubleshoot = LoopAgent(
    name="it_troubleshoot",
    description="IT技術質問を、診断 → 十分性判定のループで処理する。",
    sub_agents=[it_diagnoser, it_checker],
    max_iterations=3,
)

# ---------------------------------------------------------------- 担当3: 複合質問（Parallel）
def make_lookup_agent(name: str, desc: str, tool, key: str) -> LlmAgent:
    return LlmAgent(
        name=name,
        model="gemini-2.5-flash",
        description=desc,
        instruction=f"""あなたは情報源の照会係です。質問に自分で答えてはいけません。
回答できるかどうかの判断もしないこと。やることは次の2つだけです。
1. 問い合わせから検索キーワードを作り、必ず {tool.__name__} ツールで検索する。
2. ヒットの要点をID付きで3行以内に出力する。0件なら「該当なし」と出力する。""",
        tools=[tool],
        output_key=key,
    )


fukugou_fanout = ParallelAgent(
    name="fukugou_fanout",
    description="FAQ・規程・過去チケットを同時に照会する。",
    sub_agents=[
        make_lookup_agent("faq_lookup", "FAQを照会。", search_faq, "fukugou_faq"),
        make_lookup_agent("rules_lookup", "規程を照会。", lookup_rules, "fukugou_rules"),
        make_lookup_agent("tickets_lookup", "過去チケットを照会。", search_tickets, "fukugou_tickets"),
    ],
)

fukugou_merger = LlmAgent(
    name="fukugou_merger",
    model="gemini-2.5-flash",
    description="3つの情報源の結果を1つの回答に統合する。",
    instruction="""3つの情報源の照会結果から、問い合わせへの回答を作ってください。

FAQ: {fukugou_faq}
規程: {fukugou_rules}
過去チケット: {fukugou_tickets}

- 論点ごとに整理し、根拠のID（FAQ-／RULE-／TCK-）を併記する。
- 「該当なし」の情報源の内容は推測で補わない。
- 8行以内。""",
    include_contents="none",
)

fukugou_flow = SequentialAgent(
    name="fukugou_flow",
    description="複数の論点を含む複合質問を、3ナレッジ同時照会 → 統合の2段で処理する。",
    sub_agents=[fukugou_fanout, fukugou_merger],
)

# ---------------------------------------------------------------- 担当4: 汎用（第4章のFAQエージェント）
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

faq_agent = LlmAgent(
    name="faq_agent",
    model="gemini-2.5-flash",
    description="A社の社内規程に関するFAQに答えるエージェント。どの専門担当にも当てはまらない問い合わせの受け皿。",
    instruction=FAQ_INSTRUCTION,
    tools=[search_faq],
    disallow_transfer_to_parent=True,
    disallow_transfer_to_peers=True,
)

# ---------------------------------------------------------------- 一次受付Coordinator
HELPDESK_INSTRUCTION = """あなたはA社・社内ヘルプデスクの一次受付です。
問い合わせを分類し、担当エージェントへ委譲してください。自分では回答しないこと。

分類基準:
- 申請の可否・手続きを規程に照らして判断する必要がある問い合わせ → shinsei_flow
- IT機器・ネットワークのトラブル解決 → it_troubleshoot
- 複数の論点を含み、複数の情報源を照会する必要がある問い合わせ → fukugou_flow
- 上記のどれにも当てはまらない、または判断に迷う問い合わせ → faq_agent
"""

helpdesk_agent = LlmAgent(
    name="helpdesk_agent",
    model="gemini-2.5-flash",
    description="社内ヘルプデスクの一次受付。問い合わせを分類し、担当へ委譲する。",
    instruction=HELPDESK_INSTRUCTION,
    sub_agents=[shinsei_flow, it_troubleshoot, fukugou_flow, faq_agent],
)

# (d-2) 分類基準を明確化した改良版。「論点が2つ以上なら fukugou_flow を優先」を明文化する。
# sub_agents は親を1つしか持てないため、担当群も作り直す。
HELPDESK_INSTRUCTION_V2 = HELPDESK_INSTRUCTION.replace(
    "- 複数の論点を含み、複数の情報源を照会する必要がある問い合わせ → fukugou_flow",
    "- 論点が2つ以上ある問い合わせ → fukugou_flow\n"
    "  （申請やITの要素を含んでいても、論点が複数あればこちらを優先する）",
)


def make_helpdesk_v2() -> LlmAgent:
    shinsei2 = SequentialAgent(
        name="shinsei_flow",
        description=shinsei_flow.description,
        sub_agents=[
            shinsei_extractor.model_copy(update={"parent_agent": None}, deep=True),
            shinsei_checker.model_copy(update={"parent_agent": None}, deep=True),
            shinsei_writer.model_copy(update={"parent_agent": None}, deep=True),
        ],
    )
    it2 = LoopAgent(
        name="it_troubleshoot",
        description=it_troubleshoot.description,
        sub_agents=[
            it_diagnoser.model_copy(update={"parent_agent": None}, deep=True),
            it_checker.model_copy(update={"parent_agent": None}, deep=True),
        ],
        max_iterations=3,
    )
    fukugou2 = SequentialAgent(
        name="fukugou_flow",
        description=fukugou_flow.description,
        sub_agents=[
            ParallelAgent(
                name="fukugou_fanout",
                description=fukugou_fanout.description,
                sub_agents=[
                    make_lookup_agent("faq_lookup", "FAQを照会。", search_faq, "fukugou_faq"),
                    make_lookup_agent("rules_lookup", "規程を照会。", lookup_rules, "fukugou_rules"),
                    make_lookup_agent("tickets_lookup", "過去チケットを照会。", search_tickets, "fukugou_tickets"),
                ],
            ),
            fukugou_merger.model_copy(update={"parent_agent": None}, deep=True),
        ],
    )
    faq2 = faq_agent.model_copy(update={"parent_agent": None}, deep=True)
    return LlmAgent(
        name="helpdesk_agent_v2",
        model="gemini-2.5-flash",
        description="社内ヘルプデスクの一次受付（分類基準の改良版）。",
        instruction=HELPDESK_INSTRUCTION_V2,
        sub_agents=[shinsei2, it2, fukugou2, faq2],
    )


# ---------------------------------------------------------------- 検証シナリオ
async def ask(lab: Lab, session_id: str, question: str, agent: LlmAgent | None = None) -> None:
    SEARCH_LOG.clear()
    KB_SEARCH_LOG.clear()
    await lab.create_session("employee", session_id)
    log = await lab.send(agent or helpdesk_agent, "employee", session_id, question)
    print("--- 観察 ---")
    transfers = [args.get("agent_name") for name, args in log.function_calls if name == "transfer_to_agent"]
    print("委譲先:", transfers)
    print("テキストを出したauthor:", [a for a, _ in log.texts])
    if KB_SEARCH_LOG:
        for i, rec in enumerate(KB_SEARCH_LOG):
            print(f"  KB検索{i + 1}回目: query={rec['query']!r} → {rec['hit_ids']}")
    if SEARCH_LOG:
        for i, rec in enumerate(SEARCH_LOG):
            print(f"  FAQ検索{i + 1}回目: query={rec['query']!r} → {rec['hit_ids']}")


async def _main() -> None:
    lab = Lab(app_name="ch05_s5_5")

    section("(b) 申請可否: 週4日のリモートワークは申請できるか")
    await ask(lab, "s-shinsei", "来月から週4日リモートワークにしたいのですが、申請できますか。")

    section("(c) ITトラブル: VPN error 619")
    await ask(lab, "s-it", "社外からVPNに接続しようとすると error 619 が出て困っています。")

    section("(d-1) 複合質問: 海外出張とリモートワークとPC持ち出し")
    await ask(
        lab,
        "s-fukugou",
        "来月の海外出張中、現地からリモートワーク扱いで働けますか。貸与PCを持って行ってよいかも知りたいです。",
    )

    section("(d-2) 分類基準を明確化した改良版で同じ複合質問")
    lab_v2 = Lab(app_name="ch05_s5_5_v2")
    await ask(
        lab_v2,
        "s-fukugou2",
        "来月の海外出張中、現地からリモートワーク扱いで働けますか。貸与PCを持って行ってよいかも知りたいです。",
        agent=make_helpdesk_v2(),
    )

    section("(e) 分類に落ちる質問: 社員食堂のメニュー")
    await ask(lab, "s-general", "社員食堂の今日のランチメニューを教えてください。")


if __name__ == "__main__":
    asyncio.run(_main())
