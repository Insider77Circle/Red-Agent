"""Tests for chain building and rotation (proxy/router.py).

Chain building itself has no chain-type parameter — strict/dynamic/random
are proxychains.conf modes (covered in test_proxychains.py). What lives here
is hop selection: alive preference, per-hop country/protocol preferences,
latency ranking, and the rotation strategies (round-robin / random /
least-latency). All pool access goes through the tmp-backed fixture file.
"""

import pytest

from agent.tools import ToolRegistry
from proxy.pool import ProxyPool
from proxy.router import RotationConfig, register_router_tools


def _router_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_router_tools(registry)
    return registry


# --- build_proxy_chain tool --------------------------------------------------

def test_build_chain_picks_fastest_alive_first(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "build_proxy_chain", {"chain_length": 2})
    assert result["status"] == "chain_built"
    assert result["hops"] == 2
    # Alive proxies ranked by latency: px1 (50ms) then px3 (80ms).
    assert [hop["id"] for hop in result["chain"]] == ["px1", "px3"]
    assert result["chain_urls"][0] == "http://10.0.0.1:8080"


def test_build_chain_hops_are_unique(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "build_proxy_chain", {"chain_length": 4})
    ids = [hop["id"] for hop in result["chain"]]
    assert len(ids) == len(set(ids)) == 4


def test_build_chain_country_preferences_in_order(pool_data_file, execute):
    registry = _router_registry()
    result = execute(
        registry, "build_proxy_chain",
        {"chain_length": 2, "countries": ["DE", "FR"]},
    )
    assert [hop["id"] for hop in result["chain"]] == ["px2", "px3"]


def test_build_chain_protocol_preference(pool_data_file, execute):
    registry = _router_registry()
    result = execute(
        registry, "build_proxy_chain",
        {"chain_length": 1, "protocols": ["socks5"]},
    )
    assert result["chain"][0]["id"] == "px3"


def test_build_chain_insufficient_proxies(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "build_proxy_chain", {"chain_length": 10})
    assert result["status"] == "insufficient"
    assert result["requested"] == 10
    # Only the 4 alive proxies are available for chaining.
    assert result["available"] == 4


def test_build_chain_skips_dead_proxies(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "build_proxy_chain", {"chain_length": 4})
    ids = {hop["id"] for hop in result["chain"]}
    assert "px4" not in ids  # dead
    assert "px5" not in ids  # unchecked -> not in the alive set


# --- select_proxy tool -------------------------------------------------------

def test_select_proxy_fastest_in_country(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "select_proxy", {"country": "US"})
    assert result["status"] == "selected"
    assert result["proxy"]["id"] == "px1"  # 50ms beats px6's 200ms


def test_select_proxy_anonymity_floor(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "select_proxy", {"anonymity_level": "elite"})
    assert result["proxy"]["id"] == "px1"
    assert result["proxy"]["anonymity"] == "elite"


def test_select_proxy_no_match(pool_data_file, execute):
    registry = _router_registry()
    result = execute(registry, "select_proxy", {"country": "JP"})
    assert result["status"] == "no_match"


# --- RotationConfig strategies ------------------------------------------------

@pytest.fixture
def rotation_file(tmp_path, monkeypatch):
    path = tmp_path / "rotation.json"
    monkeypatch.setattr("proxy.router.ROTATION_FILE", path)
    return path


def test_rotation_round_robin_cycles(fixture_pool, rotation_file):
    config = RotationConfig(strategy="round-robin", proxy_ids=["px1", "px2", "px3"])
    seen = [config.get_next(fixture_pool).id for _ in range(4)]
    assert seen == ["px1", "px2", "px3", "px1"]


def test_rotation_random_returns_pool_members(fixture_pool, rotation_file):
    config = RotationConfig(strategy="random", proxy_ids=["px1", "px2"])
    for _ in range(10):
        picked = config.get_next(fixture_pool)
        assert picked is not None
        assert picked.id in {"px1", "px2"}


def test_rotation_least_latency_picks_fastest_alive(fixture_pool, rotation_file):
    config = RotationConfig(strategy="least-latency", proxy_ids=["px6", "px2", "px1"])
    assert config.get_next(fixture_pool).id == "px1"


def test_rotation_least_latency_none_alive(fixture_pool, rotation_file):
    config = RotationConfig(strategy="least-latency", proxy_ids=["px4", "px5"])
    assert config.get_next(fixture_pool) is None


def test_rotation_empty_config_returns_none(fixture_pool, rotation_file):
    config = RotationConfig(strategy="round-robin", proxy_ids=[])
    assert config.get_next(fixture_pool) is None


def test_rotation_save_load_roundtrip(fixture_pool, rotation_file):
    config = RotationConfig(strategy="least-latency", proxy_ids=["px1", "px3"])
    config.current_index = 1
    config.save()
    loaded = RotationConfig.load()
    assert loaded.strategy == "least-latency"
    assert loaded.proxy_ids == ["px1", "px3"]
    assert loaded.current_index == 1


def test_configure_rotation_tool(pool_data_file, rotation_file, execute):
    registry = _router_registry()
    result = execute(
        registry, "configure_rotation",
        {"strategy": "round-robin", "country": "US", "alive_only": True},
    )
    assert result["status"] == "configured"
    assert result["proxy_count"] == 2  # px1, px6 (px4 is dead)
    loaded = RotationConfig.load()
    assert loaded.proxy_ids == ["px1", "px6"]
    assert ProxyPool.load() is not None  # pool fixture still intact
