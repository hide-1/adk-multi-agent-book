"""オフライン検証を実行する Python プロセスのソケットを制限する。"""

import ipaddress
import socket
import sys
from functools import wraps


def _as_ip(host):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _is_localhost(host):
    return host in ("localhost", "localhost.", b"localhost", b"localhost.")


def _check_address(sock, address):
    if sock.family == socket.AF_UNIX or address is None:
        return
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        host = address[0]
        ip = _as_ip(host)
        if _is_localhost(host) or (ip is not None and ip.is_loopback):
            return
    raise PermissionError("オフライン検証ではループバック以外のソケット通信は禁止です")


def _check_before_address_conversion(method, address_index):
    @wraps(method)
    def guarded(sock, *args, **kwargs):
        address = args[address_index] if len(args) > address_index else kwargs.get("address")
        _check_address(sock, address)
        return method(sock, *args, **kwargs)

    return guarded


def _check_sendto(method):
    @wraps(method)
    def guarded(sock, *args):
        _check_address(sock, args[-1] if len(args) >= 2 else None)
        return method(sock, *args)

    return guarded


def _guard_socket(event, args):
    if event in ("socket.bind", "socket.connect", "socket.sendto", "socket.sendmsg"):
        _check_address(*args)

    if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        host = args[0]
        if host is None or _is_localhost(host):
            return
        ip = _as_ip(host)
        # IP の正引きは DNS を使わない。逆引きはループバックだけ許可する。
        if ip is not None and (event != "socket.gethostbyaddr" or ip.is_loopback):
            return
        raise PermissionError("オフライン検証では外部ホストの名前解決は禁止です")

    if event == "socket.getnameinfo":
        host = args[0][0]
        ip = _as_ip(host)
        if ip is None or not ip.is_loopback:
            raise PermissionError("オフライン検証では外部ホストの逆引きは禁止です")


if __name__ == "sitecustomize":
    sys.addaudithook(_guard_socket)
    # ソケット実装がホスト名を解決する前にも宛先を確認する。
    for name in ("bind", "connect", "connect_ex"):
        setattr(socket.socket, name, _check_before_address_conversion(getattr(socket.socket, name), 0))
    socket.socket.sendto = _check_sendto(socket.socket.sendto)
    if hasattr(socket.socket, "sendmsg"):
        socket.socket.sendmsg = _check_before_address_conversion(socket.socket.sendmsg, 3)
