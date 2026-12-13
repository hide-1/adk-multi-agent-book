"""第2章 2.7節「Hierarchical Task Decompositionパターン」

章立てを考える親が AgentTool で子に執筆を依頼し、結果を統合します。

実行（リポジトリルート）
    python -m ch02.s2_7_hierarchical
前提 Key（GOOGLE_API_KEY を設定）
"""
from google.adk.agents import LlmAgent
from google.adk.tools.agent_tool import AgentTool

from common.harness import DEFAULT_MODEL, run_agent

# リーフ: 与えられた章タイトルを調べて草稿を返す子
section_researcher = LlmAgent(
    name="SectionResearcher",
    model=DEFAULT_MODEL,
    description="与えられた章タイトルを調査し、その節の短い草稿を返す。",
    instruction="渡された章タイトルについて、事実に基づく200字程度の草稿を書け。",
)

# ルート: 章立てを設計し、子を道具として呼び、統合するマスター
report_writer = LlmAgent(
    name="ReportWriter",
    model=DEFAULT_MODEL,
    instruction=(
        "市場調査レポートの章立て（3章程度）を設計せよ。"
        "各章について SectionResearcher ツールを呼んで草稿を集め、"
        "最後に1本のレポートに統合して出力せよ。"
    ),
    tools=[AgentTool(agent=section_researcher)],  # 子を道具として使う
)

root_agent = report_writer

if __name__ == "__main__":
    final = run_agent(
        root_agent,
        prompt="生成AIエージェント市場について調査レポートを作ってほしい。",
        app_name="ch02_hierarchical",
    )
    print("=== FINAL ===")
    print(final)
