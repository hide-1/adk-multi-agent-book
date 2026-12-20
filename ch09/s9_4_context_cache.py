"""第9章 9.4節『スケーリングとコスト最適化』

ContextCacheConfig の設定を比較し、モデル応答のキャッシュ読み取りトークンを調べる。
設定時の警告を模擬経路で確認する。キーありでは同じ長い指示を使う複数ターンの読み取り数を表示する。

リポジトリのルートで `python -m ch09.s9_4_context_cache --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import logging
import sys
import warnings

from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from pydantic import ValidationError

from ch09._helpdesk import Q_SHINSEI, Lab, build_helpdesk, has_api_key, section
from ch09.s9_2_structured_log import ObservabilityPlugin
from common.harness import DEFAULT_MODEL

RUNNER_LOGGER = "google_adk.google.adk.runners"
TRANSFER_WARNING = "Every transfer swaps the system instruction"


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def make_runner(app_name: str, cfg: ContextCacheConfig | None, plugins=()) -> tuple[Runner, list[str]]:
    """Runner を組み、その間に runners ロガーへ出た WARNING を返す。"""
    cap = _Capture()
    logger = logging.getLogger(RUNNER_LOGGER)
    logger.addHandler(cap)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            app = App(name=app_name, root_agent=build_helpdesk(), context_cache_config=cfg, plugins=list(plugins))
        runner = Runner(app=app, session_service=InMemorySessionService())
    finally:
        logger.removeHandler(cap)
    return runner, cap.messages


# ---------------------------------------------------------------- offline
def offline() -> None:
    section("(a) ContextCacheConfig のフィールド")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cfg = ContextCacheConfig(min_tokens=2048, ttl_seconds=600, cache_intervals=5)
    print(cfg, " ttl_string =", cfg.ttl_string)
    print("生成時の warnings:", [f"{w.category.__name__}: {w.message}" for w in caught])
    assert (cfg.cache_intervals, cfg.ttl_seconds, cfg.min_tokens, cfg.create_http_options) == (5, 600, 2048, None)
    assert set(ContextCacheConfig.model_fields) == {"cache_intervals", "ttl_seconds", "min_tokens", "create_http_options"}
    defaults = ContextCacheConfig()
    assert (defaults.cache_intervals, defaults.ttl_seconds, defaults.min_tokens) == (10, 1800, 0)
    try:
        ContextCacheConfig(cache_interval=5)  # 綴り違い
        raise AssertionError("extra=forbid が効いていない")
    except ValidationError as e:
        print("綴り違いは ValidationError:", str(e).splitlines()[0])

    section("(b)(c) App.context_cache_config の有無と Runner 生成時の警告（logging 側）")
    runner_none, msgs_none = make_runner("helpdesk_app_nocache", None)
    runner_cfg, msgs_cfg = make_runner("helpdesk_app", cfg)
    _, msgs_none_again = make_runner("helpdesk_app_nocache", None)
    print("config 無し:", [m[:90] for m in msgs_none])
    print("config 有り:", msgs_cfg)
    print("同じ app_name でもう一度（config 無し）:", msgs_none_again)
    assert runner_none.context_cache_config is None and runner_cfg.context_cache_config is cfg
    assert len(msgs_none) == 1 and TRANSFER_WARNING in msgs_none[0]
    assert msgs_cfg == [] and msgs_none_again == []  # app_name ごとに1回だけ

    section("(d) 非推奨のワークフロークラスは warnings 側（構築のたびに出る）")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        build_helpdesk()
    cats = sorted({str(w.message).split(" is deprecated")[0] for w in caught if w.category is DeprecationWarning})
    print("DeprecationWarning を出したクラス:", cats)
    assert cats == ["LoopAgent", "ParallelAgent", "SequentialAgent"]
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def online() -> None:
    from google.adk.agents import LlmAgent
    # 同じ長い system instruction を各ターンで送る。実トークン数は model 行で確認する。
    prefix = "\n".join(f"社内規程 {i}: リモート勤務には所属長の承認が必要です。申請は社内ポータルから行います。" for i in range(500))
    agent = LlmAgent(name="cache_probe", model=DEFAULT_MODEL, instruction=prefix + "\n質問に短く答えてください。")
    plugin = ObservabilityPlugin(sink=lambda _line: None)
    cfg = ContextCacheConfig(min_tokens=2048, ttl_seconds=600, cache_intervals=5)
    app = App(name="ch09_cache_long", root_agent=agent, context_cache_config=cfg, plugins=[plugin])
    lab = Lab(app_name=app.name)
    await lab.create_session("employee", "s-cache-long")
    for turn in (1, 2, 3):
        await lab.send(agent, "employee", "s-cache-long", "リモート勤務の申請先は？", verbose=False, app=app)
        recs = [r for r in plugin.records if r["event"] == "model"]
        print(f"turn {turn}: input={sum(r['input_tokens'] or 0 for r in recs)} cache_read={sum(r['cache_read_tokens'] or 0 for r in recs)}")
        plugin.records.clear()



if __name__ == "__main__":
    if "--offline" in sys.argv or not has_api_key():
        offline()
    else:
        asyncio.run(online())
