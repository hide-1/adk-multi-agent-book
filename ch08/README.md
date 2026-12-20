# 第8章 セキュリティとガードレール

予算上限による暴走防止、承認ゲートと出力契約、ガードレール Plugin の実行順を手元で確認できます。

## 節とファイル

リポジトリ直下で実行します。**Off** は API キー・外部通信不要です。**Key** は共通の `common.harness` がシェル環境変数またはリポジトリ直下の `.env` から `GOOGLE_API_KEY` を読み込み、Gemini API を呼び出します。

| 節 | ファイル | 前提 | 確かめること |
| --- | --- | --- | --- |
| 8.1 | [s8_1_cost_governor.py](s8_1_cost_governor.py) | Off | 予算上限と計測情報が欠けた場合の停止 |
| 8.2 | [s8_2_approval_gate.py](s8_2_approval_gate.py) | Off | 件数制限、承認待ち、承認・却下、宣言漏れ |
| 8.2 | [s8_2_output_contract.py](s8_2_output_contract.py) | Off | 送信用スキーマと受け取り時の厳格な検証 |
| 8.2 | [s8_2_contract_live.py](s8_2_contract_live.py) | Off → Key | 固定応答と Gemini で `state` の値を検証 |
| 8.2 | [s8_2_approval_roundtrip.py](s8_2_approval_roundtrip.py) | Key | 承認イベントに応答し、更新の有無を確認 |
| 8.4 | [s8_4_plugin_order.py](s8_4_plugin_order.py) | Off | 先行する Plugin が応答を返した場合の処理順 |

## オフラインで試す

```bash
python -m ch08.s8_1_cost_governor
python -m ch08.s8_2_approval_gate
python -m ch08.s8_2_output_contract
python -m ch08.s8_4_plugin_order
```

`s8_1_cost_governor.py` の単価表 `PRICE_PER_1M` は [`common/harness.py`](../common/harness.py) の `DEFAULT_MODEL` に連動しており、本文の例示用単価（入力 $0.30・出力 $2.50 / 100万トークン）と模擬イベントで予算超過や fail-closed の挙動を確認します。

## Gemini を使う例（任意）

```bash
python -m ch08.s8_2_contract_live
python -m ch08.s8_2_approval_roundtrip
```

- 既定モデルは `gemini-3.6-flash` で、リポジトリ直下の `.env`（またはシェル環境変数）の `GEMINI_MODEL` でまとめて変更できます。
- `GOOGLE_API_KEY` が未設定の場合、`s8_2_contract_live.py` は前半の固定応答確認のあとに、`s8_2_approval_roundtrip.py` は開始時に `SKIP` と表示して正常終了します。
- `s8_2_contract_live.py` のオンライン部分では前回のスコアを `100` として検証しています（オフライン側には `80` の検証が残っています）。
- `s8_2_approval_roundtrip.py` の更新先はメモリ上のリストです。
