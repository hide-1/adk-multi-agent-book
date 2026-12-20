# 第9章 Google Cloudへのデプロイとオブザーバビリティ

第5章のヘルプデスクエージェントを題材に、認証経路の切り替え・起動時検査・トレース解析・構造化ログ・セッションリプレイ・シャドー比較・同時実行数計測・モデル振り分け・コンテキストキャッシュをローカルで確認できます。

| 節 | ファイル | 内容 | 前提 |
| --- | --- | --- | --- |
| 9.1 Cloud Run / Agent Runtimeへのデプロイ | [s9_1_env_switch.py](s9_1_env_switch.py) | 環境変数による Gemini API / Vertex AI の経路切り替え | Off |
| 9.1 | [s9_1_startup_check.py](s9_1_startup_check.py) | 必須変数、API キーの混入、観測設定の起動時検査 | Off |
| 9.2 Cloud Trace / Cloud Loggingによる追跡 | [s9_2_span_tree.py](s9_2_span_tree.py) | スパン木の SQLite 保存とループの停止理由 | Off / Key |
| 9.2 | [s9_2_structured_log.py](s9_2_structured_log.py) | `ObservabilityPlugin` による構造化ログ | Off / Key |
| 9.2 | [s9_2_session_to_replay.py](s9_2_session_to_replay.py) | セッションからリプレイ用 JSON への変換と再走 | Off / Key |
| 9.3 ダッシュボード設計とアラート | [s9_3_shadow_compare.py](s9_3_shadow_compare.py) | シャドー比較と実行系ツールの抑止 | Off / Key |
| 9.4 スケーリングとコスト最適化 | [s9_4_concurrency.py](s9_4_concurrency.py) | モデル呼び出しの同時実行数計測 | Off / Key |
| 9.4 | [s9_4_model_routing.py](s9_4_model_routing.py) | 役割ごとのモデル割り当てと費用の試算 | Off / Key |
| 9.4 | [s9_4_context_cache.py](s9_4_context_cache.py) | コンテキストキャッシュの設定と読み取りトークン数 | Off / Key |

Python 3.12 とリポジトリ共通の依存パッケージを使い、リポジトリ直下で実行します（`s9_1_startup_check.py` は標準ライブラリのみで動作します）。

## オフライン（キーなし）で動かすコマンド

`--offline` を付けると、API キーを設定済みの環境でも模擬経路を実行します。9.1 節の 2 本は常にローカルで完結します（`s9_1_startup_check.py` では環境変数の有無や混入を確かめるためにダミー文字列を使います）。

```bash
python -m ch09.s9_1_env_switch --offline
python -m ch09.s9_1_startup_check --offline
python -m ch09.s9_2_span_tree --offline
python -m ch09.s9_2_structured_log --offline
python -m ch09.s9_2_session_to_replay --offline
python -m ch09.s9_3_shadow_compare --offline
python -m ch09.s9_4_concurrency --offline
python -m ch09.s9_4_model_routing --offline
python -m ch09.s9_4_context_cache --offline
```

## キーありで動かすコマンド

`GOOGLE_API_KEY` を設定して実行すると、9.2〜9.4 節のサンプルが Gemini API を呼び出してトレース・ログ・比較結果を手元に出力します。既定モデルは標準が `gemini-3.6-flash`、9.4 節の軽量側が `gemini-3.5-flash-lite` で、リポジトリ直下の `.env`（`GEMINI_MODEL` / `GEMINI_LIGHT_MODEL`）から一括で変更できます。

```bash
python -m ch09.s9_2_span_tree
python -m ch09.s9_2_structured_log
python -m ch09.s9_2_session_to_replay
python -m ch09.s9_3_shadow_compare
python -m ch09.s9_4_concurrency --n 3
python -m ch09.s9_4_model_routing
python -m ch09.s9_4_context_cache
```

## このリポジトリで動かせる範囲と本文を参照する Google Cloud 手順

第9章では、手元で再現できるロジック・Plugin・変換処理の検証をこのリポジトリに収録し、Google Cloud 上の構築・運用コマンドは本文で解説しています。

### 9.1 Cloud Run / Agent Runtime へのデプロイ

- **ローカルで試せる範囲**: `s9_1_env_switch.py`（環境変数による経路切替の模擬）と `s9_1_startup_check.py`（`check_env` 純関数の起動時検査）。
- **本文を参照する Google Cloud 手順**:
  - 「コンテナ化と環境変数の取り扱い」: 必要な API の有効化、実行用サービスアカウント・IAM ロール・成果物用 GCS バケットの作成、セッション管理用 Agent Runtime リソースを作成する Python スニペット、`adk deploy cloud_run` コマンド、観測 3 変数の `env.yaml`。
  - 「シークレット管理（Secret Manager 連携）」: シークレット登録と実行用サービスアカウントへの読み取り権限付与。
  - 「4 種のサービスアカウントと Google Cloud 構成要素への割り当て」: 起動時検証（`startup_check.py`）を組み込んで FastAPI サーバを起動する手書き `main.py` と、手書き経路で `env.yaml` に追加する 5 変数。

デプロイ経路と `env.yaml` の構成差は次のとおりです。

