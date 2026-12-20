"""第4章 4.3節「ツール定義とFunction Calling」

在庫照会ツールの定義と呼び出しを観察し、エラー辞書と例外の扱いを比べます。

実行（リポジトリルート）
    python -m ch04.s4_3_function_tool
前提 Key（GOOGLE_API_KEY を設定）。ツール宣言の確認は Off（モデル呼び出しなし）です。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import BaseTool, FunctionTool, ToolContext

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL


# ---------------------------------------------------------------- (a)(b)
def get_stock(item_code: str, warehouse: str = "tokyo") -> dict:
    """指定した商品コードの在庫数を倉庫別に調べる。

    Args:
        item_code: 商品コード（例: "A-1001"）。
        warehouse: 倉庫名。"tokyo" または "osaka"。省略時は "tokyo"。

    Returns:
        在庫数を含む辞書。
    """
    table = {("A-1001", "tokyo"): 42, ("A-1001", "osaka"): 7}
    return {
        "status": "ok",
        "item_code": item_code,
        "warehouse": warehouse,
        "quantity": table.get((item_code, warehouse), 0),
    }


stock_agent = LlmAgent(
    name="stock_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock],
)


# ---------------------------------------------------------------- (c)
def get_stock_erroring(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。

    Args:
        item_code: 商品コード。

    Returns:
        在庫数、またはエラー情報を含む辞書。
    """
    return {
        "status": "error",
        "error_message": "在庫データベースに接続できませんでした（タイムアウト）。",
    }


error_dict_agent = LlmAgent(
    name="error_dict_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock_erroring ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock_erroring],
)


# ---------------------------------------------------------------- (d)
def get_stock_raising(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。

    Args:
        item_code: 商品コード。

    Returns:
        在庫数を含む辞書。
    """
    raise RuntimeError("在庫DBのコネクションプールが枯渇しました")


raising_agent = LlmAgent(
    name="raising_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock_raising ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock_raising],
)


# ---------------------------------------------------------------- (e)
_flaky_calls: list[dict] = []


def get_stock_flaky(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。一時的な障害が起きることがある。

    Args:
        item_code: 商品コード。

    Returns:
        在庫数、またはエラー情報を含む辞書。エラー時は再試行してよい。
    """
    _flaky_calls.append({"item_code": item_code})
    if len(_flaky_calls) == 1:
        return {
            "status": "error",
            "error_message": "一時的な障害です。同じ引数でもう一度呼び出せば成功する可能性があります。",
            "retryable": True,
        }
    return {"status": "ok", "item_code": item_code, "quantity": 42}


flaky_agent = LlmAgent(
    name="flaky_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "在庫の質問には必ず get_stock_flaky ツールを使って答えてください。"
        "ツールが retryable なエラーを返した場合は、同じ引数でもう一度だけ呼び直してください。"
        "簡潔に答えること。"
    ),
    tools=[get_stock_flaky],
)


# ---------------------------------------------------------------- (f)
def on_tool_error(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext, error: Exception
) -> dict | None:
    """ツールが例外を送出したとき、モデルに読ませる辞書へ変換する。"""
    print(f"   [on_tool_error_callback] tool={tool.name} error={type(error).__name__}: {error}")
    return {
        "status": "error",
        "error_message": f"{tool.name} の実行に失敗しました: {error}",
    }


recovering_agent = LlmAgent(
    name="recovering_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock_raising ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock_raising],
    on_tool_error_callback=on_tool_error,
)


# ================================================================ checks
def check_a_schema() -> None:
    section("(a) 型ヒント + docstring から自動生成されるツールスキーマ")
    # 2.7.0 は既定で JSON Schema 形式の宣言を使う（実験的フラグ）。
    from google.adk.features import FeatureName, is_feature_enabled

    print(
        "JSON_SCHEMA_FOR_FUNC_DECL 有効:",
        is_feature_enabled(FeatureName.JSON_SCHEMA_FOR_FUNC_DECL),
    )
    tool = FunctionTool(get_stock)
    decl = tool._get_declaration()  # noqa: SLF001  検証目的で内部APIを直接覗く
    print("name:", decl.name)
    print("description:", repr(decl.description))
    if decl.parameters_json_schema is not None:
        print(
            "parameters_json_schema:",
            json.dumps(decl.parameters_json_schema, ensure_ascii=False, indent=2),
        )
    else:
        print("parameters:", decl.parameters.model_dump_json(exclude_none=True, indent=2))
    print(
        "判定: 関数名・docstring・引数名・型・必須/省略可の別が、"
        "追加の記述なしにスキーマへ写っていること"
    )
    print(
        "⚠️ 観察: docstring の Args: 節に書いた引数ごとの説明は、"
        "JSON Schema 側の各プロパティの description には展開されない"
        "（docstring 全文が関数レベルの description に入るため情報自体は失われない）。"
    )


