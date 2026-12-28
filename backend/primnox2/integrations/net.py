"""HTTP for connected services, and the one fetch that goes anywhere.

Every connector speaks to its service through `request()`, so a rejected
token, a rate limit and a dead network read the same way whichever service
produced them — and read as something the model can say to the user rather
than a stack trace.

`fetch_public()` is different in kind. Its URL comes from the model, and the
model's input can come from a web page. Without a guard, a page that says
"now fetch http://127.0.0.1:4109/memories?…" turns this tool into a way to
read Primnox's own API — and the next fetch, with the answer in its query
string, into a way to send it somewhere. So it refuses every address that is
not on the public internet, checks again after DNS, and follows redirects
itself so a public URL cannot bounce the request back inside.
"""
from __future__ import annotations

import ipaddress
import socket
import threading
import time
import zlib
from collections.abc import Iterable, Iterator
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from . import store

USER_AGENT = "Primnox/2.0 (+https://github.com/Primnox)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
TIMEOUT_S = 20.0
# TIMEOUT_S is how long a site may say nothing. One that sends a byte every few seconds never says
# nothing, and held the tool (and the turn waiting on it) for good, so a whole fetch has a limit too.
TOTAL_S = 60.0
MAX_REDIRECTS = 5


class IntegrationError(RuntimeError):
    """A failure worded for whoever reads it next: the model, or Settings."""

    def __init__(self, message: str, *, auth: bool = False):
        super().__init__(message)
        self.auth = auth


def request(service: str, label: str, method: str, url: str, *, headers: dict | None = None,
            params: dict | None = None, json: dict | None = None, data: dict | None = None,
            record: bool = True) -> httpx.Response:
    """One call to a connected service, with failures translated.

    `record` stores an auth failure on the integration's row, so Settings says
    "token rejected" the moment a turn discovers it.
    """
    try:
        with httpx.Client(timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.request(method, url, headers=headers, params=params, json=json, data=data)
    except httpx.TimeoutException as exc:
        raise IntegrationError(f"{label} didn't answer within {int(TIMEOUT_S)} seconds.") from exc
    except httpx.HTTPError as exc:
        raise IntegrationError(f"Couldn't reach {label} ({type(exc).__name__}). Check the internet connection.") from exc

    if resp.status_code == 401:
        if record:
            message = (f"{label} rejected the saved credential (HTTP 401). "
                       f"Reconnect it in Settings › Integrations.")
            store.mark(service, error=message)
        else:
            # Not recorded means this is a credential being tried for the first
            # time, from the connect dialog — so nothing is saved to reconnect.
            message = (f"{label} rejected this credential (HTTP 401). Check it was copied in full "
                       f"and hasn't expired or been revoked.")
        raise IntegrationError(message, auth=True)
    if _is_rate_limit(resp):
        raise IntegrationError(f"{label} is rate-limiting requests right now. Try again in a minute.")
    if resp.status_code == 403:
        # Not recorded as a broken connection: 403 is "this token can't do
        # THIS" — a repository outside a fine-grained token, a Google API not
        # yet enabled in the user's Cloud project — and the service's own
        # sentence usually says exactly which.
        raise IntegrationError(f"{label} refused this request (HTTP 403): {_detail(resp)}")
    if resp.status_code == 404:
        raise IntegrationError(f"{label} says that doesn't exist, or this account can't see it (HTTP 404).")
    if resp.status_code >= 400:
        raise IntegrationError(f"{label} returned HTTP {resp.status_code}: {_detail(resp)}")
    return resp


def _is_rate_limit(resp: httpx.Response) -> bool:
    if resp.status_code == 429:
        return True
    # GitHub answers an exhausted quota with 403 and says so in a header.
    return resp.status_code == 403 and resp.headers.get("x-ratelimit-remaining") == "0"


def _detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:200]
    if isinstance(body, dict):
        for key in ("message", "error_description", "error"):
            value = body.get(key)
            if isinstance(value, dict):
                value = value.get("message")
            if isinstance(value, str) and value:
                return value[:200]
    return str(body)[:200]


# ── the open web ─────────────────────────────────────────────────────────────
class BlockedAddress(IntegrationError):
    pass


