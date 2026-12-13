"""第7章 7.2節『単体テスト・統合テスト・E2Eテスト』

子プロセスでソケットの遮断と例外指定を試します。
実行: python -m pytest ch07/s7_2_socket_guard.py
前提: Off（ループバックが必要）
"""

import subprocess
import sys
import textwrap


def _run_pytest(tmp_path, source: str, *args: str) -> subprocess.CompletedProcess:
    test_file = tmp_path / "test_inner.py"
    test_file.write_text(textwrap.dedent(source), encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "pytest", str(test_file), "-q", *args],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_disable_socket_blocks_at_socket_creation(tmp_path):
    """(a) --disable-socket 下では socket.socket() が SocketBlockedError になる。"""
    result = _run_pytest(
        tmp_path,
        """
        import socket
        import pytest
        import pytest_socket

        def test_external_connection_is_blocked():
            with pytest.raises(pytest_socket.SocketBlockedError):
                socket.create_connection(("192.0.2.1", 443), timeout=1)
        """,
        "--disable-socket",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout


def test_allow_hosts_permits_localhost_only(tmp_path):
    """(b) --allow-hosts=127.0.0.1 で localhost だけ通り、他ホストは connect で落ちる。"""
    result = _run_pytest(
        tmp_path,
        """
        import socket
        import pytest
        import pytest_socket

        def test_localhost_allowed_but_external_blocked():
            # 127.0.0.1 はリッスン中のポートに実接続できる
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            port = server.getsockname()[1]
            client = socket.create_connection(("127.0.0.1", port), timeout=1)
            client.close()
            server.close()

            # 許可外ホストへの connect は SocketConnectBlockedError
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            with pytest.raises(pytest_socket.SocketConnectBlockedError):
                sock.connect(("10.255.255.1", 443))
            sock.close()
        """,
        "--disable-socket",
        "--allow-hosts=127.0.0.1",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout


def test_enable_socket_marker_overrides_disable(tmp_path):
    """(c) @pytest.mark.enable_socket を付けたテストだけ遮断を解除できる。"""
    result = _run_pytest(
        tmp_path,
        """
        import socket
        import pytest

        @pytest.mark.enable_socket
        def test_socket_creation_allowed_by_marker():
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.close()
        """,
        "--disable-socket",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout
