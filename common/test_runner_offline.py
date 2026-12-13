"""第4章 4.2節『ADKのコア概念』

固定応答で最終テキストの組み立てを確認する（Off）。
実行例: python -m pytest common/test_runner_offline.py
"""
import pytest
from google.adk.agents import BaseAgent
from google.adk.apps import App
from google.adk.events import Event
from google.genai import types

from common.runner import Lab


class FixedAgent(BaseAgent):
    async def _run_async_impl(self, ctx):
        yield Event(
            author=self.name,
            content=types.Content(role="model", parts=[
                types.Part(text="A"),
                types.Part(text="非表示", thought=True),
                types.Part(text="B"),
            ]),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("use_app", [False, True])
async def test_final_text(use_app):
    agent = FixedAgent(name="fixed")
    app = App(name="example", root_agent=agent) if use_app else None
    runner = Lab("example")
    await runner.create_session("u", "s")
    log = await runner.send(agent, "u", "s", "テスト", verbose=False, app=app)
    assert log.final_text == "AB"
