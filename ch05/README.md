# 第5章 ADKによるマルチエージェント構築

サブエージェントへの委譲、ワークフローエージェント、状態管理、エラー処理を経て、社内ヘルプデスクエージェントを組み立てます。

| 節 | ファイル |
| --- | --- |
| 5.1 Sub-agent / Delegation / RoutingAgent | [s5_1_delegation.py](s5_1_delegation.py) |
| 5.2 SequentialAgent / ParallelAgent / LoopAgent | [s5_2_workflow.py](s5_2_workflow.py) |
| 5.3 状態管理とコンテキスト伝搬の実装 | [s5_3_state.py](s5_3_state.py) |
| 5.4 エラーハンドリングとフォールバック | [s5_4_error.py](s5_4_error.py) |
| 5.5 【ハンズオン】社内ヘルプデスクエージェント | [s5_5_helpdesk.py](s5_5_helpdesk.py) |

## 準備と実行

リポジトリ直下で依存パッケージ（`requirements.txt`）を導入し、リポジトリ直下の `.env` またはシェル環境に `GOOGLE_API_KEY` を設定して実行します（前提: **Key**）。既定モデルは `gemini-3.6-flash` で、`.env` の `GEMINI_MODEL` で全章まとめて変更できます。

```bash
python -m ch05.s5_1_delegation
python -m ch05.s5_5_helpdesk
```

ADK 2.7.0 では `SequentialAgent`・`ParallelAgent`・`LoopAgent` を使う例で `DeprecationWarning` が出ることがありますが、動作に影響はありません。

## 本文との対応・補足

- **5.4 のエージェント名と障害・タイムアウト例**: `s5_4_error.py` の再試行シナリオで本文の `router` にあたるエージェント名は、同ファイル内の別シナリオと区別するため `router2` としています。同じファイルには、並列 3 ソースのうち 1 本が失敗しても欠損を明示して統合する部分障害の例と、`asyncio.wait_for` で実行全体に 3 秒の上限を張り中断時点の `state` を標準出力で確認できるタイムアウト例も収録しています。
- **5.5 の初版と改良版**: `helpdesk_agent` は本文の初版構成で、第9章のサンプルでもそのまま再利用します。分類指示を改善した構成は `make_helpdesk_v2()` で試せます。
- **第4章との連携**: 5.5 の FAQ 検索は第4章のサンプルを利用しています。応答文や委譲先はモデルの判断で変わることがあるため、標準出力に表示されるツール呼び出しや `state` の変化もあわせて確認してみてください。
