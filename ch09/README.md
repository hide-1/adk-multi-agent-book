# 第9章 Google Cloudへのデプロイとオブザーバビリティ

| 節 | ファイル | 内容 | 前提 |
| --- | --- | --- | --- |
| 9.1 Cloud Run / Agent Runtimeへのデプロイ | [s9_1_env_switch.py](s9_1_env_switch.py) | 環境変数による Gemini API / Vertex AI の経路切り替え | Off |
| 9.1 | [s9_1_startup_check.py](s9_1_startup_check.py) | 必須変数、API キーの混入、観測設定の起動時検査 | Off |
| 9.2 Cloud Trace / Cloud Loggingによる追跡 | [s9_2_span_tree.py](s9_2_span_tree.py) | スパン木の SQLite 保存とループの停止理由 | Off / Key |
| 9.2 | [s9_2_structured_log.py](s9_2_structured_log.py) | Plugin による構造化ログ | Off / Key |
| 9.2 | [s9_2_session_to_replay.py](s9_2_session_to_replay.py) | セッションからリプレイ用 JSON への変換 | Off / Key |
| 9.3 ダッシュボード設計とアラート | [s9_3_shadow_compare.py](s9_3_shadow_compare.py) | シャドー比較と実行系ツールの抑止 | Off / Key |
| 9.4 スケーリングとコスト最適化 | [s9_4_concurrency.py](s9_4_concurrency.py) | モデル呼び出しの同時実行数 | Off / Key |
| 9.4 | [s9_4_model_routing.py](s9_4_model_routing.py) | 役割ごとのモデル割り当てと費用の試算 | Off / Key |
| 9.4 | [s9_4_context_cache.py](s9_4_context_cache.py) | コンテキストキャッシュの設定と読み取りトークン数 | Off / Key |

Python 3.12 とリポジトリ共通の依存パッケージを使い、リポジトリのルートで実行します。`s9_1_startup_check.py` は標準ライブラリだけで動作します。Cloud Run へのデプロイ手順は本文を参照してください。本リポジトリにはデプロイ用の雛形は含まれません。

## オフライン（キーなし）で動かすコマンド

`--offline` を指定すると、API キーを設定済みでも模擬経路を実行します。9.1 節の2本は常にローカルで完結します。`s9_1_startup_check.py` のダミー文字列は API キー変数の有無を試すためのもので、キー自体の形式や有効性は検査対象外です。

```sh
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

`GOOGLE_API_KEY` を設定し、Gemini API を利用できる環境で実行します。9.2〜9.4 節の7本が Gemini API を呼び出し、トレースやログは手元に出力します。

```sh
python -m ch09.s9_2_span_tree
python -m ch09.s9_2_structured_log
python -m ch09.s9_2_session_to_replay
python -m ch09.s9_3_shadow_compare
python -m ch09.s9_4_concurrency --n 3
python -m ch09.s9_4_model_routing
python -m ch09.s9_4_context_cache
```

## 9.2節の戻り値と出力の取り扱い

`s9_2_span_tree.py` では、ループを検出したときの `loop_stop_reason()` の戻り値に、ループ内の LLM 呼び出し回数 `llm_calls` を追加しています。

リプレイ（`s9_2_session_to_replay`）と構造化ログ（`s9_2_structured_log`）の例には架空のデータを使ってください。出力ファイルやログに問い合わせ内容や `state` が残るため、保存先と共有範囲を確認してください。

## 9.4節のモデル ID と試算

モデル振り分け例の軽量モデルは、本文の表では `gemini-2.5-flash-lite` としていますが、執筆期間中に非推奨となり使えなくなったため、サンプルコードでは検証済みの `gemini-3.5-flash-lite` に置き換えています。高性能モデルはどちらも `gemini-2.5-flash` です。仮単価は本文と共通で、100万トークンあたりの入力・出力が高性能モデルでは1,000円・5,000円、軽量モデルでは200円・1,000円です。本文とコードの試算はともに全役割を高性能モデルにすると3.45円、役割別に振り分けると1.69円です。これらは試算用の値です。
