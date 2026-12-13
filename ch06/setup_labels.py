"""第6章 6.6節『【ハンズオン】ヘルプデスクをシステムに接続する』

不足しているラベルを用意する。実行例（GH）: python -m ch06.setup_labels --dry-run
"""
import argparse

from ch06._tickets import request, require_status, ticket_repo

LABELS = {"helpdesk": "0075ca", "needs-approval": "fbca04", "approved": "0e8a16"}


def setup_labels(*, dry_run: bool) -> None:
    print("対象:", ticket_repo())
    for name, color in LABELS.items():
        response = request("GET", f"labels/{name}")
        if response.status_code == 200:
            print("設定済み:", name)
            continue
        require_status(response, 404, f"{name} の確認")
        if dry_run:
            print("作成予定:", name)
            continue
        created = request("POST", "labels", json={"name": name, "color": color})
        require_status(created, 201, f"{name} の作成")
        print("作成済み:", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="チケット用のラベルを用意します。")
    parser.add_argument("--dry-run", action="store_true", help="不足分の確認だけを行う")
    setup_labels(dry_run=parser.parse_args().dry_run)
