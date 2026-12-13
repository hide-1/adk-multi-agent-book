"""第2章 2.3節「Sequentialパターン」

契約書の条項抽出、リスク分類、修正提案を順に実行します。

実行（リポジトリルート）
    python -m ch02.s2_3_sequential
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent, SequentialAgent

from common.harness import DEFAULT_MODEL, run_agent

# 段1: 契約書本文から条項を抽出（入力はユーザーメッセージ＝契約書全文）
extractor = LlmAgent(
    name="ClauseExtractor",
    model=DEFAULT_MODEL,
    instruction="入力された契約書本文から条項を抽出し、条番号・見出し・要点の一覧にせよ。",
    output_key="clauses",
)

# 段2: 抽出済み条項だけを受け取りリスク分類（全文は渡さない）
classifier = LlmAgent(
    name="RiskClassifier",
    model=DEFAULT_MODEL,
    instruction="条項一覧 {clauses} の各項目を高/中/低のリスクに分類し、論点を添えよ。",
    output_key="risks",
)

# 段3: 高・中リスクにだけ修正提案（最終成果物）
commenter = LlmAgent(
    name="CommentWriter",
    model=DEFAULT_MODEL,
    instruction="リスク分類 {risks} のうち高・中リスクの項目に絞って修正提案コメントを書け。",
    output_key="comments",
)

contract_review = SequentialAgent(
    name="ContractReview",
    sub_agents=[extractor, classifier, commenter],
)

root_agent = contract_review

if __name__ == "__main__":
    sample = (
        "第1条 本契約の有効期間は締結日から1年とする。\n"
        "第2条 甲は乙に対し、いかなる場合も損害賠償責任を負わない。\n"
        "第3条 本契約は甲の都合により予告なく解除できる。"
    )
    final = run_agent(root_agent, prompt=sample, app_name="ch02_sequential")
    print("=== FINAL ===")
    print(final)
