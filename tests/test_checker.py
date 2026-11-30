"""Tests for health / anonymity checking (proxy/checker.py).

No live network, ever: the aiohttp transport is replaced with an in-memory
fake keyed by the checker's own endpoint constants, and ProxyConnector is
stubbed out. Anonymity classification and result bookkeeping are pure logic
and are tested directly.
"""

import asyncio

import pytest

from proxy.checker import (
    FALLBACK_IP,
    HTTPBIN_HEADERS,
    HTTPBIN_IP,
    _check_single_proxy,
    _detect_anonymity,
    _update_proxy_with_result,
)
from proxy.models import AnonymityLevel, HealthCheckResult
from tests.conftest import make_proxy


# --- Anonymity classification (pure) -----------------------------------------

def test_anonymity_transparent_on_x_forwarded_for():
    assert _detect_anonymity({"X-Forwarded-For": "203.0.113.9"}) is AnonymityLevel.TRANSPARENT


def test_anonymity_transparent_on_x_real_ip():
    assert _detect_anonymity({"X-Real-IP": "203.0.113.9"}) is AnonymityLevel.TRANSPARENT


def test_anonymity_header_names_are_case_insensitive():
    assert _detect_anonymity({"x-forwarded-for": "203.0.113.9"}) is AnonymityLevel.TRANSPARENT


def test_anonymity_anonymous_on_via():
    assert _detect_anonymity({"Via": "1.1 proxy.example"}) is AnonymityLevel.ANONYMOUS


def test_anonymity_anonymous_on_forwarded():
    assert _detect_anonymity({"Forwarded": "for=203.0.113.9"}) is AnonymityLevel.ANONYMOUS


def test_anonymity_anonymous_on_other_proxy_indicators():
    # Proxy indicators that don't expose the client IP still mark the
    # request as proxied -> anonymous, not elite.
    assert _detect_anonymity({"X-Proxy-Id": "abc123"}) is AnonymityLevel.ANONYMOUS


def test_anonymity_elite_when_no_proxy_headers():
    assert _detect_anonymity({"User-Agent": "curl/8", "Accept": "*/*"}) is AnonymityLevel.ELITE
    assert _detect_anonymity({}) is AnonymityLevel.ELITE


# --- Result bookkeeping (pure) -------------------------------------------------

def test_update_proxy_with_successful_result():
    proxy = make_proxy("a", "192.0.2.1", 8080, consecutive_failures=2)
    result = HealthCheckResult(
        proxy_id="a", reachable=True, latency_ms=42.0,
        anonymity=AnonymityLevel.ELITE,
    )
    _update_proxy_with_result(proxy, result)
    assert proxy.is_alive is True
    assert proxy.latency_ms == 42.0
    assert proxy.anonymity is AnonymityLevel.ELITE
    assert proxy.consecutive_failures == 0
    assert proxy.last_checked == result.checked_at


def test_update_proxy_with_failed_result_increments_failures():
    proxy = make_proxy("a", "192.0.2.1", 8080, consecutive_failures=1)
    result = HealthCheckResult(proxy_id="a", reachable=False, error="boom")
    _update_proxy_with_result(proxy, result)
    assert proxy.is_alive is False
    assert proxy.consecutive_failures == 2


# --- _check_single_proxy with a fake transport ---------------------------------

class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self):
        return self._payload


class _FakeSession:
    """Stand-in for aiohttp.ClientSession driven by a {url: payload} map.

    A payload that is an Exception instance is raised, simulating a
    connection failure for that URL.
    """

    def __init__(self, routes, **_kwargs):
        self._routes = routes

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, url):
        payload = self._routes[url]
        if isinstance(payload, Exception):
            raise payload
        return _FakeResponse(payload)


class _FakeProxyConnector:
    @staticmethod
    def from_url(_url):
        return None


@pytest.fixture
def fake_transport(monkeypatch):
    """Install the fake transport; returns a setter for the route map."""
    routes: dict = {}

    def _session_factory(**kwargs):
        return _FakeSession(routes, **kwargs)

    monkeypatch.setattr("proxy.checker.ProxyConnector", _FakeProxyConnector)
    monkeypatch.setattr("aiohttp.ClientSession", _session_factory)
    return routes


def test_check_single_proxy_success(fake_transport):
    fake_transport[HTTPBIN_IP] = {"origin": "203.0.113.55"}
    fake_transport[HTTPBIN_HEADERS] = {"headers": {"Via": "1.1 proxy.example"}}
    proxy = make_proxy("a", "192.0.2.1", 8080)

    result = asyncio.run(_check_single_proxy(proxy, timeout=5))

    assert result.reachable is True
    assert result.external_ip == "203.0.113.55"
    assert result.anonymity is AnonymityLevel.ANONYMOUS
    assert result.latency_ms is not None and result.latency_ms >= 0
    assert result.error is None


def test_check_single_proxy_elite(fake_transport):
    fake_transport[HTTPBIN_IP] = {"origin": "203.0.113.55"}
    fake_transport[HTTPBIN_HEADERS] = {"headers": {}}
    proxy = make_proxy("a", "192.0.2.1", 8080)

    result = asyncio.run(_check_single_proxy(proxy, timeout=5))

    assert result.reachable is True
    assert result.anonymity is AnonymityLevel.ELITE


def test_check_single_proxy_falls_back_to_ipify(fake_transport):
    fake_transport[HTTPBIN_IP] = ConnectionError("httpbin down")
    fake_transport[FALLBACK_IP] = {"ip": "198.51.100.23"}
    fake_transport[HTTPBIN_HEADERS] = {"headers": {}}
    proxy = make_proxy("a", "192.0.2.1", 8080)

    result = asyncio.run(_check_single_proxy(proxy, timeout=5))

    assert result.reachable is True
    assert result.external_ip == "198.51.100.23"


def test_check_single_proxy_unreachable(fake_transport):
    fake_transport[HTTPBIN_IP] = ConnectionError("connection refused")
    fake_transport[FALLBACK_IP] = ConnectionError("connection refused")
    proxy = make_proxy("a", "192.0.2.1", 8080)

    result = asyncio.run(_check_single_proxy(proxy, timeout=5))

    assert result.reachable is False
    assert result.latency_ms is None
    assert "connection refused" in result.error


def test_check_all_proxies_tool_with_fake_transport(
    fake_transport, pool_data_file, execute,
):
    fake_transport[HTTPBIN_IP] = {"origin": "203.0.113.55"}
    fake_transport[HTTPBIN_HEADERS] = {"headers": {}}

    from agent.tools import ToolRegistry
    from proxy.checker import register_checker_tools
    from proxy.pool import ProxyPool

    registry = ToolRegistry()
    register_checker_tools(registry)
    result = execute(registry, "check_all_proxies", {})

    assert result["total"] == 6
    assert result["alive"] == 6  # the fake transport answers for every proxy
    assert result["dead"] == 0
    # Results were written back to the (tmp-backed) pool.
    pool = ProxyPool.load()
    assert all(p.is_alive is True for p in pool.proxies)
