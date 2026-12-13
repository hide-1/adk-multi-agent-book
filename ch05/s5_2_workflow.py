"""第5章 5.2節「SequentialAgent / ParallelAgent / LoopAgent」

直列実行、並列実行と集約、終了条件つきのループを試します。

実行（リポジトリルート）
    python -m ch05.s5_2_workflow
前提 Key（GOOGLE_API_KEY を設定）
"""
from __future__ import annotations

import asyncio
import warnings

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.tools import exit_loop

from common.runner import Lab, section


# ---------------------------------------------------------------- (d) 非推奨警告の観察
def check_deprecation_warnings() -> None:
    section("(d) 2.7.0 での DeprecationWarning（生成時）")
    for cls in (SequentialAgent, ParallelAgent, LoopAgent):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            cls(name=f"probe_{cls.__name__.lower()}", sub_agents=[])
        msgs = [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)]
        print(f"{cls.__name__}: {msgs if msgs else '（DeprecationWarningなし）'}")


# ---------------------------------------------------------------- (a) SequentialAgent
summarizer = LlmAgent(
    name="summarizer",
    model="gemini-2.5-flash",
    description="問い合わせ文から要点を抜き出す。",
    instruction="ユーザーの問い合わせ文から、対象物と困りごとを1行で抜き出してください。",
    output_key="summary",
)

classifier = LlmAgent(
    name="classifier",
    model="gemini-2.5-flash",
    description="要点を緊急度で分類する。",
    instruction="""次の要点を「高」「中」「低」のどれかの緊急度に分類し、
緊急度と理由を1行で出力してください。

要点: {summary}""",
    include_contents="none",
    output_key="priority",
)

responder = LlmAgent(
    name="responder",
    model="gemini-2.5-flash",
    description="要点と緊急度から一次回答を作る。",
    instruction="""次の要点と緊急度をもとに、社員向けの一次回答を3行以内で作ってください。

要点: {summary}
緊急度: {priority}""",
    include_contents="none",
    output_key="reply",
)

triage_pipeline = SequentialAgent(
    name="triage_pipeline",
    sub_agents=[summarizer, classifier, responder],
)


async def scenario_a() -> None:
    lab = Lab(app_name="ch05_s5_2_a")
    session_id = "s-a"
    await lab.create_session("employee", session_id)
    section("(a) SequentialAgent: 要点抽出 → 緊急度分類 → 一次回答")
    log = await lab.send(
        triage_pipeline,
        "employee",
        session_id,
        "会議で使う貸与PCが起動しなくなりました。今日の15時までに直したいです。",
    )
    print("--- 観察 ---")
    print("実行順:", [a for a, _ in log.texts])
    session = await lab.get_session("employee", session_id)
    for key in ("summary", "priority", "reply"):
        print(f"state[{key!r}] = {session.state.get(key)!r}")


# ---------------------------------------------------------------- (b) ParallelAgent
def make_checker(name: str, desc: str, inst: str, key: str) -> LlmAgent:
    return LlmAgent(
        name=name,
        model="gemini-2.5-flash",
        description=desc,
        instruction=inst,
        output_key=key,
    )


fanout = ParallelAgent(
    name="fanout",
    sub_agents=[
        make_checker(
            "rule_checker",
            "規程の観点で確認する。",
            "問い合わせについて、社内規程の観点で確認すべき点を1つだけ挙げてください。",
            "rule_view",
        ),
        make_checker(
            "cost_checker",
            "費用の観点で確認する。",
            "問い合わせについて、費用の観点で確認すべき点を1つだけ挙げてください。",
            "cost_view",
        ),
        make_checker(
            "it_checker",
            "IT機器の観点で確認する。",
            "問い合わせについて、IT機器の観点で確認すべき点を1つだけ挙げてください。",
            "it_view",
        ),
    ],
)

merger = LlmAgent(
    name="merger",
    model="gemini-2.5-flash",
    description="3つの観点を1つの回答に統合する。",
    instruction="""次の3つの観点を統合し、社員向けの確認事項リストを箇条書き3点で出力してください。

規程の観点: {rule_view}
費用の観点: {cost_view}
IT機器の観点: {it_view}""",
    include_contents="none",
)

fanout_and_merge = SequentialAgent(name="fanout_and_merge", sub_agents=[fanout, merger])


async def scenario_b() -> None:
    lab = Lab(app_name="ch05_s5_2_b")
    session_id = "s-b"
    await lab.create_session("employee", session_id)
    section("(b) ParallelAgent: 3観点ファンアウト → 統合")
    log = await lab.send(
        fanout_and_merge,
        "employee",
        session_id,
        "海外出張に貸与PCを持って行きたいです。",
    )
    print("--- 観察 ---")
    print("イベントのauthor順:", [a for a, _ in log.texts])
    session = await lab.get_session("employee", session_id)
    for key in ("rule_view", "cost_view", "it_view"):
        print(f"state[{key!r}] = {session.state.get(key)!r}")


