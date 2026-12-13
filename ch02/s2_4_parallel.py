"""第2章 2.4節「Parallelパターン」

顧客フィードバックを4つの観点から並列に分析し、結果を統合します。

実行（リポジトリルート）
    python -m ch02.s2_4_parallel
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent

from common.harness import DEFAULT_MODEL, run_agent

# 4観点。各自ユニークな output_key に書く（並列でも競合しない）
sentiment = LlmAgent(
    name="Sentiment", model=DEFAULT_MODEL,
    instruction="入力フィードバックの感情を positive/negative/neutral で判定せよ。",
    output_key="sentiment",
)
keywords = LlmAgent(
    name="Keywords", model=DEFAULT_MODEL,
    instruction="入力フィードバックから重要キーワードを3つ抽出せよ。",
    output_key="keywords",
)
urgency = LlmAgent(
    name="Urgency", model=DEFAULT_MODEL,
    instruction="入力フィードバックの緊急度を高/中/低で判定せよ。",
    output_key="urgency",
)
category = LlmAgent(
    name="Category", model=DEFAULT_MODEL,
    instruction="入力フィードバックを不具合/要望/質問/その他に分類せよ。",
    output_key="category",
)

# 4観点を同時に流すファンアウト
fanout = ParallelAgent(
    name="FeedbackFanout",
    sub_agents=[sentiment, keywords, urgency, category],
)

# 集約役: 4観点をまとめて1行のレポートにする
aggregator = LlmAgent(
    name="Aggregator", model=DEFAULT_MODEL,
    instruction=(
        "次の分析結果を1つのレポートに統合せよ。"
        "感情={sentiment} / キーワード={keywords} / 緊急度={urgency} / 分類={category}"
    ),
    output_key="report",
)

feedback_analysis = SequentialAgent(
    name="FeedbackAnalysis",
    sub_agents=[fanout, aggregator],
)

root_agent = feedback_analysis

if __name__ == "__main__":
    sample = "アプリが起動直後に毎回落ちて全く使えません。至急直してほしい。"
    final = run_agent(root_agent, prompt=sample, app_name="ch02_parallel")
    print("=== FINAL ===")
    print(final)
