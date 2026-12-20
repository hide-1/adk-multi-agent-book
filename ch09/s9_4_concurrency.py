"""第9章 9.4節『スケーリングとコスト最適化』

ModelCallCounter でモデル呼び出し回数と同時実行数のピークを数える。
模擬呼び出しで正常完了・例外・短絡を確認する。キーありでは `--n 3` などで同時に流す件数を指定できる。

リポジトリのルートで `python -m ch09.s9_4_concurrency --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import sys
import time
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.apps import App
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins import BasePlugin
from google.adk.sessions import InMemorySessionService, Session

from ch09._helpdesk import Q_FUKUGOU, Lab, build_helpdesk, has_api_key, iter_llm_agents, section
from common.harness import DEFAULT_MODEL

FANOUT = ("faq_lookup", "rules_lookup", "tickets_lookup")


class ModelCallCounter(BasePlugin):
    def __init__(self) -> None:
        super().__init__(name="model_call_counter")
        self.calls_by_invocation: dict[str, dict[str, int]] = {}
        self.in_flight = 0
        self.max_in_flight = 0
        self.max_in_flight_fanout = 0
        self._fanout_in_flight = 0
        self._open: dict[str, list[str]] = {}  # invocation_id → 飛行中

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> Optional[LlmResponse]:
        inv, name = callback_context.invocation_id, callback_context.agent_name
        per = self.calls_by_invocation.setdefault(inv, {})
        per[name] = per.get(name, 0) + 1
        self._open.setdefault(inv, []).append(name)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        if name in FANOUT:
            self._fanout_in_flight += 1
            self.max_in_flight_fanout = max(
                self.max_in_flight_fanout, self._fanout_in_flight
            )
        return None

    def _land(self, inv: str, name: str) -> None:
        """飛行中の1回を降ろす。二重には降ろさない。"""
        open_ = self._open.get(inv, [])
        if name not in open_:
            return
        open_.remove(name)
        if not open_:
            self._open.pop(inv, None)
        self.in_flight -= 1
        if name in FANOUT:
            self._fanout_in_flight -= 1

    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> Optional[LlmResponse]:
        self._land(callback_context.invocation_id, callback_context.agent_name)
        return None

    async def on_model_error_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
        error: Exception,
    ) -> Optional[LlmResponse]:
        self._land(callback_context.invocation_id, callback_context.agent_name)
        return None

    async def after_run_callback(
        self, *, invocation_context: InvocationContext
    ) -> None:
        inv = invocation_context.invocation_id
        for name in list(self._open.get(inv, [])):  # 短絡で残った分
            self._land(inv, name)
        self._open.pop(inv, None)

    @property
    def total_calls(self) -> int:
        return sum(sum(v.values()) for v in self.calls_by_invocation.values())


# ---------------------------------------------------------------- offline
async def offline() -> None:
    section("(a)(b) 模擬 Context で N=3 件の複合質問を模擬（fanout 3本は同時に before → after）")
    counter = ModelCallCounter()
    root = build_helpdesk()
    agents = {a.name: a for a in iter_llm_agents(root)}
    sess = Session(id="s-off", app_name="ch09", user_id="u1", state={})

    def ic(inv: str, name: str) -> InvocationContext:
        return InvocationContext(session_service=InMemorySessionService(), invocation_id=inv,
                                 agent=agents[name], session=sess)

    def ctx(inv: str, name: str) -> CallbackContext:
        return CallbackContext(ic(inv, name))

    req, resp = LlmRequest(model=DEFAULT_MODEL), LlmResponse()
    n = 3
    for i in range(n):  # 3件の分類は逐次、fanout は3件×3本が同時に飛ぶ最悪ケースを模擬
        await counter.before_model_callback(callback_context=ctx(f"e-{i}", "helpdesk_agent"), llm_request=req)
        await counter.after_model_callback(callback_context=ctx(f"e-{i}", "helpdesk_agent"), llm_response=resp)
    for i in range(n):
        for name in FANOUT:
            await counter.before_model_callback(callback_context=ctx(f"e-{i}", name), llm_request=req)
    for i in range(n):
        for name in FANOUT:
            await counter.after_model_callback(callback_context=ctx(f"e-{i}", name), llm_response=resp)
    for i in range(n):
        await counter.before_model_callback(callback_context=ctx(f"e-{i}", "fukugou_merger"), llm_request=req)
        await counter.after_model_callback(callback_context=ctx(f"e-{i}", "fukugou_merger"), llm_response=resp)
        await counter.after_run_callback(invocation_context=ic(f"e-{i}", "helpdesk_agent"))
    print("invocation ごとの呼び出し:", counter.calls_by_invocation)
    print("総呼び出し:", counter.total_calls, " in-flight 最大:", counter.max_in_flight, " fanout の in-flight 最大:", counter.max_in_flight_fanout)
    assert all(sum(v.values()) == 5 for v in counter.calls_by_invocation.values())
    assert counter.total_calls == 5 * n and counter.max_in_flight == 3 * n and counter.max_in_flight_fanout == 3 * n
    assert counter.in_flight == 0 and counter._open == {}

    section("(d) 例外経路（on_model_error）と他 Plugin の before_model 短絡（after_run）で in-flight が残らない")
    err = RuntimeError("429 RESOURCE_EXHAUSTED")
    await counter.before_model_callback(callback_context=ctx("e-err", "rules_lookup"), llm_request=req)
    assert counter.in_flight == 1 and counter._fanout_in_flight == 1
    await counter.on_model_error_callback(callback_context=ctx("e-err", "rules_lookup"), llm_request=req, error=err)
    print("例外で終わった後の in-flight:", counter.in_flight, " fanout:", counter._fanout_in_flight)
    assert counter.in_flight == 0 and counter._fanout_in_flight == 0
    await counter.after_model_callback(callback_context=ctx("e-err", "rules_lookup"), llm_response=resp)  # 二重に降ろさない
    assert counter.in_flight == 0 and counter._fanout_in_flight == 0
    await counter.before_model_callback(callback_context=ctx("e-short", "helpdesk_agent"), llm_request=req)
    assert counter.in_flight == 1  # 他 Plugin が短絡すると after_model も on_model_error も来ない
    await counter.after_run_callback(invocation_context=ic("e-short", "helpdesk_agent"))
    print("after_run で捨てた後の in-flight:", counter.in_flight, " 残り:", counter._open)
    assert counter.in_flight == 0 and counter._open == {}
    assert counter.calls_by_invocation["e-err"] == {"rules_lookup": 1}
    assert counter.calls_by_invocation["e-short"] == {"helpdesk_agent": 1}
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def online(n: int) -> None:
    counter = ModelCallCounter()
    app = App(name="ch09_s9_4_conc", root_agent=build_helpdesk(), plugins=[counter])
    lab = Lab(app_name=app.name)

    async def one(i: int) -> float:
        sid = f"s-{i}"
        await lab.create_session("employee", sid)
        t0 = time.perf_counter()
        await lab.send(app.root_agent, "employee", sid, Q_FUKUGOU, verbose=False, app=app)
        return time.perf_counter() - t0

    section(f"(a)(b)(c) 複合質問を N={n} 件同時に流す")
    t0 = time.perf_counter()
    durations = await asyncio.gather(*(one(i) for i in range(n)))
    wall = time.perf_counter() - t0
    print("--- 観察 ---")
    for inv, per in counter.calls_by_invocation.items():
        print(f"  {inv}: {per}  計 {sum(per.values())} 回")
    print(f"総モデル呼び出し: {counter.total_calls} 回（{n} 件）")
    print(f"in-flight 最大: {counter.max_in_flight}（fanout だけ: {counter.max_in_flight_fanout}）")
    print(f"wall-clock: {wall:.1f}s / 各件の所要 {[round(d, 1) for d in durations]} / 逐次なら約 {sum(durations):.1f}s")


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 3
    asyncio.run(offline() if ("--offline" in sys.argv or not has_api_key()) else online(n))
