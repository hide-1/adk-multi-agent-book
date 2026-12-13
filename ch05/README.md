# 第5章 ADKによるマルチエージェント構築

| 節 | ファイル |
| --- | --- |
| 5.1 Sub-agent / Delegation / RoutingAgent | [s5_1_delegation.py](s5_1_delegation.py) |
| 5.2 SequentialAgent / ParallelAgent / LoopAgent | [s5_2_workflow.py](s5_2_workflow.py) |
| 5.3 状態管理とコンテキスト伝搬の実装 | [s5_3_state.py](s5_3_state.py) |
| 5.4 エラーハンドリングとフォールバック | [s5_4_error.py](s5_4_error.py) |
| 5.5 【ハンズオン】社内ヘルプデスクエージェント | [s5_5_helpdesk.py](s5_5_helpdesk.py) |

Python 3.12 で、リポジトリルートから `python -m pip install -r requirements.txt` を実行します。
ルートの `.env` またはシェル環境に `GOOGLE_API_KEY` を設定してください（Key）。

```bash
python -m ch05.s5_1_delegation
python -m ch05.s5_5_helpdesk
```

- 5.4 の再試行例で本文の `router` に対応するエージェント名は `router2` です。
- 5.5 の `helpdesk_agent` は本文の初版で、第9章でもこの構成を使います。`make_helpdesk_v2()` は分類指示の改善例を試すために、別のエージェントツリーを組み立てます。
- 5.5 の FAQ 検索は第4章のサンプルを利用します。応答文や委譲先はモデルの判断で変わるため、ツール呼び出しや状態も合わせて確認してください。
