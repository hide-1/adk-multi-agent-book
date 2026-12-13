"""第7章 7.2節『単体テスト・統合テスト・E2Eテスト』

入力と期待値の表を使って往復数の見積もりをテストします。
実行: python -m pytest ch07/s7_2_table_driven.py
前提: Off
"""

import pytest

ROUTES = {
    "shinsei_flow": ("sequential", 3),  # 内容抽出 → 規程照会 → 回答生成の3段
    "it_troubleshoot": ("loop", 2),     # 診断 → 十分性判定 × 周回数
    "fukugou_flow": ("sequential", 2),  # 3ソース同時照会 → 統合の2段
    "faq_agent": ("single", 1),         # 単体のLlmAgent
}


def estimate_round_trips(route: str, iterations: int = 1) -> int:
    kind, children = ROUTES[route]
    inner = children * iterations if kind == "loop" else children
    return 1 + inner  # 一次受付からの委譲で+1往復


CASES = [
    ("shinsei_3steps", "shinsei_flow", 1, 4),
    ("it_loop_converged", "it_troubleshoot", 1, 3),
    ("it_loop_hits_max_iterations", "it_troubleshoot", 3, 7),
    ("fukugou_fanout_merge", "fukugou_flow", 1, 3),
    ("faq_fallback", "faq_agent", 1, 2),
]


@pytest.mark.parametrize("name,route,iterations,expected", CASES)
def test_estimate_round_trips(name, route, iterations, expected):
    assert estimate_round_trips(route, iterations) == expected
