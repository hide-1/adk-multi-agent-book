"""第2章 2.6節「Coordinatorパターン」

問い合わせの内容に応じて中央のエージェントから担当へ委譲します。

実行（リポジトリルート）
    python -m ch02.s2_6_coordinator
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent

from common.harness import DEFAULT_MODEL, run_agent

# 専門エージェント。description が Coordinator のルーティング根拠になる
returns_agent = LlmAgent(
    name="ReturnsAgent",
    model=DEFAULT_MODEL,
    description="返品・交換・返金に関する問い合わせに対応する。",
    instruction="返品・交換・返金の問い合わせに、手順を添えて答えよ。",
)
tech_agent = LlmAgent(
    name="TechAgent",
    model=DEFAULT_MODEL,
    description="製品の技術的な不具合・使い方の問い合わせに対応する。",
    instruction="技術的な不具合や使い方の問い合わせに、切り分け手順を添えて答えよ。",
)
billing_agent = LlmAgent(
    name="BillingAgent",
    model=DEFAULT_MODEL,
    description="請求・支払い・料金プランに関する問い合わせに対応する。",
    instruction="請求・支払い・料金の問い合わせに正確に答えよ。",
)

# 中央: 分類して適切な担当へ委譲する（業務知識は持たせない）
coordinator = LlmAgent(
    name="SupportCoordinator",
    model=DEFAULT_MODEL,
    instruction=(
        "顧客の問い合わせ内容を分類し、最も適切な担当エージェントへ委譲せよ。"
        "返品・交換なら ReturnsAgent、技術的問題なら TechAgent、"
        "請求・支払いなら BillingAgent。判断がつかなければ理由を尋ねよ。"
    ),
    sub_agents=[returns_agent, tech_agent, billing_agent],
)

root_agent = coordinator

if __name__ == "__main__":
    sample = "先週買った掃除機が届いたのですが、色が違うので交換したいです。"
    final = run_agent(root_agent, prompt=sample, app_name="ch02_coordinator")
    print("=== FINAL ===")
    print(final)
