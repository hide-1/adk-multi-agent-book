"""第6章 6.6節『【ハンズオン】ヘルプデスクをシステムに接続する』

GitHub の応答を模擬して確認する。実行（Off）: python -m pytest ch06/test_ch06_offline.py
"""
from datetime import datetime
from unittest.mock import Mock

import pytest
import requests

from ch06 import _tickets as tickets
from ch06.cleanup import cleanup
from ch06.s6_6_itsm import confirm_approval
from ch06.setup_labels import LABELS, setup_labels

REPO = "example/helpdesk-test"


def response(status, **data):
    return Mock(status_code=status, json=lambda: data)


@pytest.fixture(autouse=True)
def api(monkeypatch, tmp_path):
    monkeypatch.setattr(tickets, "RECORDS", tmp_path / "records.json")
    monkeypatch.setattr(tickets, "load_dotenv", lambda path: None)
    monkeypatch.setenv("TICKET_REPO", REPO)
    monkeypatch.setenv("GITHUB_TOKEN", "dummy")
    mock = Mock()
    monkeypatch.setattr(requests, "request", mock)
    return mock


@pytest.mark.parametrize("repo", ["", "your-name/helpdesk-test", "owner/..", "owner/repo/issues"])
def test_invalid_repo(api, monkeypatch, repo):
    monkeypatch.setenv("TICKET_REPO", repo)
    with pytest.raises(SystemExit, match="TICKET_REPO"):
        setup_labels(dry_run=False)
    api.assert_not_called()


def test_connection_error(api):
    api.side_effect = requests.Timeout()
    with pytest.raises(SystemExit, match="通信"):
        tickets.get_ticket(1)


def test_setup_labels(api):
    existing = {"approved"}
    created = []

    def github(method, url, **kwargs):
        if method == "GET":
            return response(200 if url.split("/")[-1] in existing else 404)
        assert method == "POST"
        name = kwargs["json"]["name"]
        created.append(name)
        existing.add(name)
        return response(201)

    api.side_effect = github
    setup_labels(dry_run=True)
    assert not created
    setup_labels(dry_run=False)
    setup_labels(dry_run=False)
    assert existing == set(LABELS)
    assert created == ["helpdesk", "needs-approval"]


def seed(api):
    api.side_effect = [response(201, number=n, html_url=f"issues/{n}") for n in (3, 7)]
    for _ in range(2):
        tickets.create_ticket("件名", "内容", ["helpdesk"])
    records = tickets.read_records()
    assert len({r["nonce"] for r in records}) == 2
    for call, record in zip(api.call_args_list, records, strict=True):
        assert call.kwargs["json"]["body"] == marked_body(record)
    api.reset_mock(side_effect=True)
    return tickets.read_records()


def marked_body(record):
    return f"内容\n\n<!-- ch06-ticket run={record['run_id']} nonce={record['nonce']} -->"


def open_issue(record, **changes):
    data = dict(repository_url=f"{tickets.GITHUB_API}/repos/{REPO}",
                number=record["number"], body=marked_body(record), state="open")
    return response(200, **(data | changes))


@pytest.mark.parametrize("case", ["nonce", "missing", "closed", "repository", "legacy"])
def test_cleanup_retains_unverified_issue(api, capsys, case):
    records = seed(api)
    changes = {
        "nonce": {"body": marked_body(records[0]).replace(records[0]["nonce"], records[1]["nonce"])},
        "missing": {"body": "内容"},
        "closed": {"state": "closed"},
        "repository": {"repository_url": f"{tickets.GITHUB_API}/repos/example/other"},
        "legacy": {},
    }
    first = open_issue(records[0], **changes[case])
    if case == "legacy":
        del records[0]["nonce"]
        tickets.write_records(records)
    api.side_effect = [first, open_issue(records[1]), response(200, state="closed")]
    cleanup(apply=True)
    assert "#3 をスキップ" in capsys.readouterr().out
    assert [c.args[0] for c in api.call_args_list] == ["GET", "GET", "PATCH"]
    assert api.call_args.args[1].endswith("/issues/7")
    assert tickets.read_records() == records[:1]