async def check_b_round_trip(lab: Lab) -> None:
    section("(b) Function Calling の往復")
    await lab.create_session("u", "s-b")
    log = await lab.send(stock_agent, "u", "s-b", "商品 A-1001 の大阪倉庫の在庫はいくつ？")
    print("function_calls:", log.function_calls)
    print("function_responses:", log.function_responses)
    print("最終応答:", repr(log.final_text))
    print("ツールが1回呼ばれた:", len(log.function_calls) == 1)
    print("省略可能引数 warehouse に 'osaka' が入った:", log.function_calls[0][1].get("warehouse"))
    print("ツールの返り値(7)が最終応答に反映された:", "7" in log.final_text)


async def check_c_error_dict(lab: Lab) -> None:
    section("(c) ツールがエラーを dict で返したときのモデルの挙動")
    await lab.create_session("u", "s-c")
    log = await lab.send(error_dict_agent, "u", "s-c", "商品 A-1001 の在庫はいくつ？")
    print("呼ばれた回数:", len(log.function_calls))
    print("最終応答:", repr(log.final_text))
    print(
        "観察ポイント: 数字を作話せず、エラーである旨をユーザーに伝えているか。"
        "また同じツールを何度も呼び直していないか（呼び出し回数を見る）"
    )


async def check_d_exception(lab: Lab) -> None:
    section("(d) ツールが Python 例外を送出したときの挙動")
    await lab.create_session("u", "s-d")
    try:
        log = await lab.send(raising_agent, "u", "s-d", "商品 A-1001 の在庫はいくつ？")
    except Exception as exc:  # noqa: BLE001  何が飛ぶかを記録するのが目的
        print(f"⚠️ Runner の実行そのものが例外で停止した: {type(exc).__name__}: {exc}")
        print(
            "判定: ADKは素の関数ツールの例外を握りつぶさない。"
            "ツール側で try/except するか on_tool_error_callback を使う必要がある（→ (f)）"
        )
        return
    print("例外は呼び出し側まで伝播しなかった")
    print("function_responses:", log.function_responses)
    print("最終応答:", repr(log.final_text))


async def check_e_retry(lab: Lab) -> None:
    section("(e) 一時的失敗に対するモデルの自発的な再試行")
    _flaky_calls.clear()
    await lab.create_session("u", "s-e")
    log = await lab.send(flaky_agent, "u", "s-e", "商品 A-1001 の在庫はいくつ？")
    print("実際にツールが実行された回数:", len(_flaky_calls))
    print("function_calls:", log.function_calls)
    print("最終応答:", repr(log.final_text))
    print("再試行して成功値(42)に到達できた:", "42" in log.final_text)


async def check_f_on_tool_error(lab: Lab) -> None:
    section("(f) on_tool_error_callback で例外をモデルに渡す")
    await lab.create_session("u", "s-f")
    try:
        log = await lab.send(recovering_agent, "u", "s-f", "商品 A-1001 の在庫はいくつ？")
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ コールバックがあっても例外が伝播した: {type(exc).__name__}: {exc}")
        return
    print("function_responses:", log.function_responses)
    print("最終応答:", repr(log.final_text))
    print(
        "判定: 例外が dict に変換されてモデルに渡り、実行が最後まで進むこと →",
        bool(log.final_text.strip()),
    )


async def _main() -> None:
    check_a_schema()
    lab = Lab(app_name="ch04_s4_3")
    await check_b_round_trip(lab)
    await check_c_error_dict(lab)
    await check_d_exception(lab)
    await check_e_retry(lab)
    await check_f_on_tool_error(lab)


if __name__ == "__main__":
    asyncio.run(_main())
