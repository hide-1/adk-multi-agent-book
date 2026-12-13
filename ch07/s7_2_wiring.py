"""第7章 7.2節『単体テスト・統合テスト・E2Eテスト』

最小構成のヘルプデスクで委譲先の順序と反復上限を確認します。
実行: python -m pytest ch07/s7_2_wiring.py
前提: Off
"""

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent


def build_helpdesk() -> LlmAgent:
    """本書のヘルプデスクの一次受付を組み立てる。"""
    shinsei_flow = SequentialAgent(
        name="shinsei_flow",
        sub_agents=[
            LlmAgent(name="shinsei_extractor", output_key="shinsei_summary"),
            LlmAgent(name="shinsei_checker", output_key="shinsei_rules"),
            LlmAgent(name="shinsei_writer"),
        ],
    )
    it_troubleshoot = LoopAgent(
        name="it_troubleshoot",
        sub_agents=[
            LlmAgent(name="it_diagnoser", output_key="it_diagnosis"),
            LlmAgent(name="it_checker", output_key="it_gap"),
        ],
        max_iterations=3,
    )
    fukugou_flow = SequentialAgent(
        name="fukugou_flow",
        sub_agents=[
            ParallelAgent(
                name="fukugou_fanout",
                sub_agents=[
                    LlmAgent(name="faq_lookup", output_key="fukugou_faq"),
                    LlmAgent(name="rules_lookup", output_key="fukugou_rules"),
                    LlmAgent(name="tickets_lookup", output_key="fukugou_tickets"),
                ],
            ),
            LlmAgent(name="fukugou_merger"),
        ],
    )
    faq_agent = LlmAgent(name="faq_agent")
    return LlmAgent(
        name="helpdesk_agent",
        sub_agents=[shinsei_flow, it_troubleshoot, fukugou_flow, faq_agent],
    )


def test_helpdesk_wiring_is_fixed():
    helpdesk = build_helpdesk()
    assert [agent.name for agent in helpdesk.sub_agents] == [
        "shinsei_flow",
        "it_troubleshoot",
        "fukugou_flow",
        "faq_agent",
    ]
    assert helpdesk.sub_agents[0].sub_agents[1].output_key == "shinsei_rules"
    assert helpdesk.sub_agents[1].max_iterations == 3
