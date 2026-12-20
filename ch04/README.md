# 第4章 ADK入門と単一エージェント開発

ADK の環境構築からコア概念、Function Calling、Agentic Search、社内 FAQ 応答エージェントまでを段階的に試せます。

| 節 | ファイル |
| --- | --- |
| 4.1 環境構築 | 下記の ADK CLI 手順 |
| 4.2 ADKのコア概念 | [s4_2_core_concepts.py](s4_2_core_concepts.py)、[s4_2c_state_prefixes.py](s4_2c_state_prefixes.py) |
| 4.2.4 Memory ― セッション横断の永続記憶 | [s4_2b_memory.py](s4_2b_memory.py) |
| 4.3 ツール定義とFunction Calling | [s4_3_function_tool.py](s4_3_function_tool.py)、[s4_3b_retry.py](s4_3b_retry.py) |
| 4.4 Agentic Search | [s4_4_google_search.py](s4_4_google_search.py)、[s4_4b_mixed_tools.py](s4_4b_mixed_tools.py) |
| 4.5 【ハンズオン】社内FAQ応答エージェント | [s4_5_faq_agent.py](s4_5_faq_agent.py) |

## 準備と認証設定

リポジトリ直下で依存パッケージ（`requirements.txt`）を導入し、`GOOGLE_API_KEY` を設定します（前提: **Key**）。

- **`.env` とシェル環境変数の優先順**: このリポジトリのサンプルは共通ハーネスがリポジトリ直下の `.env` を読み込みます。シェル側に同じ環境変数が設定されている場合は、シェル側の値が優先されます（`adk` CLI 単体で動かす場合は、エージェントのディレクトリから上位ディレクトリに向かって `.env` を探索します）。
- **API キーの変数名**: `GOOGLE_API_KEY` に統一してください。
- **Vertex AI への切り替え**: Vertex AI 経路を使う場合は `GOOGLE_GENAI_USE_ENTERPRISE=1`（`true` も可）、`GOOGLE_CLOUD_PROJECT`、`GOOGLE_CLOUD_LOCATION` を設定します。ADK 2.7.0 では現行の `GOOGLE_GENAI_USE_ENTERPRISE` が旧名 `GOOGLE_GENAI_USE_VERTEXAI` より優先されます。

## 4.1 の CLI 手順

4.1 節はサンプルスクリプトを使わず、リポジトリ直下で `adk` コマンドを直接実行して確認します。

本文のコマンド例にある `--api_key <YOUR_API_KEY>` はプレースホルダ表記です。そのまま貼り付けず、次のように `--api_key` を省いて実行し、対話プロンプトで `1. Google AI` を選んで API キーを入力して作成してください（既存の環境変数がある場合は既定値として使えます。作成後は生成された `.env` で後から変更できます）。

```bash
adk create hello_agent --model gemini-3.6-flash
adk run hello_agent "こんにちは。あなたは何ができますか。1文で答えてください。"
```

書籍本文では執筆時点の `gemini-2.5-flash` を指定していますが、ここでは本リポジトリ既定の `gemini-3.6-flash` に読み替えています。

ローカルの API サーバで HTTP 経由の動作を確かめる場合は、`adk api_server` を起動して別ターミナルから `curl` を送ります。`adk web` と `adk api_server` には認証がないため、既定の `127.0.0.1` のままローカル環境だけで試してください。

```bash
# ターミナル 1: ローカル API サーバを起動
adk api_server --port 8765

# ターミナル 2: アプリ一覧とセッション作成を確認
curl http://127.0.0.1:8765/list-apps
curl -X POST http://127.0.0.1:8765/apps/hello_agent/users/u1/sessions \
  -H 'Content-Type: application/json' -d '{}'
```

## サンプルの実行

リポジトリ直下からモジュールとして実行します。

```bash
python -m ch04.s4_2_core_concepts
python -m ch04.s4_5_faq_agent
```

## 本文との対応・補足

- **4.2 の実行経路**: 本文では `Runner` を直接組み立てて解説していますが、`s4_2_core_concepts.py` などのサンプルではセッション作成やイベント表示をまとめた共通ハーネス `common.runner.Lab` 経由で実行しています。
- **4.2.4 の Memory 検索**: `InMemoryMemoryService` は空白などで区切られた単語を照合するため、日本語の自然文はヒットしにくくなります。英単語を含む `VPN error 619` の例と結果を比べてみてください。
- **4.3 の必須引数エラーと再試行設定**: 本文に掲載している必須引数不足時のエラー出力は、ADK の挙動を示す観測例です（`s4_3_function_tool.py` では関数から生成されるスキーマで必須引数を確認できます）。また、`s4_3b_retry.py` では再試行の様子を手元で短時間に観察できるよう、`RetryConfig(max_attempts=4, initial_delay=0.2, jitter=0.0)` と Plugin の `max_retries=3` を設定しています。
- **4.4 の検索ツールと 4.5 へのつながり**: 4.4 の2本は実際に Google Search を実行します（前提: **Key＋Srch**）。回答や引用元は実行時点の Web 結果に依存し、`s4_4b_mixed_tools.py` には複数ツール混在時のエラーを観察する例も含まれます。本文 4.4 後半の FAQ 用指示・検索ツールの設計断片は、4.5 の `s4_5_faq_agent.py` に統合実装しています。
- **既定モデルと変更方法**: 第4章のサンプルは既定で `gemini-3.6-flash`（[`common/harness.py`](../common/harness.py) の `DEFAULT_MODEL`）を使います。別モデルで試したい場合は、リポジトリ直下の `.env`（またはシェル環境変数）で `GEMINI_MODEL` を設定してください。
