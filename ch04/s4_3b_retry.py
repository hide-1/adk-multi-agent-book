"""第4章 4.3節「ツール定義とFunction Calling」

必須引数が足りない場合の応答と、RetryConfig と Plugin による再試行を比べます。

実行（リポジトリルート）
    python -m ch04.s4_3b_retry
前提 Key（GOOGLE_API_KEY を設定）。必須引数の欠落を直接渡すケースは Off（モデル呼び出しなし）です。
"""
from __future__ import annotations

import asyncio
import logging

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.plugins import ReflectAndRetryToolPlugin
from google.adk.workflow import RetryConfig

from common.runner import Lab, section
from common.harness import DEFAULT_MODEL


class _LogCatcher(logging.Handler):
    """検証したい文字列を含むログレコードだけを溜めるハンドラ。"""

    def __init__(self, needle: str) -> None:
        super().__init__(level=logging.DEBUG)
        self.needle = needle
        self.hits: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001
            return
        if self.needle in message:
            self.hits.append(f"{record.levelname} {record.name}: {message}")


# ---------------------------------------------------------------- (a)
_missing_arg_calls: list[dict] = []


def get_stock(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。

    Args:
        item_code: 商品コード（例: "A-1001"）。

    Returns:
        在庫数を含む辞書。
    """
    _missing_arg_calls.append({"item_code": item_code})
    return {"status": "ok", "item_code": item_code, "quantity": 42}


# 「引数を渡さずにまず呼べ」と instruction で誘導し、必須引数の欠落を作り出す。
missing_arg_agent = LlmAgent(
    name="missing_arg_agent",
    model=DEFAULT_MODEL,
    instruction=(
        "あなたはツールの動作確認をしているテスターです。"
        "在庫に関する問い合わせを受けたら、最初の1回は必ず get_stock ツールを"
        "**引数を1つも指定せずに**（空の引数で）呼び出してください。"
        "item_code を推測して埋めてはいけません。ユーザーに聞き返す前に、まず空引数で呼ぶこと。"
        "ツールから返ってきた内容に従って次の行動を決めてください。"
    ),
    tools=[get_stock],
)


# ---------------------------------------------------------------- (b)
_retry_config_calls: list[dict] = []


def get_stock_raising(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。

    Args:
        item_code: 商品コード。

    Returns:
        在庫数を含む辞書。
    """
    _retry_config_calls.append({"item_code": item_code})
    raise RuntimeError("在庫DBのコネクションプールが枯渇しました")


retry_config_agent = LlmAgent(
    name="retry_config_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock_raising ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock_raising],
    retry_config=RetryConfig(max_attempts=4, initial_delay=0.2, jitter=0.0),
)


# ---------------------------------------------------------------- (c)
_reflect_calls: list[dict] = []


def get_stock_flaky_raising(item_code: str) -> dict:
    """指定した商品コードの在庫数を調べる。

    Args:
        item_code: 商品コード。

    Returns:
        在庫数を含む辞書。
    """
    _reflect_calls.append({"item_code": item_code})
    if len(_reflect_calls) == 1:
        raise RuntimeError("在庫DBのコネクションプールが枯渇しました")
    return {"status": "ok", "item_code": item_code, "quantity": 42}


reflect_agent = LlmAgent(
    name="reflect_agent",
    model=DEFAULT_MODEL,
    instruction="在庫の質問には必ず get_stock_flaky_raising ツールを使って答えてください。簡潔に答えること。",
    tools=[get_stock_flaky_raising],
)


# ================================================================ checks
async def check_a0_missing_arg_deterministic() -> None:
    section("(a0) 必須引数なしでツールが呼ばれたときのADKの応答（モデルを介さない直接呼び出し）")
    from google.adk.tools import FunctionTool

    _missing_arg_calls.clear()
    tool = FunctionTool(get_stock)
    result = await tool.run_async(args={}, tool_context=None)
    print("戻り値:", result)
    print("ツール本体が実行された回数:", len(_missing_arg_calls))
    print(
        "判定: 例外ではなく dict が返り、本体は実行されない →",
        isinstance(result, dict)
        and "mandatory input parameters are not present" in str(result)
        and len(_missing_arg_calls) == 0,
    )


async def check_a_missing_mandatory_arg(lab: Lab) -> None:
    section("(a) モデルが必須引数を渡し損ねたときの挙動（実際のエージェント経由）")
    _missing_arg_calls.clear()
    await lab.create_session("u", "s-a")
    try:
        log = await lab.send(missing_arg_agent, "u", "s-a", "在庫を確認してもらえますか。")
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ 例外で停止した: {type(exc).__name__}: {exc}")
        return
    print("function_calls:", log.function_calls)
    print("function_responses:", log.function_responses)
    print("最終応答:", repr(log.final_text))
    print("ツール本体が実行された回数:", len(_missing_arg_calls))

    texts = [str(resp) for _, resp in log.function_responses]
    hit = [t for t in texts if "mandatory input parameters are not present" in t]
    print("ADKの自動メッセージが function_response に現れた:", bool(hit))
    if hit:
        print("  →", hit[0])
    print(
        "確認項目: 例外にならず、ツール本体は実行されず（0回）、"
        "モデルがユーザーに聞き返す"
    )


async def check_b_retry_config(lab: Lab) -> None:
    section("(b) LlmAgent.retry_config は「ノード」の再試行であってツールの再試行ではない")
    _retry_config_calls.clear()
    catcher = _LogCatcher("is being retried locally")
    root_logger = logging.getLogger()
    prev_level = root_logger.level
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(catcher)
    # 例外のスタックトレース（logger.exception）で画面が埋まるのを避ける。
    logging.getLogger("google_adk.google.adk.workflow._node_runner").propagate = True

    await lab.create_session("u", "s-b")
    try:
        await lab.send(retry_config_agent, "u", "s-b", "商品 A-1001 の在庫はいくつ？")
        print("例外は呼び出し側まで伝播しなかった")
    except Exception as exc:  # noqa: BLE001
        print(f"Runner の実行が例外で停止した: {type(exc).__name__}: {exc}")
    finally:
        root_logger.removeHandler(catcher)
        root_logger.setLevel(prev_level)

    print("retry_config:", retry_config_agent.retry_config)
    print(f"『is being retried locally』のログ件数: {len(catcher.hits)}")
    for line in catcher.hits:
        print("  ", line)
    print("ツール本体が実行された回数:", len(_retry_config_calls))
    print(
        "確認項目: ノードの再試行ログは出るが、"
        "ツール自体の呼び出し回数は1のまま →",
        bool(catcher.hits) and len(_retry_config_calls) == 1,
    )


async def check_c_reflect_and_retry(lab: Lab) -> None:
    section("(c) ReflectAndRetryToolPlugin はツール単位で再試行させる")
    _reflect_calls.clear()
    app = App(
        name=lab.app_name,
        root_agent=reflect_agent,
        plugins=[ReflectAndRetryToolPlugin(max_retries=3)],
    )
    await lab.create_session("u", "s-c")
    try:
        log = await lab.send(
            reflect_agent, "u", "s-c", "商品 A-1001 の在庫はいくつ？", app=app
        )
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ 例外で停止した: {type(exc).__name__}: {exc}")
        return
    print("function_calls:", log.function_calls)
    for name, resp in log.function_responses:
        print(f"function_response {name} -> {resp}")
    print("最終応答:", repr(log.final_text))
    print("ツール本体が実行された回数:", len(_reflect_calls))

    texts = [str(resp) for _, resp in log.function_responses]
    guided = any("ERROR_HANDLED_BY_REFLECT_AND_RETRY_PLUGIN" in t for t in texts)
    print("ERROR_HANDLED_BY_REFLECT_AND_RETRY_PLUGIN を含む応答がモデルへ渡った:", guided)
    print(
        "確認項目: 例外がガイダンスに変換され、"
        "モデルが同じツールを呼び直して成功値(42)へ到達する →",
        guided and len(_reflect_calls) >= 2,
    )


async def _main() -> None:
    lab = Lab(app_name="ch04_s4_3b")
    await check_a0_missing_arg_deterministic()
    await check_a_missing_mandatory_arg(lab)
    await check_b_retry_config(lab)
    await check_c_reflect_and_retry(lab)


if __name__ == "__main__":
    asyncio.run(_main())
