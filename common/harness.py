"""ルートの設定を読み、エージェントを新規セッションで1ターン実行する。"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(_REPO_ROOT / ".env")

# 新しい変数を優先し、旧名での明示指定も受け付ける。
os.environ.setdefault(
    "GOOGLE_GENAI_USE_ENTERPRISE",
    os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "false"),
)

from google.adk.agents import BaseAgent  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402



def _env_model(names: tuple[str, ...], default: str) -> str:
    """names を先頭から順に見て、空白だけでない最初の値を返す。なければ default。"""
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return default


# 全章のモデルはここ 1 か所で決まる。差し替えは .env（または環境変数）で行う。
# GEMINI_MODEL → 旧名 LAB_MODEL → 既定、の順に採用する。
DEFAULT_MODEL = _env_model(("GEMINI_MODEL", "LAB_MODEL"), "gemini-3.6-flash")
# 分類・抽出・照会など軽量な役割用（第9章 9.4 のモデル振り分けで使う）。
LIGHT_MODEL = _env_model(("GEMINI_LIGHT_MODEL",), "gemini-3.5-flash-lite")



def has_api_key() -> bool:
    """Google AI Studio の API キーが設定されているかを返す。"""
    return bool(os.environ.get("GOOGLE_API_KEY", "").strip())


def _text_of(content) -> str:
    """thought パートを除く全テキストパートを連結する（multi-part 応答対応）。"""
    return "".join(
        part.text
        for part in content.parts
        if part.text and not getattr(part, "thought", False)
    )


async def _run(
    agent: BaseAgent, prompt: str, app_name: str, state: dict | None
) -> str:
    session_service = InMemorySessionService()
    user_id, session_id = "lab-user", "lab-session"
    await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
        state=state or {},  # instruction の {key} 参照を初期化するため
    )
    runner = Runner(agent=agent, app_name=app_name, session_service=session_service)
    message = types.Content(role="user", parts=[types.Part(text=prompt)])

    final_text = ""
    async for event in runner.run_async(
        user_id=user_id, session_id=session_id, new_message=message
    ):
        author = getattr(event, "author", "?")
        if event.content and event.content.parts:
            text = _text_of(event.content)
            if text.strip():
                print(f"── [{author}]\n{text.strip()}\n")
        if event.is_final_response() and event.content and event.content.parts:
            final_text = _text_of(event.content)
    return final_text


def run_agent(
    agent: BaseAgent,
    prompt: str,
    app_name: str = "lab",
    state: dict | None = None,
) -> str:
    """エージェントを1プロンプト分実行し、最終応答テキストを返す。

    state: セッション初期状態。instruction が {key} を参照する場合、
           1周目で未定義にならないよう初期値を入れておく。
    """
    return asyncio.run(_run(agent, prompt, app_name, state))
