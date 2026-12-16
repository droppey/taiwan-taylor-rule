import ssl

import pytest

from study import net


def _no_check(body: bytes) -> None:
    pass


def test_error_reply_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "_download", lambda url, user_agent=net.BROWSER_UA: b"oops")

    def reject(body: bytes) -> None:
        raise RuntimeError("bad reply")

    cache = tmp_path / "x.json"
    with pytest.raises(RuntimeError, match="bad reply"):
        net.fetch("https://example.test/x", cache, reject)
    assert not cache.exists()
    assert list(tmp_path.iterdir()) == []


def test_cache_hit_skips_download(tmp_path, monkeypatch):
    def refuse(url, user_agent=net.BROWSER_UA):
        raise AssertionError("must not download when the cache exists")

    monkeypatch.setattr(net, "_download", refuse)
    cache = tmp_path / "x.json"
    cache.write_bytes(b"cached")
    assert net.fetch("https://example.test/x", cache, _no_check) == b"cached"


def test_fetch_writes_cache_after_check(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "_download", lambda url, user_agent=net.BROWSER_UA: b"fresh")
    cache = tmp_path / "sub" / "x.json"
    assert net.fetch("https://example.test/x", cache, _no_check) == b"fresh"
    assert cache.read_bytes() == b"fresh"


def test_ssl_context_is_not_strict_but_verifies():
    ctx = net.ssl_context()
    assert not ctx.verify_flags & ssl.VERIFY_X509_STRICT
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
