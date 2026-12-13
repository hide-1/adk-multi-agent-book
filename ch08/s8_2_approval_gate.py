"""第8章 8.2節『プロンプトインジェクション対策』

承認の要否、件数制限、承認対象の宣言漏れを確認します。
実行: python -m ch08.s8_2_approval_gate
前提: Off
"""

import asyncio
from types import SimpleNamespace

from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.tool_confirmation import ToolConfirmation

APPROVAL_REQUIRED = {"update_record", "send_notification"}  # Write系の承認台帳
ALLOWED_TARGETS = {"internal-report", "weekly-digest"}      # 対象の許可リスト
MAX_ITEMS_PER_CALL = 100                                    # 量的上限


class ApprovalPlugin(BasePlugin):
    """機械ガード → 人間承認の二段ゲートを全ツール呼び出しに敷く。"""

    def __init__(self):
        super().__init__(name="approval_gate")

    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        if tool.name not in APPROVAL_REQUIRED:
            return None  # 読み取り系はそのまま実行

        # 1) 前段の機械ガード。聞くまでもないものは人間に到達させない
        if tool_args.get("target") not in ALLOWED_TARGETS:
            return {"status": "rejected", "reason": "許可リスト外の対象"}
        # 件数は「非負の整数で上限以内」だけを通す。LLM出力のargsは型が保証されない
        # ため、型崩れ・欠落・負数は判定不能として拒否に倒す（fail-closed）。
        # boolはintのサブクラスのため、明示除外しないと True が件数1として通ってしまう
        count = tool_args.get("count")
        if (isinstance(count, bool) or not isinstance(count, int)
                or not 0 <= count <= MAX_ITEMS_PER_CALL):
            return {"status": "rejected",
                    "reason": f"件数を判定できないか、1回の上限 {MAX_ITEMS_PER_CALL} 件を超過"}

        # 2) 機械ガードを通過したものだけ、人間の承認へ
        confirmation = tool_context.tool_confirmation
        if confirmation is None:
            tool_context.request_confirmation(
                hint=(f"{tool.name} を実行してよいか"
                      f"（対象: {tool_args.get('target')} / 件数: {tool_args.get('count')}）"))
            return {"status": "pending_approval"}
        if not confirmation.confirmed:
            return {"status": "rejected", "reason": "承認者が却下"}
        return None  # 承認済み。ツールを実行する


# ---- 検証（決定論。API キー不要）----

class _StubToolContext:
    """tool_confirmation の保持と request_confirmation の記録だけを行う最小スタブ。"""

    def __init__(self, confirmation=None):
        self.tool_confirmation = confirmation
        self.requested = []

    def request_confirmation(self, *, hint=None, payload=None):
        self.requested.append(hint)


def _tool(name: str):
    return SimpleNamespace(name=name)


async def main() -> None:
    plugin = ApprovalPlugin()

    # 1) 承認不要ツールは素通り
    ctx = _StubToolContext()
    out = await plugin.before_tool_callback(
        tool=_tool("search_docs"), tool_args={"query": "q"}, tool_context=ctx)
    assert out is None and ctx.requested == []
    print("OK: 読み取り系ツールは素通り")

    # 2) 許可リスト外は機械ガードが拒否（人間に到達しない）
    ctx = _StubToolContext()
    out = await plugin.before_tool_callback(
        tool=_tool("update_record"),
        tool_args={"target": "prod-master", "count": 1}, tool_context=ctx)
    assert out["status"] == "rejected" and ctx.requested == []
    print("OK: 許可リスト外を機械ガードが拒否")

    # 3) 量的上限超過も機械ガードが拒否
    ctx = _StubToolContext()
    out = await plugin.before_tool_callback(
        tool=_tool("update_record"),
        tool_args={"target": "internal-report", "count": 500}, tool_context=ctx)
    assert out["status"] == "rejected" and ctx.requested == []
    print("OK: 量的上限超過を機械ガードが拒否")

    # 3b) 判定不能な件数（文字列・欠落・負数・bool）も fail-closed で拒否
    for bad_args in ({"target": "internal-report", "count": "500"},
                     {"target": "internal-report"},
                     {"target": "internal-report", "count": -1},
                     {"target": "internal-report", "count": True}):
        ctx = _StubToolContext()
        out = await plugin.before_tool_callback(
            tool=_tool("update_record"), tool_args=bad_args, tool_context=ctx)
        assert out["status"] == "rejected" and ctx.requested == []
    print("OK: 型崩れ・欠落・負数・boolの件数を fail-closed で拒否")

    # 4) ガード通過・未承認 → 承認要求を発火して pending
    ctx = _StubToolContext()
    out = await plugin.before_tool_callback(
        tool=_tool("update_record"),
        tool_args={"target": "internal-report", "count": 10}, tool_context=ctx)
    assert out["status"] == "pending_approval" and len(ctx.requested) == 1
    print("OK: 機械ガード通過分だけが人間の承認へ")

    # 5) 承認済みなら実行に進む／却下なら拒否
    ctx = _StubToolContext(ToolConfirmation(confirmed=True))
    out = await plugin.before_tool_callback(
        tool=_tool("update_record"),
        tool_args={"target": "internal-report", "count": 10}, tool_context=ctx)
    assert out is None
    ctx = _StubToolContext(ToolConfirmation(confirmed=False))
    out = await plugin.before_tool_callback(
        tool=_tool("update_record"),
        tool_args={"target": "internal-report", "count": 10}, tool_context=ctx)
    assert out["status"] == "rejected"
    print("OK: 承認済みは実行、却下は拒否")

    # 6) 宣言漏れの差分テスト:
    #    Write系の命名規約から「承認必須であるべき一覧」を機械的に導出し、
    #    承認台帳との差分を検査する。台帳のハードコード検査にしない。
    all_tool_names = {"search_docs", "update_record", "send_notification",
                      "delete_archive"}  # ←新しいWriteツールが増えた想定
    write_prefixes = ("update_", "send_", "delete_", "create_", "write_")
    should_require = {n for n in all_tool_names if n.startswith(write_prefixes)}
    missing = should_require - APPROVAL_REQUIRED
    assert missing == {"delete_archive"}  # 宣言漏れを検出できた
    print(f"OK: 宣言漏れを差分テストで検出（{missing}）")

    print("=== ALL PASS ===")


if __name__ == "__main__":
    asyncio.run(main())
