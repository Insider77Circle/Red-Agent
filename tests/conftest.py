"""Shared fixtures for the RedAgent test suite.

Everything here is offline: pools are built from in-memory fixture data and
persistence is redirected to pytest tmp dirs, so no test touches the real
``data/`` directory or the network.
"""

import asyncio
import sys
from pathlib import Path

import pytest

# Make the repository root importable (tests live in <root>/tests/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proxy.models import AnonymityLevel, ProxyEntry, ProxyProtocol  # noqa: E402
from proxy.pool import ProxyPool  # noqa: E402


def make_proxy(
    proxy_id: str,
    host: str,
    port: int,
    protocol: ProxyProtocol = ProxyProtocol.HTTP,
    country: str | None = None,
    is_alive: bool | None = None,
    latency_ms: float | None = None,
    anonymity: AnonymityLevel = AnonymityLevel.UNKNOWN,
    tags: list[str] | None = None,
    source: str = "test",
    consecutive_failures: int = 0,
    **kwargs,
) -> ProxyEntry:
    return ProxyEntry(
        id=proxy_id,
        host=host,
        port=port,
        protocol=protocol,
        country=country,
        is_alive=is_alive,
        latency_ms=latency_ms,
        anonymity=anonymity,
        tags=tags or [],
        source=source,
        consecutive_failures=consecutive_failures,
        **kwargs,
    )


@pytest.fixture
def fixture_proxies() -> list[ProxyEntry]:
    """A small, varied pool: mixed protocols, countries, health, latency."""
    return [
        make_proxy("px1", "10.0.0.1", 8080, ProxyProtocol.HTTP, "US",
                   is_alive=True, latency_ms=50.0,
                   anonymity=AnonymityLevel.ELITE, tags=["fast"]),
        make_proxy("px2", "10.0.0.2", 3128, ProxyProtocol.HTTP, "DE",
                   is_alive=True, latency_ms=120.0,
                   anonymity=AnonymityLevel.ANONYMOUS),
        make_proxy("px3", "10.0.0.3", 1080, ProxyProtocol.SOCKS5, "FR",
                   is_alive=True, latency_ms=80.0,
                   anonymity=AnonymityLevel.ELITE, tags=["fast"]),
        make_proxy("px4", "10.0.0.4", 9050, ProxyProtocol.SOCKS5, "US",
                   is_alive=False, latency_ms=None,
                   anonymity=AnonymityLevel.UNKNOWN, consecutive_failures=3),
        make_proxy("px5", "10.0.0.5", 8443, ProxyProtocol.HTTPS, "NL",
                   is_alive=None, latency_ms=None,
                   anonymity=AnonymityLevel.UNKNOWN),
        make_proxy("px6", "10.0.0.6", 8080, ProxyProtocol.HTTP, "US",
                   is_alive=True, latency_ms=200.0,
                   anonymity=AnonymityLevel.TRANSPARENT, tags=["slow"],
                   consecutive_failures=1),
    ]


@pytest.fixture
def fixture_pool(fixture_proxies) -> ProxyPool:
    return ProxyPool(list(fixture_proxies))


@pytest.fixture
def pool_data_file(tmp_path, monkeypatch, fixture_proxies):
    """Persist the fixture pool to a tmp file and point the pool module at it.

    Tools call ``ProxyPool.load()`` internally, which reads the module-level
    ``DATA_FILE`` — patching it redirects all persistence into the tmp dir.
    """
    data_file = tmp_path / "proxies.json"
    monkeypatch.setattr("proxy.pool.DATA_FILE", data_file)
    ProxyPool(list(fixture_proxies)).save()
    return data_file


@pytest.fixture
def empty_pool_data_file(tmp_path, monkeypatch):
    """Point the pool module at a tmp path where no pool file exists yet."""
    data_file = tmp_path / "proxies.json"
    monkeypatch.setattr("proxy.pool.DATA_FILE", data_file)
    return data_file


@pytest.fixture
def execute():
    """Run a ToolRegistry.execute() coroutine from a sync test."""
    def _execute(registry, name, arguments=None):
        return asyncio.run(registry.execute(name, arguments or {}))
    return _execute
