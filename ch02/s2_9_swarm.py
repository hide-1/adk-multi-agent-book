"""第2章 2.9節「Swarmパターン」

3人の専門家が互いの評価を参照して見直し、合意判定役が収束を確認します。

実行（リポジトリルート）
    python -m ch02.s2_9_swarm
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent

from common.harness import DEFAULT_MODEL, run_agent

# 3観点の専門家。各自ユニークな output_key に書き、他者の前回評価を参照する
market = LlmAgent(
    name="MarketExpert",
    model=DEFAULT_MODEL,
    instruction="製品コンセプトの市場性を短く評価せよ。他観点の前回評価 {tech_eval} {profit_eval} も踏まえよ。",
    output_key="market_eval",
)
tech = LlmAgent(
    name="TechExpert",
    model=DEFAULT_MODEL,
    instruction="製品コンセプトの技術実現性を短く評価せよ。{market_eval} {profit_eval} を踏まえよ。",
    output_key="tech_eval",
)
profit = LlmAgent(
    name="ProfitExpert",
    model=DEFAULT_MODEL,
    instruction="製品コンセプトの収益性を短く評価せよ。{market_eval} {tech_eval} を踏まえよ。",
    output_key="profit_eval",
)

# 1ラウンド = 3人が同時に再評価（各自が別の output_key に書くので競合しない）
one_round = ParallelAgent(name="EvalRound", sub_agents=[market, tech, profit])


def exit_loop(tool_context):
    tool_context.actions.escalate = True
    return {}


# 3観点が収束したらループを抜ける合意判定役
consensus = LlmAgent(
    name="ConsensusChecker",
    model=DEFAULT_MODEL,
    instruction=(
        "評価 {market_eval} / {tech_eval} / {profit_eval} が概ね一致し収束していれば "
        "exit_loop を呼べ。まだ食い違うなら何も呼ぶな。"
    ),
    tools=[exit_loop],
)

swarm = LoopAgent(
    name="EvaluationSwarm",
    sub_agents=[one_round, consensus],
    max_iterations=4,  # 収束しなくても4ラウンドで打ち切る
)

root_agent = swarm

if __name__ == "__main__":
    final = run_agent(
        root_agent,
        prompt="新製品コンセプト『AIが家計を自動最適化するアプリ』を多角評価してほしい。",
        app_name="ch02_swarm",
        # 1周目で参照される他観点の評価を空で初期化
        state={"market_eval": "", "tech_eval": "", "profit_eval": ""},
    )
    print("=== FINAL ===")
    print(final)
