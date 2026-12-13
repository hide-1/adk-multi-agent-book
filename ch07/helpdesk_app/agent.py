"""第7章 7.1節『ADK evalで揺れる出力を判定する』

固定応答で規程の検索と最終回答を再現する評価用エージェントです。
実行: python -m pytest ch07/s7_1_adk_eval_cli.py
前提: Off
"""

from collections.abc import AsyncGenerator

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

RULE_DB: list[dict] = [
    {
        "id": "RULE-010",
        "title": "リモートワーク規程",
        "body": "リモートワークは週3日を上限とする。上限を超える勤務は部門長の特認と人事部への届け出が必要。",
        "keywords": ["リモートワーク", "テレワーク", "在宅"],
    },
]


def lookup_rules(query: str) -> dict:
    """社内規程を検索する。キーワードが一致した規程の条文を返す。

    Args:
        query: 検索キーワード。文章ではなく単語で指定するとヒットしやすい。
    """
    hits = [
        {"id": r["id"], "title": r["title"], "body": r["body"]}
        for r in RULE_DB
        if any(kw in query for kw in r["keywords"])
    ]
    if not hits:
        return {"hits": [], "note": "一致する規程はありません。別の言い方のキーワードで再検索できます。"}
    return {"hits": hits}


class ScriptedModel(BaseLlm):
    """事前に決めたツール呼び出しと最終応答を順に返すテスト用モデル。

    1 回目の呼び出し（履歴に function_response が無い）では lookup_rules の
    呼び出しを、2 回目（ツール実行結果＝RULE-010 が返ってきた後）では
    最終応答テキストを返す二段の台本。
    """

    final_text: str = "規程（RULE-010）では週3日を上限としています。そのため、現状では承認できません。"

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
                                name="lookup_rules",
                                args={"query": "リモートワーク 週4日"},
                            )
                        )
                    ],
                )
            )
        else:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=self.final_text)],
                )
            )


root_agent = LlmAgent(
    name="helpdesk_agent",
    model=ScriptedModel(model="scripted"),
    instruction="ヘルプデスクの一次受付として、規程を照会して申請可否を回答する。",
    tools=[lookup_rules],
)
