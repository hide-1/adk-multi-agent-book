# 第7章 テストと評価

評価データセットの検証、決定論テスト・統合テスト、LLM-as-a-Judge（Critic）、CI での失敗検知、トレース・Plugin 順序のデバッグを手元で確認できます。

## 準備と実行

リポジトリ直下で開発用依存パッケージ（`requirements-dev.txt`）を導入した Python 3.12 環境を使います。全 57 件が **Off**（API キー・外部通信不要）で、`adk` CLI・pytest・pytest-asyncio・pytest-socket・Bash・tee・grep を使用します。

```bash
python -m pytest ch07
python -m pytest -p socket --disable-socket --allow-hosts=127.0.0.1,localhost ch07 -q
```

2 本目は pytest プロセスからの外部通信を遮断した実行例です（子プロセスの通信まで一括で遮断したい場合は、[ルート README](../README.md) のオフラインテスト手順にある `scripts/sitecustomize.py` を併用してください）。

## 節とファイル

| 節 | ファイル | 確かめること |
| --- | --- | --- |
| 7.1 | [s7_1_eval_assets.py](s7_1_eval_assets.py)、[s7_1_metric_catalog.py](s7_1_metric_catalog.py) | 評価データの形式、指標、しきい値、日本語の ROUGE |
| 7.1 | [s7_1_adk_eval_cli.py](s7_1_adk_eval_cli.py)、[s7_1_agent_evaluator.py](s7_1_agent_evaluator.py) | CLI と Python からの評価 |
| 7.1 | [helpdesk_app/agent.py](helpdesk_app/agent.py)、[eval/test_config.json](eval/test_config.json) | 固定応答アプリと合格基準 |
| 7.2 | [s7_2_table_driven.py](s7_2_table_driven.py)、[s7_2_scripted_model.py](s7_2_scripted_model.py)、[s7_2_wiring.py](s7_2_wiring.py) | 往復数、状態の伝搬、委譲構造 |
| 7.2 | [s7_2_ast_contract.py](s7_2_ast_contract.py)、[s7_2_socket_guard.py](s7_2_socket_guard.py) | import 規約と通信の遮断 |
| 7.3 | [s7_3_critic_schema.py](s7_3_critic_schema.py)、[s7_3_critic_wiring.py](s7_3_critic_wiring.py)、[s7_3_schema_violation.py](s7_3_schema_violation.py) | 採点の型、判定結果の受け渡し、違反時の例外 |
| 7.4 | [s7_1_adk_eval_cli.py](s7_1_adk_eval_cli.py) | CI で評価失敗とコマンド異常を検出する方法 |
| 7.5 | [s7_5_api_server.py](s7_5_api_server.py)、[s7_5_plugin_order.py](s7_5_plugin_order.py) | HTTP 経由の状態確認と、エラー記録・回復の順序 |

## 静的ケースを 1 件だけ評価する

```bash
adk eval ch07/helpdesk_app \
  "ch07/eval/helpdesk.evalset.json:shinsei_remote_4days" \
  --config_file_path ch07/eval/test_config.json --print_detailed_results
```

- **ケース ID（`:shinsei_remote_4days`）を付けて実行してください。** 省略すると User Simulator を使うシナリオ駆動ケースも実行対象となり、LLM 呼び出しが発生し得ます（pytest ではシナリオ駆動ケースのスキーマ適合を確認します）。
- ADK 2.7.0 の `adk eval` は評価に失敗しても終了コード `0` を返す場合があります。標準出力の `Tests passed: 1` と `Tests failed: 0` を確認してください（しきい値はツール軌跡 `1.0`、応答一致 `0.7` です）。

## ローカル API サーバの手動確認とループバック制限時の実行

`adk api_server ch07` や `adk web ch07` を手動で起動する場合は、アプリの親ディレクトリ `ch07` を指定し、一覧から `helpdesk_app` を選びます（一覧にデータ用の `eval` が表示される場合があります）。`s7_5_api_server.py` のテストと同じ経路を `curl` で直接試す例は次のとおりです。

```bash
# ターミナル 1: 固定応答アプリをローカルで起動
adk api_server --port 8765 --session_service_uri memory:// ch07

# ターミナル 2: アプリ一覧と初期 state 付きセッション作成を確認
curl http://127.0.0.1:8765/list-apps
curl -X POST http://127.0.0.1:8765/apps/helpdesk_app/users/u1/sessions \
  -H 'Content-Type: application/json' \
  -d '{"state": {"target_ticket_count": 5}}'
```

ローカルの待ち受け（ループバック接続）が制限されている環境では、`s7_5_api_server.py` の 4 件と `s7_2_socket_guard.py` の 1 件を除いた残り 52 件を実行できます。

```bash
python -m pytest ch07 --ignore=ch07/s7_5_api_server.py -k 'not test_allow_hosts_permits_localhost_only'
```

## 本文との対応・補足

| 本文の例 | このサンプルでの構成 |
| --- | --- |
| 7.1 `eval/helpdesk.evalset.json`、`eval/helpdesk_static.evalset.json` | リポジトリ直下からは `ch07/eval/helpdesk.evalset.json`（静的・シナリオ各 1 件）と `ch07/eval/helpdesk_static.evalset.json`（静的 1 件）を指定します。 |
| 7.1 第5章のルートを使う `helpdesk_app` | `ch07.helpdesk_app` は単一エージェントで構成し、`ScriptedModel` が規程検索と回答を再現します。 |
| 7.1 `AgentEvaluator.evaluate(num_runs=2)` | 既定値が `2` であることは `s7_1_eval_assets.py` で確認し、固定応答の評価テストは `num_runs=1` で実行します。 |
| 7.2 `helpdesk.agents.build_helpdesk`・E2E fixtures | 配線確認は `s7_2_wiring.py` 内の最小ビルダーで再現します。`mock_ticket_service` と `reception` は故障注入のための本文の E2E 設計例です。 |
| 7.3 Gemini を指定した Critic と 2 軸スコア JSON | `s7_3_critic_wiring.py` ではオフライン検証のためモデルを差し替えられる `build_critic(model)` を使います。同ファイルの固定応答 `SCRIPTED_VERDICT` は `evidence_grounding` の 1 軸に絞ってスキーマ通過と確信度調整（`-0.6`）を簡潔に確認する構成で、本文 JSON の 2 軸（`evidence_grounding`・`internal_consistency`）は `s7_3_critic_schema.py` で検証しています。 |
| 7.4 夜間全量評価 YAML・`incident_misroute_0712`・`HELPDESK_LLM_BACKEND` | いずれも本文の運用設計例です。このリポジトリの CI（[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)）は push / PR 時のオフライン検証（固定応答モデル・静的ケース・外部通信遮断）を担っています。 |
| 7.5 `RawErrorRecorder` とリプレイのつながり | `s7_5_plugin_order.py` の `RawErrorRecorder(log)` は呼び出し順の記録リスト `log` を引数に取り、テスト関数（`test_reflect_and_retry_plugin_converts_error_after_recorder` など）が組み立てるテスト専用の最小 `App`（`broken_tool` を持つ構成）で順序を検証します。本番セッションから `adk run --replay` 用 JSON へ変換する処理は、第9章の [s9_2_session_to_replay.py](../ch09/s9_2_session_to_replay.py) で扱っています。 |
