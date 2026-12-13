# 第4章 ADK入門と単一エージェント開発

| 節 | ファイル |
| --- | --- |
| 4.1 環境構築 | 下記の `adk create` 手順 |
| 4.2 ADKのコア概念 | [s4_2_core_concepts.py](s4_2_core_concepts.py)、[s4_2c_state_prefixes.py](s4_2c_state_prefixes.py) |
| 4.2.4 Memory ― セッション横断の永続記憶 | [s4_2b_memory.py](s4_2b_memory.py) |
| 4.3 ツール定義とFunction Calling | [s4_3_function_tool.py](s4_3_function_tool.py)、[s4_3b_retry.py](s4_3b_retry.py) |
| 4.4 Agentic Search | [s4_4_google_search.py](s4_4_google_search.py)、[s4_4b_mixed_tools.py](s4_4b_mixed_tools.py) |
| 4.5 【ハンズオン】社内FAQ応答エージェント | [s4_5_faq_agent.py](s4_5_faq_agent.py) |

Python 3.12 で、リポジトリルートから `python -m pip install -r requirements.txt` を実行します。
各サンプルには `GOOGLE_API_KEY` が必要です（Key）。ルートの `.env` またはシェル環境に設定してください。

## 4.1 の CLI 手順

4.1 に対応するサンプルスクリプトはありません。ルートで次を実行し、`adk create` の対話で AI Studio を選んで API キーを入力してください。

```bash
adk create hello_agent --model gemini-2.5-flash
adk run hello_agent "こんにちは。あなたは何ができますか。1文で答えてください。"
```

## サンプルの実行

```bash
python -m ch04.s4_2_core_concepts
python -m ch04.s4_5_faq_agent
```

- `InMemoryMemoryService` は空白などで区切られた単語を照合するため、日本語の自然文はほとんどヒットしません。英単語を含む `VPN error 619` の例と比べてください。
- 4.4 の2本は Google Search を実際に実行します（Srch）。回答や引用元はその時点の Web に依存します。混在例には API エラーを観察する構成も含まれます。
- モデルを変更するには、各スクリプトの `model=` に指定された文字列を書き換えます。
- `s4_3b_retry.py` の `RetryConfig(max_attempts=4, initial_delay=0.2, jitter=0.0)` と Plugin の `max_retries=3` は、この例の動作を観察するための設定値です。本文で説明する既定値とは異なります。
