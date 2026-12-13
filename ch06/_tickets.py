"""第6章 6.6節『【ハンズオン】ヘルプデスクをシステムに接続する』

GitHub Issues への起票、記録、照会と承認を扱う（GH）。
利用例（Key＋GH）: python -m ch06.s6_6_itsm
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests
from dotenv import load_dotenv

GITHUB_API = "https://api.github.com"
RECORDS = Path(__file__).with_name(".created_issues.json")
RUN_ID = uuid4().hex


def ticket_repo() -> str:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    repo = os.getenv("TICKET_REPO", "").strip()
    if (
        not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo)
        or repo.lower().startswith(("your-name/", "your-org/"))
        or repo.split("/")[1] in {".", ".."}
    ):
        raise SystemExit("TICKET_REPO に専用のテスト用リポジトリを 所有者名/リポジトリ名 で設定してください。")
    return repo


def github_token() -> str:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise SystemExit("GITHUB_TOKEN にテスト用リポジトリの Issues を読み書きできる PAT を設定してください。")
    return token


def request(method: str, path: str, **kwargs) -> requests.Response:
    repo = ticket_repo()
    token = github_token()
    try:
        return requests.request(
            method, f"{GITHUB_API}/repos/{repo}/{path}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            timeout=10, allow_redirects=False, **kwargs,
        )
    except requests.RequestException:
        raise SystemExit("GitHub と通信できません。接続を確認し、再実行前に GitHub で処理結果を確認してください。") from None


def require_status(response: requests.Response, expected: int, action: str) -> None:
    if response.status_code != expected:
        raise SystemExit(f"{action}に失敗しました（HTTP {response.status_code}）。リポジトリと権限を確認してください。")


def read_records() -> list[dict]:
    try:
        records = json.loads(RECORDS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise SystemExit(f"{RECORDS.name} を読み込めません。内容と権限を確認してください。") from None
    if not isinstance(records, list) or not all(
        isinstance(r, dict) and type(r.get("number")) is int and r["number"] > 0
        and all(isinstance(r.get(k), str) and r[k] for k in ("repo", "run_id", "created_at"))
        for r in records
    ):
        raise SystemExit(f"{RECORDS.name} の記録形式が不正です。")
    return records


def write_records(records: list[dict]) -> None:
    temp = RECORDS.with_suffix(".json.tmp")
    try:
        temp.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
        temp.replace(RECORDS)
    except OSError:
        raise SystemExit(f"{RECORDS.name} を更新できません。GitHub 側の状態を確認してください。") from None


def get_ticket(number: int) -> dict:
    """チケットを1件照会する。番号・件名・状態・ラベル・本文の要点を返す。

    Args:
        number: チケット番号。
    """
    resp = request("GET", f"issues/{number}")
    if resp.status_code == 404:
        return {
            "status": "error",
            "message": f"チケット #{number} は存在しません。番号を確認してください。",
        }
    if resp.status_code != 200:
        return {
            "status": "error",
            "message": f"チケットシステムに接続できません（HTTP {resp.status_code}）。",
        }
    issue = resp.json()
    return {
        "status": "ok",
        "number": issue["number"],
        "title": issue["title"],
        "state": issue["state"],
        "labels": [label["name"] for label in issue["labels"]],
        "body": (issue["body"] or "")[:500],
    }


def issue_marker(run_id: str, nonce: str) -> str:
    return f"<!-- ch06-ticket run={run_id} nonce={nonce} -->"


def create_ticket(title: str, body: str, labels: list[str]) -> dict:
    """チケットを起票する。起票できたらチケット番号を返す。

    Args:
        title: チケットの件名。何の依頼かが一覧で分かる1行にする。
        body: 問い合わせの内容・これまでの調査結果・依頼事項。
        labels: 分類ラベル。人の承認が必要な依頼は "needs-approval" を含める。
    """
    repo = ticket_repo()
    if any(record["repo"] != repo for record in read_records()):
        raise SystemExit("以前の TICKET_REPO に戻し、記録された Issue を片付けてから起票してください。")
    nonce = uuid4().hex
    body = f"{body}\n\n{issue_marker(RUN_ID, nonce)}"
    resp = request("POST", "issues", json={"title": title, "body": body, "labels": labels})
    if resp.status_code != 201:
        return {
            "status": "error",
            "message": f"起票に失敗しました（HTTP {resp.status_code}）。時間をおいて再試行してください。",
        }
    issue = resp.json()
    try:
        records = read_records()
        records.append({
            "repo": repo, "number": issue["number"], "run_id": RUN_ID, "nonce": nonce,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        write_records(records)
    except SystemExit as exc:
        raise SystemExit(f"{repo} #{issue['number']} は起票済みです。手動で片付けてください。{exc}") from None
    return {"status": "ok", "number": issue["number"], "url": issue["html_url"]}


def approve_ticket(number: int) -> None:
    """デモ用に部門長役のラベル操作を行う。"""
    path = f"issues/{number}/labels"
    removed = request("DELETE", f"{path}/needs-approval")
    require_status(removed, 200, "needs-approval の取り外し")
    added = request("POST", path, json={"labels": ["approved"]})
    require_status(added, 200, "approved の追加")
