"""Tests for the assembled tool registry (main.build_tool_registry).

The registry must build with no API key present, expose the full tool set,
and its read-only tools must execute against fixture pool data entirely
offline.
"""

import pytest

from main import build_tool_registry


@pytest.fixture
def registry(monkeypatch):
    # Building and using the registry must never require an API key.
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    return build_tool_registry()


def test_registry_builds_without_api_key(registry):
    definitions = registry.get_tool_definitions()
    assert len(definitions) == 35


def test_registry_tool_names(registry):
    names = {d["function"]["name"] for d in registry.get_tool_definitions()}
    expected = {
        # pool
        "add_proxy", "remove_proxy", "list_proxies", "clear_dead_proxies",
        "import_proxies", "clean_stale_proxies",
        # checker
        "check_proxy", "check_all_proxies", "check_proxy_anonymity",
        # router
        "select_proxy", "build_proxy_chain", "configure_rotation",
        "get_rotation_next", "check_tor_availability",
        # proxychains
        "generate_proxychains_conf", "set_chain_type", "export_chain",
        "generate_and_apply_chain",
        # discovery
        "discover_proxies", "list_discovery_sources",
        # metrics
        "show_pool_stats", "show_latency_report",
    }
    assert expected <= names


def test_registry_definitions_have_openai_shape(registry):
    for definition in registry.get_tool_definitions():
        assert definition["type"] == "function"
        function = definition["function"]
        assert function["name"]
        assert function["description"]
        assert "parameters" in function


def test_unknown_tool_returns_error(registry, execute):
    result = execute(registry, "no_such_tool", {})
    assert "error" in result
    assert "Unknown tool" in result["error"]


def test_list_proxies_executes_against_fixture_pool(registry, pool_data_file, execute):
    result = execute(registry, "list_proxies", {})
    assert result["total"] == 6
    ids = {p["id"] for p in result["proxies"]}
    assert ids == {"px1", "px2", "px3", "px4", "px5", "px6"}


def test_list_discovery_sources_executes(registry, execute):
    result = execute(registry, "list_discovery_sources", {})
    assert result["total"] == 6
    names = {s["name"] for s in result["sources"]}
    assert "proxyscrape" in names
    assert "geonode" in names


def test_show_pool_stats_executes_against_fixture_pool(registry, pool_data_file, execute):
    result = execute(registry, "show_pool_stats", {})
    assert result["total_proxies"] == 6
    assert result["alive"] == 4
    assert result["dead"] == 1
    assert result["unchecked"] == 1
    # Honest metrics: success rate is computed from checked proxies only.
    assert result["checked"] == 5
    assert result["success_rate"] == pytest.approx(0.8)
    # Latency aggregates come from the fixture pool's recorded values.
    latency = result["latency"]
    assert latency["avg_ms"] == pytest.approx(112.5)
    assert latency["min_ms"] == 50.0
    assert latency["max_ms"] == 200.0
    assert latency["median_ms"] == 120.0


def test_show_pool_stats_empty_pool(registry, empty_pool_data_file, execute):
    result = execute(registry, "show_pool_stats", {})
    assert result["status"] == "empty"


def test_show_latency_report_executes(registry, pool_data_file, execute):
    result = execute(registry, "show_latency_report", {"top_n": 2})
    assert result["total_with_data"] == 4
    assert [entry["id"] for entry in result["fastest"]] == ["px1", "px3"]
