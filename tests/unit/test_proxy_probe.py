"""_test_proxy runs parallel probes and flags a flaky proxy as unstable."""
import asyncio

import pytest

from releasi.api.routes import accounts as acc


def _run(results):
    it = iter(results)

    async def fake_probe(_url):
        return next(it)

    orig = acc._proxy_probe
    acc._proxy_probe = fake_probe
    try:
        return asyncio.run(acc._test_proxy("http://u:p@h:1"))
    finally:
        acc._proxy_probe = orig


def ok(ms):
    return {"ok": True, "ms": ms, "ip": "1.2.3.4", "country": "GB"}


def test_all_fast_is_stable():
    r = _run([ok(300), ok(400), ok(500), ok(350)])
    assert r.ok and r.stable and r.failures == 0 and r.warning is None
    assert r.latency_ms == 375 and r.slowest_ms == 500


def test_one_timeout_is_ok_but_unstable():
    r = _run([ok(300), {"ok": False, "ms": 15000, "error": "Connection timed out"}, ok(400), ok(900)])
    assert r.ok and r.stable is False and r.failures == 1
    assert "1 of 4 checks failed" in r.warning and "15.0s" in r.warning


def test_slow_but_working_is_unstable():
    r = _run([ok(300), ok(7200), ok(400), ok(500)])
    assert r.ok and r.stable is False and "7.2s" in r.warning


def test_all_failed_prefers_auth_error():
    r = _run([
        {"ok": False, "ms": 100, "error": "Connection timed out"},
        {"ok": False, "ms": 90, "error": "Authentication failed: check username/password", "fatal": True},
        {"ok": False, "ms": 100, "error": "Connection timed out"},
        {"ok": False, "ms": 100, "error": "Connection timed out"},
    ])
    assert not r.ok and r.failures == 4 and r.error.startswith("Authentication failed")
