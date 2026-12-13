"""第7章 7.5節『トレースを起点にデバッグする』

ローカルの ADK API サーバーでセッションと実行イベントを確認します。
実行: python -m pytest ch07/s7_5_api_server.py
前提: Off（ループバックが必要）
"""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ADK_BIN = Path(sys.executable).parent / "adk"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _request(method: str, url: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


@pytest.fixture(scope="module")
def server_url():
    port = _free_port()
    env = dict(os.environ)
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        env.pop(key, None)
    proc = subprocess.Popen(
        [
            str(ADK_BIN), "api_server",
            "--port", str(port),
            "--no-reload",
            "--session_service_uri", "memory://",
            "ch07",
        ],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):  # 起動待ち（最大60秒）
            try:
                _request("GET", f"{url}/list-apps")
                break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("adk api_server did not start in time")
        yield url
    finally:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=15)


def test_list_apps_discovers_helpdesk_app(server_url):
    # ADK は同じ階層のデータ用ディレクトリも一覧に含めることがある。
    apps = _request("GET", f"{server_url}/list-apps")
    assert isinstance(apps, list)
    assert all(isinstance(name, str) for name in apps)
    assert "helpdesk_app" in apps


def test_create_session_with_initial_state_and_read_back(server_url):
    # 自動採番: ボディは {"state": {...}} のラップ形式（CreateSessionRequest）
    created = _request(
        "POST",
        f"{server_url}/apps/helpdesk_app/users/u1/sessions",
        {"state": {"target_ticket_count": 5}},
    )
    assert created["appName"] == "helpdesk_app"
    assert created["userId"] == "u1"
    assert created["state"] == {"target_ticket_count": 5}
    assert created["events"] == []

    # GET で state を読み戻せる
    fetched = _request(
        "GET",
        f"{server_url}/apps/helpdesk_app/users/u1/sessions/{created['id']}",
    )
    assert fetched["state"] == {"target_ticket_count": 5}


def test_create_session_with_explicit_id_takes_bare_state_body(server_url):
    # 明示 ID 指定: ボディは state 辞書そのもの（ラップすると二重にネストされる）
    created = _request(
        "POST",
        f"{server_url}/apps/helpdesk_app/users/u1/sessions/my-session-01",
        {"target_ticket_count": 5},
    )
    assert created["id"] == "my-session-01"
    assert created["state"] == {"target_ticket_count": 5}


def test_run_endpoint_completes_without_api_key(server_url):
    created = _request(
        "POST",
        f"{server_url}/apps/helpdesk_app/users/u2/sessions",
        {"state": {"target_ticket_count": 5}},
    )
    events = _request(
        "POST",
        f"{server_url}/run",
        {
            "appName": "helpdesk_app",
            "userId": "u2",
            "sessionId": created["id"],
            "newMessage": {
                "role": "user",
                "parts": [{"text": "来月から週4日リモートワークにしたいのですが、申請できますか。"}],
            },
        },
    )
    # ScriptedModel の台本どおり: ツール呼び出し → ツール応答 → 最終テキスト
    calls = [
        p["functionCall"]["name"]
        for e in events
        for p in e["content"]["parts"]
        if "functionCall" in p
    ]
    assert calls == ["lookup_rules"]
    final_texts = [
        p["text"]
        for e in events
        for p in e["content"]["parts"]
        if "text" in p
    ]
    assert final_texts == ["規程（RULE-010）では週3日を上限としています。そのため、現状では承認できません。"]
