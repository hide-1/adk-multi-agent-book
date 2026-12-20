"""第9章 9.1〜9.4節のサンプルで使うヘルプデスク構成。

第5章の定義から新しいエージェント木を組み直し、モデル割り当てやツールを差し替えられるようにする。
使用例は `python -m ch09.s9_1_env_switch --offline`。前提は Off（キー不要・通信なし）。
"""
from __future__ import annotations

from typing import Callable

from google.adk.agents import BaseAgent, LlmAgent, LoopAgent, ParallelAgent, SequentialAgent

from ch05 import s5_5_helpdesk as s55
from common.harness import DEFAULT_MODEL, LIGHT_MODEL, has_api_key  # noqa: F401
from common.runner import Lab, TurnLog, section  # noqa: F401

# 第5章のヘルプデスクと同じ問い合わせ例。
Q_SHINSEI = "来月から週4日リモートワークにしたいのですが、申請できますか。"
Q_IT = "社外からVPNに接続しようとすると error 619 が出て困っています。"
Q_FUKUGOU = "来月の海外出張中、現地からリモートワーク扱いで働けますか。貸与PCを持って行ってよいかも知りたいです。"

# 構成内の LlmAgent 名（ツリー順）。model の割り当て表はこの名前をキーにする。
LLM_AGENT_NAMES = [
    "helpdesk_agent",
    "shinsei_extractor", "shinsei_checker", "shinsei_writer",
    "it_diagnoser", "it_checker",
    "faq_lookup", "rules_lookup", "tickets_lookup", "fukugou_merger",
    "faq_agent",
]


def _leaf(src: LlmAgent, models: dict[str, str], tool_wrapper) -> LlmAgent:
    """s5_5 の LlmAgent を親なしで複製し、model と tools だけ差し替える。"""
    update: dict = {"parent_agent": None, "model": models.get(src.name, models.get("*", DEFAULT_MODEL))}
    if tool_wrapper is not None and src.tools:
        update["tools"] = [tool_wrapper(t) for t in src.tools]
    return src.model_copy(update=update, deep=True)


def build_helpdesk(
    models: dict[str, str] | None = None,
    *,
    root_name: str = "helpdesk_agent",
    instruction: str | None = None,
    tool_wrapper: Callable[[Callable], Callable] | None = None,
) -> LlmAgent:
    """s5_5 と同じ4担当構成のヘルプデスクを新しく組む。

    models: エージェント名 → モデル文字列。"*" が既定。未指定は common.harness の DEFAULT_MODEL。
    instruction: 一次受付の分類基準を差し替える（既定は s5_5 の HELPDESK_INSTRUCTION）。
    tool_wrapper: 各 LlmAgent の tools を包む関数（シャドー運用のスタブ化などに使う）。
    """
    m = dict(models or {})
    shinsei = SequentialAgent(
        name="shinsei_flow",
        description=s55.shinsei_flow.description,
        sub_agents=[_leaf(a, m, tool_wrapper) for a in (s55.shinsei_extractor, s55.shinsei_checker, s55.shinsei_writer)],
    )
    it = LoopAgent(
        name="it_troubleshoot",
        description=s55.it_troubleshoot.description,
        sub_agents=[_leaf(a, m, tool_wrapper) for a in (s55.it_diagnoser, s55.it_checker)],
        max_iterations=s55.it_troubleshoot.max_iterations,
    )
    fanout = ParallelAgent(
        name="fukugou_fanout",
        description=s55.fukugou_fanout.description,
        sub_agents=[_leaf(a, m, tool_wrapper) for a in s55.fukugou_fanout.sub_agents],
    )
    fukugou = SequentialAgent(
        name="fukugou_flow",
        description=s55.fukugou_flow.description,
        sub_agents=[fanout, _leaf(s55.fukugou_merger, m, tool_wrapper)],
    )
    faq = _leaf(s55.faq_agent, m, tool_wrapper)
    return LlmAgent(
        name=root_name,
        model=m.get(root_name, m.get("helpdesk_agent", m.get("*", DEFAULT_MODEL))),
        description=s55.helpdesk_agent.description,
        instruction=instruction or s55.HELPDESK_INSTRUCTION,
        sub_agents=[shinsei, it, fukugou, faq],
    )


def _tool_name(t) -> str:
    return getattr(t, "name", None) or getattr(t, "__name__", repr(t))


def describe_tree(agent: BaseAgent, depth: int = 0) -> list[dict]:
    """構成を「名前・クラス・model・tools・子・max_iterations」の行に平坦化する（差分比較用）。"""
    row = {
        "depth": depth,
        "name": agent.name,
        "class": type(agent).__name__,
        "model": agent.model if isinstance(agent, LlmAgent) else None,
        "tools": [_tool_name(t) for t in agent.tools] if isinstance(agent, LlmAgent) else [],
        "sub_agents": [a.name for a in agent.sub_agents],
        "max_iterations": getattr(agent, "max_iterations", None),
    }
    rows = [row]
    for sub in agent.sub_agents:
        rows.extend(describe_tree(sub, depth + 1))
    return rows


def model_table(agent: BaseAgent) -> dict[str, str]:
    """LlmAgent 名 → model の対応表。"""
    return {r["name"]: r["model"] for r in describe_tree(agent) if r["model"] is not None}


def iter_llm_agents(agent: BaseAgent):
    if isinstance(agent, LlmAgent):
        yield agent
    for sub in agent.sub_agents:
        yield from iter_llm_agents(sub)