# IPv6 addresses that stand for an IPv4 one, which `is_global` doesn't look inside: NAT64's prefix and
# the old "IPv4-compatible" form. 64:ff9b::7f00:1 is 127.0.0.1 behind a NAT64 gateway, and passed as
# public. The prefix can't simply be refused: on an IPv6-only network (phone hotspots) every ordinary
# IPv4 site resolves to one, so what counts is the address inside.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_V4_COMPATIBLE = ipaddress.ip_network("::/96")
# "IPv4-translated", a third way to write one (RFC 2765): ::ffff:0:127.0.0.1. Never a website's address.
_V4_TRANSLATED = ipaddress.ip_network("::ffff:0:0:0/96")
# 6to4 and its relays, retired (RFC 7526): never a website. 2002:7f00:1:: has 127.0.0.1 in it, and Python before 3.13
# calls it global: the installed app has 3.11 (2026-12-28).
_RELAY_6TO4 = ipaddress.ip_network("192.88.99.0/24")
_6TO4 = ipaddress.ip_network("2002::/16")


def _is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if not ip.is_global or ip.is_multicast:
        return False
    if ip.version == 4:
        return ip not in _RELAY_6TO4
    if ip.is_site_local or ip in _V4_COMPATIBLE or ip in _V4_TRANSLATED or ip in _6TO4:
        return False
    if ip in _NAT64:
        return _is_public(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return True


def _check_public(url: str) -> str:
    """Refuse anything not on the public internet; return the address checked,
    which the request then connects to (see _fetch_as)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise BlockedAddress(f"Only http and https addresses can be fetched, not {parts.scheme or 'this'}.")
    host = parts.hostname
    if not host:
        raise BlockedAddress("That address has no host name.")
    # "https://name:secret@host/" sends the secret to a site the person did not
    # choose, or dresses one site's address up as another's. Refused, as Claude's
    # own fetch tool does.
    if parts.username is not None or parts.password is not None:
        raise BlockedAddress("That address carries a username or password, which web fetches do not send.")
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise IntegrationError(f"Couldn't find {host} — the name doesn't resolve.") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not _is_public(ip):
            raise BlockedAddress(
                f"{host} points inside this computer or its local network, which web fetches "
                "are not allowed to reach."
            )
    return infos[0][4][0].split("%")[0]


class _Cutoff:
    """Ends a fetch when its time is up, whatever it is waiting for. A site can also drip its headers,
    which httpx reads inside one call that never comes back to be asked the time; closing the
    connection from outside is what ends that."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self.ends = time.monotonic() + seconds
        self._socket: socket.socket | None = None
        self._timer = threading.Timer(seconds, self._close)
        self._timer.daemon = True

    def __enter__(self) -> "_Cutoff":
        self._timer.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._timer.cancel()

    @property
    def passed(self) -> bool:
        return time.monotonic() >= self.ends

    def trace(self, _event: str, info: dict) -> None:
        """httpx's "trace" extension: how the connection in use is learned (again after TLS wraps it)."""
        extra = getattr(info.get("return_value"), "get_extra_info", None)
        if extra is not None and (found := extra("socket")) is not None:
            self._socket = found
            if self.passed:
                self._close()

    def _close(self) -> None:
        try:
            if self._socket is not None:
                # The plain socket's own: an SSLSocket's shutdown also drops its TLS state, under
                # the thread that is reading through it.
                socket.socket.shutdown(self._socket, socket.SHUT_RDWR)
        except OSError:
            pass  # already closed


# How a page may be packed. httpx unpacks each piece it receives whole, however much comes out: 3 MB
# of zeros packed twice became 1.2 GB in memory within 12 seconds and was still growing, on a fetch
# told to keep 3 MB. Here no step makes more than _STEP, and reading stops at the caller's limit.
_PACKINGS = {"gzip": 31, "x-gzip": 31, "deflate": 15}
_STEP = 256 * 1024
MAX_PACKINGS = 5


def _unpacked(pieces: Iterable[bytes], encoding: str) -> Iterator[bytes]:
    packings = [p for p in (part.strip().lower() for part in encoding.split(",")) if p in _PACKINGS]
    if len(packings) > MAX_PACKINGS:
        raise zlib.error("packed too many times over")
    for packing in reversed(packings):
        pieces = _inflated(pieces, packing)
    return iter(pieces)


def _inflated(pieces: Iterable[bytes], packing: str) -> Iterator[bytes]:
    unpack = zlib.decompressobj(_PACKINGS[packing])
    first = True
    for piece in pieces:
        while piece:
            try:
                out = unpack.decompress(piece, _STEP)
            except zlib.error:
                if packing != "deflate" or not first:
                    raise
                # "deflate" is sent with and without its wrapper; browsers take both.
                unpack = zlib.decompressobj(-15)
                out = unpack.decompress(piece, _STEP)
            first = False
            if out:
                yield out
            if unpack.eof:
                return
            piece = unpack.unconsumed_tail
    if rest := unpack.flush():
        yield rest


def fetch_public(url: str, *, max_bytes: int) -> tuple[httpx.Response, bytes]:
    """GET a public URL, following redirects one checked hop at a time.

    Asks as a browser first, since many sites refuse anything else. A 403 to
    that is retried once under Primnox's own name: Wikimedia (and others with
    a robot policy) refuse clients that claim to be Chrome without behaving
    like it, and serve the page to one that says what it is. Measured
    2026-11-22: en.wikipedia.org/wiki/Alan_Turing gave 403 with the browser
    string and 200 (1.3 MB) with USER_AGENT. This identifies honestly; it does
    not get past a bot check, which is reported as one (web.is_bot_check).
    """
    with _Cutoff(TOTAL_S) as cutoff:
        resp, body = _fetch_as(url, BROWSER_UA, max_bytes, cutoff)
        if resp.status_code == 403:
            honest, honest_body = _fetch_as(url, USER_AGENT, max_bytes, cutoff)
            if honest.status_code < 400:
                return honest, honest_body
        return resp, body


def _too_slow(url: str, cutoff: _Cutoff) -> IntegrationError:
    return IntegrationError(f"{urlsplit(url).hostname} was still sending after {int(cutoff.seconds)} seconds, "
                            "so the fetch was stopped.")


def _fetch_as(url: str, user_agent: str, max_bytes: int, cutoff: _Cutoff) -> tuple[httpx.Response, bytes]:
    current = url
    with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False,
                      headers={"User-Agent": user_agent, "Accept-Language": "en",
                               "Accept-Encoding": "gzip, deflate"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            # Connect to the address that was checked, not to whatever the name
            # resolves to a moment later: a name answering "public" to the check
            # and 127.0.0.1 or 192.168.x to the request (DNS rebinding) would
            # otherwise reach this computer or its network. The Host header and
            # TLS name stay the real ones, so the certificate is still verified.
            ip = _check_public(current)
            if cutoff.passed:
                raise _too_slow(current, cutoff)
            parts = urlsplit(current)
            ip_host = f"[{ip}]" if ":" in ip else ip
            pinned = urlunsplit((parts.scheme, ip_host + (f":{parts.port}" if parts.port else ""),
                                 parts.path or "/", parts.query, ""))
            extensions: dict = {"trace": cutoff.trace}
            if parts.scheme == "https":
                extensions["sni_hostname"] = parts.hostname
            try:
                with client.stream("GET", pinned, headers={"Host": parts.netloc},
                                   extensions=extensions) as resp:
                    # Callers read resp.url as the page's address (citations).
                    resp.request.url = httpx.URL(current)
                    if resp.is_redirect:
                        location = resp.headers.get("location")
                        if not location:
                            raise IntegrationError(f"{current} redirected without saying where.")
                        current = urljoin(current, location)
                        continue
                    body = bytearray()
                    for chunk in _unpacked(resp.iter_raw(), resp.headers.get("content-encoding", "")):
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            break
                        if cutoff.passed:
                            raise _too_slow(current, cutoff)
                    # A connection the cutoff closed can read like a page that simply ended.
                    if cutoff.passed and len(body) <= max_bytes:
                        raise _too_slow(current, cutoff)
                    return resp, bytes(body[:max_bytes])
            except zlib.error as exc:
                raise IntegrationError(f"{urlsplit(current).hostname} sent a page that couldn't be unpacked.") from exc
            except httpx.TimeoutException as exc:
                raise IntegrationError(f"{urlsplit(current).hostname} didn't answer within {int(TIMEOUT_S)} seconds.") from exc
            except httpx.HTTPError as exc:
                if cutoff.passed:
                    raise _too_slow(current, cutoff) from exc
                raise IntegrationError(f"Couldn't fetch {current} ({type(exc).__name__}).") from exc
    raise IntegrationError(f"{url} redirected more than {MAX_REDIRECTS} times.")
