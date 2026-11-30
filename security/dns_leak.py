import asyncio
import secrets
from typing import Optional

import aiohttp
from aiohttp_socks import ProxyConnector
from pydantic import BaseModel, Field

from agent.tools import ToolRegistry
from proxy.models import ProxyEntry
from proxy.pool import ProxyPool


# ---------------------------------------------------------------------------
# DNS leak detection with resolver readback
#
# Mechanism (dnsleaktest-style readback, via the bash.ws API):
# The previous implementation fired trigger lookups at ipleak.net but never
# read back which DNS resolvers the service observed, so its "verdict" was
# an IP-equality heuristic that could pass a DNS-leaking proxy. ipleak.net
# exposes no clean per-test readback API, so this implementation uses the
# dnsleaktest (bash.ws) pattern instead, which does:
#
#   1. Generate a unique test identifier per resolution path (one for the
#      direct connection, one for the proxied connection). Two identifiers
#      are used so the resolvers observed on each path are attributed to
#      that path unambiguously.
#   2. Trigger: resolve unique hostnames "<n>.<test_id>.bash.ws". The DNS
#      lookup itself is the signal — the HTTP response is irrelevant.
#      Lookups made through the proxy are resolved by whatever resolver
#      the proxy path uses, which is exactly what we want to observe.
#   3. Readback: GET https://bash.ws/dnsleak/test/<test_id> returns a JSON
#      array of observations; entries with "type" == "dns" are the
#      resolver IPs that queried the service's authoritative servers on
#      behalf of that test identifier.
#
# Network I/O lives in _trigger_dns_lookups / _fetch_dns_readback; parsing
# (_parse_dns_readback) and the verdict (_evaluate_dns_leak) are pure
# functions so both are unit-testable with fixtures.
# ---------------------------------------------------------------------------

READBACK_BASE_URL = "https://bash.ws/dnsleak/test"
TRIGGER_DOMAIN = "bash.ws"
TRIGGER_COUNT = 3          # unique subdomains resolved per path
READBACK_SETTLE_SECONDS = 1.0  # grace period for observations to appear


def _new_test_id() -> str:
    """Unique per-run, per-path test identifier for the readback service."""
    return secrets.token_hex(8)


def _parse_dns_readback(payload) -> list[str]:
    """
    Parse a bash.ws dnsleak readback payload into the list of DNS resolver
    IPs observed for the test identifier.

    Payload shape: a JSON array of objects like
        {"ip": "203.0.113.53", "country": "...", "asn": "...", "type": "dns"}
    Entries with type "ip" describe the HTTP exit address, not a resolver,
    and are ignored here. Raises ValueError on a malformed payload so the
    caller can treat the readback as unobtainable (INCONCLUSIVE) rather
    than as "no resolvers seen".
    """
    if not isinstance(payload, list):
        raise ValueError(f"Malformed readback payload: expected list, got {type(payload).__name__}")
    servers: list[str] = []
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        if entry.get("type") == "dns" and entry.get("ip"):
            ip = str(entry["ip"])
            if ip not in servers:
                servers.append(ip)
    return servers


def _evaluate_dns_leak(
    direct_dns_servers: list[str],
    proxy_dns_servers: list[str],
) -> tuple[Optional[bool], str, str]:
    """
    Pure verdict logic over the two observed resolver sets.

    Returns (leak_detected, verdict, message):
      - (True,  "LEAK")        the proxy path resolved through at least one
                               resolver the direct path used — the proxy's
                               DNS egress matches the direct/ISP path.
      - (False, "NO_LEAK")     both readbacks were obtained and the proxy
                               path resolves through independent resolvers.
      - (None,  "INCONCLUSIVE") either readback is missing/empty, so no
                               determination is possible. An inconclusive
                               result must never be reported as a pass.
    """
    if not direct_dns_servers or not proxy_dns_servers:
        return (
            None,
            "INCONCLUSIVE",
            "Could not obtain DNS resolver readback for one or both paths. "
            "DNS leak status is INCONCLUSIVE — this is not a pass. "
            "Manual verification recommended.",
        )

    shared = sorted(set(direct_dns_servers) & set(proxy_dns_servers))
    if shared:
        return (
            True,
            "LEAK",
            "DNS LEAK: the proxy path resolved through resolver(s) also used "
            f"by the direct connection ({', '.join(shared)}). DNS queries are "
            "egressing via the direct/ISP resolver path, not the proxy's.",
        )

    return (
        False,
        "NO_LEAK",
        "No DNS leak: the proxy path resolves through independent resolvers "
        f"({', '.join(proxy_dns_servers)}) that differ from the direct "
        f"connection's ({', '.join(direct_dns_servers)}).",
    )


async def _trigger_dns_lookups(session: aiohttp.ClientSession, test_id: str, count: int = TRIGGER_COUNT) -> None:
    """
    Force fresh DNS resolutions of unique subdomains for `test_id` through
    the session's connection path (direct or via proxy). Responses and
    errors are irrelevant — the authoritative server's observation of the
    resolver is the measurement.
    """
    for i in range(count):
        host = f"{i}.{test_id}.{TRIGGER_DOMAIN}"
        try:
            async with session.get(f"https://{host}/", ssl=False) as resp:
                await resp.read()
        except Exception:
            pass


