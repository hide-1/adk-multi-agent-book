"""第4章 4.4節「Agentic Search」

Google Search と関数ツールを併用する構成を比べ、引用元の伝わり方を確認します。

実行（リポジトリルート）
    python -m ch04.s4_4b_mixed_tools
前提 Key + Srch（GOOGLE_API_KEY を設定し、Google Search を使用）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.google_search_tool import GoogleSearchTool

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL

MIXED_INSTRUCTION = (
    "あなたは社内アシスタントです。"
    "社内の在庫に関する質問には get_stock ツールを使い、"
    "世の中一般の事実に関する質問には Google 検索を使ってください。"
    "3行以内で簡潔に答えてください。"
)


def get_stock(item_code: str) -> dict:
    """社内倉庫の在庫数を商品コードで調べる。

    Args:
        item_code: 商品コード（例: "A-1001"）。

    Returns:
        在庫数を含む辞書。
    """
    return {"status": "ok", "item_code": item_code, "quantity": 42}


# (a) 素朴に並べたエージェント
naive_agent = LlmAgent(
    name="naive_mixed_agent",
    model=DEFAULT_MODEL,
    instruction=MIXED_INSTRUCTION,
    tools=[google_search, get_stock],
)

# (b) 2.7.0 のワークアラウンドフラグを使ったエージェント
bypass_agent = LlmAgent(
    name="bypass_mixed_agent",
    model=DEFAULT_MODEL,
    instruction=MIXED_INSTRUCTION,
    tools=[GoogleSearchTool(bypass_multi_tools_limit=True), get_stock],
)

# (c) 自分で検索専用サブエージェントを立て、AgentTool で持たせる
my_search_agent = LlmAgent(
    name="web_search_agent",
    model=DEFAULT_MODEL,
    description="Google検索で一般的な事実を調べる専門エージェント。検索したい内容を渡す。",
    instruction="渡された内容を google_search で調べ、要点だけを返してください。",
    tools=[google_search],
)
manual_agent = LlmAgent(
    name="manual_mixed_agent",
    model=DEFAULT_MODEL,
    instruction=MIXED_INSTRUCTION,
    tools=[AgentTool(agent=my_search_agent), get_stock],
)

# (d) (c) と同じだが、2.7.0 で追加された propagate_grounding_metadata を有効にする。
#     引用元情報を親まで持ち上げられるかの比較用。
grounded_agent = LlmAgent(
    name="grounded_mixed_agent",
    model=DEFAULT_MODEL,
    instruction=MIXED_INSTRUCTION,
    tools=[
        AgentTool(agent=my_search_agent, propagate_grounding_metadata=True),
        get_stock,
    ],
)

# (e) (d) と同じだが、サブエージェント名を ADK 内部と同じ 'google_search_agent' にする。
#     base_llm_flow._maybe_add_grounding_metadata がツール名を
#     'google_search_agent' と直接比較しているため、名前が一致するかどうかで
#     引用元の伝播可否が変わるはず、という仮説の検証。
named_search_agent = LlmAgent(
    name="google_search_agent",
    model=DEFAULT_MODEL,
    description="Google検索で一般的な事実を調べる専門エージェント。検索したい内容を渡す。",
    instruction="渡された内容を google_search で調べ、要点だけを返してください。",
    tools=[google_search],
)
named_agent = LlmAgent(
    name="named_mixed_agent",
    model=DEFAULT_MODEL,
    instruction=MIXED_INSTRUCTION,
    tools=[
        AgentTool(agent=named_search_agent, propagate_grounding_metadata=True),
        get_stock,
    ],
)


async def dump_canonical_tools(agent: LlmAgent) -> None:
    ctx = ReadonlyContext.__new__(ReadonlyContext)  # 依存のない最小のダミー
    try:
        tools = await agent.canonical_tools(ctx)
    except Exception as exc:  # noqa: BLE001
        print(f"  canonical_tools() の取得に失敗: {type(exc).__name__}: {exc}")
        return
    for tool in tools:
        print(f"  - {tool.name} ({type(tool).__name__})")


async def run_mixed(lab: Lab, agent: LlmAgent, tag: str) -> None:
    print(f"\n[{tag}] モデルに渡るツール一覧:")
    await dump_canonical_tools(agent)

    # 1) 関数ツールが必要な質問
    await lab.create_session("u", f"{tag}-fn")
    try:
        log = await lab.send(agent, "u", f"{tag}-fn", "商品 A-1001 の在庫はいくつ？")
        print(f"[{tag}] 関数ツール質問 → calls={log.called_tool_names} final={log.final_text[:80]!r}")
    except Exception as exc:  # noqa: BLE001  例外の中身そのものが検証結果
        print(f"[{tag}] ⚠️ 関数ツール質問で例外: {type(exc).__name__}: {str(exc)[:400]}")

    # 2) 検索が必要な質問
    await lab.create_session("u", f"{tag}-web")
    try:
        log = await lab.send(agent, "u", f"{tag}-web", (
                "PyPI で公開されている google-adk パッケージの最新バージョンは何ですか。"
                "在庫とは無関係な一般知識なので、必ずGoogle検索の方を使って確認してください。"
            ),)
        queries = []
        chunks = 0
        for gm in log.grounding:
            queries.extend(getattr(gm, "web_search_queries", None) or [])
            chunks += len(getattr(gm, "grounding_chunks", None) or [])
        print(
            f"[{tag}] 検索質問 → calls={log.called_tool_names} "
            f"親に届いた検索クエリ={queries} 親に届いた引用元数={chunks} "
            f"final={log.final_text[:80]!r}"
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[{tag}] ⚠️ 検索質問で例外: {type(exc).__name__}: {str(exc)[:400]}")


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_4b")

    section("(a) tools=[google_search, 関数ツール] をそのまま書く")
    await run_mixed(lab, naive_agent, "naive")

    section("(b) GoogleSearchTool(bypass_multi_tools_limit=True) を使う")
    await run_mixed(lab, bypass_agent, "bypass")

    section("(c) 自分で検索専用サブエージェント + AgentTool を組む")
    await run_mixed(lab, manual_agent, "manual")

    section("(d) (c) に propagate_grounding_metadata=True を付けた場合の引用元の伝播")
    await run_mixed(lab, grounded_agent, "grounded")

    section("(e) サブエージェント名を 'google_search_agent' にした場合")
    await run_mixed(lab, named_agent, "named")
    print(
        "比較ポイント: 親の grounding_metadata に検索クエリ・引用元が届くのはどれか。"
        "届かない構成では、引用元は子の内側で消える。"
    )


if __name__ == "__main__":
    asyncio.run(_main())
