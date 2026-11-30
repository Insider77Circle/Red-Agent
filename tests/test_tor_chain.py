"""
Tests for Tor-as-final-hop chain building.

No live network: the Tor availability check is injected as a fake
`tor_checker` callable into proxy.router._build_chain. Config tests call
proxy.proxychains._build_conf directly on fixture proxies.
"""
import asyncio

from proxy.models import ProxyEntry, ProxyProtocol
from proxy.proxychains import _build_conf
from proxy.router import TOR_CHAIN_ID, _build_chain


def make_proxy(pid, host, port, latency=100.0, protocol=ProxyProtocol.HTTP):
    return ProxyEntry(
        id=pid,
        host=host,
        port=port,
        protocol=protocol,
        is_alive=True,
        latency_ms=latency,
    )


PROXIES = [
    make_proxy("p1", "192.0.2.1", 8080, latency=50.0),
    make_proxy("p2", "192.0.2.2", 8080, latency=80.0),
    make_proxy("p3", "192.0.2.3", 1080, latency=120.0, protocol=ProxyProtocol.SOCKS5),
]


async def tor_available(host, port):
    return {"status": "available", "is_tor": True, "exit_ip": "192.0.2.99",
            "message": "Tor is running and confirmed."}


async def tor_unavailable(host, port):
    return {"status": "unavailable", "error": "Connection refused",
            "message": f"Tor SOCKS5 not reachable at socks5://{host}:{port}."}


async def tor_not_confirmed(host, port):
    # SOCKS5 answers but check.torproject.org says it is not Tor.
    return {"status": "available", "is_tor": False, "exit_ip": "192.0.2.5",
            "message": "SOCKS5 is reachable but Tor not confirmed."}


def proxy_lines(conf: str) -> list[str]:
    """Non-comment lines inside the [ProxyList] section, in order."""
    section = conf.split("[ProxyList]", 1)[1]
    return [ln.strip() for ln in section.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


# --- proxychains config ------------------------------------------------------

def test_conf_tor_hop_is_last_when_enabled():
    conf = _build_conf(PROXIES[:2], chain_type="strict_chain", tor_final_hop=True)
    lines = proxy_lines(conf)
    assert len(lines) == 3
    assert lines[-1] == "socks5\t127.0.0.1\t9050"
    assert "127.0.0.1" not in lines[0]
    assert "127.0.0.1" not in lines[1]


def test_conf_no_tor_hop_by_default():
    conf = _build_conf(PROXIES[:2], chain_type="strict_chain")
    lines = proxy_lines(conf)
    assert len(lines) == 2
    assert all("9050" not in ln for ln in lines)


def test_conf_tor_hop_custom_port():
    conf = _build_conf(PROXIES[:1], tor_final_hop=True, tor_port=9150)
    assert proxy_lines(conf)[-1] == "socks5\t127.0.0.1\t9150"


def test_conf_tor_hop_nondefault_host():
    # Tor running on a separate host (e.g. Darell's Kali VM), not localhost:
    # the config must emit exactly the endpoint that was specified.
    conf = _build_conf(PROXIES[:2], tor_final_hop=True,
                       tor_host="192.168.56.101", tor_port=9050)
    lines = proxy_lines(conf)
    assert lines[-1] == "socks5\t192.168.56.101\t9050"
    assert all("127.0.0.1" not in ln for ln in lines)


def test_export_chain_emits_configured_tor_endpoint(tmp_path, monkeypatch):
    # Full tool path: export_chain with a non-default Tor endpoint must
    # write that endpoint as the last [ProxyList] line.
    import proxy.proxychains as proxychains

    class FakePool:
        def __init__(self, proxies):
            self._by_id = {p.id: p for p in proxies}

        def get_by_id(self, pid):
            return self._by_id.get(pid)

    fake = FakePool(PROXIES[:2])
    monkeypatch.setattr(proxychains.ProxyPool, "load", classmethod(lambda cls: fake))

    holder = {}

    class FakeRegistry:
        def register(self, name, description, parameters_model):
            def deco(fn):
                holder[name] = fn
                return fn
            return deco

    proxychains.register_proxychains_tools(FakeRegistry())
    out = tmp_path / "proxychains.conf"
    result = holder["export_chain"](
        chain_proxy_ids=["p1", "p2"],
        tor_final_hop=True,
        tor_host="192.168.56.101",
        tor_port=9050,
        output_path=str(out),
    )
    assert result["status"] == "exported"
    lines = proxy_lines(out.read_text(encoding="utf-8"))
    assert lines[-1] == "socks5\t192.168.56.101\t9050"
    assert result["chain"][-1]["address"] == "192.168.56.101:9050"


# --- Chain building ----------------------------------------------------------

def test_chain_appends_tor_as_final_hop():
    result = asyncio.run(_build_chain(
        PROXIES, chain_length=2, tor_final_hop=True, tor_checker=tor_available,
    ))
    assert result["status"] == "chain_built"
    assert result["hops"] == 3
    assert result["tor_final_hop"] is True
    last = result["chain"][-1]
    assert last["id"] == TOR_CHAIN_ID
    assert last["address"] == "127.0.0.1:9050"
    assert result["chain_urls"][-1] == "socks5://127.0.0.1:9050"
    # Pool hops come first, Tor only at the end.
    assert [h["id"] for h in result["chain"][:-1]] == result["chain_proxy_ids"]


def test_chain_without_tor_has_no_tor_hop():
    result = asyncio.run(_build_chain(PROXIES, chain_length=2))
    assert result["status"] == "chain_built"
    assert result["hops"] == 2
    assert result["tor_final_hop"] is False
    assert all(h["id"] != TOR_CHAIN_ID for h in result["chain"])


def test_chain_fails_clearly_when_tor_unavailable():
    result = asyncio.run(_build_chain(
        PROXIES, chain_length=2, tor_final_hop=True, tor_checker=tor_unavailable,
    ))
    assert result["status"] == "tor_unavailable"
    assert "Tor" in result["message"]
    assert "no silent fallback" in result["message"].lower()
    # No chain was produced — the caller cannot mistake this for a chain.
    assert "chain" not in result
    assert "chain_urls" not in result


def test_chain_fails_when_socks_is_not_tor():
    result = asyncio.run(_build_chain(
        PROXIES, chain_length=2, tor_final_hop=True, tor_checker=tor_not_confirmed,
    ))
    assert result["status"] == "tor_unavailable"
    assert "chain" not in result


def test_chain_tor_check_uses_configured_endpoint():
    # The availability probe must target the SPECIFIED endpoint (here a
    # Kali VM address), not a hardcoded localhost.
    seen = {}

    async def recording_checker(host, port):
        seen["host"], seen["port"] = host, port
        return {"status": "available", "is_tor": True}

    result = asyncio.run(_build_chain(
        PROXIES, chain_length=1, tor_final_hop=True,
        tor_host="192.168.56.101", tor_port=9050, tor_checker=recording_checker,
    ))
    assert result["status"] == "chain_built"
    assert seen == {"host": "192.168.56.101", "port": 9050}
    assert result["chain"][-1]["address"] == "192.168.56.101:9050"
    assert result["chain_urls"][-1] == "socks5://192.168.56.101:9050"
