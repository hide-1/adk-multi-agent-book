# 第7章　テストと評価

リポジトリ直下で、開発用依存関係を導入した Python 3.12 環境を使います。
全57件が **Off**（API キー・外部接続不要）です。ADK の eval 拡張と同じ環境の
`adk`、pytest、pytest-asyncio、pytest-socket、Bash、tee、grep が必要です。

```sh
python -m pytest ch07
python -m pytest -p socket --disable-socket --allow-hosts=127.0.0.1,localhost ch07 -q
```

後者は pytest プロセスの接続先を制限します。子プロセスの通信まで一括で制限する場合は実行環境側でも設定してください。

## 節とファイル

| 節 | ファイル | 確かめること |
|---|---|---|
| 7.1 | `s7_1_eval_assets.py`、`s7_1_metric_catalog.py` | 評価データの形式、指標、しきい値、日本語の ROUGE |
| 7.1 | `s7_1_adk_eval_cli.py`、`s7_1_agent_evaluator.py` | CLI と Python からの評価 |
| 7.1 | `helpdesk_app/agent.py`、`eval/test_config.json` | 固定応答と合格基準 |
| 7.2 | `s7_2_table_driven.py`、`s7_2_scripted_model.py`、`s7_2_wiring.py` | 往復数、状態の伝搬、委譲構造 |
| 7.2 | `s7_2_ast_contract.py`、`s7_2_socket_guard.py` | import 規約と通信の遮断 |
| 7.3 | `s7_3_critic_schema.py`、`s7_3_critic_wiring.py`、`s7_3_schema_violation.py` | 採点の型、判定結果の受け渡し、違反時の例外 |
| 7.4 | `s7_1_adk_eval_cli.py` | CI で評価失敗とコマンド異常を検出する方法 |
| 7.5 | `s7_5_api_server.py`、`s7_5_plugin_order.py` | HTTP 経由の状態確認と、エラーの記録・回復の順序 |

## 静的ケースを1件だけ評価する

```sh
adk eval ch07/helpdesk_app \
  "ch07/eval/helpdesk.evalset.json:shinsei_remote_4days" \
  --config_file_path ch07/eval/test_config.json --print_detailed_results
```

**ケース ID を付けてください。** 省略すると User Simulator を使うシナリオも対象になり、モデル呼び出しが発生し得ます。pytest ではシナリオの形式だけを確認します。

ADK 2.7.0 の `adk eval` は評価に失敗しても終了コードが 0 になる場合があります。
上の例では `Tests passed: 1` と `Tests failed: 0` を確認します。ツール軌跡のしきい値は 1.0、応答一致のしきい値は 0.7 です。

## ループバックを使えない場合

`s7_5_api_server.py` の4件は 127.0.0.1 の空きポートで ADK を起動します。
`s7_2_socket_guard.py` の1件は子プロセス内でローカル接続が許可されることを確認します。
ローカルの待ち受けも禁止されている環境では、次のように残り52件を実行します。

```sh
python -m pytest ch07 --ignore=ch07/s7_5_api_server.py -k 'not test_allow_hosts_permits_localhost_only'
```

手動で起動する場合、`adk api_server ch07` と `adk web ch07` にはアプリの親を指定します。
一覧にデータ用の `eval` も表示される場合は、`helpdesk_app` を選びます。

## 本文との対応

| 本文の例 | このサンプル |
|---|---|
| 7.1 の `eval/helpdesk.evalset.json`、`eval/helpdesk_static.evalset.json` | 直下からは `ch07/eval/helpdesk.evalset.json`（静的・シナリオ各1件）と `ch07/eval/helpdesk_static.evalset.json`（静的1件のみ） |
| 第5章のルートを使う `helpdesk_app` | `ch07.helpdesk_app` は単一のエージェントです。ScriptedModel が規程検索と回答を再現します。 |
| `AgentEvaluator.evaluate(num_runs=2)` | 既定値が2であることを別途確認し、固定応答の評価は `num_runs=1` で実行します。 |
| 7.2 の `helpdesk.agents.build_helpdesk` | このモジュールは含みません。`s7_2_wiring.py` の最小ビルダーで構造を確かめます。 |
| 7.2 の E2E fixtures（`mock_ticket_service`、`reception`） | 故障注入のための本文のみの設計例です。 |
| 7.4 の `incident_misroute_0712`、`HELPDESK_LLM_BACKEND` | 本文のみの設計例です。配布データにはこのケースはなく、モデルは固定です。 |
| 7.5 のリプレイ | テスト用ツールで失敗を起こし、Plugin の動作順を確認します。 |
