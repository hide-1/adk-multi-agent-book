"""第9章 9.2節『Cloud Trace / Cloud Loggingによる追跡』

スパンを SQLite に保存し、セッションのスパン木からループの停止理由を調べる。
模擬スパンで読み書きと停止理由の判定を確認する。キーありではヘルプデスクのトレースを取得する。

リポジトリのルートで `python -m ch09.s9_2_span_tree --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from google.adk.telemetry.setup import OTelHooks, maybe_set_otel_providers
from google.adk.telemetry.sqlite_span_exporter import SqliteSpanExporter
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from ch09._helpdesk import Q_IT, Q_SHINSEI, Q_FUKUGOU, Lab, build_helpdesk, has_api_key, section

MAX_ITERATIONS = 3  # s5_5 の it_troubleshoot と同じ


@dataclass
class SpanRec:
    span_id: str
    parent_id: str | None
    name: str


def to_records(spans) -> list[SpanRec]:
    """OTel ReadableSpan の列を、木の復元に要る3要素へ落とす。"""
    out = []
    for s in spans:
        parent = format(s.parent.span_id, "016x") if s.parent is not None else None
        out.append(SpanRec(format(s.context.span_id, "016x"), parent, s.name))
    return out


def build_tree(recs: list[SpanRec]) -> dict[str | None, list[SpanRec]]:
    children: dict[str | None, list[SpanRec]] = {}
    for r in recs:
        children.setdefault(r.parent_id, []).append(r)
    return children


def print_tree(children, parent: str | None = None, depth: int = 0) -> None:
    for r in children.get(parent, []):
        print("  " * depth + r.name)
        print_tree(children, r.span_id, depth + 1)


def subtree(children, root: SpanRec) -> list[SpanRec]:
    acc, stack = [], [root]
    while stack:
        cur = stack.pop()
        acc.append(cur)
        stack.extend(children.get(cur.span_id, []))
    return acc


def loop_stop_reason(recs: list[SpanRec], loop_name="it_troubleshoot", body_name="it_diagnoser", max_iterations=MAX_ITERATIONS) -> dict:
    """スパン数から Loop の反復回数と停止理由を判定する。"""
    children = build_tree(recs)
    loops = [r for r in recs if r.name == f"invoke_agent {loop_name}"]
    if not loops:
        return {"found": False}
    inner = subtree(children, loops[0])
    iterations = sum(1 for r in inner if r.name == f"invoke_agent {body_name}")
    exited = any(r.name == "execute_tool exit_loop" for r in inner)
    if exited:
        reason = "exit_loop"
    elif iterations >= max_iterations:
        reason = "max_iterations"
    else:
        reason = "unknown"
    return {"found": True, "iterations": iterations, "exit_loop_called": exited, "reason": reason,
            "llm_calls": sum(1 for r in inner if r.name == "call_llm")}


def count_by_name(recs: list[SpanRec]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in recs:
        counts[r.name] = counts.get(r.name, 0) + 1
    return dict(sorted(counts.items()))


# ---------------------------------------------------------------- telemetry 配線
def setup_exporters(db_path: str) -> tuple[SqliteSpanExporter, InMemorySpanExporter]:
    sqlite_exp = SqliteSpanExporter(db_path=db_path)
    mem_exp = InMemorySpanExporter()
    maybe_set_otel_providers([OTelHooks(span_processors=[SimpleSpanProcessor(sqlite_exp), SimpleSpanProcessor(mem_exp)])])
    return sqlite_exp, mem_exp


# ---------------------------------------------------------------- offline
def offline(sqlite_exp: SqliteSpanExporter) -> None:
    section("(b) 手で張ったスパンを SQLite に往復させて木を復元")
    tracer = trace.get_tracer("ch09")
    with tracer.start_as_current_span("invocation"):
        with tracer.start_as_current_span("invoke_agent helpdesk_agent"):
            with tracer.start_as_current_span("call_llm") as s:
                s.set_attribute("gcp.vertex.agent.session_id", "s-offline")
                s.set_attribute("gcp.vertex.agent.invocation_id", "e-offline")
    recs = to_records(sqlite_exp.get_all_spans_for_session("s-offline"))
    print_tree(build_tree(recs))
    assert [r.name for r in recs] == ["invocation", "invoke_agent helpdesk_agent", "call_llm"], recs
    assert recs[0].parent_id is None and recs[2].parent_id == recs[1].span_id

    section("(c) 模擬スパン列で停止理由の判定を固定")

    def fake_loop(iterations: int, exit_at_last: bool) -> list[SpanRec]:
        recs = [SpanRec("root", None, "invocation"), SpanRec("hd", "root", "invoke_agent helpdesk_agent"),
                SpanRec("loop", "root", "invoke_agent it_troubleshoot")]
        for i in range(iterations):
            recs += [SpanRec(f"d{i}", "loop", "invoke_agent it_diagnoser"), SpanRec(f"dl{i}", f"d{i}", "call_llm"),
                     SpanRec(f"dt{i}", f"d{i}", "execute_tool search_it_kb"),
                     SpanRec(f"c{i}", "loop", "invoke_agent it_checker"), SpanRec(f"cl{i}", f"c{i}", "call_llm")]
            if exit_at_last and i == iterations - 1:
                recs.append(SpanRec(f"ce{i}", f"c{i}", "execute_tool exit_loop"))
        return recs

    r1 = loop_stop_reason(fake_loop(1, True)); print("1周で exit_loop:", r1)
    r3 = loop_stop_reason(fake_loop(3, False)); print("3周して未収束:", r3)
    r3e = loop_stop_reason(fake_loop(3, True)); print("3周目で exit_loop:", r3e)
    assert (r1["iterations"], r1["reason"]) == (1, "exit_loop")
    assert (r3["iterations"], r3["reason"]) == (3, "max_iterations")
    assert (r3e["iterations"], r3e["reason"]) == (3, "exit_loop")  # 同数でも exit_loop を優先
    assert r3["llm_calls"] == 6
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def online(sqlite_exp: SqliteSpanExporter, mem_exp: InMemorySpanExporter) -> None:
    lab = Lab(app_name="ch09_s9_2_span")
    for label, question in (("IT", Q_IT), ("申請", Q_SHINSEI), ("複合", Q_FUKUGOU)):
        section(f"実測スパン木: {label}")
        mem_exp.clear()
        await lab.create_session("employee", label)
        await lab.send(build_helpdesk(), "employee", label, question, verbose=False)
        recs = to_records(mem_exp.get_finished_spans())
        print_tree(build_tree(recs))
        from_db = to_records(sqlite_exp.get_all_spans_for_session(label))
        print("SQLite / memory:", len(from_db), len(recs))
        print("loop:", loop_stop_reason(from_db))

    section("複合経路を直接実行したスパン木")
    flow = build_helpdesk().find_agent("fukugou_flow").model_copy(update={"parent_agent": None}, deep=True)
    mem_exp.clear()
    await lab.create_session("employee", "forced-composite")
    await lab.send(flow, "employee", "forced-composite", Q_FUKUGOU, verbose=False)
    print_tree(build_tree(to_records(mem_exp.get_finished_spans())))

    section("実 LLM で exit_loop を除去した Loop の上限停止")
    root = build_helpdesk()
    loop = root.find_agent("it_troubleshoot").model_copy(update={"parent_agent": None}, deep=True)
    checker = loop.find_agent("it_checker")
    checker.tools = []
    checker.instruction = "診断の不備を一つ短く指摘してください。"
    mem_exp.clear()
    await lab.create_session("employee", "forced-loop")
    await lab.send(loop, "employee", "forced-loop", Q_IT, verbose=False)
    recs = to_records(mem_exp.get_finished_spans())
    result = loop_stop_reason(recs)
    print_tree(build_tree(recs))
    print("上限停止:", result)
    assert result["iterations"] == 3 and result["reason"] == "max_iterations"



if __name__ == "__main__":
    db = Path(tempfile.mkdtemp()) / "spans.sqlite"
    sq, mem = setup_exporters(str(db))
    print("SQLite:", db)
    if "--offline" in sys.argv or not has_api_key():
        offline(sq)
    else:
        asyncio.run(online(sq, mem))
