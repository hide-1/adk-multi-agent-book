"""第6章 6.6節『【ハンズオン】ヘルプデスクをシステムに接続する』

起票記録から対象を確認し、指定時のみ閉じる。実行例（GH）: python -m ch06.cleanup
"""
import argparse
import re

from ch06._tickets import (
    GITHUB_API, issue_marker, read_records, request, require_status, ticket_repo, write_records,
)


def skip_reason(record: dict, issue: dict) -> str:
    expected = f"{GITHUB_API}/repos/{record['repo']}"
    if (issue.get("repository_url") or "").lower() != expected.lower():
        return "リポジトリが一致しません"
    if issue.get("number") != record["number"] or "pull_request" in issue:
        return "対象の Issue を確認できません"
    if issue.get("state") != "open":
        return "open ではありません"
    nonce = record.get("nonce")
    if not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce):
        return "記録に有効な nonce がありません"
    marker = issue_marker(record["run_id"], nonce)
    if marker not in (issue.get("body") or "").splitlines():
        return "本文の起票マーカーが一致しません"
    return ""


def cleanup(*, apply: bool = False) -> None:
    repo = ticket_repo()
    records = read_records()
    if any(r["repo"] != repo for r in records):
        raise SystemExit("TICKET_REPO と異なる起票記録があります。何も変更しません。")
    print(f"{repo} の対象は {len(records)} 件です。")
    skipped = []
    for index, record in enumerate(records):
        number = record["number"]
        print(f"#{number}  {record['created_at']}  {record['run_id']}")
        if apply:
            current = request("GET", f"issues/{number}")
            require_status(current, 200, f"#{number} の照会")
            reason = skip_reason(record, current.json())
            if reason:
                print(f"#{number} をスキップしました（{reason}）。記録を残します。")
                skipped.append(record)
                continue
            result = request("PATCH", f"issues/{number}", json={"state": "closed"})
            require_status(result, 200, f"#{number} のクローズ")
            if result.json().get("state") != "closed":
                raise SystemExit(f"#{number} のクローズを確認できません。")
            write_records(skipped + records[index + 1:])
            print(f"#{number} を閉じました。")
    if not apply:
        print("確認のみ。閉じるには --apply を指定してください。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="記録した Issue を確認します。")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="対象を閉じる")
    mode.add_argument("--dry-run", action="store_true", help="対象を表示するだけ（既定）")
    cleanup(apply=parser.parse_args().apply)
