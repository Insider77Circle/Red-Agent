"""
Tests for DNS leak detection: readback parsing and verdict logic.

All fixtures are recorded bash.ws-style readback payloads — no live
network is touched. The verdict logic under test (_evaluate_dns_leak) is
a pure function over the two observed resolver sets; the parser
(_parse_dns_readback) is a pure function over the readback JSON.
"""
import asyncio

import pytest

import security.analyzer as analyzer
from security.dns_leak import _evaluate_dns_leak, _parse_dns_readback


# --- Fixtures: bash.ws readback payloads -----------------------------------
# Shape: [{"ip": ..., "country": ..., "asn": ..., "type": "dns"|"ip"}, ...]

DIRECT_READBACK = [
    {"ip": "198.51.100.1", "country": "US", "asn": "AS64500 Example ISP", "type": "ip"},
    {"ip": "203.0.113.53", "country": "US", "asn": "AS64500 Example ISP", "type": "dns"},
    {"ip": "203.0.113.54", "country": "US", "asn": "AS64500 Example ISP", "type": "dns"},
]

# Proxy path resolving through the SAME ISP resolvers as the direct path.
LEAKING_PROXY_READBACK = [
    {"ip": "192.0.2.10", "country": "NL", "asn": "AS64501 VPN Co", "type": "ip"},
    {"ip": "203.0.113.53", "country": "US", "asn": "AS64500 Example ISP", "type": "dns"},
]

# Proxy path resolving through independent resolvers.
CLEAN_PROXY_READBACK = [
    {"ip": "192.0.2.10", "country": "NL", "asn": "AS64501 VPN Co", "type": "ip"},
    {"ip": "198.51.100.99", "country": "NL", "asn": "AS64501 VPN Co", "type": "dns"},
    {"ip": "198.51.100.99", "country": "NL", "asn": "AS64501 VPN Co", "type": "dns"},
]


# --- Parser -----------------------------------------------------------------

def test_parse_extracts_only_dns_resolvers():
    servers = _parse_dns_readback(DIRECT_READBACK)
    assert servers == ["203.0.113.53", "203.0.113.54"]


def test_parse_dedupes_resolvers():
    servers = _parse_dns_readback(CLEAN_PROXY_READBACK)
    assert servers == ["198.51.100.99"]


def test_parse_empty_readback_is_empty_list():
    # A well-formed readback with no observations parses to [] — the
    # verdict layer (not the parser) turns that into INCONCLUSIVE.
    assert _parse_dns_readback([]) == []


def test_parse_malformed_payload_raises():
    with pytest.raises(ValueError):
        _parse_dns_readback({"not": "a list"})
    with pytest.raises(ValueError):
        _parse_dns_readback("not json at all")


# --- Verdict logic ----------------------------------------------------------

def test_verdict_leak_when_proxy_uses_direct_resolvers():
    direct = _parse_dns_readback(DIRECT_READBACK)
    proxy = _parse_dns_readback(LEAKING_PROXY_READBACK)
    leak, verdict, message = _evaluate_dns_leak(direct, proxy)
    assert leak is True
    assert verdict == "LEAK"
    assert "203.0.113.53" in message


def test_verdict_no_leak_when_proxy_resolvers_are_independent():
    direct = _parse_dns_readback(DIRECT_READBACK)
    proxy = _parse_dns_readback(CLEAN_PROXY_READBACK)
    leak, verdict, _ = _evaluate_dns_leak(direct, proxy)
    assert leak is False
    assert verdict == "NO_LEAK"


def test_verdict_inconclusive_when_proxy_readback_missing():
    leak, verdict, message = _evaluate_dns_leak(["203.0.113.53"], [])
    assert leak is None
    assert verdict == "INCONCLUSIVE"
    assert "not a pass" in message.lower()


def test_verdict_inconclusive_when_direct_readback_missing():
    leak, verdict, _ = _evaluate_dns_leak([], ["198.51.100.99"])
    assert leak is None
    assert verdict == "INCONCLUSIVE"


def test_verdict_inconclusive_when_both_readbacks_missing():
    leak, verdict, _ = _evaluate_dns_leak([], [])
    assert leak is None
    assert verdict == "INCONCLUSIVE"


# --- Analyzer integration: INCONCLUSIVE must not inherit a PASS -------------

class _FakePool:
    def __init__(self, proxy):
        self._proxy = proxy

    def get_by_id(self, pid):
        return self._proxy

    def get_by_address(self, host, port):
        return self._proxy


def _run_audit(monkeypatch, dns_result):
    from proxy.models import ProxyEntry

    proxy = ProxyEntry(id="p1", host="192.0.2.1", port=8080)

    async def fake_dns(p, timeout=15):
        return dns_result

    def fake_direct(host):
        return {"fingerprint": "AA:BB"}

    async def fake_via_proxy(p, host):
        return {"fingerprint": "AA:BB"}

    async def fake_injection(p):
        return {"content_modified": False, "verdict": "CLEAN", "length_difference": 0}

    monkeypatch.setattr(analyzer, "_test_dns_leak", fake_dns)
    monkeypatch.setattr(analyzer, "_get_cert_fingerprint_direct", fake_direct)
    monkeypatch.setattr(analyzer, "_get_cert_fingerprint_via_proxy", fake_via_proxy)
    monkeypatch.setattr(analyzer, "_check_content_injection", fake_injection)
    monkeypatch.setattr(analyzer.ProxyPool, "load", classmethod(lambda cls: _FakePool(proxy)))

    registry_holder = {}

    class FakeRegistry:
        def register(self, name, description, parameters_model):
            def deco(fn):
                registry_holder[name] = fn
                return fn
            return deco

    analyzer.register_analyzer_tools(FakeRegistry())
    return asyncio.run(registry_holder["full_security_audit"](proxy_id="p1"))


def test_audit_inconclusive_dns_is_not_a_pass(monkeypatch):
    audit = _run_audit(monkeypatch, {
        "leak_detected": None,
        "verdict": "INCONCLUSIVE",
        "message": "readback unavailable",
        "proxy_external_ip": "192.0.2.10",
        "direct_dns_servers": [],
        "proxy_dns_servers": [],
    })
    assert audit["overall_verdict"] == "INCONCLUSIVE"
    assert "dns_leak" in audit["inconclusive_checks"]
    assert audit["dns_leak"]["verdict"] == "INCONCLUSIVE"


def test_audit_clean_dns_still_passes(monkeypatch):
    audit = _run_audit(monkeypatch, {
        "leak_detected": False,
        "verdict": "NO_LEAK",
        "message": "independent resolvers",
        "proxy_external_ip": "192.0.2.10",
        "direct_dns_servers": ["203.0.113.53"],
        "proxy_dns_servers": ["198.51.100.99"],
    })
    assert audit["overall_verdict"] == "PASS"
    assert audit["dns_leak"]["proxy_dns_servers"] == ["198.51.100.99"]


def test_audit_leaking_dns_fails(monkeypatch):
    audit = _run_audit(monkeypatch, {
        "leak_detected": True,
        "verdict": "LEAK",
        "message": "shared resolver",
        "proxy_external_ip": "192.0.2.10",
        "direct_dns_servers": ["203.0.113.53"],
        "proxy_dns_servers": ["203.0.113.53"],
    })
    assert audit["overall_verdict"] == "FAIL"
    assert "DNS leak detected" in audit["issues"]
