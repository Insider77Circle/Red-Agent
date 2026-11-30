"""Tests for the proxy pool (proxy/pool.py) and its registered tools.

This is the file CONTRIBUTING.md cites: ``pytest tests/test_proxy_pool.py -v``.
All persistence is redirected to tmp dirs by the conftest fixtures — the
real ``data/proxies.json`` is never touched.
"""

import json

from agent.tools import ToolRegistry
from proxy.models import ProxyProtocol
from proxy.pool import ProxyPool, register_pool_tools
from tests.conftest import make_proxy


def _pool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_pool_tools(registry)
    return registry


# --- Core pool behaviour ---------------------------------------------------

def test_empty_pool_initialization():
    pool = ProxyPool()
    assert pool.proxies == []


def test_add_and_lookup(fixture_pool):
    assert len(fixture_pool.proxies) == 6
    assert fixture_pool.get_by_id("px3").host == "10.0.0.3"
    assert fixture_pool.get_by_address("10.0.0.2", 3128).id == "px2"
    assert fixture_pool.get_by_id("missing") is None
    assert fixture_pool.get_by_address("10.9.9.9", 1) is None


def test_add_appends_new_proxy(fixture_pool):
    new = make_proxy("px7", "10.0.0.7", 8080)
    fixture_pool.add(new)
    assert len(fixture_pool.proxies) == 7
    assert fixture_pool.get_by_id("px7") is new


def test_remove_by_id(fixture_pool):
    assert fixture_pool.remove_by_id("px1") is True
    assert fixture_pool.get_by_id("px1") is None
    assert fixture_pool.remove_by_id("px1") is False  # already gone


def test_remove_by_address(fixture_pool):
    assert fixture_pool.remove_by_address("10.0.0.4", 9050) is True
    assert len(fixture_pool.proxies) == 5
    assert fixture_pool.remove_by_address("10.0.0.4", 9050) is False


# --- Persistence -----------------------------------------------------------

def test_save_and_load_roundtrip(pool_data_file, fixture_proxies):
    loaded = ProxyPool.load()
    assert [p.id for p in loaded.proxies] == [p.id for p in fixture_proxies]
    px1 = loaded.get_by_id("px1")
    assert px1.protocol is ProxyProtocol.HTTP
    assert px1.is_alive is True
    assert px1.latency_ms == 50.0
    # The file on disk is plain JSON with one object per proxy.
    raw = json.loads(pool_data_file.read_text(encoding="utf-8"))
    assert len(raw) == 6
    assert raw[0]["id"] == "px1"


def test_load_missing_file_returns_empty(empty_pool_data_file):
    assert ProxyPool.load().proxies == []


def test_load_corrupt_file_returns_empty(empty_pool_data_file):
    empty_pool_data_file.write_text("{not valid json", encoding="utf-8")
    assert ProxyPool.load().proxies == []


# --- Filtering -------------------------------------------------------------

def test_find_by_protocol(fixture_pool):
    result = fixture_pool.find(protocol="socks5")
    assert {p.id for p in result} == {"px3", "px4"}


def test_find_by_country_is_case_insensitive(fixture_pool):
    result = fixture_pool.find(country="us")
    assert {p.id for p in result} == {"px1", "px4", "px6"}


def test_find_alive_only(fixture_pool):
    result = fixture_pool.find(alive_only=True)
    assert {p.id for p in result} == {"px1", "px2", "px3", "px6"}


def test_find_by_tags(fixture_pool):
    result = fixture_pool.find(tags=["fast"])
    assert {p.id for p in result} == {"px1", "px3"}


def test_find_combined_filters(fixture_pool):
    result = fixture_pool.find(protocol="http", country="US", alive_only=True)
    assert {p.id for p in result} == {"px1", "px6"}


# --- Metadata merging / dedup support --------------------------------------

def test_merge_entry_fills_missing_country_and_tracks_sources(fixture_pool):
    merged = fixture_pool.merge_entry(
        "10.0.0.5", 8443, {"country": "NL", "source": "geonode"},
    )
    assert merged is not None
    assert merged.country == "NL"  # was None, now filled
    assert "geonode" in merged.sources


def test_merge_entry_does_not_overwrite_country(fixture_pool):
    merged = fixture_pool.merge_entry("10.0.0.1", 8080, {"country": "ZZ"})
    assert merged.country == "US"


def test_merge_entry_unknown_address(fixture_pool):
    assert fixture_pool.merge_entry("203.0.113.1", 80, {"country": "US"}) is None


# --- Registered tools (dedup lives here) -----------------------------------

def test_add_proxy_tool_rejects_duplicates(empty_pool_data_file, execute):
    registry = _pool_registry()
    first = execute(registry, "add_proxy", {"host": "198.51.100.7", "port": 8080})
    assert first["status"] == "added"

    second = execute(registry, "add_proxy", {"host": "198.51.100.7", "port": 8080})
    assert second["status"] == "duplicate"
    assert ProxyPool.load().proxies[0].host == "198.51.100.7"
    assert len(ProxyPool.load().proxies) == 1


def test_list_proxies_tool_filters(pool_data_file, execute):
    registry = _pool_registry()
    result = execute(registry, "list_proxies", {"country": "US", "alive_only": True})
    assert result["total"] == 2
    assert {p["id"] for p in result["proxies"]} == {"px1", "px6"}


def test_remove_proxy_tool(pool_data_file, execute):
    registry = _pool_registry()
    result = execute(registry, "remove_proxy", {"proxy_id": "px2"})
    assert result["status"] == "removed"
    assert ProxyPool.load().get_by_id("px2") is None

    again = execute(registry, "remove_proxy", {"proxy_id": "px2"})
    assert again["status"] == "not_found"


def test_import_proxies_tool_dedup_and_errors(empty_pool_data_file, execute):
    registry = _pool_registry()
    text = "\n".join([
        "198.51.100.1:8080",
        "198.51.100.2:3128",
        "198.51.100.1:8080",   # duplicate of the first line
        "# a comment line",
        "not-a-proxy",          # malformed
    ])
    result = execute(registry, "import_proxies", {"text": text})
    assert result["added"] == 2
    assert result["skipped_duplicates"] == 1
    assert result["errors"] == 1
    assert len(ProxyPool.load().proxies) == 2


def test_clear_dead_proxies_tool(pool_data_file, execute):
    registry = _pool_registry()
    # px4 has 3 consecutive failures; the default threshold is 3.
    result = execute(registry, "clear_dead_proxies", {})
    assert result["removed"] == 1
    assert result["remaining"] == 5
    assert ProxyPool.load().get_by_id("px4") is None
    assert ProxyPool.load().get_by_id("px6") is not None  # only 1 failure
