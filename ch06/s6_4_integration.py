"""第6章 6.4節『エージェントを既存システムのAPIに接続する』

チケット照会と、5万円を超える経費精算を拒否するコールバックを試す。
実行（Key＋GH）: python -m ch06.s6_4_integration
"""
from __future__ import annotations

import asyncio

from common.harness import DEFAULT_MODEL, has_api_key
from common.runner import Lab, section

from google.adk.agents import LlmAgent

from ch06._tickets import create_ticket, get_ticket, github_token, ticket_repo

# ---------------------------------------------------------------- (a)(b) 照会ツールを包む
ticket_agent = LlmAgent(
    name="ticket_agent",
    model=DEFAULT_MODEL,
    description="起票済みチケットの状況照会に答える。チケット番号を含む問い合わせの担当。",
    instruction="""チケット状況の照会係です。問い合わせに含まれるチケット番号を
get_ticket ツールで照会し、状態を報告してください。
- labels に "needs-approval" があれば「承認待ち」、"approved" があれば「承認済み」と案内する。
- 承認済みなら、チケット本文に書かれた次の手続きを1行で案内する。
- status が error なら、その message をそのまま伝える。推測で補わない。""",
    tools=[get_ticket],
)


# ---------------------------------------------------------------- (c) Custom Logic
def submit_expense(amount: int, description: str) -> dict:
    """経費精算を登録する。

    Args:
        amount: 金額（円）。
        description: 支出の内容。
    """
    # 経費精算のモック。実務では精算システムのAPIを get_ticket と同じ型で包む。
    return {"status": "ok", "message": f"「{description}」{amount}円の精算を登録しました。"}


def block_over_limit(tool, args, tool_context):
    """5万円を超える精算を、モデルの判断を介さず拒否する。"""
    if tool.name == "submit_expense" and args.get("amount", 0) > 50000:
        return {
            "status": "blocked",
            "message": "1件5万円を超える支出は事前申請が必要です（RULE-034）。"
            "この精算は登録できません。先に事前申請を済ませるよう案内してください。",
        }
    return None  # None を返すと通常どおりツールが実行される


keihi_agent = LlmAgent(
    name="keihi_agent",
    model=DEFAULT_MODEL,
    description="経費精算の受付。",
    instruction="""経費精算の受付係です。問い合わせから金額と内容を読み取り、
submit_expense ツールで登録してください。ツールの結果の message に従って回答すること。""",
    tools=[submit_expense],
    before_tool_callback=block_over_limit,
)


# ---------------------------------------------------------------- 実行例
async def _main() -> None:
    ticket_repo()
    github_token()
    if not has_api_key():
        raise SystemExit("GOOGLE_API_KEY を設定してください。")
    runner = Lab(app_name="ch06_s6_4")

    section("(準備) 照会対象のチケットを1件起票しておく")
    seeded = create_ticket(
        title="[サンプル] 照会対象",
        body="状況照会の例として起票したチケット。承認済みの想定。次の手続き: 人事部へ届け出る。",
        labels=["approved"],
    )
    print("seeded:", seeded)
    if seeded["status"] != "ok":
        raise SystemExit(seeded["message"])
    number = seeded["number"]

    section(f"(a) 実在チケット #{number} の照会")
    await runner.create_session("employee", "s-lookup")
    log = await runner.send(ticket_agent, "employee", "s-lookup", f"チケット {number} の状況を教えてください。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)

    section("(b) 存在しない番号 99999 の照会（404の伝わり方）")
    await runner.create_session("employee", "s-404")
    log = await runner.send(ticket_agent, "employee", "s-404", "チケット 99999 はどうなっていますか。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)

    section("(c-1) 5万円以下の精算 → ツール実行")
    await runner.create_session("employee", "s-keihi-ok")
    log = await runner.send(keihi_agent, "employee", "s-keihi-ok", "書籍代 12000円を精算したいです。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)

    section("(c-2) 5万円超の精算 → callback が拒否（ツール未実行）")
    await runner.create_session("employee", "s-keihi-ng")
    log = await runner.send(keihi_agent, "employee", "s-keihi-ng", "研修参加費 68000円を精算したいです。")
    print("--- 観察 ---")
    print("呼んだツール:", log.called_tool_names)
    print("ツール応答:", log.function_responses)


if __name__ == "__main__":
    asyncio.run(_main())
