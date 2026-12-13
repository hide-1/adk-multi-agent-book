"""第9章 9.2節『Cloud Trace / Cloud Loggingによる追跡』

セッションのユーザー発話と状態から `adk run --replay` 用 JSON を組み立てる。
模擬セッションで JSON の往復を確認する。キーありでは新しいセッションへ発話を再投入する。

リポジトリのルートで `python -m ch09.s9_2_session_to_replay --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

from google.adk.cli.cli import InputFile
from google.adk.events import Event
from google.adk.sessions import Session
from google.genai import types

from ch09._helpdesk import Q_IT, Q_SHINSEI, Lab, build_helpdesk, has_api_key, section

DROP_STATE_KEYS = {"_time"}


def user_queries(session: Session) -> list[str]:
    """author が user のイベントからテキストを順に取り出す。"""
    queries: list[str] = []
    for ev in session.events:
        if ev.author != "user" or not ev.content or not ev.content.parts:
            continue
        text = "".join(p.text or "" for p in ev.content.parts).strip()
        if text:
            queries.append(text)
    return queries


def replay_state(session: Session) -> dict:
    return {k: v for k, v in session.state.items() if not k.startswith("temp:") and k not in DROP_STATE_KEYS}


def session_to_input_file(session: Session) -> InputFile:
    return InputFile(state=replay_state(session), queries=user_queries(session))


def write_replay_json(session: Session, path: Path) -> Path:
    path.write_text(session_to_input_file(session).model_dump_json(indent=2), encoding="utf-8")
    return path


def _user_event(text: str, invocation_id: str) -> Event:
    return Event(author="user", invocation_id=invocation_id,
                 content=types.Content(role="user", parts=[types.Part(text=text)]))


def _agent_event(author: str, invocation_id: str, text: str | None = None, call: str | None = None) -> Event:
    parts = []
    if call:
        parts.append(types.Part(function_call=types.FunctionCall(name=call, args={"agent_name": "shinsei_flow"})))
    if text:
        parts.append(types.Part(text=text))
    return Event(author=author, invocation_id=invocation_id, content=types.Content(role="model", parts=parts))


# ---------------------------------------------------------------- offline
def offline() -> None:
    section("(a)(b)(c) 2ターンの模擬セッションを InputFile へ変換")
    fake = Session(
        id="s-prod-001", app_name="helpdesk", user_id="employee",
        state={"user:dept": "sales", "shinsei_summary": "週4日リモート", "temp:scratch": "x", "_time": "2026-09-07T00:00:00"},
        events=[
            _user_event(Q_SHINSEI, "e-1"),
            _agent_event("helpdesk_agent", "e-1", call="transfer_to_agent"),
            _agent_event("shinsei_writer", "e-1", text="週3日が上限です（RULE-010）。"),
            _user_event(Q_IT, "e-2"),
            _agent_event("it_diagnoser", "e-2", text="error 619 は到達失敗（KB-101）。"),
        ],
    )
    out = write_replay_json(fake, Path(tempfile.mkdtemp()) / "replay.json")
    print(out.read_text(encoding="utf-8"))
    loaded = InputFile.model_validate_json(out.read_text(encoding="utf-8"))
    assert loaded.queries == [Q_SHINSEI, Q_IT], loaded.queries
    assert loaded.state == {"user:dept": "sales", "shinsei_summary": "週4日リモート"}, loaded.state
    assert "temp:scratch" not in loaded.state and "_time" not in loaded.state
    assert set(InputFile.model_fields) == {"state", "queries"}
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def online() -> None:
    lab = Lab(app_name="ch09_s9_2_replay")
    agent = build_helpdesk()
    section("(d-1) 本番相当: 2ターン流してセッションを取る")
    await lab.create_session("employee", "s-prod")
    for q in (Q_SHINSEI, Q_IT):
        await lab.send(agent, "employee", "s-prod", q, verbose=False)
    session = await lab.get_session("employee", "s-prod")
    print("イベント数:", len(session.events), " state keys:", sorted(session.state))
    out = write_replay_json(session, Path(tempfile.mkdtemp()) / "replay.json")
    print("書き出し:", out)
    print(out.read_text(encoding="utf-8")[:400])

    section("(d-2) 手元の再現: replay JSON の queries を新しいセッションへ流す（adk run --replay と同じ手順）")
    replay = InputFile.model_validate_json(out.read_text(encoding="utf-8"))
    lab2 = Lab(app_name="ch09_s9_2_replay")
    await lab2.create_session("employee", "s-replay", state=replay.state)
    for q in replay.queries:
        log = await lab2.send(build_helpdesk(), "employee", "s-replay", q, verbose=False)
        transfers = [a.get("agent_name") for n, a in log.function_calls if n == "transfer_to_agent"]
        print(f"[user] {q[:30]}… → 委譲先 {transfers} / 最終応答 {log.final_text[:60]!r}")


if __name__ == "__main__":
    if "--offline" in sys.argv or not has_api_key():
        offline()
    else:
        asyncio.run(online())
