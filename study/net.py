"""Downloads with a local cache: a server is asked once, and a bad reply is never cached."""
import os
import ssl
import time
import urllib.request
from pathlib import Path
from typing import Callable

BROWSER_UA = "Mozilla/5.0"


def ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    # TW government certs (CBC) lack a Subject Key Identifier; Python 3.13+ strict mode rejects them.
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def _download(url: str, user_agent: str | None = BROWSER_UA) -> bytes:
    time.sleep(1)  # be polite to free services
    headers = {"User-Agent": user_agent} if user_agent else {}  # None keeps Python's own agent (FRED times out on browser agents)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60, context=ssl_context()) as r:
        return r.read()


def _write(cache: Path, data: bytes) -> None:
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_name(cache.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cache)  # an interrupted write never leaves half a file behind


def fetch(url: str, cache: Path, check: Callable[[bytes], None], user_agent: str | None = BROWSER_UA) -> bytes:
    """Return the cached reply, or download, `check` it, and only then cache it."""
    if cache.exists():
        return cache.read_bytes()
    body = _download(url, user_agent=user_agent)
    check(body)  # raises on an error page, so it is never read back later as data
    _write(cache, body)
    return body
