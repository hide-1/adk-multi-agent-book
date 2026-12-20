"""第4章 4.2節「ADKのコア概念」

state の接頭辞ごとに、同じターン、別ターン、別セッション、別ユーザーから見える範囲を比べます。

実行（リポジトリルート）
    python -m ch04.s4_2c_state_prefixes
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio

from google.adk.agents import LlmAgent
from google.adk.tools import ToolContext

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL


def remember_all_scopes(tool_context: ToolContext) -> dict:
    """4種類のスコープすべてにテスト値を書き込む。

    Returns:
        書き込んだキーの一覧を含む辞書。
    """
    tool_context.state["plain"] = "X"
    tool_context.state["app:cfg"] = "X"
    tool_context.state["user:pref"] = "X"
    tool_context.state["temp:scratch"] = "X"
    return {"status": "ok", "written": ["plain", "app:cfg", "user:pref", "temp:scratch"]}


def read_all_scopes(tool_context: ToolContext) -> dict:
    """先ほど書き込んだ4つのキーを読み出す。

    Returns:
        キーごとに読めた値（読めなければ null）を含む辞書。
    """
    seen = {
        key: tool_context.state.get(key)
        for key in ("plain", "app:cfg", "user:pref", "temp:scratch")
    }
    print(f"   [read_all_scopes] 同一invocation内で読めた値: {seen}")
    return {"status": "ok", "seen": seen}


state_agent = LlmAgent(
    name="state_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "ユーザーから何か言われたら、まず remember_all_scopes ツールを1回呼び、"
        "続けて read_all_scopes ツールを1回呼び、その後『記録しました』とだけ答えてください。"
    ),
    tools=[remember_all_scopes, read_all_scopes],
)


async def check_a_prefix_lifetime(lab: Lab) -> None:
    section("(a) 4種類の接頭辞に書き込んだ直後の session.state")
    await lab.create_session("user-p", "s-p1")
    log = await lab.send(state_agent, "user-p", "s-p1", "この設定を記録しておいてください。")
    print("function_calls:", log.function_calls)

    session = await lab.get_session("user-p", "s-p1")
    print("session.state:", dict(session.state))
    print("接頭辞なし plain が残る:", "plain" in session.state)
    print("app:cfg が残る:", "app:cfg" in session.state)
    print("user:pref が残る:", "user:pref" in session.state)
    print("temp:scratch が残る:", "temp:scratch" in session.state)
    print("確認項目: temp: だけが残らない →", "temp:scratch" not in session.state)


async def check_b_state_delta(lab: Lab) -> None:
    section("(b) イベントの state_delta にはどう載るか")
    session = await lab.get_session("user-p", "s-p1")
    for i, ev in enumerate(session.events):
        actions = getattr(ev, "actions", None)
        delta = dict(getattr(actions, "state_delta", {}) or {}) if actions else {}
        if delta:
            print(f"  events[{i}] author={ev.author} state_delta={delta}")
    print(
        "観察ポイント: temp: 付きのキーはイベントの state_delta にも載らない。"
        "それでも同一 invocation の中では (a) の read_all_scopes から読めている"
        "（invocation 中だけ生きるオーバーレイとして扱われる）。"
    )


async def check_c_scope_across_sessions(lab: Lab) -> None:
    section("(c) 同一 user_id・別セッションから見た state")
    await lab.create_session("user-p", "s-p2")
    session2 = await lab.get_session("user-p", "s-p2")
    print("新しいセッションの state:", dict(session2.state))
    print("app:cfg が引き継がれる:", "app:cfg" in session2.state)
    print("user:pref が引き継がれる:", "user:pref" in session2.state)
    print("接頭辞なし plain は引き継がれない:", "plain" not in session2.state)

    # 別ユーザーからも見てみる（app: だけが見えるはず）
    await lab.create_session("user-q", "s-q1")
    session3 = await lab.get_session("user-q", "s-q1")
    print("別ユーザーの新セッションの state:", dict(session3.state))
    print("app:cfg は別ユーザーにも見える:", "app:cfg" in session3.state)
    print("user:pref は別ユーザーには見えない:", "user:pref" not in session3.state)


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_2c")
    await check_a_prefix_lifetime(lab)
    await check_b_state_delta(lab)
    await check_c_scope_across_sessions(lab)


if __name__ == "__main__":
    asyncio.run(_main())
