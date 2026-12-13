"""第8章 8.4節『入出力フィルタリングと監査ログ』

先行する Plugin の戻り値で後続の処理が止まることを確認します。
実行: python -m ch08.s8_4_plugin_order
前提: Off
"""

import asyncio
from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

seen = []

def sample_tool(value: int) -> dict:
    """Return a value."""
    return {'value': value}

class FakeModel(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        if 'first_tool' in seen:
            yield LlmResponse(content=types.Content(role='model', parts=[types.Part(text='done')]))
        else:
            yield LlmResponse(content=types.Content(role='model', parts=[
                types.Part(function_call=types.FunctionCall(name='sample_tool', args={'value': 3}))]))

class First(BasePlugin):
    def __init__(self, where):
        super().__init__(name='first')
        self.where = where
    async def before_model_callback(self, *, callback_context, llm_request):
        seen.append('first_model')
        if self.where == 'model':
            return LlmResponse(content=types.Content(role='model', parts=[types.Part(text='blocked')]))
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        seen.append('first_tool')
        return {'status': 'blocked'}

class Second(BasePlugin):
    def __init__(self):
        super().__init__(name='second')
    async def before_model_callback(self, *, callback_context, llm_request):
        seen.append('second_model')
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        seen.append('second_tool')

async def run(where):
    seen.clear()
    service = InMemorySessionService()
    await service.create_session(app_name='order', user_id='u', session_id='s')
    agent = LlmAgent(name='agent', model=FakeModel(model='fake'), tools=[sample_tool])
    runner = Runner(app_name='order', agent=agent, session_service=service, plugins=[First(where), Second()])
    async for event in runner.run_async(user_id='u', session_id='s', new_message=types.Content(role='user', parts=[types.Part(text='go')])):
        pass
    if where == 'model':
        assert seen == ['first_model'], seen
    else:
        assert seen[:3] == ['first_model', 'second_model', 'first_tool'] and 'second_tool' not in seen, seen
    print(f'PASS: {where} 順序 {seen}')

async def main():
    await run('model')
    await run('tool')

if __name__ == '__main__':
    asyncio.run(main())
