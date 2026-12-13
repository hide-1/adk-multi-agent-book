"""第9章 9.3節『ダッシュボード設計とアラート』

同じ問い合わせに対する2構成の応答、委譲先、トークン数、ツール呼び出しを比較する。
模擬結果と実行系ツールの抑止を確認する。キーありでは2構成のヘルプデスクを実行する。

リポジトリのルートで `python -m ch09.s9_3_shadow_compare --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.apps import App
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins import BasePlugin
from google.adk.sessions import InMemorySessionService, Session
from google.adk.tools import FunctionTool
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from ch05.s5_5_helpdesk import HELPDESK_INSTRUCTION_V2, lookup_rules
from ch09._helpdesk import Q_FUKUGOU, Lab, build_helpdesk, has_api_key, section

EXECUTION_TOOLS = {"create_ticket", "send_email", "update_calendar"}  # シャドー側で止める実行系ツール


@dataclass
class RunResult:
    config: str
    final_text: str = ""
    transfers: list[str] = field(default_factory=list)
    tokens_by_agent: dict[str, dict[str, int]] = field(default_factory=dict)
    tool_calls: list[dict[str, str]] = field(default_factory=list)
    stubbed_calls: list[dict[str, str]] = field(default_factory=list)
    critic_score: Optional[dict[str, int]] = None  # 第7章3節の Critic 軸スコア（0〜3）。ここでは空欄

    @property
    def total_tokens(self) -> dict[str, int]:
        return {"input": sum(t["input"] for t in self.tokens_by_agent.values()),
                "output": sum(t["output"] for t in self.tokens_by_agent.values())}


@dataclass
class ComparisonRecord:
    input_text: str
    primary: RunResult
    shadow: RunResult

    def side_by_side(self) -> dict:
        return {
            "input": self.input_text,
            "columns": [self.primary.config, self.shadow.config],
            "transfers": [self.primary.transfers, self.shadow.transfers],
            "total_tokens": [self.primary.total_tokens, self.shadow.total_tokens],
            "agents_called": [sorted(self.primary.tokens_by_agent), sorted(self.shadow.tokens_by_agent)],
            "tool_calls": [len(self.primary.tool_calls), len(self.shadow.tool_calls)],
            "stubbed_calls": [len(self.primary.stubbed_calls), len(self.shadow.stubbed_calls)],
            "final_text": [self.primary.final_text[:80], self.shadow.final_text[:80]],
            "critic_score": [self.primary.critic_score, self.shadow.critic_score],
        }


def _hash(args: dict) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(args, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


class ShadowRecorderPlugin(BasePlugin):
    """構成1つぶんの記録係。shadow=True なら実行系ツールを止める。"""

    def __init__(self, result: RunResult, shadow: bool) -> None:
        super().__init__(name=f"recorder_{result.config}")
        self.result, self.shadow = result, shadow

    async def after_model_callback(self, *, callback_context: CallbackContext, llm_response: LlmResponse) -> Optional[LlmResponse]:
        u = llm_response.usage_metadata
        if u is not None:
            t = self.result.tokens_by_agent.setdefault(callback_context.agent_name, {"input": 0, "output": 0})
            t["input"] += (u.prompt_token_count or 0) + (u.tool_use_prompt_token_count or 0)
            t["output"] += (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)
        return None

    async def before_tool_callback(self, *, tool: BaseTool, tool_args: dict[str, Any], tool_context: ToolContext) -> Optional[dict[str, Any]]:
        if self.shadow and tool.name in EXECUTION_TOOLS:
            self.result.stubbed_calls.append({"agent": tool_context.agent_name, "tool": tool.name, "args": _hash(tool_args)})
            return {"status": "stubbed", "note": "shadow mode: execution suppressed"}
        return None

    async def after_tool_callback(self, *, tool: BaseTool, tool_args: dict[str, Any], tool_context: ToolContext,
                                  result: dict[str, Any]) -> Optional[dict[str, Any]]:
        self.result.tool_calls.append({"agent": tool_context.agent_name, "tool": tool.name, "args": _hash(tool_args)})
        if tool.name == "transfer_to_agent":
            self.result.transfers.append(str(tool_args.get("agent_name")))
        return None


# ---------------------------------------------------------------- offline
def create_ticket(title: str) -> dict:
    """チケットを起票する（実行系ツールの例。シャドー側では呼ばれてはいけない）。"""
    raise AssertionError("シャドー側で実行系ツールが呼ばれた")


async def offline() -> None:
    section("(b) シャドー側の before_tool_callback は実行系だけ止める")
    res = RunResult(config="v2")
    plugin = ShadowRecorderPlugin(res, shadow=True)
    root = build_helpdesk()
    sess = Session(id="s-off", app_name="ch09", user_id="u1", state={})
    ic = InvocationContext(session_service=InMemorySessionService(), invocation_id="e-off", agent=root.sub_agents[3], session=sess)
    tc = ToolContext(ic, function_call_id="fc-1")
    stub = await plugin.before_tool_callback(tool=FunctionTool(func=create_ticket), tool_args={"title": "VPN"}, tool_context=tc)
    passthrough = await plugin.before_tool_callback(tool=FunctionTool(func=lookup_rules), tool_args={"query": "VPN"}, tool_context=tc)
    print("create_ticket →", stub, "/ lookup_rules →", passthrough)
    assert stub == {"status": "stubbed", "note": "shadow mode: execution suppressed"} and passthrough is None
    assert res.stubbed_calls == [{"agent": "faq_agent", "tool": "create_ticket", "args": _hash({"title": "VPN"})}]
    primary_plugin = ShadowRecorderPlugin(RunResult(config="v1"), shadow=False)
    assert await primary_plugin.before_tool_callback(tool=FunctionTool(func=create_ticket), tool_args={}, tool_context=tc) is None

    section("(a) 模擬結果で比較レコードの構造を固定")
    cc = CallbackContext(ic)
    usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=300, candidates_token_count=40)
    await plugin.after_model_callback(callback_context=cc, llm_response=LlmResponse(usage_metadata=usage))
    await plugin.after_model_callback(callback_context=cc, llm_response=LlmResponse(usage_metadata=usage))
    await plugin.after_tool_callback(tool=FunctionTool(func=lookup_rules), tool_args={"query": "VPN"}, tool_context=tc, result={"hits": []})
    v1 = RunResult(config="v1", final_text="週3日が上限です（RULE-010）", transfers=["shinsei_flow"],
                   tokens_by_agent={"helpdesk_agent": {"input": 500, "output": 20}, "shinsei_writer": {"input": 200, "output": 80}})
    res.final_text, res.transfers = "論点1: …（RULE-010）論点2: …（RULE-021）", ["fukugou_flow"]
    rec = ComparisonRecord(input_text=Q_FUKUGOU, primary=v1, shadow=res)
    print(json.dumps(rec.side_by_side(), ensure_ascii=False, indent=1))
    sbs = rec.side_by_side()
    assert sbs["columns"] == ["v1", "v2"] and sbs["transfers"] == [["shinsei_flow"], ["fukugou_flow"]]
    assert sbs["total_tokens"] == [{"input": 700, "output": 100}, {"input": 600, "output": 80}]
    assert sbs["tool_calls"] == [0, 1] and sbs["stubbed_calls"] == [0, 1] and sbs["critic_score"] == [None, None]
    assert set(asdict(v1)) == {"config", "final_text", "transfers", "tokens_by_agent", "tool_calls", "stubbed_calls", "critic_score"}
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def run_config(config: str, agent, shadow: bool, question: str) -> RunResult:
    res = RunResult(config=config)
    app = App(name=f"ch09_s9_3_{config}", root_agent=agent, plugins=[ShadowRecorderPlugin(res, shadow=shadow)])
    lab = Lab(app_name=app.name)
    await lab.create_session("employee", "s-shadow")
    log = await lab.send(agent, "employee", "s-shadow", question, verbose=False, app=app)
    res.final_text = log.final_text
    return res


async def online() -> None:
    section("(c) 複合質問を v1（本番相当）と v2（シャドー）に流す")
    v1 = await run_config("v1", build_helpdesk(), shadow=False, question=Q_FUKUGOU)
    v2 = await run_config("v2", build_helpdesk(instruction=HELPDESK_INSTRUCTION_V2, root_name="helpdesk_agent_v2"), shadow=True, question=Q_FUKUGOU)
    rec = ComparisonRecord(input_text=Q_FUKUGOU, primary=v1, shadow=v2)
    print(json.dumps(rec.side_by_side(), ensure_ascii=False, indent=1))
    print("エージェント別トークン v1:", v1.tokens_by_agent)
    print("エージェント別トークン v2:", v2.tokens_by_agent)


if __name__ == "__main__":
    asyncio.run(offline() if ("--offline" in sys.argv or not has_api_key()) else online())
