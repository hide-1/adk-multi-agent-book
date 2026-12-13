"""セッションの管理と、各ターンのイベントの記録を行う。"""

from __future__ import annotations

from dataclasses import dataclass, field

from common.harness import DEFAULT_MODEL, _text_of

from google.adk.agents import BaseAgent
from google.adk.apps import App
from google.adk.memory import BaseMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService, Session
from google.genai import types


__all__ = ["DEFAULT_MODEL", "Lab", "TurnLog", "section"]


@dataclass
class TurnLog:
    """1ターン分のイベント観察結果。"""

    final_text: str = ""
    function_calls: list[tuple[str, dict]] = field(default_factory=list)
    function_responses: list[tuple[str, object]] = field(default_factory=list)
    texts: list[tuple[str, str]] = field(default_factory=list)
    grounding: list[object] = field(default_factory=list)

    @property
    def called_tool_names(self) -> list[str]:
        return [name for name, _ in self.function_calls]


class Lab:
    """1つの app_name のもとでセッションを作り分けられる実行環境。"""

    def __init__(
        self,
        app_name: str,
        memory_service: BaseMemoryService | None = None,
    ) -> None:
        self.app_name = app_name
        self.session_service = InMemorySessionService()
        self.memory_service = memory_service

    async def create_session(
        self, user_id: str, session_id: str, state: dict | None = None
    ) -> Session:
        return await self.session_service.create_session(
            app_name=self.app_name,
            user_id=user_id,
            session_id=session_id,
            state=state or {},
        )

    async def get_session(self, user_id: str, session_id: str) -> Session:
        return await self.session_service.get_session(
            app_name=self.app_name, user_id=user_id, session_id=session_id
        )

    async def send(
        self,
        agent: BaseAgent,
        user_id: str,
        session_id: str,
        prompt: str,
        verbose: bool = True,
        app: App | None = None,
    ) -> TurnLog:
        """1ターン送信し、イベントを観察して TurnLog に畳み込む。

        `app` に `google.adk.apps.App` を渡すと、`agent` の代わりにその App で
        Runner を組む（Plugin を使う場合に指定する）。App の `name` は
        `self.app_name` と一致させておくこと（セッションの引き当てに使われる）。
        """
        if app is not None:
            runner = Runner(
                app=app,
                session_service=self.session_service,
                memory_service=self.memory_service,
            )
        else:
            runner = Runner(
                agent=agent,
                app_name=self.app_name,
                session_service=self.session_service,
                memory_service=self.memory_service,
            )
        message = types.Content(role="user", parts=[types.Part(text=prompt)])
        log = TurnLog()

        if verbose:
            print(f"── [user] {prompt}")
        async for event in runner.run_async(
            user_id=user_id, session_id=session_id, new_message=message
        ):
            author = getattr(event, "author", "?")
            if getattr(event, "grounding_metadata", None):
                log.grounding.append(event.grounding_metadata)
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call:
                        fc = part.function_call
                        log.function_calls.append((fc.name, dict(fc.args or {})))
                        if verbose:
                            print(f"   ↳ [{author}] call {fc.name}({dict(fc.args or {})})")
                    if part.function_response:
                        fr = part.function_response
                        log.function_responses.append((fr.name, fr.response))
                        if verbose:
                            print(f"   ↳ [{author}] resp {fr.name} -> {fr.response}")
                    if part.text and part.text.strip():
                        log.texts.append((author, part.text.strip()))
                        if verbose:
                            print(f"── [{author}] {part.text.strip()}")
            if event.is_final_response() and event.content and event.content.parts:
                log.final_text = _text_of(event.content)
        return log


def section(title: str) -> None:
    print(f"\n########## {title} ##########")
