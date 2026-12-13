# 第2章 マルチエージェントの設計パターン

| 節 | ファイル |
| --- | --- |
| 2.3 Sequentialパターン | [s2_3_sequential.py](s2_3_sequential.py) |
| 2.4 Parallelパターン | [s2_4_parallel.py](s2_4_parallel.py) |
| 2.5 Loopパターン | [s2_5_loop.py](s2_5_loop.py) |
| 2.6 Coordinatorパターン | [s2_6_coordinator.py](s2_6_coordinator.py) |
| 2.7 Hierarchical Task Decompositionパターン | [s2_7_hierarchical.py](s2_7_hierarchical.py) |
| 2.8 Review and Critiqueパターン | [s2_8_review_critique.py](s2_8_review_critique.py) |
| 2.9 Swarmパターン | [s2_9_swarm.py](s2_9_swarm.py) |

Python 3.12 で、リポジトリルートから `python -m pip install -r requirements.txt` を実行します。
ルートの `.env` またはシェル環境に `GOOGLE_API_KEY` を設定してください（Key）。
既定モデルは `gemini-2.5-flash` です。`LAB_MODEL` で変更できます。

```bash
python -m ch02.s2_3_sequential
python -m ch02.s2_5_loop
```

ADK 2.7.0 で `SequentialAgent`・`ParallelAgent`・`LoopAgent` を使う例では
`DeprecationWarning` が出る場合があります。想定された警告です。

| 例 | 周回上限 | 上限まで進んだ場合のモデル呼び出しの目安 |
| --- | ---: | --- |
| 2.5 Loop | 5 | 3役 × 5周で約15回 |
| 2.8 Review and Critique | 3 | 2役 × 3周で約6回 |
| 2.9 Swarm | 4 | 並列3役と合意判定1役 × 4周で約16回 |

早期終了やツール呼び出し後の応答生成によって、実際の回数は変わります。
