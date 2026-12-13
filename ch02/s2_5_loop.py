"""第2章 2.5節「Loopパターン」

仮説の更新を繰り返し、十分性の判定または周回上限で終了します。

実行（リポジトリルート）
    python -m ch02.s2_5_loop
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent, LoopAgent

from common.harness import DEFAULT_MODEL, run_agent

# 情報を集める検索役。結果を state["findings"] に残す
searcher = LlmAgent(
    name="Searcher",
    model=DEFAULT_MODEL,
    instruction="仮説 {hypothesis} を検証する情報を集め、要点を箇条書きでまとめよ。",
    output_key="findings",
)

# 集まった情報で仮説を書き直す更新役
refiner = LlmAgent(
    name="Refiner",
    model=DEFAULT_MODEL,
    instruction="調査結果 {findings} をもとに仮説 {hypothesis} を1文に更新せよ。",
    output_key="hypothesis",
)


# 十分ならループを抜けるためのツール
def exit_loop(tool_context):
    tool_context.actions.escalate = True  # ループ終了のシグナル
    return {}


# 「もう答えを出せるか」を判定する役
checker = LlmAgent(
    name="SufficiencyChecker",
    model=DEFAULT_MODEL,
    instruction=(
        "調査結果 {findings} が問いに答えるのに十分なら exit_loop を呼べ。"
        "不足していれば何も呼ばず、次の反復に回せ。"
    ),
    tools=[exit_loop],
)

research_loop = LoopAgent(
    name="ResearchLoop",
    sub_agents=[searcher, refiner, checker],
    max_iterations=5,  # 収束しなくても5周で必ず止める安全弁
)

root_agent = research_loop

if __name__ == "__main__":
    final = run_agent(
        root_agent,
        prompt="この仮説を検証してほしい。",
        app_name="ch02_loop",
        # instruction が参照する {hypothesis} を初期化しておく
        state={"hypothesis": "リモートワークは開発チームの生産性を上げる"},
    )
    print("=== FINAL ===")
    print(final)
