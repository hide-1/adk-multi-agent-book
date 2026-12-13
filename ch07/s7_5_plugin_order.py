"""第7章 7.5節『トレースを起点にデバッグする』

エラーの記録と回復を行う Plugin の登録順を比較します。
実行: python -m pytest ch07/s7_5_plugin_order.py
前提: Off
"""

from collections.abc import AsyncGenerator
from typing import Any, Optional

import pytest
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.events import Event
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins import BasePlugin, ReflectAndRetryToolPlugin
from google.adk.runners import InMemoryRunner
from google.genai import types


def test_base_plugin_error_callback_names():
    """エラー系コールバックの正確なメソッド名一覧（4つ）。"""
    error_callbacks = [n for n in dir(BasePlugin) if "error" in n]
    assert sorted(error_callbacks) == [
        "on_agent_error_callback",
        "on_model_error_callback",
        "on_run_error_callback",
        "on_tool_error_callback",
    ]


class ToolCallingModel(BaseLlm):
    """1回目にツール呼び出し、2回目に最終テキストを返す台本モデル。"""

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        has_tool_result = any(
            part.function_response is not None
            for content in llm_request.contents
            for part in (content.parts or [])
        )
        if not has_tool_result:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                name="broken_tool", args={}
                            )
                        )
                    ],
                )
            )
        else:
            yield LlmResponse(
                content=types.Content(
                    role="model", parts=[types.Part(text="done")]
                )
            )


def broken_tool() -> dict:
    """常に失敗するツール（on_tool_error_callback 発火用）。"""
    raise RuntimeError("boom")


class RecordingPlugin(BasePlugin):
    """呼ばれたコールバックを共有ログに記録するダミー Plugin。"""

    def __init__(self, name: str, log: list[str], recover: bool = False):
        super().__init__(name=name)
        self._log = log
        self._recover = recover

    async def before_run_callback(self, *, invocation_context) -> Optional[types.Content]:
        self._log.append(f"{self.name}:before_run")
        return None

    async def before_tool_callback(
        self, *, tool, tool_args, tool_context
    ) -> Optional[dict]:
        self._log.append(f"{self.name}:before_tool")
        return None

    async def on_tool_error_callback(
        self, *, tool, tool_args, tool_context, error: Exception
    ) -> Optional[dict[str, Any]]:
        self._log.append(f"{self.name}:on_tool_error")
        if self._recover:
            return {"recovered_by": self.name, "error": str(error)}
        return None


class RawErrorRecorder(RecordingPlugin):
    """本文7.5.1の観測用 Plugin。生の例外を記録だけして None を返し、後続へ渡す。"""

    def __init__(self, log: list[str]):
        super().__init__(name="raw_error_recorder", log=log, recover=False)
        self.raw_errors: list[Exception] = []

    async def on_tool_error_callback(
        self, *, tool, tool_args, tool_context, error: Exception
    ) -> Optional[dict[str, Any]]:
        self.raw_errors.append(error)
        return await super().on_tool_error_callback(
            tool=tool, tool_args=tool_args, tool_context=tool_context, error=error
        )


def _make_app(name: str, plugins: list[BasePlugin]) -> App:
    return App(
        name=name,
        root_agent=LlmAgent(
            name="agent_under_test",
            model=ToolCallingModel(model="scripted"),
            tools=[broken_tool],
        ),
        plugins=plugins,
    )


async def _run(app: App) -> list[Event]:
    runner = InMemoryRunner(app=app)
    session = await runner.session_service.create_session(
        app_name=app.name, user_id="u1"
    )
    events: list[Event] = []
    async for event in runner.run_async(
        user_id="u1",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text="go")]),
    ):
        events.append(event)
    return events


@pytest.mark.asyncio
async def test_recorder_first_sees_error_then_passes_to_recoverer():
    """本文の「先に見て、記録して、渡す」: 観測が先頭なら生のエラーを見たうえで回復系へ渡る。"""
    log: list[str] = []
    recorder = RawErrorRecorder(log)
    app = _make_app(
        "plugin_order_app",
        plugins=[recorder, RecordingPlugin("recoverer", log, recover=True)],
    )
    await _run(app)

    # 登録リスト順（raw_error_recorder → recoverer）で呼ばれる
    assert log.index("raw_error_recorder:before_run") < log.index("recoverer:before_run")
    assert log.index("raw_error_recorder:before_tool") < log.index("recoverer:before_tool")
    # 観測は None を返すので、後続の回復系まで順に届く
    assert log.index("raw_error_recorder:on_tool_error") < log.index("recoverer:on_tool_error")
    assert isinstance(recorder.raw_errors[0], RuntimeError)


@pytest.mark.asyncio
async def test_recorder_behind_recoverer_never_sees_error():
    """アンチパターン: 回復系が先頭だと早期脱出し、観測の on_tool_error は呼ばれない。"""
    log: list[str] = []
    recorder = RawErrorRecorder(log)
    app = _make_app(
        "plugin_order_app2",
        plugins=[RecordingPlugin("recoverer", log, recover=True), recorder],
    )
    await _run(app)

    assert "recoverer:on_tool_error" in log
    assert "raw_error_recorder:on_tool_error" not in log
    assert recorder.raw_errors == []


@pytest.mark.asyncio
async def test_reflect_and_retry_plugin_converts_error_after_recorder():
    """本文のコード断片と同じ並び。実クラスが例外を再試行指示のツール応答へ変換する。"""
    log: list[str] = []
    recorder = RawErrorRecorder(log)
    app = _make_app(
        "plugin_order_app3",
        plugins=[recorder, ReflectAndRetryToolPlugin(max_retries=2)],
    )
    events = await _run(app)  # 例外は外へ出ず、run は正常終了する

    # 先頭の観測が生の例外を捕捉している
    assert "raw_error_recorder:on_tool_error" in log
    assert isinstance(recorder.raw_errors[0], RuntimeError)

    # イベント列上の function_response は再試行指示のツール応答に置き換わっている
    responses = [
        part.function_response.response
        for event in events
        for part in (event.content.parts if event.content else [])
        if part.function_response is not None
    ]
    assert len(responses) == 1
    resp = responses[0]
    assert resp["error_type"] == "RuntimeError"
    assert resp["error_details"] == "boom"  # 型とメッセージは残るがトレースバックは無い
    assert resp["retry_count"] == 1
    assert "Do not repeat the exact same call" in resp["reflection_guidance"]

    # モデルは変換後の応答を受け取り、最終テキストまで到達する
    final_texts = [
        part.text
        for event in events
        for part in (event.content.parts if event.content else [])
        if part.text
    ]
    assert final_texts == ["done"]