def test_append_and_cleanup(api):
    records = seed(api)
    assert [r["number"] for r in records] == [3, 7]
    for record in records:
        assert record["repo"] == REPO
        assert record["run_id"] == tickets.RUN_ID
        assert datetime.fromisoformat(record["created_at"]).tzinfo
    cleanup()
    api.assert_not_called()
    assert tickets.read_records() == records
    api.side_effect = [result for r in records for result in (
        open_issue(r), response(200, state="closed")
    )]
    cleanup(apply=True)
    assert [call.args for call in api.call_args_list] == [
        (method, f"{tickets.GITHUB_API}/repos/{REPO}/issues/{n}")
        for n in (3, 7) for method in ("GET", "PATCH")
    ]
    assert all(call.kwargs["json"] == {"state": "closed"} for call in api.call_args_list[1::2])
    assert tickets.read_records() == []


def test_mixed_repositories_stop_before_first_close(api):
    records = seed(api)
    records[1]["repo"] = "example/other"
    tickets.write_records(records)
    with pytest.raises(SystemExit, match="TICKET_REPO"):
        cleanup(apply=True)
    api.assert_not_called()
    assert tickets.read_records() == records


def test_partial_cleanup(api):
    records = seed(api)
    api.side_effect = [open_issue(records[0]), response(200, state="closed"),
                       open_issue(records[1]), response(403)]
    with pytest.raises(SystemExit, match="403"):
        cleanup(apply=True)
    assert tickets.read_records() == records[1:]


def issue(*labels):
    return response(200, number=3, title="申請", state="open",
                    labels=[{"name": name} for name in labels], body="例" * 600)


def test_manual_approval(api, monkeypatch):
    prompt = Mock(return_value="")
    monkeypatch.setattr("builtins.input", prompt)
    api.return_value = issue("approved")
    assert confirm_approval([3]) == 3
    prompt.assert_called_once()
    assert api.call_count == 1 and api.call_args.args[0] == "GET"
    assert len(tickets.get_ticket(3)["body"]) == 500


@pytest.mark.parametrize("labels", [[], ["needs-approval"], ["needs-approval", "approved"]])
def test_incomplete_approval(api, monkeypatch, labels):
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    api.return_value = issue(*labels)
    with pytest.raises(SystemExit, match="承認を確認できません"):
        confirm_approval([3])


def test_auto_approval(api):
    api.side_effect = [response(200), response(200), issue("approved")]
    assert confirm_approval([3], auto_approve=True) == 3
    assert [c.args[0] for c in api.call_args_list] == ["DELETE", "POST", "GET"]


@pytest.mark.parametrize("statuses", [[403], [200, 403]])
def test_label_failure(api, statuses):
    api.side_effect = [response(status) for status in statuses]
    with pytest.raises(SystemExit, match="403"):
        confirm_approval([3], auto_approve=True)
    assert api.call_count == len(statuses)


def test_repo_change_before_creation(api, monkeypatch):
    records = seed(api)
    monkeypatch.setenv("TICKET_REPO", "example/other")
    with pytest.raises(SystemExit, match="TICKET_REPO"):
        tickets.create_ticket("件名", "内容", ["helpdesk"])
    api.assert_not_called()
    assert tickets.read_records() == records


def test_failed_creation_has_no_record(api):
    api.return_value = response(403)
    assert tickets.create_ticket("件名", "内容", ["helpdesk"])["status"] == "error"
    assert not tickets.RECORDS.exists()


def test_invalid_record_stops_cleanup(api):
    tickets.RECORDS.write_text('[{"number": true}]', encoding="utf-8")
    with pytest.raises(SystemExit, match="記録形式"):
        cleanup(apply=True)
    api.assert_not_called()
