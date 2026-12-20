# 実践 マルチエージェントシステム

技術評論社刊『実践 マルチエージェントシステム ──Google ADKで実現するAIチームの設計地図』の読者向けサンプルコード集です。[書籍サポートページ](https://gihyo.jp/book/2027/978-4-297-16099-9/support)

## 動作環境

- **動作確認済み環境**: Python 3.12 / `google-adk==2.7.0`
- テストやオフライン検証まで動かす場合は、開発用依存パッケージ（`requirements-dev.txt`）もあわせて導入してください。

## クイックスタート

サポートページから配布リポジトリを開き、クローン URL を `REPOSITORY_URL` に設定して手元に取得します（以下は Bash の例です）。

```bash
git clone "$REPOSITORY_URL" adk-book-samples
cd adk-book-samples
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

テストも実行する場合は、続けて開発用依存パッケージを導入します。

```bash
python -m pip install -r requirements-dev.txt
```

`.env` の `GOOGLE_API_KEY` に Google AI Studio の API キーを設定したら、最初のサンプルを実行してみましょう。

```bash
python -m ch02.s2_3_sequential
```

すべてのコマンドは**リポジトリ直下**から実行してください。リポジトリ直下を起点にすることで、`common` や各章のモジュール、評価データへの相対パスがそのまま解決されます。

## モデル設定と本文との違い

書籍本文では執筆時点の `gemini-2.5-flash` / `gemini-2.5-flash-lite` を使っていますが、廃止・移行に伴い本リポジトリでは `gemini-3.6-flash`（標準）と `gemini-3.5-flash-lite`（軽量）を既定にしています（第7章のテストは固定応答モデルを使用します）。

各章のサンプルのモデル指定は共通ハーネス [`common/harness.py`](common/harness.py) に集約しているため、別モデルを試したい場合や将来モデルが変わった場合も、`.env`（またはシェル環境変数）の 2 変数を書き換えるだけで、ハーネス経由で動くサンプルすべてに反映されます。4.1 節の `adk` CLI 例だけはハーネスを通らないので、`--model` の値を直接書き換えてください（[第4章 README](ch04/README.md)）。

```dotenv
GEMINI_MODEL=gemini-3.6-flash
GEMINI_LIGHT_MODEL=gemini-3.5-flash-lite
```

- `GEMINI_MODEL` は第2〜9章のオンライン実行例すべてで使われます（旧変数名 `LAB_MODEL` も後方互換として受け付けます）。
- `GEMINI_LIGHT_MODEL` は第9章 9.4 の役割別モデル振り分けで使われます。
- 未設定（または空白のみ）の場合は上記の既定値が使われます。

## サンプル一覧

コード例のある第2章・第4章〜第9章のサンプルを収録しています（概念・設計解説が中心の第1章・第3章は本文を参照してください）。

前提記号の意味は次のとおりです。

- **Off**: API キー・外部通信不要（一部テストではローカルのループバック通信を使用）
- **Key**: Gemini API キー（`GOOGLE_API_KEY`）が必要
- **Srch**: Google Search グラウンディングを実行
- **GH**: GitHub トークン（`GITHUB_TOKEN`）と専用テスト用リポジトリ（`TICKET_REPO`）が必要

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
| 第9章 | 9.4 同時実行・キャッシュ | [s9_4_concurrency.py](ch09/s9_4_concurrency.py)、[s9_4_context_cache.py](ch09/s9_4_context_cache.py) | Off または Key |
| 第9章 | 9.4 モデル振り分けと費用試算 | [s9_4_model_routing.py](ch09/s9_4_model_routing.py) | Off または Key |
| 第9章 | 9.2〜9.4 共通ヘルプデスク | [_helpdesk.py](ch09/_helpdesk.py) | Off または Key |

### 章をまたぐ依存関係

右側の章が左側のモジュールを参照しています（第7章は独立した固定応答モデルを使用します）。

```text
common               ← ch02, ch04, ch05, ch06, ch08, ch09
ch04.s4_5_faq_agent  ← ch05.s5_5_helpdesk ← ch09
```

## 実行時の注意点

- **ADK 2.7.0 の非推奨警告**: `SequentialAgent`・`ParallelAgent`・`LoopAgent` を使うサンプルでは実行時に `DeprecationWarning` が表示されることがあります。ADK 2.7.0 の仕様によるもので、動作に影響はありません。
- **API キーと環境変数の優先順**: API キーは `GOOGLE_API_KEY` に統一してください。共通ハーネス（[`common/harness.py`](common/harness.py)）はリポジトリ直下の `.env` を読み込みますが、同じ変数がシェル環境に設定されている場合はシェル側が優先されます。
- **API 利用料と第6章の実行先**: API 利用料は実行者の負担となります。第6章のサンプルは GitHub に実際の Issue を作成するため、Issues を有効にした専用のテスト用リポジトリを用意し、架空のデータで試してください（準備と片付けの手順は [第6章 README](ch06/README.md) を参照してください）。

## 本文との対応・主な違い

各章の詳しい補足は、それぞれの章の `README.md` にまとめています。

| 節 | サンプルでの扱い |
| --- | --- |
| 全章（モデル指定） | 書籍本文の `gemini-2.5-flash` / `gemini-2.5-flash-lite` に代わり、`common/harness.py` で `gemini-3.6-flash`（標準）と `gemini-3.5-flash-lite`（軽量）を既定にしています。`.env` の `GEMINI_MODEL` / `GEMINI_LIGHT_MODEL` で全章まとめて差し替えられます。 |
| 4.1 | 本文の `adk create` 例にある `<YOUR_API_KEY>` はプレースホルダ表記です。手元では `--api_key` を省いて実行し、対話プロンプトで `1. Google AI` を選んで API キーを入力して作成してください（作成後は生成された `.env` で変更できます）。 |
| 4.3 | `s4_3b_retry.py` では再試行の挙動を手元で観察しやすいよう、`RetryConfig(max_attempts=4, initial_delay=0.2, jitter=0.0)` と Plugin の `max_retries=3` を設定しています。 |
| 5.4 | 再試行例のエージェント名は、同ファイル内の別シナリオと区別するため `router2` としています（本文では `router`）。 |
| 5.5 | 初版の `helpdesk_agent` は第9章でも再利用します。分類指示を改善した構成は `make_helpdesk_v2()` で試せます。 |
| 7.1 | 評価データはリポジトリ直下から `ch07/eval/helpdesk.evalset.json`（静的・シナリオ各1件）と `ch07/eval/helpdesk_static.evalset.json`（静的1件）を指定します。`ch07.helpdesk_app` は固定応答の単一エージェントです。Python からの評価は `num_runs=1` で実行し、既定値 2 は別テストで確認しています。 |
| 7.2 | `helpdesk.agents.build_helpdesk` の配線確認は `s7_2_wiring.py` の最小ビルダーで再現しています。`mock_ticket_service` と `reception` は本文の E2E 設計例です。 |
| 7.4 | `incident_misroute_0712`・`HELPDESK_LLM_BACKEND`・夜間全量評価 YAML は本文の設計例です。このリポジトリの CI（[.github/workflows/ci.yml](.github/workflows/ci.yml)）は push / PR 時のオフライン検証を担います。 |
| 7.5 | リプレイに関わる Plugin の順序は、テスト用ツールで失敗を発生させて確認します。 |
| 8.1・8.2 | コスト計算は例示用の単価と模擬イベントによる試算、承認イベントの例はメモリ上のリスト更新で動作を確認します。 |
| 9.1〜9.4 | Google Cloud へのデプロイや Cloud Logging / Cloud Run の運用設定は本文を参照してください。このリポジトリでは環境切替・起動時検査・トレース・構造化ログ・シャドー比較・同時実行・モデル振り分け・キャッシュをローカルで試せます。 |
| 9.2 | `s9_2_span_tree.py` の `loop_stop_reason()` は、本文の返却値に加えてループ内の LLM 呼び出し回数 `llm_calls` も返します。 |
| 9.4 | `s9_4_model_routing.py` は標準モデル（既定 `gemini-3.6-flash`）と軽量モデル（既定 `gemini-3.5-flash-lite`）を役割別に割り当て、オンラインでの実機比較と `--offline` での費用試算（全役割標準 3.45円 vs 役割別 1.69円）の両方に対応します。単価表は本文の例示数値を使い、`heavy` / `light` 区分に連動します。 |

## オフラインテスト

API キーなしで、リポジトリ全体のオフライン検証を一括実行できます。CI（[.github/workflows/ci.yml](.github/workflows/ci.yml)）と同じく、`scripts/sitecustomize.py` と `pytest-socket` で外部への通信を遮断した状態で検証します（ローカルのループバック接続のみ許可）。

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

サンプルコードは Apache License 2.0 のもとで提供します（[LICENSE](LICENSE)）。
