# マルチエージェントシステム ― ADKで実践するAIチームの構築と運用

技術評論社刊『マルチエージェントシステム ― ADKで実践するAIチームの構築と運用』の読者向けサンプルです。[書籍サポートページ](https://gihyo.jp/book/2027/978-4-297-16099-9/support)

## 動作環境

Python 3.12 を推奨します。動作確認と CI には Python 3.12 と `google-adk==2.7.0` を使います。Python 3.10 は ADK のメタデータ上の下限で、このサンプルでは未検証です。`requirements-dev.txt` の固定版には Python 3.11 以上が必要です。

## クイックスタート

サポートページから配布リポジトリを開き、コピーしたクローン URL を `REPOSITORY_URL` に設定します。以下は Bash を使う例です。

```bash
git clone "$REPOSITORY_URL" adk-book-samples
cd adk-book-samples
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

テストも動かす場合は `python -m pip install -r requirements-dev.txt` を実行します。
`.env` の `GOOGLE_API_KEY` に Google AI Studio の API キーを設定し、次を実行します。

```bash
python -m ch02.s2_3_sequential
```

すべてのコマンドはリポジトリ直下から実行します。Python が `common` と `chNN` を見つけ、評価 CLI も表に示したルート相対パスからデータを読み込めます。

## サンプル一覧

**Off** はキー不要、**Key** は Gemini API キー、**Srch** は Google Search の実行、**GH** は GitHub トークンとテスト用リポジトリが前提です。Off のテストにはループバックを使うものがあります。第1章・第3章など、配布用コードがない章は収録していません。

| 章 | 節 | ファイル | 前提 |
| --- | --- | --- | --- |
| [第2章](ch02/README.md) | 2.3 Sequential | [s2_3_sequential.py](ch02/s2_3_sequential.py) | Key |
| 第2章 | 2.4 Parallel | [s2_4_parallel.py](ch02/s2_4_parallel.py) | Key |
| 第2章 | 2.5 Loop | [s2_5_loop.py](ch02/s2_5_loop.py) | Key |
| 第2章 | 2.6 Coordinator | [s2_6_coordinator.py](ch02/s2_6_coordinator.py) | Key |
| 第2章 | 2.7 Hierarchical Task Decomposition | [s2_7_hierarchical.py](ch02/s2_7_hierarchical.py) | Key |
| 第2章 | 2.8 Review and Critique | [s2_8_review_critique.py](ch02/s2_8_review_critique.py) | Key |
| 第2章 | 2.9 Swarm | [s2_9_swarm.py](ch02/s2_9_swarm.py) | Key |
| [第4章](ch04/README.md) | 4.1 環境構築 | [ADK CLI 手順](ch04/README.md) | Key |
| 第4章 | 4.2 コア概念と状態スコープ | [s4_2_core_concepts.py](ch04/s4_2_core_concepts.py)、[s4_2c_state_prefixes.py](ch04/s4_2c_state_prefixes.py) | Key |
| 第4章 | 4.2.4 Memory | [s4_2b_memory.py](ch04/s4_2b_memory.py) | Key |
| 第4章 | 4.3 Function Calling と再試行 | [s4_3_function_tool.py](ch04/s4_3_function_tool.py)、[s4_3b_retry.py](ch04/s4_3b_retry.py) | Key |
| 第4章 | 4.4 Agentic Search | [s4_4_google_search.py](ch04/s4_4_google_search.py)、[s4_4b_mixed_tools.py](ch04/s4_4b_mixed_tools.py) | Key＋Srch |
| 第4章 | 4.5 社内 FAQ | [s4_5_faq_agent.py](ch04/s4_5_faq_agent.py) | Key |
| [第5章](ch05/README.md) | 5.1 委譲 | [s5_1_delegation.py](ch05/s5_1_delegation.py) | Key |
| 第5章 | 5.2 ワークフロー | [s5_2_workflow.py](ch05/s5_2_workflow.py) | Key |
| 第5章 | 5.3 状態管理 | [s5_3_state.py](ch05/s5_3_state.py) | Key |
| 第5章 | 5.4 エラー処理 | [s5_4_error.py](ch05/s5_4_error.py) | Key |
| 第5章 | 5.5 社内ヘルプデスク | [s5_5_helpdesk.py](ch05/s5_5_helpdesk.py) | Key |
| [第6章](ch06/README.md) | 6.4 API 接続 | [s6_4_integration.py](ch06/s6_4_integration.py) | Key＋GH |
| 第6章 | 6.6 ヘルプデスクの ITSM 接続 | [s6_6_itsm.py](ch06/s6_6_itsm.py) | Key＋GH |
| 第6章 | 6.4・6.6 チケット操作 | [_tickets.py](ch06/_tickets.py) | GH |
| 第6章 | 6.6 準備・片付け | [setup_labels.py](ch06/setup_labels.py)、[cleanup.py](ch06/cleanup.py) | GH |
| 第6章 | 6.6 オフラインテスト | [test_ch06_offline.py](ch06/test_ch06_offline.py) | Off |
| [第7章](ch07/README.md) | 7.1 評価データと指標 | [s7_1_eval_assets.py](ch07/s7_1_eval_assets.py)、[s7_1_metric_catalog.py](ch07/s7_1_metric_catalog.py) | Off |
| 第7章 | 7.1・7.4 CLI と Python からの評価 | [s7_1_adk_eval_cli.py](ch07/s7_1_adk_eval_cli.py)、[s7_1_agent_evaluator.py](ch07/s7_1_agent_evaluator.py) | Off |
| 第7章 | 7.1 評価対象と設定 | [helpdesk_app/agent.py](ch07/helpdesk_app/agent.py)、[eval/](ch07/eval/) | Off |
| 第7章 | 7.2 テストの層 | [s7_2_table_driven.py](ch07/s7_2_table_driven.py)、[s7_2_scripted_model.py](ch07/s7_2_scripted_model.py)、[s7_2_wiring.py](ch07/s7_2_wiring.py)、[s7_2_ast_contract.py](ch07/s7_2_ast_contract.py)、[s7_2_socket_guard.py](ch07/s7_2_socket_guard.py) | Off |
| 第7章 | 7.3 採点とスキーマ | [s7_3_critic_schema.py](ch07/s7_3_critic_schema.py)、[s7_3_critic_wiring.py](ch07/s7_3_critic_wiring.py)、[s7_3_schema_violation.py](ch07/s7_3_schema_violation.py) | Off |
| 第7章 | 7.5 デバッグとトレース | [s7_5_api_server.py](ch07/s7_5_api_server.py)、[s7_5_plugin_order.py](ch07/s7_5_plugin_order.py) | Off |
| [第8章](ch08/README.md) | 8.1 予算上限 | [s8_1_cost_governor.py](ch08/s8_1_cost_governor.py) | Off |
| 第8章 | 8.2 承認と出力契約 | [s8_2_approval_gate.py](ch08/s8_2_approval_gate.py)、[s8_2_output_contract.py](ch08/s8_2_output_contract.py) | Off |
| 第8章 | 8.2 固定応答と Gemini での出力契約 | [s8_2_contract_live.py](ch08/s8_2_contract_live.py) | 前半 Off、後半 Key |
| 第8章 | 8.2 承認イベント | [s8_2_approval_roundtrip.py](ch08/s8_2_approval_roundtrip.py) | Key |
| 第8章 | 8.4 Plugin の順序 | [s8_4_plugin_order.py](ch08/s8_4_plugin_order.py) | Off |
| [第9章](ch09/README.md) | 9.1 環境切り替えと起動時検査 | [s9_1_env_switch.py](ch09/s9_1_env_switch.py)、[s9_1_startup_check.py](ch09/s9_1_startup_check.py) | Off |
| 第9章 | 9.2 トレース・ログ・リプレイ | [s9_2_span_tree.py](ch09/s9_2_span_tree.py)、[s9_2_structured_log.py](ch09/s9_2_structured_log.py)、[s9_2_session_to_replay.py](ch09/s9_2_session_to_replay.py) | Off または Key |
| 第9章 | 9.3 シャドー比較 | [s9_3_shadow_compare.py](ch09/s9_3_shadow_compare.py) | Off または Key |
| 第9章 | 9.4 同時実行・モデル振り分け・キャッシュ | [s9_4_concurrency.py](ch09/s9_4_concurrency.py)、[s9_4_model_routing.py](ch09/s9_4_model_routing.py)、[s9_4_context_cache.py](ch09/s9_4_context_cache.py) | Off または Key |
| 第9章 | 9.2〜9.4 共通ヘルプデスク | [_helpdesk.py](ch09/_helpdesk.py) | Off または Key |

### 章をまたぐ依存関係

左側のモジュールを右側が参照します。第7章は独立した固定応答モデルを使います。

```text
common               ← ch02, ch04, ch05, ch06, ch08, ch09
ch04.s4_5_faq_agent  ← ch05.s5_5_helpdesk ← ch09
```

## 実行時の注意点

- ADK 2.7.0 では `SequentialAgent`、`ParallelAgent`、`LoopAgent` を使う例で `DeprecationWarning` が出る場合があります。
- 第2章のモデルは `LAB_MODEL` で変更できます。既定値は `gemini-2.5-flash` です。第4〜6章のモデルを変える場合は、スクリプトの `model=` に指定した文字列を書き換えます。
- API 利用料は実行者の負担です。第6章のサンプルは GitHub に実際の Issue を作成します。Issues を有効にした専用のテスト用リポジトリで、架空のデータを使ってください。準備と片付けは第6章の README に従ってください。

### 本文との対応

| 節 | 配布サンプルでの扱い |
| --- | --- |
| 4.3 | `s4_3b_retry.py` は `RetryConfig(max_attempts=4, initial_delay=0.2, jitter=0.0)` と Plugin の `max_retries=3` を指定します。再試行を観察するための設定値です。 |
| 5.4 | 本文の `router` に対応する再試行例のエージェント名は `router2` です。 |
| 5.5 | 初版の `helpdesk_agent` を第9章でも使います。分類指示の改善は `make_helpdesk_v2()` で試せます。 |
| 7.1 | 直下からの評価データは `ch07/eval/helpdesk.evalset.json`（静的・シナリオ各1件）と `ch07/eval/helpdesk_static.evalset.json`（静的1件）です。`ch07.helpdesk_app` は固定応答の単一エージェントです。Python からの評価は `num_runs=1` で実行し、既定値の2は別テストで確認します。 |
| 7.2 | `helpdesk.agents.build_helpdesk` の配線は `s7_2_wiring.py` の最小ビルダーで確かめられます。`mock_ticket_service` と `reception` は本文の E2E 設計例です。 |
| 7.4 | `incident_misroute_0712` と `HELPDESK_LLM_BACKEND` は本文の設計例です。配布テストは静的ケースと固定応答モデルを使います。 |
| 7.5 | リプレイに関係する Plugin の順序は、テスト用ツールで失敗を起こして確認します。 |
| 8.1・8.2 | 費用の計算には例示用の単価と模擬イベントを使います。承認イベントの例はメモリ上のリストを更新します。 |
| 9.1 | Cloud Run へのデプロイ手順は本文を参照してください。ここでは環境と起動時検査をローカルで試せます。 |
| 9.2 | `s9_2_span_tree.py` では、ループを検出したときの `loop_stop_reason()` の戻り値に、ループ内の LLM 呼び出し回数 `llm_calls` を追加しています。 |
| 9.4 | 軽量モデルは、本文では `gemini-2.5-flash-lite` としていますが、執筆期間中に非推奨となり使えなくなったため、`s9_4_model_routing.py` では検証済みの `gemini-3.5-flash-lite` に置き換えています。仮単価と試算額は共通で、全役割に高性能モデルを使うと3.45円、役割別に振り分けると1.69円です。 |

## オフラインテスト

リポジトリ直下の Bash で実行します。CI は依存の導入後に `PYTHONPATH` から `scripts/sitecustomize.py` を読み込み、Python の外向きソケット通信を遮断します。pytest では pytest-socket も使い、テスト用のループバック接続を許可します。

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pip check

(
  set -eo pipefail
  unset GOOGLE_API_KEY GEMINI_API_KEY
  export PYTHON_DOTENV_DISABLED=1
  export PYTHONPATH="$PWD/scripts:$PWD"

  python -m compileall -q common ch02 ch04 ch05 ch06 ch07 ch08 ch09
  python -m scripts.import_smoke
  python -m pytest -q --disable-socket --allow-hosts=127.0.0.1,localhost common ch06 ch07

  python -m ch08.s8_1_cost_governor
  python -m ch08.s8_2_approval_gate
  python -m ch08.s8_2_output_contract
  python -m ch08.s8_4_plugin_order
  python -m ch08.s8_2_contract_live | grep '^SKIP:'

  python -m ch09.s9_1_env_switch --offline
  python -m ch09.s9_1_startup_check --offline
  python -m ch09.s9_2_span_tree --offline
  python -m ch09.s9_2_structured_log --offline
  python -m ch09.s9_2_session_to_replay --offline
  python -m ch09.s9_3_shadow_compare --offline
  python -m ch09.s9_4_concurrency --offline
  python -m ch09.s9_4_model_routing --offline
  python -m ch09.s9_4_context_cache --offline
)
```

## ライセンス

サンプルは Apache License 2.0 の条項に従い、現状有姿かつ無保証で提供します。[LICENSE](LICENSE)
