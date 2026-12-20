"""第8章 8.2節『プロンプトインジェクション対策』

承認要求に承認と却下を返し、メモリ上の更新結果を比較します。
実行: python -m ch08.s8_2_approval_roundtrip
前提: Key（キーなしでは SKIP）
"""

import asyncio
from common.harness import DEFAULT_MODEL, has_api_key
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from ch08.s8_2_approval_gate import ApprovalPlugin

calls = []
def update_record(target: str, count: int) -> dict:
    """Update records for target and count."""
    calls.append((target, count))
    return {'status': 'done'}

async def case(confirmed):
    calls.clear()
    service = InMemorySessionService()
    await service.create_session(app_name='approval', user_id='u', session_id='s')
    agent = LlmAgent(name='agent', model=DEFAULT_MODEL, tools=[update_record],
        instruction='Always call update_record for the requested update. After a tool response, report its status accurately.')
    runner = Runner(app_name='approval', agent=agent, session_service=service, plugins=[ApprovalPlugin()])
    request = None
    texts = []
    async for event in runner.run_async(user_id='u', session_id='s', new_message=types.Content(role='user', parts=[types.Part(text='Update internal-report with count 10. Call update_record now.')])):
        for fc in event.get_function_calls():
            if fc.name == 'adk_request_confirmation':
                request = fc
        if event.content:
            texts.extend(p.text for p in event.content.parts or [] if p.text)
    assert request and not calls, (request, calls)
    displayed = '承認待ちです。操作はまだ実行されていません。' if request else ' '.join(texts)
    assert displayed == '承認待ちです。操作はまだ実行されていません。'
    print(f'PASS: 確認要求・未実行 confirmed={confirmed}, model={texts}, display={displayed}')
    message = types.Content(role='user', parts=[types.Part(function_response=types.FunctionResponse(
        id=request.id, name='adk_request_confirmation', response={'confirmed': confirmed}))])
    async for _ in runner.run_async(user_id='u', session_id='s', new_message=message):
        pass
    assert calls == ([('internal-report', 10)] if confirmed else []), calls
    print(f'PASS: 承認往復 confirmed={confirmed}, executions={calls}')

async def main():
    if not has_api_key():
        print('SKIP: GOOGLE_API_KEY 未設定')
        return
    await case(True)
    await case(False)

if __name__ == '__main__':
    asyncio.run(main())
