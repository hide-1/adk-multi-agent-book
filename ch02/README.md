# 第2章 マルチエージェントの設計パターン

第2章で紹介する 7 つの設計パターンの最小実装です。

| 節 | ファイル |
| --- | --- |
| 2.3 Sequentialパターン | [s2_3_sequential.py](s2_3_sequential.py) |
| 2.4 Parallelパターン | [s2_4_parallel.py](s2_4_parallel.py) |
| 2.5 Loopパターン | [s2_5_loop.py](s2_5_loop.py) |
| 2.6 Coordinatorパターン | [s2_6_coordinator.py](s2_6_coordinator.py) |
| 2.7 Hierarchical Task Decompositionパターン | [s2_7_hierarchical.py](s2_7_hierarchical.py) |
| 2.8 Review and Critiqueパターン | [s2_8_review_critique.py](s2_8_review_critique.py) |
| 2.9 Swarmパターン | [s2_9_swarm.py](s2_9_swarm.py) |

## 準備と実行

リポジトリ直下で依存パッケージ（`requirements.txt`）を導入し、リポジトリ直下の `.env` またはシェル環境に `GOOGLE_API_KEY` を設定して実行します（前提: **Key**）。

```bash
python -m ch02.s2_3_sequential
python -m ch02.s2_5_loop
```

- 既定モデルは `gemini-3.6-flash` です。リポジトリ直下の `.env` またはシェル環境変数で `GEMINI_MODEL`（後方互換の `LAB_MODEL` も可）を設定すると、第2章を含む全章のサンプルで使うモデルをまとめて切り替えられます（詳細は [ルート README](../README.md) を参照してください）。
- ADK 2.7.0 では `SequentialAgent`・`ParallelAgent`・`LoopAgent` を使う例で `DeprecationWarning` が出ることがありますが、動作に影響はありません。
- 2.7 節の `s2_7_hierarchical.py` では、実行時の出力が長くなりすぎないよう、子エージェント `SectionResearcher` の指示に「200字程度」の目安を加えています。

## 反復を含む例の呼び出し回数の目安

| 例 | 周回上限 | 上限まで進んだ場合のモデル呼び出しの目安 |
| --- | ---: | --- |
| 2.5 Loop | 5 | 3役 × 5周で約15回 |
| 2.8 Review and Critique | 3 | 2役 × 3周で約6回 |
| 2.9 Swarm | 4 | 並列3役＋合意判定1役 × 4周で約16回 |

早期終了やツール呼び出し後の応答生成によって、実際の回数は前後します。
