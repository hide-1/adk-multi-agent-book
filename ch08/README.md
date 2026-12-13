# 第8章　安全とガードレール

リポジトリ直下で実行します。**Off** は API キーも外部通信も不要です。
**Key** は共通の `common.harness` が環境変数またはリポジトリ直下の `.env` から
`GOOGLE_API_KEY` を読み込みます。キーがあると Gemini を呼び出し、料金が発生する場合があります。

| 節 | ファイル | 前提 | 確かめること |
|---|---|---|---|
| 8.1 | `s8_1_cost_governor.py` | Off | 予算上限と計測情報が欠けた場合の停止 |
| 8.2 | `s8_2_approval_gate.py` | Off | 件数制限、承認待ち、承認・却下、宣言漏れ |
| 8.2 | `s8_2_output_contract.py` | Off | 送信用スキーマと受け取り時の厳格な検証 |
| 8.2 | `s8_2_contract_live.py` | Off → Key | 固定応答と Gemini で state の値を検証 |
| 8.2 | `s8_2_approval_roundtrip.py` | Key | 承認イベントに応答し、更新の有無を確認 |
| 8.4 | `s8_4_plugin_order.py` | Off | 先行する Plugin が応答を返した場合の処理順 |

## オフラインで試す

```sh
python -m ch08.s8_1_cost_governor
python -m ch08.s8_2_approval_gate
python -m ch08.s8_2_output_contract
python -m ch08.s8_4_plugin_order
```

コスト計算には例示用の単価と人工イベントを使います。実際の請求額の算出には使えません。

## Gemini を使う例（任意）

```sh
python -m ch08.s8_2_contract_live
python -m ch08.s8_2_approval_roundtrip
```

キー未設定時は、1本目は固定応答の確認後に、2本目は開始時に `SKIP` と表示して正常終了します。
1本目のオンライン部分では前回のスコアを100としています。2本目の更新先はメモリ上のリストです。
