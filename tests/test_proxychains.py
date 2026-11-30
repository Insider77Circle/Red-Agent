"""Tests for proxychains.conf generation (proxy/proxychains.py).

Covers the three chain modes (strict / dynamic / random — exactly one is
active in the generated file), proxy_dns handling, the proxy-line format
(including the https->http type mapping and auth), and the export tool
writing a real file from a fixture pool.
"""

from agent.tools import ToolRegistry
from proxy.proxychains import _build_conf, _proxy_to_conf_line, register_proxychains_tools
from tests.conftest import make_proxy


def _active_chain_lines(conf: str) -> list[str]:
    """Chain-mode lines that are NOT commented out."""
    modes = {"strict_chain", "dynamic_chain", "random_chain"}
    return [line for line in conf.splitlines() if line.strip() in modes]


def test_conf_strict_chain_is_the_only_active_mode(fixture_proxies):
    conf = _build_conf(fixture_proxies, chain_type="strict_chain")
    assert _active_chain_lines(conf) == ["strict_chain"]
    assert "# dynamic_chain" in conf
    assert "# random_chain" in conf


def test_conf_dynamic_chain_is_default(fixture_proxies):
    conf = _build_conf(fixture_proxies)
    assert _active_chain_lines(conf) == ["dynamic_chain"]


def test_conf_random_chain(fixture_proxies):
    conf = _build_conf(fixture_proxies, chain_type="random_chain")
    assert _active_chain_lines(conf) == ["random_chain"]


def test_conf_proxy_dns_enabled(fixture_proxies):
    conf = _build_conf(fixture_proxies, proxy_dns=True)
    assert "\nproxy_dns\n" in conf


def test_conf_proxy_dns_disabled_is_commented(fixture_proxies):
    conf = _build_conf(fixture_proxies, proxy_dns=False)
    assert "\nproxy_dns\n" not in conf
    assert "# proxy_dns" in conf


def test_conf_timeouts_and_proxy_list(fixture_proxies):
    conf = _build_conf(
        fixture_proxies, tcp_read_timeout=12345, tcp_connect_timeout=6789,
    )
    assert "tcp_read_time_out 12345" in conf
    assert "tcp_connect_time_out 6789" in conf
    assert "[ProxyList]" in conf
    assert "# Proxies: 6" in conf


def test_conf_quiet_mode(fixture_proxies):
    assert "quiet_mode" in _build_conf(fixture_proxies, quiet_mode=True)
    assert "quiet_mode" not in _build_conf(fixture_proxies, quiet_mode=False)


def test_proxy_line_plain_http():
    proxy = make_proxy("a", "192.0.2.1", 8080)
    assert _proxy_to_conf_line(proxy) == "http\t192.0.2.1\t8080"


def test_proxy_line_https_maps_to_http_type():
    from proxy.models import ProxyProtocol
    proxy = make_proxy("a", "192.0.2.1", 8443, protocol=ProxyProtocol.HTTPS)
    assert _proxy_to_conf_line(proxy).startswith("http\t")


def test_proxy_line_socks5_kept():
    from proxy.models import ProxyProtocol
    proxy = make_proxy("a", "192.0.2.1", 1080, protocol=ProxyProtocol.SOCKS5)
    assert _proxy_to_conf_line(proxy) == "socks5\t192.0.2.1\t1080"


def test_proxy_line_with_auth():
    proxy = make_proxy("a", "192.0.2.1", 8080, username="alice", password="s3cret")
    assert _proxy_to_conf_line(proxy) == "http\t192.0.2.1\t8080\talice\ts3cret"


def test_proxy_line_username_without_password():
    proxy = make_proxy("a", "192.0.2.1", 8080, username="alice")
    assert _proxy_to_conf_line(proxy) == "http\t192.0.2.1\t8080\talice"


def test_conf_contains_all_proxy_lines(fixture_proxies):
    conf = _build_conf(fixture_proxies)
    for proxy in fixture_proxies:
        assert _proxy_to_conf_line(proxy) in conf


# --- Tools -------------------------------------------------------------------

def _proxychains_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_proxychains_tools(registry)
    return registry


def test_export_chain_tool_writes_ordered_file(pool_data_file, tmp_path, execute):
    registry = _proxychains_registry()
    out = tmp_path / "chain.conf"
    result = execute(registry, "export_chain", {
        "chain_proxy_ids": ["px3", "px1"],
        "chain_type": "strict_chain",
        "output_path": str(out),
    })
    assert result["status"] == "exported"
    assert result["hops"] == 2
    content = out.read_text(encoding="utf-8")
    assert _active_chain_lines(content) == ["strict_chain"]
    # Order preserved: px3's socks5 line comes before px1's http line.
    assert content.index("socks5\t10.0.0.3\t1080") < content.index("http\t10.0.0.1\t8080")


def test_export_chain_tool_missing_id(pool_data_file, tmp_path, execute):
    registry = _proxychains_registry()
    result = execute(registry, "export_chain", {
        "chain_proxy_ids": ["px1", "nope"],
        "output_path": str(tmp_path / "chain.conf"),
    })
    assert result["status"] == "error"
    assert "nope" in result["message"]


def test_generate_conf_tool_uses_alive_proxies(pool_data_file, tmp_path, execute):
    registry = _proxychains_registry()
    out = tmp_path / "generated.conf"
    result = execute(registry, "generate_proxychains_conf", {
        "chain_type": "dynamic_chain",
        "output_path": str(out),
    })
    assert result["status"] == "generated"
    assert result["proxy_count"] == 4  # only alive proxies, latency-sorted
    content = out.read_text(encoding="utf-8")
    assert "10.0.0.4" not in content  # dead proxy excluded
    assert content.index("10.0.0.1") < content.index("10.0.0.6")  # 50ms before 200ms