| デプロイ経路 | 主なコマンド | `env.yaml` に設定する変数 |
| --- | --- | --- |
| ADK CLI 経路 | `adk deploy cloud_run`（Dockerfile 自動生成） | 観測 3 変数（`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS`、`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`、`ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN`） |
| 手書き `main.py` 経路（起動時検証あり） | `gcloud run deploy --source .` | 上記の観測 3 変数に加え、追加 5 変数（`GOOGLE_GENAI_USE_ENTERPRISE`、`GOOGLE_CLOUD_PROJECT`、`GOOGLE_CLOUD_LOCATION`、`SESSION_SERVICE_URI`、`ARTIFACT_SERVICE_URI`） |

### 9.2 Cloud Trace / Cloud Logging による追跡

- **ローカルで試せる範囲**:
  - `s9_2_span_tree.py`: スパン木の SQLite 保存と `loop_stop_reason()`（本文の返却値に加えてループ内の LLM 呼び出し回数 `llm_calls` を返します）。
  - `s9_2_structured_log.py`: `ObservabilityPlugin` の構造化ログ出力。本文の抜粋に加えて、レイテンシ計測用の `before_model_callback`・状態掃除用の `after_run_callback`・ローカル検証用の出力先差し替え（`sink`）と `records` 保持を備えています。
  - `s9_2_session_to_replay.py`: セッションから `adk run --replay` 用の `InputFile`（`state`・`queries`）への変換と、共通 `Lab` による再走。
- **本文を参照する Google Cloud 手順**: Cloud Logging のバケット設定（`_Default` の保持期間・Log Analytics 有効化、監査用バケット `helpdesk-audit` の作成とロック）、監査ログシンクの作成、Data Access 監査ログの有効化、Logs Explorer の検索クエリ 3 種（トレース ID / セッション ID / エージェント名と停止理由）。
- **出力データの取り扱い**:
  - リプレイ JSON（`s9_2_session_to_replay.py`）: ユーザーの問い合わせ文（`queries`）とセッション `state` をそのまま保存します。実データの内容が残るため、架空のデータで試し、保存先と共有範囲を確認してください。
  - 構造化ログ（`s9_2_structured_log.py`）: セッション・呼び出しの識別子、モデル・トークン数・レイテンシなどの計測値、ツール名と引数のハッシュ（`args_hash`）を記録します。問い合わせ本文やツールの生の引数は載せません。

### 9.3 ダッシュボード設計とアラート

- **ローカルで試せる範囲**: `s9_3_shadow_compare.py`（シャドー比較と実行系ツールの抑止）。
- **本文を参照する Google Cloud 手順**: 停止・検知イベントのログベース指標作成、Pub/Sub push サブスクリプションと Cloud Run シャドーサービスの連携、Cloud Run リビジョン間の段階的トラフィック切替（10% 割り当てと切り戻し）。

### 9.4 スケーリングとコスト最適化

- **ローカルで試せる範囲**:
  - `s9_4_concurrency.py`: `ModelCallCounter` による同時実行数計測。本文の抜粋に加えて、正常完了時の `after_model_callback` と総呼び出し数を集計する `total_calls` プロパティを備えています。
  - `s9_4_model_routing.py`: 役割ごとのモデル割り当てと費用試算（オンライン比較・`--offline` 試算の両対応、次節参照）。
  - `s9_4_context_cache.py`: `ContextCacheConfig`（`min_tokens=2048` / `ttl_seconds=600` / `cache_intervals=5`）の設定とキャッシュ読み取りトークン数の確認（本文抜粋に計測用 Plugin を加えています）。
- **本文を参照する Google Cloud 手順**: Cloud Run の同時実行数・最小/最大インスタンス数の設定（`gcloud run services update ... --concurrency=20 --min=1 --max=2`）。

## 9.4 節のモデル振り分けと費用試算

`s9_4_model_routing.py` では、標準側（判定・診断・合成・汎用回答）に [`common/harness.py`](../common/harness.py) の `DEFAULT_MODEL`（既定 `gemini-3.6-flash`）、軽量側（分類・抽出・照会）に `LIGHT_MODEL`（既定 `gemini-3.5-flash-lite`）を割り当てています（書籍本文では執筆時点の `gemini-2.5-flash` / `gemini-2.5-flash-lite` を使用）。

別のモデル組み合わせで比較したい場合も、リポジトリ直下の `.env`（またはシェル環境変数）で `GEMINI_MODEL` と `GEMINI_LIGHT_MODEL` を書き換えるだけで、比較元 A（全役割を標準モデル）と役割別構成 B の両方に一括反映されます。

- **オンライン比較**: `python -m ch09.s9_4_model_routing` で、複合質問・申請可否の2問について構成 A / B の委譲先・実トークン数・仮置きコストを比較できます。
- **オフライン試算**: `python -m ch09.s9_4_model_routing --offline` で、役割別のモデル割り当てと模擬トークン数による費用試算を確認できます。
- **単価表の扱い**: `PRICE_PER_1M` はモデル ID ではなく `heavy` / `light` 区分に連動しているため、モデルを差し替えたり標準・軽量に同じモデル ID を指定したりしてもそのまま試算できます。仮単価（100万トークンあたり標準：入力 1,000円・出力 5,000円、軽量：入力 200円・出力 1,000円）とオフライン試算額（全役割標準 **3.45円** vs 役割別 **1.69円**）は本文と共通の例示数値です。
