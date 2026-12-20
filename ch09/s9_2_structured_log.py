"""第9章 9.2節『Cloud Trace / Cloud Loggingによる追跡』

ObservabilityPlugin でモデル・ツール呼び出しと停止理由を JSON 行に記録する。
模擬コールバックと台本 LLM でログを確認する。キーありでは複合質問のログを標準出力に出す。

リポジトリのルートで `python -m ch09.s9_2_structured_log --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import os
import sys
import time
import warnings
from typing import Any, AsyncGenerator, Optional

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.apps import App
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins import BasePlugin
from google.adk.plugins.reflect_retry_tool_plugin import ReflectAndRetryToolPlugin
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService, Session
from google.adk.tools import FunctionTool, exit_loop
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.adk.tools.transfer_to_agent_tool import transfer_to_agent
from google.genai import types
from opentelemetry import trace

from ch05.s5_5_helpdesk import lookup_rules, search_it_kb
from ch09._helpdesk import Q_FUKUGOU, Q_IT, Lab, build_helpdesk, has_api_key, section
from common.harness import DEFAULT_MODEL

LOG_FIELDS = ["event", "session_id", "invocation_id", "user_id", "agent_name", "parent_agent", "tool_name",
              "model", "input_tokens", "output_tokens", "cache_read_tokens", "latency_ms", "trace_id", "span_id"]


def hash_args(args: dict[str, Any]) -> str:
    raw = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def event_text(event: Event) -> str:
    """イベントの本文テキストを連結して返す（無ければ空文字）。"""
    if not event.content or not event.content.parts:
        return ""
    return "".join(p.text or "" for p in event.content.parts).strip()


class ObservabilityPlugin(BasePlugin):
    """モデル呼び出し・ツール呼び出し・最終応答を JSON 1行にして stdout へ出す。"""

    LOOP_NAME = "it_troubleshoot"  # 強制停止の行を書く Loop
    LOOP_BODY = "it_diagnoser"  # 反復回数として数える本体

    def __init__(
        self,
        sink=None,
        project: str | None = None,
        *,
        shadow: bool = False,
    ) -> None:
        super().__init__(name="observability")
        self.sink = sink if sink is not None else print
        self.project = project or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.shadow = shadow
        self._started: dict[str, float] = {}
        self._iterations: dict[str, int] = {}  # invocation_id -> 本体の回数
        self._exited: set[str] = set()  # exit_loop を呼んだ invocation_id
        self.records: list[dict] = []

    # --- 共通部分 ---
    def _rec(self, ic: InvocationContext, event: str, author: str) -> dict:
        """InvocationContext から監査スキーマの軸4つとトレース相関を組む。"""
        agent = ic.agent.find_agent(author)
        parent = getattr(agent, "parent_agent", None)
        rec: dict[str, Any] = {
            "event": event,
            "session_id": ic.session.id,
            "invocation_id": ic.invocation_id,
            "user_id": ic.user_id,
            "agent_name": author,
            "parent_agent": parent.name if parent is not None else None,
            "tool_name": None, "model": None,
            "input_tokens": None, "output_tokens": None,
            "cache_read_tokens": None,
            "latency_ms": None, "trace_id": None, "span_id": None,
        }
        if self.shadow:
            rec["shadow"] = True
        sc = trace.get_current_span().get_span_context()
        if sc.is_valid:
            rec["trace_id"] = format(sc.trace_id, "032x")
            rec["span_id"] = format(sc.span_id, "016x")
            if self.project:
                rec["logging.googleapis.com/trace"] = (
                    f"projects/{self.project}/traces/{rec['trace_id']}")
                rec["logging.googleapis.com/spanId"] = rec["span_id"]
        return rec

    def _base(self, ctx: CallbackContext, event: str) -> dict:
        """モデル・ツールのコールバック用。Context の内側の InvocationContext を使う。"""
        return self._rec(ctx.get_invocation_context(), event, ctx.agent_name)

    @staticmethod
    def _key(ctx: CallbackContext) -> str:
        return f"model:{ctx.invocation_id}:{ctx.agent_name}"

    def _emit(self, rec: dict) -> None:
        self.records.append(rec)
        self.sink(json.dumps(rec, ensure_ascii=False))

    # --- コールバック（シグネチャは base_plugin.py に合わせる） ---
    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> Optional[LlmResponse]:
        self._started[self._key(callback_context)] = time.perf_counter()
        return None

    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> Optional[LlmResponse]:
        rec = self._base(callback_context, "model")
        t0 = self._started.pop(self._key(callback_context), None)
        if t0 is not None:
            rec["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        rec["model"] = llm_response.model_version
        u = llm_response.usage_metadata
        if u is not None:  # ADK の gen_ai.usage.* と同じ集計
            rec["input_tokens"] = ((u.prompt_token_count or 0)
                                   + (u.tool_use_prompt_token_count or 0))
            rec["output_tokens"] = ((u.candidates_token_count or 0)
                                    + (u.thoughts_token_count or 0))
            rec["cache_read_tokens"] = u.cached_content_token_count or 0
        self._emit(rec)
        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        rec = self._base(tool_context, "tool")
        rec["tool_name"] = tool.name
        rec["args_hash"] = hash_args(tool_args)  # 生の引数は載せない
        if tool.name == "transfer_to_agent":  # 委譲先だけ平文（自己完結率の分子）
            rec["target_agent"] = tool_args.get("agent_name")
        if tool.name == "exit_loop":  # Loop の収束の印
            self._exited.add(tool_context.invocation_id)
        self._emit(rec)
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> Optional[dict[str, Any]]:
        rec = self._base(tool_context, "error")  # 生の例外を、リトライ Plugin が変換する前に残す
        rec["tool_name"] = tool.name
        rec["args_hash"] = hash_args(tool_args)
        rec["error_type"] = type(error).__name__  # メッセージ本文は載せない
        self._emit(rec)
        return None  # 回復は後続の Plugin に渡す

    async def before_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        if agent.name == self.LOOP_BODY:  # 本体が動いた回数 = 反復回数
            key = callback_context.invocation_id
            self._iterations[key] = self._iterations.get(key, 0) + 1
        return None

    async def after_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        if agent.name != self.LOOP_NAME:
            return None
        key = callback_context.invocation_id
        n = self._iterations.get(key, 0)
        limit = getattr(agent, "max_iterations", None)
        if key not in self._exited and limit and n >= limit:
            rec = self._base(callback_context, "stop")
            rec["stop_reason"] = "max_iterations"
            rec["iterations"] = n
            self._emit(rec)
        return None

    async def on_event_callback(
        self,
        *,
        invocation_context: InvocationContext,
        event: Event,
    ) -> Optional[Event]:
        if event.author == "user" or not event.is_final_response():
            return None
        self._emit(self._rec(invocation_context, "final", event.author))
        if event_text(event).startswith("[CostGovernor]"):
            rec = self._rec(invocation_context, "stop", event.author)
            rec["stop_reason"] = "cost_budget"
            self._emit(rec)
        return None

    async def after_run_callback(
        self,
        *,
        invocation_context: InvocationContext,
    ) -> None:
        # before_model で止められた呼び出しは after_model が呼ばれず t0 が残る。
        # invocation 単位で捨て、次の invocation に持ち越さない。
        prefix = f"model:{invocation_context.invocation_id}:"
        for key in [k for k in self._started if k.startswith(prefix)]:
            del self._started[key]
        self._iterations.pop(invocation_context.invocation_id, None)
        self._exited.discard(invocation_context.invocation_id)


# ---------------------------------------------------------------- 台本 LLM
class ScriptedLlm(BaseLlm):
    """台本どおりに応答を返す BaseLlm。文字列はテキスト応答、(name, args) は function_call。"""

    model: str = "scripted"
    script: list = []

    def __init__(self, script: list) -> None:
        super().__init__(script=list(script))

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        item = self.script.pop(0)
        if isinstance(item, str):
            content = types.Content(role="model", parts=[types.Part(text=item)])
        else:
            name, args = item
            content = types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name=name, args=args))])
        yield LlmResponse(content=content, model_version=self.model,
                          usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=5))


@functools.wraps(search_it_kb)  # 名前と docstring を写す（LLM の function_call 名は search_it_kb のまま）
def _kb_timeout(query: str) -> dict:
    raise TimeoutError("kb timeout")


def _timeout_wrapper(tool):
    return _kb_timeout if getattr(tool, "__name__", "") == search_it_kb.__name__ else tool


async def run_scripted(scripts: dict[str, list], *, extra_plugins=(), tool_wrapper=None) -> list[dict]:
    """root → it_troubleshoot へ転送する IT 経路を台本 LLM で1 invocation 回し、観測 Plugin の行を返す。"""
    lines: list[str] = []
    plugin = ObservabilityPlugin(sink=lines.append, project="demo-project")
    models = {"helpdesk_agent": ScriptedLlm([("transfer_to_agent", {"agent_name": "it_troubleshoot"})])}
    models.update({name: ScriptedLlm(script) for name, script in scripts.items()})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        root = build_helpdesk(models, tool_wrapper=tool_wrapper)
    app = App(name="helpdesk_app", root_agent=root, plugins=[plugin, *extra_plugins])  # 観測 Plugin を先頭に
    runner = Runner(app=app, session_service=InMemorySessionService())
    await runner.session_service.create_session(app_name="helpdesk_app", user_id="u1", session_id="s-scripted")
    async for _ in runner.run_async(user_id="u1", session_id="s-scripted",
                                    new_message=types.Content(role="user", parts=[types.Part(text=Q_IT)])):
        pass
    for line in lines:
        print(line)
    return [json.loads(x) for x in lines]


# ---------------------------------------------------------------- offline
def _model_event(author: str, text: str, invocation_id: str = "e-off") -> Event:
    return Event(author=author, invocation_id=invocation_id,
                 content=types.Content(role="model", parts=[types.Part(text=text)]))


async def offline() -> None:
    section("(a)(b) 模擬した Context / LlmResponse でコールバックを直接呼ぶ")
    lines: list[str] = []
    plugin = ObservabilityPlugin(sink=lines.append, project="demo-project")
    root = build_helpdesk()
    checker = root.sub_agents[0].sub_agents[1]  # shinsei_flow > shinsei_checker
    sess = Session(id="s-off", app_name="ch09", user_id="u1", state={})
    ic = InvocationContext(session_service=InMemorySessionService(), invocation_id="e-off", agent=checker, session=sess)
    cc = CallbackContext(ic)
    await plugin.before_model_callback(callback_context=cc, llm_request=LlmRequest(model=DEFAULT_MODEL))
    resp = LlmResponse(model_version=DEFAULT_MODEL, usage_metadata=types.GenerateContentResponseUsageMetadata(
        prompt_token_count=100, tool_use_prompt_token_count=0, candidates_token_count=20, thoughts_token_count=5,
        cached_content_token_count=64))
    await plugin.after_model_callback(callback_context=cc, llm_response=resp)
    tc = ToolContext(ic, function_call_id="fc-1")
    await plugin.after_tool_callback(tool=FunctionTool(func=lookup_rules), tool_args={"query": "リモートワーク"},
                                     tool_context=tc, result={"hits": []})
    for line in lines:
        print(line)
    model_rec, tool_rec = (json.loads(x) for x in lines)
    for rec in (model_rec, tool_rec):
        assert all(k in rec for k in LOG_FIELDS), sorted(set(LOG_FIELDS) - set(rec))
        assert (rec["session_id"], rec["invocation_id"], rec["agent_name"], rec["parent_agent"]) == ("s-off", "e-off", "shinsei_checker", "shinsei_flow")
        assert rec["user_id"] == "u1" and "shadow" not in rec  # 既定では shadow を付けない
    assert (model_rec["input_tokens"], model_rec["output_tokens"], model_rec["cache_read_tokens"]) == (100, 25, 64)
    assert model_rec["latency_ms"] is not None and model_rec["model"] == DEFAULT_MODEL
    assert tool_rec["tool_name"] == "lookup_rules" and tool_rec["args_hash"].startswith("sha256:")
    assert "リモートワーク" not in lines[1]  # 生の引数が漏れない
    assert model_rec["trace_id"] is None and "logging.googleapis.com/trace" not in model_rec  # スパン無し
    lines.clear()
    await plugin.after_tool_callback(tool=FunctionTool(func=transfer_to_agent), tool_args={"agent_name": "shinsei_flow"},
                                     tool_context=tc, result=None)
    print(lines[0])
    xfer = json.loads(lines[0])
    assert xfer["tool_name"] == "transfer_to_agent" and xfer["target_agent"] == "shinsei_flow"  # 委譲先だけ平文
    assert "target_agent" not in tool_rec  # 他のツールには付かない

    section("(f) on_event_callback: 最終応答から final 行、[CostGovernor] から stop 行")
    root_ic = InvocationContext(session_service=InMemorySessionService(), invocation_id="e-off", agent=root, session=sess)
    lines.clear()
    # user の発話と function_call のイベントからは行を出さない
    await plugin.on_event_callback(invocation_context=root_ic, event=_model_event("user", "申請できますか"))
    call = Event(author="helpdesk_agent", invocation_id="e-off", content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name="transfer_to_agent", args={"agent_name": "shinsei_flow"}))]))
    assert not call.is_final_response()
    await plugin.on_event_callback(invocation_context=root_ic, event=call)
    assert lines == [], lines
    # 専門担当の最終応答 → final 行。agent_name は author、parent は root から引く
    await plugin.on_event_callback(invocation_context=root_ic, event=_model_event("shinsei_writer", "申請できます。"))
    print(lines[0])
    final = json.loads(lines[0])
    assert (final["event"], final["agent_name"], final["parent_agent"]) == ("final", "shinsei_writer", "shinsei_flow")
    assert (final["session_id"], final["invocation_id"]) == ("s-off", "e-off")
    assert "stop_reason" not in final and "申請できます" not in lines[0]  # 本文は載せない
    # CostGovernor の短絡応答 → final 行に加えて stop 行
    lines.clear()
    await plugin.on_event_callback(invocation_context=root_ic, event=_model_event("helpdesk_agent", "[CostGovernor] 日次予算を超過しました"))
    for line in lines:
        print(line)
    assert len(lines) == 2
    final, stop = (json.loads(x) for x in lines)
    assert final["event"] == "final" and final["agent_name"] == "helpdesk_agent" and final["parent_agent"] is None
    assert (stop["event"], stop["stop_reason"], stop["agent_name"]) == ("stop", "cost_budget", "helpdesk_agent")
    assert "日次予算" not in lines[1]

    section("(c) OTel スパンの内側で呼ぶと trace 相関フィールドが付く")
    from opentelemetry.sdk.trace import TracerProvider
    trace.set_tracer_provider(TracerProvider())
    lines.clear()
    with trace.get_tracer("lab").start_as_current_span("call_llm"):
        await plugin.after_model_callback(callback_context=cc, llm_response=resp)
    rec = json.loads(lines[0])
    print(lines[0])
    assert len(rec["trace_id"]) == 32 and len(rec["span_id"]) == 16
    assert rec["logging.googleapis.com/trace"] == f"projects/demo-project/traces/{rec['trace_id']}"
    section("(e) before_model で止められた呼び出しの t0 は after_run_callback で捨てる")
    lines.clear()
    await plugin.before_model_callback(callback_context=cc, llm_request=LlmRequest(model=DEFAULT_MODEL))
    assert len(plugin._started) == 1  # after_model が呼ばれない（CostGovernor 等が短絡した）状況
    await plugin.after_run_callback(invocation_context=ic)
    assert plugin._started == {}, plugin._started
    assert lines == []  # 掃除は行を出さない
    print("_started after after_run_callback:", plugin._started)

    section("(g) Loop の強制停止: exit_loop 無しで max_iterations 周なら stop 行、exit_loop ありなら無し")
    loop = root.sub_agents[1]  # it_troubleshoot (LoopAgent, max_iterations=3)
    diagnoser, checker_it = loop.sub_agents
    assert (loop.name, diagnoser.name, loop.max_iterations) == ("it_troubleshoot", "it_diagnoser", 3)

    def loop_contexts(invocation_id: str) -> tuple[CallbackContext, CallbackContext, ToolContext]:
        svc = InMemorySessionService()
        lc = CallbackContext(InvocationContext(session_service=svc, invocation_id=invocation_id, agent=loop, session=sess))
        dc = CallbackContext(InvocationContext(session_service=svc, invocation_id=invocation_id, agent=diagnoser, session=sess))
        ct = ToolContext(InvocationContext(session_service=svc, invocation_id=invocation_id, agent=checker_it, session=sess),
                         function_call_id="fc-exit")
        return lc, dc, ct

    # 3周して exit_loop 無し → stop 行が1本
    lines.clear()
    lc, dc, _ = loop_contexts("e-loop-max")
    for _ in range(3):
        await plugin.before_agent_callback(agent=diagnoser, callback_context=dc)
        await plugin.before_agent_callback(agent=checker_it, callback_context=dc)  # 判定係は数えない
    await plugin.after_agent_callback(agent=loop, callback_context=lc)
    for line in lines:
        print(line)
    assert len(lines) == 1, lines
    stop = json.loads(lines[0])
    assert (stop["event"], stop["stop_reason"], stop["iterations"]) == ("stop", "max_iterations", 3)
    assert (stop["agent_name"], stop["parent_agent"], stop["invocation_id"]) == ("it_troubleshoot", "helpdesk_agent", "e-loop-max")
    # 3周目で exit_loop → tool 行だけで stop 行は出ない
    lines.clear()
    lc, dc, ct = loop_contexts("e-loop-exit")
    for _ in range(3):
        await plugin.before_agent_callback(agent=diagnoser, callback_context=dc)
    await plugin.after_tool_callback(tool=FunctionTool(func=exit_loop), tool_args={}, tool_context=ct, result=None)
    await plugin.after_agent_callback(agent=loop, callback_context=lc)
    print(lines[0])
    assert [json.loads(x)["event"] for x in lines] == ["tool"], lines
    assert json.loads(lines[0])["tool_name"] == "exit_loop"
    # 1周で exit_loop（通常の収束）→ stop 行は出ない。Loop 以外の after_agent は無視
    lines.clear()
    lc, dc, ct = loop_contexts("e-loop-1")
    await plugin.before_agent_callback(agent=diagnoser, callback_context=dc)
    await plugin.after_tool_callback(tool=FunctionTool(func=exit_loop), tool_args={}, tool_context=ct, result=None)
    await plugin.after_agent_callback(agent=checker_it, callback_context=dc)
    await plugin.after_agent_callback(agent=loop, callback_context=lc)
    assert [json.loads(x)["event"] for x in lines] == ["tool"], lines
    # 数えた回数と印は after_run_callback で invocation 分だけ消える
    assert set(plugin._iterations) == {"e-loop-max", "e-loop-exit", "e-loop-1"} and plugin._exited == {"e-loop-exit", "e-loop-1"}
    for inv in ("e-loop-max", "e-loop-exit", "e-loop-1"):
        await plugin.after_run_callback(invocation_context=InvocationContext(
            session_service=InMemorySessionService(), invocation_id=inv, agent=root, session=sess))
    assert plugin._iterations == {} and plugin._exited == set()
    print("_iterations / _exited after after_run_callback:", plugin._iterations, plugin._exited)

    section("(h) shadow=True なら全行に shadow: true が付く")
    shadow_lines: list[str] = []
    shadow_plugin = ObservabilityPlugin(sink=shadow_lines.append, project="demo-project", shadow=True)
    await shadow_plugin.after_tool_callback(tool=FunctionTool(func=lookup_rules), tool_args={"query": "リモートワーク"},
                                            tool_context=tc, result={"hits": []})
    await shadow_plugin.on_event_callback(invocation_context=root_ic, event=_model_event("shinsei_writer", "申請できます。"))
    for line in shadow_lines:
        print(line)
    assert all(json.loads(x)["shadow"] is True for x in shadow_lines) and len(shadow_lines) == 2

    section("(j) exit_loop 1周停止でも最後の final 行は parent_agent: it_troubleshoot（台本 LLM で Runner を回す）")
    recs = await run_scripted({"it_diagnoser": ["原因仮説: VPN 設定。対処: 再設定。根拠: KB-1"],
                               "it_checker": [("exit_loop", {})]})
    finals = [(r["agent_name"], r["parent_agent"]) for r in recs if r["event"] == "final"]
    print("final 行:", finals)
    assert finals == [("it_diagnoser", "it_troubleshoot"), ("it_checker", "it_troubleshoot")], finals
    assert [r["tool_name"] for r in recs if r["event"] == "tool"] == ["transfer_to_agent", "exit_loop"]
    assert not any(r["event"] == "stop" for r in recs)  # 収束停止なので stop 行は無い
    assert all("原因仮説" not in json.dumps(r, ensure_ascii=False) for r in recs)  # 本文は載せない
    # 3周して exit_loop 無し → final 行は判定文から、続けて stop 行
    recs = await run_scripted({"it_diagnoser": ["診断1", "診断2", "診断3"],
                               "it_checker": ["KB ID が無い", "対処が曖昧", "根拠が無い"]})
    assert [r["parent_agent"] for r in recs if r["event"] == "final"][-1] == "it_troubleshoot"
    assert [(r["event"], r.get("stop_reason"), r.get("iterations")) for r in recs][-1] == ("stop", "max_iterations", 3)

    section("(i) ツール例外は ReflectAndRetryToolPlugin が反省文に変換する前に error 行として出る")
    recs = await run_scripted({"it_diagnoser": [("search_it_kb", {"query": "error 619"}), "原因仮説: ... 根拠: KB-1"],
                               "it_checker": [("exit_loop", {})]},
                              extra_plugins=[ReflectAndRetryToolPlugin(max_retries=2)], tool_wrapper=_timeout_wrapper)
    kinds = [(r["event"], r["agent_name"]) for r in recs]
    err = [r for r in recs if r["event"] == "error"]
    assert len(err) == 1 and (err[0]["tool_name"], err[0]["error_type"]) == ("search_it_kb", "TimeoutError"), err
    assert "kb timeout" not in json.dumps(err[0]) and err[0]["args_hash"].startswith("sha256:")  # メッセージも引数も載せない
    assert kinds.index(("error", "it_diagnoser")) < kinds.index(("final", "it_diagnoser"))  # 反省文を読んだ再応答より前
    # リトライ Plugin が回復値（反省文）を返すと、その値で after_tool_callback も呼ばれる。tool 行は error 行の後
    assert kinds.index(("error", "it_diagnoser")) < kinds.index(("tool", "it_diagnoser"))
    assert [r["tool_name"] for r in recs if r["event"] == "tool"] == ["transfer_to_agent", "search_it_kb", "exit_loop"]
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def online() -> None:
    plugin = ObservabilityPlugin()
    root = build_helpdesk().find_agent("fukugou_fanout").model_copy(update={"parent_agent": None}, deep=True)
    app = App(name="ch09_s9_2_log", root_agent=root, plugins=[plugin])  # 分類を経由せず Parallel を直接実行
    lab = Lab(app_name="ch09_s9_2_log")
    section("(d) 複合質問で Parallel の子3本が同じ invocation_id を持つか")
    await lab.create_session("employee", "s-fukugou")
    await lab.send(app.root_agent, "employee", "s-fukugou", Q_FUKUGOU, verbose=False, app=app)
    fanout = {r["agent_name"]: r["invocation_id"] for r in plugin.records
              if r["event"] == "model" and r["agent_name"] in ("faq_lookup", "rules_lookup", "tickets_lookup")}
    print("--- 観察 ---")
    print("fanout の invocation_id:", fanout)
    assert set(fanout) == {"faq_lookup", "rules_lookup", "tickets_lookup"} and len(set(fanout.values())) == 1
    print("invocation_id の種類数:", len(set(r["invocation_id"] for r in plugin.records)))
    print("agent ごとの model 行数:", {a: sum(1 for r in plugin.records if r["event"] == "model" and r["agent_name"] == a)
                                  for a in sorted({r["agent_name"] for r in plugin.records})})
    print("final 行:", [(r["agent_name"], r["parent_agent"]) for r in plugin.records if r["event"] == "final"])


if __name__ == "__main__":
    asyncio.run(offline() if ("--offline" in sys.argv or not has_api_key()) else online())
