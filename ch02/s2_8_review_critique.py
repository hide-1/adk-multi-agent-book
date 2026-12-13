"""第2章 2.8節「Review and Critiqueパターン」

生成役と批評役が、基準を満たすまでコードを改良します。

実行（リポジトリルート）
    python -m ch02.s2_8_review_critique
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent, LoopAgent

from common.harness import DEFAULT_MODEL, run_agent

# 生成役: 要求に対しコードを書く。前回の批評 {critique} があれば反映する
generator = LlmAgent(
    name="Generator",
    model=DEFAULT_MODEL,
    instruction=(
        "要求に従い Python 関数を書け。"
        "直前の批評 {critique} があれば必ず反映して改稿せよ。"
    ),
    output_key="code",
)


def exit_loop(tool_context):
    tool_context.actions.escalate = True  # 基準を満たしたのでループ終了
    return {}


# 評価役: 基準を明文化。満たせば exit_loop、なければ改善点を述べる
critic = LlmAgent(
    name="Critic",
    model=DEFAULT_MODEL,
    instruction=(
        "コード {code} を次の基準でレビューせよ: 入力検証がある/例外処理がある/型ヒントがある。"
        "すべて満たしていれば exit_loop を呼べ。"
        "不足があれば、その不足点だけを簡潔に述べよ（exit_loop は呼ぶな）。"
    ),
    output_key="critique",
    tools=[exit_loop],
)

review_loop = LoopAgent(
    name="ReviewLoop",
    sub_agents=[generator, critic],
    max_iterations=3,  # 品質が頭打ちでも3周で止める
)

root_agent = review_loop

if __name__ == "__main__":
    final = run_agent(
        root_agent,
        prompt="2つの整数を割り算する関数 divide(a, b) を書いてほしい。",
        app_name="ch02_review_critique",
        # 1周目で参照される {critique} を初期化
        state={"critique": ""},
    )
    print("=== FINAL ===")
    print(final)
