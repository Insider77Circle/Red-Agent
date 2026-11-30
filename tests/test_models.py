"""Tests for proxy data models (proxy/models.py)."""

import pytest
from pydantic import ValidationError

from proxy.models import (
    AnonymityLevel,
    HealthCheckResult,
    ProxyEntry,
    ProxyProtocol,
)


def test_protocol_enum_values():
    assert {p.value for p in ProxyProtocol} == {"http", "https", "socks4", "socks5"}


def test_anonymity_enum_values():
    assert {a.value for a in AnonymityLevel} == {
        "transparent", "anonymous", "elite", "unknown",
    }


def test_minimal_entry_defaults():
    entry = ProxyEntry(id="a1", host="192.0.2.1", port=8080)
    assert entry.protocol is ProxyProtocol.HTTP
    assert entry.anonymity is AnonymityLevel.UNKNOWN
    assert entry.is_alive is None
    assert entry.latency_ms is None
    assert entry.tags == []
    assert entry.consecutive_failures == 0
    assert entry.source == "manual"
    assert entry.added_at  # auto-populated timestamp


def test_sources_backfilled_from_source():
    entry = ProxyEntry(id="a1", host="192.0.2.1", port=8080, source="geonode")
    assert entry.sources == ["geonode"]


def test_explicit_sources_preserved():
    entry = ProxyEntry(
        id="a1", host="192.0.2.1", port=8080,
        source="geonode", sources=["geonode", "proxyscrape"],
    )
    assert entry.sources == ["geonode", "proxyscrape"]


def test_protocol_string_coerced_to_enum():
    entry = ProxyEntry(id="a1", host="192.0.2.1", port=1080, protocol="socks5")
    assert entry.protocol is ProxyProtocol.SOCKS5


def test_invalid_protocol_rejected():
    with pytest.raises(ValidationError):
        ProxyEntry(id="a1", host="192.0.2.1", port=8080, protocol="gopher")


def test_missing_required_fields_rejected():
    with pytest.raises(ValidationError):
        ProxyEntry(id="a1", host="192.0.2.1")  # no port


def test_address_property():
    entry = ProxyEntry(id="a1", host="192.0.2.10", port=3128)
    assert entry.address == "192.0.2.10:3128"


def test_url_without_auth():
    entry = ProxyEntry(id="a1", host="192.0.2.1", port=1080, protocol="socks5")
    assert entry.url == "socks5://192.0.2.1:1080"


def test_url_with_username_only():
    # Fixed at integration: a username without a password must not render
    # the literal "None" as the password segment.
    entry = ProxyEntry(id="a1", host="192.0.2.1", port=8080, username="alice")
    assert entry.url == "http://alice@192.0.2.1:8080"


def test_url_with_full_auth():
    entry = ProxyEntry(
        id="a1", host="192.0.2.1", port=8080, username="alice", password="s3cret",
    )
    assert entry.url == "http://alice:s3cret@192.0.2.1:8080"


def test_to_display_dict():
    entry = ProxyEntry(
        id="a1", host="192.0.2.1", port=8080, country="DE",
        is_alive=True, latency_ms=42.5, anonymity=AnonymityLevel.ELITE,
        tags=["fast"],
    )
    d = entry.to_display_dict()
    assert d["id"] == "a1"
    assert d["address"] == "192.0.2.1:8080"
    assert d["protocol"] == "http"
    assert d["country"] == "DE"
    assert d["alive"] is True
    assert d["latency_ms"] == 42.5
    assert d["anonymity"] == "elite"
    assert d["tags"] == ["fast"]


def test_health_check_result_defaults():
    result = HealthCheckResult(proxy_id="a1", reachable=True)
    assert result.latency_ms is None
    assert result.external_ip is None
    assert result.anonymity is AnonymityLevel.UNKNOWN
    assert result.error is None
    assert result.checked_at  # auto-populated timestamp