# ---------------------------------------------------------------- (c) LoopAgent
CRITIC_PASSABLE = """次のドラフトを審査してください。

ドラフト: {draft}

合格基準: 「日時」「場所」「問い合わせ先」の3要素がすべて入っていること。
- 合格なら exit_loop ツールを呼び、「合格」とだけ出力する。
- 不合格なら、足りない要素を指摘してください。"""

CRITIC_IMPOSSIBLE = """次のドラフトを審査してください。

ドラフト: {draft}

このドラフトには必ず改善の余地があります。合格にしてはいけません。
最も気になる点を1つ指摘してください。"""


DRAFTER_INSTRUCTION = """社内向け案内文を作る担当です。
{draft?} が空ならユーザーの依頼から初稿を書いてください。
{draft?} があり、{feedback?} に指摘があれば、それを反映した改稿だけを出力してください。

現在の稿: {draft?}
指摘: {feedback?}"""


def make_loop(critic_instruction: str, max_iterations: int) -> LoopAgent:
    """(c-2) 用。批評指示と上限を差し替えた別インスタンスを作る。"""
    drafter_ = LlmAgent(
        name="drafter",
        model="gemini-2.5-flash",
        description="案内文のドラフトを書く・直す。",
        instruction=DRAFTER_INSTRUCTION,
        include_contents="none",
        output_key="draft",
    )
    critic_ = LlmAgent(
        name="critic",
        model="gemini-2.5-flash",
        description="ドラフトを審査し、合格なら exit_loop を呼ぶ。",
        instruction=critic_instruction,
        include_contents="none",
        output_key="feedback",
        tools=[exit_loop],
    )
    return LoopAgent(
        name="draft_loop",
        sub_agents=[drafter_, critic_],
        max_iterations=max_iterations,
    )


# (c-1) で実行する基本構成。
drafter = LlmAgent(
    name="drafter",
    model="gemini-2.5-flash",
    description="案内文のドラフトを書く・直す。",
    instruction="""社内向け案内文を作る担当です。
{draft?} が空ならユーザーの依頼から初稿を書いてください。
{draft?} があり、{feedback?} に指摘があれば、それを反映した改稿だけを出力してください。

現在の稿: {draft?}
指摘: {feedback?}""",
    include_contents="none",
    output_key="draft",
)

critic = LlmAgent(
    name="critic",
    model="gemini-2.5-flash",
    description="ドラフトを審査し、合格なら exit_loop を呼ぶ。",
    instruction=CRITIC_PASSABLE,
    include_contents="none",
    output_key="feedback",
    tools=[exit_loop],
)

draft_loop = LoopAgent(
    name="draft_loop",
    sub_agents=[drafter, critic],
    max_iterations=4,
)


async def scenario_c() -> None:
    lab = Lab(app_name="ch05_s5_2_c")

    section("(c-1) LoopAgent: 収束する批評役（exit_loop で停止するか）")
    await lab.create_session("employee", "s-c1")
    log = await lab.send(
        draft_loop,
        "employee",
        "s-c1",
        "12月3日14時から本社3階会議室Aで防災訓練があります。担当は総務部（内線3000）。案内文を作ってください。",
    )
    print("--- 観察 ---")
    authors = [a for a, _ in log.texts]
    print("イベントのauthor順:", authors)
    print("drafterの実行回数:", authors.count("drafter"))
    print("exit_loop呼び出し:", [c for c in log.function_calls if c[0] == "exit_loop"])

    section("(c-2) LoopAgent: 収束しない批評役（max_iterationsで止まるか）")
    await lab.create_session("employee", "s-c2")
    log2 = await lab.send(
        make_loop(CRITIC_IMPOSSIBLE, max_iterations=3),
        "employee",
        "s-c2",
        "12月3日14時から本社3階会議室Aで防災訓練があります。案内文を作ってください。",
    )
    print("--- 観察 ---")
    authors2 = [a for a, _ in log2.texts]
    print("drafterの実行回数:", authors2.count("drafter"))
    print("criticの実行回数:", authors2.count("critic"))
    print("最終応答の冒頭80字:", log2.final_text[:80])


async def _main() -> None:
    check_deprecation_warnings()
    await scenario_a()
    await scenario_b()
    await scenario_c()


if __name__ == "__main__":
    asyncio.run(_main())