async def _fetch_dns_readback(
    session: aiohttp.ClientSession,
    test_id: str,
) -> Optional[list[str]]:
    """
    Fetch and parse the resolver readback for `test_id`.
    Returns the resolver IP list, or None if the readback could not be
    obtained (service unreachable, timeout, malformed response) — the
    caller must treat None as INCONCLUSIVE, never as an empty result.
    """
    try:
        async with session.get(f"{READBACK_BASE_URL}/{test_id}") as resp:
            if resp.status != 200:
                return None
            payload = await resp.json(content_type=None)
        return _parse_dns_readback(payload)
    except Exception:
        return None


async def _test_dns_leak(proxy: ProxyEntry, timeout: int = 15) -> dict:
    """
    Test for DNS leaks by comparing the DNS resolvers actually observed on
    the direct path vs the proxy path, using per-path test identifiers and
    the bash.ws readback API (see module header).
    """
    results = {
        "proxy": proxy.to_display_dict(),
        "proxy_external_ip": None,
        "direct_ip": None,
        "direct_dns_servers": [],
        "proxy_dns_servers": [],
        "leak_detected": None,
        "verdict": "INCONCLUSIVE",
        "error": None,
    }

    direct_test_id = _new_test_id()
    proxy_test_id = _new_test_id()
    client_timeout = aiohttp.ClientTimeout(total=timeout)

    try:
        # --- Direct path: trigger lookups + note the direct exit IP -------
        async with aiohttp.ClientSession(timeout=client_timeout) as direct_session:
            try:
                async with direct_session.get("https://ipinfo.io/json") as resp:
                    direct_info = await resp.json()
                    results["direct_ip"] = direct_info.get("ip", "unknown")
            except Exception:
                results["direct_ip"] = "could not determine"

            await _trigger_dns_lookups(direct_session, direct_test_id)

        # --- Proxy path: external IP + trigger lookups through the proxy --
        connector = ProxyConnector.from_url(proxy.url)
        async with aiohttp.ClientSession(connector=connector, timeout=client_timeout) as proxy_session:
            try:
                async with proxy_session.get("https://httpbin.org/ip") as resp:
                    data = await resp.json()
                    results["proxy_external_ip"] = data.get("origin", "unknown")
            except Exception:
                try:
                    async with proxy_session.get("https://api.ipify.org?format=json") as resp:
                        data = await resp.json()
                        results["proxy_external_ip"] = data.get("ip", "unknown")
                except Exception as e:
                    results["error"] = f"Cannot reach test endpoints through proxy: {str(e)[:100]}"
                    results["message"] = (
                        "INCONCLUSIVE: the proxy could not be reached, so no DNS "
                        "measurement was possible. This is not a pass."
                    )
                    return results

            await _trigger_dns_lookups(proxy_session, proxy_test_id)

        # --- Readback (via a direct session; it is a plain API query) -----
        await asyncio.sleep(READBACK_SETTLE_SECONDS)
        async with aiohttp.ClientSession(timeout=client_timeout) as readback_session:
            direct_servers = await _fetch_dns_readback(readback_session, direct_test_id)
            proxy_servers = await _fetch_dns_readback(readback_session, proxy_test_id)

        if direct_servers is not None:
            results["direct_dns_servers"] = direct_servers
        if proxy_servers is not None:
            results["proxy_dns_servers"] = proxy_servers

        leak, verdict, message = _evaluate_dns_leak(
            results["direct_dns_servers"],
            results["proxy_dns_servers"],
        )
        results["leak_detected"] = leak
        results["verdict"] = verdict
        results["message"] = message

    except Exception as e:
        results["error"] = str(e)[:200]
        results["leak_detected"] = None
        results["verdict"] = "INCONCLUSIVE"
        results["message"] = (
            "INCONCLUSIVE: the DNS leak test failed before a determination "
            "could be made. This is not a pass."
        )

    return results


# --- Tool parameter models ---

class DNSLeakParams(BaseModel):
    proxy_id: Optional[str] = Field(default=None, description="Proxy ID to test")
    host: Optional[str] = Field(default=None, description="Proxy host (use with port)")
    port: Optional[int] = Field(default=None, description="Proxy port (use with host)")
    timeout_seconds: int = Field(default=15, description="Timeout for DNS leak test")


# --- Tool registration ---

def register_dns_tools(registry: ToolRegistry):

    @registry.register(
        name="test_dns_leak",
        description="Test a proxy for DNS leaks by comparing the DNS resolvers observed on the direct vs proxy paths (resolver readback, not an IP heuristic). Verdict is LEAK, NO_LEAK, or INCONCLUSIVE — inconclusive is never a pass.",
        parameters_model=DNSLeakParams,
    )
    async def test_dns_leak(
        proxy_id: str | None = None,
        host: str | None = None,
        port: int | None = None,
        timeout_seconds: int = 15,
    ) -> dict:
        pool = ProxyPool.load()
        proxy = None
        if proxy_id:
            proxy = pool.get_by_id(proxy_id)
        elif host and port:
            proxy = pool.get_by_address(host, port)

        if not proxy:
            return {"status": "not_found", "message": "Proxy not found in pool"}

        return await _test_dns_leak(proxy, timeout_seconds)
