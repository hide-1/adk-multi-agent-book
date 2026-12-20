"""第9章 9.4節『スケーリングとコスト最適化』

全役割で同じモデルを使う構成と、役割別にモデルを振り分ける構成を比較する。
模擬トークン数から仮単価で試算する。キーありでは実際の委譲先・トークン数を比較する。

リポジトリのルートで `python -m ch09.s9_4_model_routing --offline` を実行する。
前提は Off（キー不要・通信なし）。 Key（Gemini API）で試す場合は GOOGLE_API_KEY を設定し、--offline を外す。
"""
from __future__ import annotations

import asyncio
import sys

from google.adk.apps import App

from ch09._helpdesk import DEFAULT_MODEL, LIGHT_MODEL, LLM_AGENT_NAMES, Q_FUKUGOU, Q_SHINSEI, Lab, build_helpdesk, has_api_key, model_table, section
from ch09.s9_3_shadow_compare import RunResult, ShadowRecorderPlugin

# 標準側は common.harness の DEFAULT_MODEL（GEMINI_MODEL）、軽量側は LIGHT_MODEL（GEMINI_LIGHT_MODEL）に連動する。
# 2 つに同じ ID を指定しても動くよう、単価と試算は ID でなく「heavy / light」の区分で引く。
HEAVY_MODEL = DEFAULT_MODEL

HEAVY, LIGHT = "heavy", "light"
TIER_MODEL = {HEAVY: HEAVY_MODEL, LIGHT: LIGHT_MODEL}

# 役割 → 軽量／高性能。分類・抽出・照会（キーワード抽出＋ツール呼び出し）は軽量、判定・診断・合成は高性能。
ROLE_OF = {
    "helpdesk_agent": ("分類", LIGHT),
    "shinsei_extractor": ("抽出", LIGHT),
    "shinsei_checker": ("規程照会の判定", HEAVY),
    "shinsei_writer": ("合成", HEAVY),
    "it_diagnoser": ("診断", HEAVY),
    "it_checker": ("十分性判定", HEAVY),
    "faq_lookup": ("照会", LIGHT),
    "rules_lookup": ("照会", LIGHT),
    "tickets_lookup": ("照会", LIGHT),
    "fukugou_merger": ("合成", HEAVY),
    "faq_agent": ("汎用回答", HEAVY),
}
TIER_OF = {name: tier for name, (_, tier) in ROLE_OF.items()}
ROUTING = {name: TIER_MODEL[tier] for name, tier in TIER_OF.items()}
ALL_HEAVY = {name: HEAVY for name in TIER_OF}  # A: 全役割を標準モデルにした構成

# 第1章5節の仮置き単価（円 / 100万トークン）。軽量側は同表どおり高性能の 1/5 で、実勢価格ではない。
PRICE_PER_1M = {HEAVY: {"input": 1000, "output": 5000}, LIGHT: {"input": 200, "output": 1000}}


def estimate_cost(tokens_by_agent: dict[str, dict[str, int]], tiers: dict[str, str]) -> float:
    """tiers: エージェント名 → "heavy" / "light"。"""
    yen = 0.0
    for agent, t in tokens_by_agent.items():
        price = PRICE_PER_1M[tiers[agent]]
        yen += t["input"] / 1e6 * price["input"] + t["output"] / 1e6 * price["output"]
    return round(yen, 4)


# ---------------------------------------------------------------- offline
def offline() -> None:
    section("(a) 役割別の model 割り当て")
    a, b = build_helpdesk(), build_helpdesk(ROUTING)
    ta, tb = model_table(a), model_table(b)
    for name in LLM_AGENT_NAMES:
        print(f"  {name:18s} {ROLE_OF[name][0]:8s} A={ta[name]:22s} B={tb[name]}")
    assert set(ta) == set(LLM_AGENT_NAMES) and all(m == HEAVY_MODEL for m in ta.values())
    assert tb == ROUTING
    light = [n for n, t in TIER_OF.items() if t == LIGHT and tb[n] == LIGHT_MODEL]
    print("軽量に振った役割:", light)
    assert sorted(light) == sorted(["helpdesk_agent", "shinsei_extractor", "faq_lookup", "rules_lookup", "tickets_lookup"])
    assert set(tb.values()) == {HEAVY_MODEL, LIGHT_MODEL}  # 同一 ID なら集合は 1 要素になる

    section("(b) 仮置き単価でのコスト算術")
    tokens = {"helpdesk_agent": {"input": 600, "output": 20}, "faq_lookup": {"input": 300, "output": 40},
              "rules_lookup": {"input": 300, "output": 40}, "tickets_lookup": {"input": 300, "output": 40},
              "fukugou_merger": {"input": 500, "output": 150}}
    cost_a, cost_b = estimate_cost(tokens, ALL_HEAVY), estimate_cost(tokens, TIER_OF)
    print(f"同じトークン量で A={cost_a} 円 / B={cost_b} 円")
    # A: (2000/1e6*1000) + (290/1e6*5000) = 2.0 + 1.45 = 3.45
    # B: 軽量分 1500 in / 140 out → 0.3 + 0.14, 高性能分 500 in / 150 out → 0.5 + 0.75
    assert cost_a == 3.45 and round(cost_b, 2) == 1.69, (cost_a, cost_b)
    print("\n=== OFFLINE PASS ===")


# ---------------------------------------------------------------- online
async def run(config: str, models: dict[str, str] | None, question: str, sid: str) -> RunResult:
    res = RunResult(config=config)
    agent = build_helpdesk(models)
    app = App(name=f"ch09_s9_4_route_{config}", root_agent=agent, plugins=[ShadowRecorderPlugin(res, shadow=False)])
    lab = Lab(app_name=app.name)
    await lab.create_session("employee", sid)
    log = await lab.send(agent, "employee", sid, question, verbose=False, app=app)
    res.final_text = log.final_text
    return res


async def online() -> None:
    for label, q in (("複合質問", Q_FUKUGOU), ("申請可否", Q_SHINSEI)):
        section(f"(c) {label}: A（全役割が標準モデル）vs B（役割別）")
        ra = await run("A", None, q, f"s-a-{label}")
        rb = await run("B", ROUTING, q, f"s-b-{label}")
        for r, tiers in ((ra, ALL_HEAVY), (rb, TIER_OF)):
            print(f"  {r.config}: 委譲先={r.transfers} 総トークン={r.total_tokens} 仮置きコスト={estimate_cost(r.tokens_by_agent, tiers)}円")
            print(f"     エージェント別: {r.tokens_by_agent}")
            print(f"     最終応答: {r.final_text[:80]!r}")


if __name__ == "__main__":
    if "--offline" in sys.argv or not has_api_key():
        offline()
    else:
        asyncio.run(online())
