"""One open connection per provider, instead of a new one for every step.

A Code turn asks the model dozens of times, and urllib closes the connection after each: every step
began with a TCP and TLS handshake, two or three round trips, before the provider read a word of it
(docs/inference-audit.md puts it at 100 to 300 ms).

This sits under urllib rather than replacing it, so what the gateway relies on stays as it was: the
redirect that drops keys, Stop closing the socket, the watchdog. Only a request marked by `keep()` uses
it; everything else, a redirected request included, gets a connection of its own.

A request is sent a second time only when sending it failed. Once it has all gone out the provider may
be answering, and asking again would pay twice; that failure is raised, for the gateway's own retries.
"""
from __future__ import annotations

import http.client
import select
import threading
import time
import urllib.error
import urllib.request

# Providers' front doors hold an idle connection for a minute or more; past this it is likely gone.
IDLE_S = 55.0
MOST_IDLE = 4           # per host: helpers run side by side
# The model on this computer has no handshake worth saving.
KEEPS = {"https"}
# After "[DONE]" a reply has its last, empty chunk left to read. It is waited for on another thread: on
# the turn's own it cost 40 ms a step against a server slow to send it, more than the handshake saved.
# Not for long, though: a reply left half way is still being written, and paid for, until it is closed.
_LAST_BYTES_S = 0.5
_LAST_BYTES = 65_536

_lock = threading.Lock()
_idle: "dict[tuple, list[tuple[float, http.client.HTTPConnection]]]" = {}


def keep(req) -> None:
    if isinstance(req, urllib.request.Request):         # a plain address is a one-off
        req.primnox_keep = True


def _usable(conn: http.client.HTTPConnection, since: float) -> bool:
    if conn.sock is None or conn.sock.fileno() < 0 or time.monotonic() - since > IDLE_S:
        return False
    try:
        # Nothing should be waiting on an idle connection: what is, is the other side closing it.
        return not select.select([conn.sock], [], [], 0)[0]
    except (OSError, ValueError):
        return False


def _take(key: tuple) -> http.client.HTTPConnection | None:
    while True:
        with _lock:
            waiting = _idle.get(key)
            if not waiting:
                return None
            since, conn = waiting.pop()             # the newest: the likeliest to be alive
        if _usable(conn, since):
            return conn
        conn.close()


def _give_back(key: tuple, conn: http.client.HTTPConnection) -> None:
    now = time.monotonic()
    with _lock:
        waiting = _idle.setdefault(key, [])
        waiting.append((now, conn))
        gone = [c for s, c in waiting if now - s > IDLE_S] + [c for _s, c in waiting[:-MOST_IDLE]]
        waiting[:] = [(s, c) for s, c in waiting if c not in gone]
    for c in gone:
        c.close()


def close_all() -> None:
    with _lock:
        conns = [c for waiting in _idle.values() for _s, c in waiting]
        _idle.clear()
    for c in conns:
        c.close()


class _Reply(http.client.HTTPResponse):
    """Gives its connection back when it is closed, if it was read to the end."""
    conn: http.client.HTTPConnection | None = None
    key: tuple = ()

    def _read_out(self, conn) -> bool:
        try:
            conn.sock.settimeout(_LAST_BYTES_S)
            until, left = time.monotonic() + _LAST_BYTES_S, _LAST_BYTES
            while left > 0 and not self.isclosed() and time.monotonic() < until:
                got = len(self.read1(left))
                if not got:
                    break
                left -= got
        except Exception:                                      # noqa: BLE001
            return False
        return self.isclosed()

    def close(self) -> None:
        conn, self.conn = self.conn, None                      # once, whoever closes it first
        if conn is None:
            return super().close()
        sock = conn.sock
        # Cut by Stop or the watchdog (gateway._cut): the socket is gone, or no longer to be trusted.
        whole = sock is not None and sock.fileno() >= 0 and not self.will_close
        if whole and not self.isclosed():
            threading.Thread(target=self._finish, args=(conn,), daemon=True).start()
        else:
            self._done(conn, whole)

    def _finish(self, conn) -> None:
        self._done(conn, self._read_out(conn))

    def _done(self, conn, whole: bool) -> None:
        super().close()
        if whole:
            _give_back(self.key, conn)
        else:
            conn.close()


def _open(req, make):
    key = (req.type, req.host)
    headers = dict(req.unredirected_hdrs)
    headers.update({k: v for k, v in req.headers.items() if k not in headers})
    headers = {k.title(): v for k, v in headers.items()} | {"Connection": "keep-alive"}
    try:
        while True:
            conn = _take(key)
            used = conn is not None
            if conn is None:
                conn = make(req.host, timeout=req.timeout)
                conn.response_class = _Reply
            else:
                conn.timeout = req.timeout
                conn.sock.settimeout(req.timeout if isinstance(req.timeout, (int, float)) else None)
            try:
                conn.request(req.get_method(), req.selector, req.data, headers)
            except OSError:
                conn.close()
                if used:
                    continue                                   # it had closed; nothing was asked yet
                raise
            break
        try:
            reply = conn.getresponse()
        except BaseException:
            conn.close()
            raise
    except OSError as exc:
        raise urllib.error.URLError(exc) from exc
    reply.conn, reply.key = conn, key
    reply.url, reply.msg = req.get_full_url(), reply.reason    # as urllib's own does
    return reply


def _ours(req) -> bool:
    # Through a proxy's tunnel urllib does more than this; leave that to it.
    return getattr(req, "primnox_keep", False) and req.type in KEEPS and not req._tunnel_host and not req.has_proxy()


class Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        if not _ours(req):
            return super().https_open(req)
        return _open(req, lambda host, timeout: http.client.HTTPSConnection(host, timeout=timeout, context=self._context))


class Http(urllib.request.HTTPHandler):
    def http_open(self, req):
        return _open(req, http.client.HTTPConnection) if _ours(req) else super().http_open(req)
