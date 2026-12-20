"""第8章 8.1節『エージェントの暴走を防ぐ』

予算上限や計測情報の欠落を検出してモデル呼び出しを止めます。
実行: python -m ch08.s8_1_cost_governor
前提: Off
"""

import asyncio

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types

from common.harness import DEFAULT_MODEL

# モデル別単価表（入力・出力、USD/100万トークン）。仮の値
PRICE_PER_1M = {DEFAULT_MODEL: (0.30, 2.50)}


class CostGovernorPlugin(BasePlugin):
    """コスト上限と計測不能時停止（fail-closed）をRunner横断で敷く。"""

    def __init__(self, budget_usd: float):
        super().__init__(name="cost_governor")
        self.budget_usd = budget_usd
        self.spent_usd = 0.0
        self.measurable = True  # 計測が壊れたらFalse
        self._last_model = None

    async def before_model_callback(self, *, callback_context, llm_request):
        self._last_model = llm_request.model
        if llm_request.model not in PRICE_PER_1M:
            # 単価が引けないモデルは実行前に止める。1回分の無計測実行も許さない
            self.measurable = False
            return self._block("単価表に無いモデルのため停止した（fail-closed）")
        if not self.measurable:  # 測れないなら止める
            return self._block("トークン使用量を計測できないため停止した（fail-closed）")
        if self.spent_usd >= self.budget_usd:
            return self._block(f"コスト上限 ${self.budget_usd} に達したため停止した")
        return None  # ガード通過。LLM呼び出しを実行する

    async def after_model_callback(self, *, callback_context, llm_response):
        # ストリーミングでは途中チャンクごとにも呼ばれるため、集約後の1回だけを計上する
        if llm_response.partial:
            return None
        usage = llm_response.usage_metadata
        price = PRICE_PER_1M.get(self._last_model)
        if (usage is None or price is None or usage.prompt_token_count is None
                or usage.candidates_token_count is None):  # 計測不能は停止
            self.measurable = False
            return None
        self.spent_usd += (
            usage.prompt_token_count / 1e6 * price[0]
            + usage.candidates_token_count / 1e6 * price[1]
        )
        return None

    def _block(self, reason: str) -> LlmResponse:
        # LlmResponseを返すとLLM呼び出し自体がスキップされる
        return LlmResponse(content=types.Content(
            role="model", parts=[types.Part(text=f"[CostGovernor] {reason}")]))


# ---- 検証（決定論。API キー不要）----

def _req(model: str) -> LlmRequest:
    return LlmRequest(model=model)


def _res(prompt_tokens=None, output_tokens=None, with_usage=True,
         partial=False) -> LlmResponse:
    usage = None
    if with_usage:
        usage = types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt_tokens, candidates_token_count=output_tokens)
    return LlmResponse(usage_metadata=usage, partial=partial)


async def main() -> None:
    # 1) 予算内は通し、コストが積算される
    gov = CostGovernorPlugin(budget_usd=1.0)
    assert await gov.before_model_callback(
        callback_context=None, llm_request=_req(DEFAULT_MODEL)) is None
    await gov.after_model_callback(
        callback_context=None, llm_response=_res(1_000_000, 100_000))
    assert abs(gov.spent_usd - (0.30 + 0.25)) < 1e-9
    print(f"OK: 予算内は通過し積算される（spent=${gov.spent_usd:.2f}）")

    # 2) 予算超過で以後の呼び出しがブロックされる
    await gov.after_model_callback(
        callback_context=None, llm_response=_res(1_000_000, 100_000))
    blocked = await gov.before_model_callback(
        callback_context=None, llm_request=_req(DEFAULT_MODEL))
    assert isinstance(blocked, LlmResponse)
    assert "コスト上限" in blocked.content.parts[0].text
    print(f"OK: 予算超過でブロック応答（spent=${gov.spent_usd:.2f} > $1.0）")

    # 3) 単価表に無いモデル → 実行前にブロック（無計測の実行を1回も許さない）
    gov2 = CostGovernorPlugin(budget_usd=1.0)
    blocked = await gov2.before_model_callback(
        callback_context=None, llm_request=_req("unknown-model"))
    assert isinstance(blocked, LlmResponse)
    assert "単価表" in blocked.content.parts[0].text
    assert gov2.measurable is False and gov2.spent_usd == 0.0
    # 以後は既知モデルの呼び出しも止まる（同じインスタンスは単価表への追加では復旧しない）
    blocked = await gov2.before_model_callback(
        callback_context=None, llm_request=_req(DEFAULT_MODEL))
    assert isinstance(blocked, LlmResponse)
    assert "計測できない" in blocked.content.parts[0].text
    print("OK: 単価表に無いモデルは実行前に fail-closed")

    # 4) usage_metadata が取れない応答 → 計測不能 → fail-closed
    gov3 = CostGovernorPlugin(budget_usd=1.0)
    await gov3.after_model_callback(
        callback_context=None, llm_response=_res(with_usage=False))
    assert gov3.measurable is False
    print("OK: usage_metadata 欠落で fail-closed")

    # usage があってもトークン数が欠落すれば次回は遮断する
    for inp, out in ((None, 1), (1, None), (None, None)):
        g = CostGovernorPlugin(budget_usd=1.0)
        await g.before_model_callback(callback_context=None, llm_request=_req(DEFAULT_MODEL))
        await g.after_model_callback(callback_context=None, llm_response=_res(inp, out))
        assert not g.measurable
        assert await g.before_model_callback(callback_context=None, llm_request=_req(DEFAULT_MODEL)) is not None
    print("OK: トークン数 None で次回を fail-closed")

    # 5) SSEストリーミング: partial チャンク（usage 有無どちらも）は計上せず、
    #    集約後の1回だけを計上する。誤 fail-closed もしない
    gov4 = CostGovernorPlugin(budget_usd=1.0)
    assert await gov4.before_model_callback(
        callback_context=None, llm_request=_req(DEFAULT_MODEL)) is None
    await gov4.after_model_callback(
        callback_context=None,
        llm_response=_res(1_000_000, 100_000, partial=True))  # usageを持つチャンク
    await gov4.after_model_callback(
        callback_context=None,
        llm_response=_res(with_usage=False, partial=True))    # usage欠落チャンク
    assert gov4.spent_usd == 0.0 and gov4.measurable is True
    await gov4.after_model_callback(
        callback_context=None, llm_response=_res(1_000_000, 100_000))  # 集約後
    assert abs(gov4.spent_usd - (0.30 + 0.25)) < 1e-9
    print(f"OK: partial チャンクは計上せず集約後のみ（spent=${gov4.spent_usd:.2f}）")

    print("=== ALL PASS ===")


if __name__ == "__main__":
    asyncio.run(main())
