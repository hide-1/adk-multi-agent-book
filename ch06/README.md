# 第6章 実業務へのマルチエージェント適用（GitHub Issues を使うヘルプデスク）

第5章のヘルプデスクを GitHub Issues に接続し、照会・起票・承認フローと安全な片付けまでを体験できます。

> **実行前の重要な注意**
> 実行すると GitHub に実際の Issue が作成されます。Issues を有効にした**専用のテスト用リポジトリ**（非公開の空リポジトリ推奨）を用意してください。問い合わせ文と照会した Issue 本文の先頭 500 文字がモデルとログに渡るため、必ず架空のデータだけを使い、個人情報や秘密情報は入力しないでください。

## 節とファイル

| 節 | ファイル | 内容 | 前提 |
| --- | --- | --- | --- |
| 6.4 エージェントを既存システムのAPIに接続する | [s6_4_integration.py](s6_4_integration.py) | 照会用の起票、存在しない番号の照会、`ticket_agent` の定義、5万円超の経費精算を事前拒否するコールバック（モック） | Key＋GH |
| 6.6 【ハンズオン】ヘルプデスクをシステムに接続する | [s6_6_itsm.py](s6_6_itsm.py) | FAQ からの起票、承認依頼（2書式）、承認後の照会、一次受付への委譲 | Key＋GH |
| 6.4・6.6 共通チケット操作 | [_tickets.py](_tickets.py) | GitHub API 通信・認証、`get_ticket`、`create_ticket`、起票マーカーと記録の管理 | GH |
| 6.6 準備・片付け | [setup_labels.py](setup_labels.py)、[cleanup.py](cleanup.py) | 必要ラベルの作成と、記録に基づく安全なクローズ | GH |
| 6.6 オフライン確認 | [test_ch06_offline.py](test_ch06_offline.py) | 模擬応答を使ったオフライン検証 | Off |

### 本文からの整理ポイント

- 本文の 6.4・6.6 に分かれて登場する GitHub API 呼び出し・認証・設定読み込みは、共通モジュール [`_tickets.py`](_tickets.py) にまとめています。
- `get_ticket` は HTTP 200 で本文の先頭 500 文字までを取得し、HTTP 404 の場合は専用の未検出エラーを返します。`create_ticket` は POST 送信前に本文末尾へ識別用 HTML コメント（`run_id`・`nonce`）を付与し、HTTP 201 を確認したあとに Issue 番号などの起票記録を `ch06/.created_issues.json` に保存します。
- `s6_6_itsm.py` の照会担当は 6.4 の `ticket_agent` 定義を再利用しており、一次受付（`make_helpdesk()`）に組み込む際は ADK の親エージェント制約に合わせて同設定の別インスタンスを生成しています。

## 準備

リポジトリ直下で依存パッケージを導入し、同じ場所の `.env` またはシェル環境変数に次の値を設定します（キーやトークンをリポジトリにコミットしないでください）。

- **GH**: `TICKET_REPO` に専用テスト用リポジトリを `所有者名/リポジトリ名` 形式で指定します（`.env.example` の例 `your-name/helpdesk-test` を実際の値に置き換えてください）。`GITHUB_TOKEN` には、そのリポジトリだけを対象に Issues の読み書きを許可した fine-grained PAT を使います。手動承認するアカウントもラベルを変更できる権限が必要です。
- **Key**: `GOOGLE_API_KEY` に Google AI Studio の API キーを設定します（各エージェントの既定モデルは `gemini-3.6-flash` で、`.env` の `GEMINI_MODEL` でまとめて変更できます）。
- **Off**: 開発用依存パッケージ（`requirements-dev.txt`）を導入すれば、キーも外部通信も不要でオフラインテストを実行できます。

## 実行手順

すべてリポジトリ直下から順に実行します。起票記録ファイル（`ch06/.created_issues.json`）を共有するため、複数コマンドを同時に実行しないでください。

1. **ラベルの準備**: 不足しているラベルを確認し、作成します（既存ラベルは変更しません）。

   ```bash
   python -m ch06.setup_labels --dry-run
   python -m ch06.setup_labels
   ```

2. **6.4 の API 接続と経費精算チェック**: 照会用 Issue を 1 件起票し、照会・存在しない番号（99999）の確認・5万円超の経費精算拒否（モック）を試します。

   ```bash
   python -m ch06.s6_4_integration
   ```

3. **6.6 の FAQ 起票と承認フロー**: FAQ で答えられない問い合わせの起票と、書式の異なる 2 件の承認依頼を試します（起票件数はモデルの応答により変わります）。

   ```bash
   python -m ch06.s6_6_itsm
   ```

   承認依頼の URL が表示されたら、部門長役として GitHub で内容を確認し、`needs-approval` ラベルを外して `approved` を付けてから端末で Enter を押します。ラベル変更が確認できた場合だけ次の照会へ進みます。2 回目の承認依頼では、「承認を求める事項」と「承認後に残る手続き」の書き分けに注目してください。

   なお、`python -m ch06.s6_6_itsm --auto-approve` は人の判断を省いて自動でラベルを付け替える**デモ専用**オプションです（再実行すると新しい Issue が起票されます）。

4. **起票した Issue の片付け**: 記録された Issue を一覧で確認し、問題なければクローズします。

   ```bash
   python -m ch06.cleanup
   python -m ch06.cleanup --apply
   ```

   - 既定では対象一覧を表示するだけです。**記録ファイル `ch06/.created_issues.json` の内容を信頼できない場合は `--apply` を実行しないでください。** 記録ファイルは手動で編集せず、片付けが終わるまで `TICKET_REPO` を変更しないでください。
   - `--apply` は、全記録が現在の `TICKET_REPO` と一致することを確認してから各 Issue を取得し、リポジトリ・番号・本文中のマーカー（`run_id` / `nonce`）が一致して状態が `open` の Issue だけをクローズします。成功分だけ記録から外し、不一致やクローズ済みのものは理由を表示して記録に残します（Issue やラベル自体は削除しません）。
   - 通信や記録保存の途中で失敗した場合は、再実行前に GitHub 上で起票状況とラベルを確認し、記録に残らなかった Issue は GitHub 側で個別に閉じてください。

## オフライン確認

GitHub や Gemini API に接続せず、模擬応答で動作を検証できます。

```bash
python -m pytest ch06/test_ch06_offline.py --disable-socket
```
