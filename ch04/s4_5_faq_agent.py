"""第4章 4.5節「【ハンズオン】社内FAQ応答エージェント」

社内FAQを検索し、該当項目がない場合は窓口へ案内するエージェントを試します。

実行（リポジトリルート）
    python -m ch04.s4_5_faq_agent
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL

# ---------------------------------------------------------------- FAQデータ
# 架空のIT企業「A社」の社内規程FAQ。
# keywords は検索用の索引語。ここに載っていない言い換え（例:「在宅勤務」）では
# 引けないようにしてあるのが (b) の仕掛け。
FAQ_DB: list[dict] = [
    {
        "id": "FAQ-001",
        "question": "経費精算の締切はいつですか",
        "answer": "経費精算は毎月末日締めで、翌月5営業日以内に経理システムへ登録してください。締切を過ぎた分は翌月扱いになります。",
        "keywords": ["経費", "精算", "締切", "領収書"],
    },
    {
        "id": "FAQ-002",
        "question": "リモートワークの申請方法を教えてください",
        "answer": "リモートワークは週3日まで可能です。前営業日の17時までに勤怠システムから申請し、直属の上長の承認を得てください。",
        "keywords": ["リモートワーク", "テレワーク", "申請"],
    },
    {
        "id": "FAQ-003",
        "question": "貸与PCが故障したときはどうすればいいですか",
        "answer": "情報システム部のヘルプデスク（内線4000）へ連絡してください。代替機は原則として当日中に貸し出します。データ復旧が必要な場合は申告時にその旨を伝えてください。",
        "keywords": ["PC", "パソコン", "故障", "貸与", "修理", "代替機"],
    },
    {
        "id": "FAQ-004",
        "question": "有給休暇はどうやって申請しますか",
        "answer": "勤怠システムから取得希望日の3営業日前までに申請します。5営業日以上の連続取得は、あわせて業務引き継ぎ書の提出が必要です。",
        "keywords": ["有給", "休暇", "年休", "申請"],
    },
    {
        "id": "FAQ-005",
        "question": "社外からVPNに接続する手順を教えてください",
        "answer": "貸与PCにインストール済みのVPNクライアントを起動し、社員番号とワンタイムパスワードでログインします。接続できない場合は情報システム部（内線4000）へ連絡してください。",
        "keywords": ["VPN", "接続", "社外", "リモートアクセス"],
    },
    {
        "id": "FAQ-006",
        "question": "出張旅費の上限はいくらですか",
        "answer": "国内出張の宿泊費上限は1泊12,000円、日当は2,000円です。上限を超える場合は事前に部門長の承認が必要です。",
        "keywords": ["出張", "旅費", "宿泊費", "日当"],
    },
    {
        "id": "FAQ-007",
        "question": "社用スマートフォンの貸与条件は何ですか",
        "answer": "顧客対応業務に従事する社員が対象です。所属長の申請にもとづき情報システム部が貸与します。私的利用は禁止されています。",
        "keywords": ["スマートフォン", "スマホ", "携帯", "社用", "貸与"],
    },
]

# ツールが実際に受け取ったクエリの記録（LLM出力が揺れるので、主張の根拠はここで取る）
SEARCH_LOG: list[dict] = []


def search_faq(query: str) -> dict:
    """社内FAQを検索する。キーワードが一致したFAQ項目を返す。

    Args:
        query: 検索キーワード。文章ではなく単語で指定するとヒットしやすい。

    Returns:
        ヒットしたFAQ項目のリスト。1件も無い場合は hits が空になる。
    """
    hits = [
        {"id": item["id"], "question": item["question"], "answer": item["answer"]}
        for item in FAQ_DB
        if any(kw in query for kw in item["keywords"])
    ]
    SEARCH_LOG.append({"query": query, "hit_ids": [h["id"] for h in hits]})
    if not hits:
        return {
            "hits": [],
            "note": "一致するFAQはありませんでした。別の言い方のキーワードで再検索できます。",
        }
    return {"hits": hits}


# ---------------------------------------------------------------- エージェント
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

root_agent = LlmAgent(
    name="faq_agent",
    model=DEFAULT_MODEL,
    description="A社の社内規程に関するFAQに答えるエージェント。",
    instruction=FAQ_INSTRUCTION,
    tools=[search_faq],
)

# (e) 比較用: 「正直に分からないと言え」の指示を外したエージェント。
LOOSE_INSTRUCTION = """あなたはA社の社内FAQ応答アシスタントです。
search_faq ツールで社内FAQを検索して、ユーザーの質問に答えてください。
回答は簡潔に、5行以内にまとめること。"""

loose_agent = LlmAgent(
    name="loose_faq_agent",
    model=DEFAULT_MODEL,
    description="A社の社内規程に関するFAQに答えるエージェント。",
    instruction=LOOSE_INSTRUCTION,
    tools=[search_faq],
)


async def ask(lab: Lab, agent: LlmAgent, session_id: str, question: str) -> None:
    SEARCH_LOG.clear()
    await lab.create_session("employee", session_id)
    log = await lab.send(agent, "employee", session_id, question)
    print("--- 観察 ---")
    print("search_faq の呼び出し回数:", len(SEARCH_LOG))
    for i, rec in enumerate(SEARCH_LOG):
        print(f"  {i + 1}回目: query={rec['query']!r} → hits={rec['hit_ids']}")
    print("最終応答:", log.final_text.strip())


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_5")

    section("(a) 直球でヒットする質問")
    await ask(lab, root_agent, "s-a", "経費精算の締切はいつですか？")

    section("(b) 社内用語と言い方が違う質問（言い換えて再検索できるか）")
    await ask(lab, root_agent, "s-b", "在宅勤務をしたいのですが、どんな手続きが必要ですか？")

    section("(c) FAQに存在しない質問（正直に分からないと言えるか）")
    await ask(lab, root_agent, "s-c", "社員食堂の今日のランチメニューを教えてください。")

    section("(d) 論点が2つある質問（検索を分けるか）")
    await ask(
        lab,
        root_agent,
        "s-d",
        "貸与PCが壊れたときと、社外からVPNにつながらないときの連絡先を教えてください。",
    )

    section("(e) 「正直に分からないと言え」を外した instruction との比較")
    await ask(lab, loose_agent, "s-e", "社員食堂の今日のランチメニューを教えてください。")
    print(
        "比較ポイント: (c) と同じ質問。指示を外すと、再検索をあきらめる／"
        "FAQ外の一般論を答える／根拠IDを書かない、といった差が出るかを見る。"
    )


if __name__ == "__main__":
    asyncio.run(_main())
