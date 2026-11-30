# Red-Agent as an MCP Server

`mcp_server.py` exposes Red-Agent's entire tool layer over the
[Model Context Protocol](https://modelcontextprotocol.io) (stdio transport),
so any MCP client — Claude Desktop, Claude Code, or another agent — can drive
the proxy command center directly.

The server is a thin adapter over the same `ToolRegistry` the chat
application builds (`main.build_tool_registry()`): tool names, descriptions,
and input schemas come straight from the registry (each schema is the tool's
pydantic `parameters_model` rendered with `model_json_schema()`), so the MCP
surface and the chat surface can never drift apart.

## No API key required

The MCP server never constructs a chat session and never reads
`DEEPSEEK_API_KEY`. The DeepSeek key is only needed by the interactive chat
CLI (`python main.py`). Tools that inherently need live network access
(proxy discovery, health checks, proxied requests) are exposed like
everything else — they simply do their job when called.

## Running it

```bash
git clone https://github.com/Insider77Circle/Red-Agent.git
cd Red-Agent

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt -r requirements-mcp.txt

python mcp_server.py            # speaks MCP on stdio; logs go to stderr
```

The server reads and writes the same pool file as the chat app
(`data/proxies.json`), so state is shared between the two front-ends.

## Client configuration

Point any MCP client at the server with a stdio server entry. Generic
example (the shape used by Claude Desktop / Claude Code `mcpServers`
configs):

```json
{
  "mcpServers": {
    "red-agent": {
      "command": "/path/to/Red-Agent/venv/bin/python",
      "args": ["/path/to/Red-Agent/mcp_server.py"],
      "cwd": "/path/to/Red-Agent"
    }
  }
}
```

Use the venv's Python interpreter so the `mcp` package and Red-Agent's core
dependencies are importable. No `env` block is needed — there is no API key
to pass.

## Behavior notes

- Tool results are returned as JSON text content.
- Tool failures (unknown tool, invalid arguments, exceptions inside a tool)
  are returned as MCP tool errors carrying the exception message; the server
  keeps running.
- `proxy_exec` runs arbitrary shell commands with proxy environment
  variables set — it is part of Red-Agent's tool layer and is exposed like
  every other tool. Only connect clients you trust to this server.

## Exposed tools (35)

Generated from the live registry — identical to what `tools/list` returns.

| Tool | Description | Parameters |
|---|---|---|
| `add_proxy` | Add a single proxy to the local pool. Requires host and port. Protocol defaults to HTTP. | `host`, `port`, `protocol`, `username`, `password`, `tags` |
| `remove_proxy` | Remove a proxy from the pool by its ID or by host:port address. | `proxy_id`, `host`, `port` |
| `list_proxies` | List all proxies in the pool, optionally filtered by protocol, country, alive status, or tags. | `protocol`, `country`, `alive_only`, `tags` |
| `clear_dead_proxies` | Remove all proxies that have failed health checks beyond the failure threshold. | `failure_threshold` |
| `import_proxies` | Bulk import proxies from text. Expects one proxy per line in ip:port format. | `text`, `protocol` |
| `clean_stale_proxies` | Remove proxies that haven't been seen during discovery for a specified number of hours. Helps keep the pool fresh by pruning entries no longer reported by any source. | `stale_hours` |
| `check_proxy` | Health-check a single proxy for connectivity, latency, and anonymity level. | `proxy_id`, `host`, `port`, `timeout_seconds` |
| `check_all_proxies` | Run concurrent health checks on all proxies in the pool. Returns summary statistics. | `timeout_seconds`, `max_concurrent` |
| `check_proxy_anonymity` | Specifically check a proxy's anonymity level (transparent, anonymous, or elite). | `proxy_id`, `host`, `port` |
| `discover_proxies` | Fetch proxies from public APIs (ProxyScrape, Geonode, Proxy-List.Download, PubProxy, Free-Proxy-List.net). Adds new ones to the pool with smart dedup. Optionally auto-validates new proxies and discards dead ones. | `source`, `protocol`, `country`, `anonymity`, `limit`, `auto_validate`, `validate_timeout`, `validate_concurrency` |
| `list_discovery_sources` | List all available proxy discovery sources. | — |
| `select_proxy` | Find the best proxy matching criteria (country, latency, protocol, anonymity). Returns the fastest alive match. | `country`, `max_latency_ms`, `protocol`, `anonymity_level` |
| `build_proxy_chain` | Build a multi-hop proxy chain from the pool. Prefers geographic diversity and alive proxies. | `chain_length`, `countries`, `protocols`, `tor_final_hop`, `tor_host`, `tor_port` |
| `configure_rotation` | Configure proxy rotation strategy. Selects proxies from the pool based on filters and sets up rotation. | `strategy`, `protocol`, `country`, `alive_only` |
| `get_rotation_next` | Get the next proxy from the configured rotation. Must configure_rotation first. | — |
| `check_tor_availability` | Check if Tor SOCKS5 proxy is available on localhost. | `tor_host`, `tor_port` |
| `generate_proxychains_conf` | Generate a proxychains.conf file from the proxy pool. Supports filtering and all chain modes. | `chain_type`, `proxy_dns`, `alive_only`, `protocol`, `country`, `max_proxies`, `output_path`, `tcp_read_timeout`, `tcp_connect_timeout`, `quiet_mode` |
| `set_chain_type` | Update the chain type in the existing proxychains.conf file. | `chain_type` |
| `export_chain` | Export a specific proxy chain (list of proxy IDs) to a proxychains.conf file. | `chain_proxy_ids`, `chain_type`, `proxy_dns`, `output_path`, `tor_final_hop`, `tor_host`, `tor_port` |
| `generate_and_apply_chain` | Generate a proxychains.conf file from a list of proxy IDs AND set it as the active config for built-in proxy execution. Combines export_chain + apply_proxy_config in one step. | `chain_proxy_ids`, `proxy_dns`, `timeout` |
| `proxy_fetch` | Execute an HTTP request through a proxy or proxy chain. Specify proxy_id for single-hop or chain_proxy_ids for multi-hop. If neither is specified, uses the active proxy config (if set) or direct connection. Returns status code, headers, and body (truncated to 4KB). | `url`, `method`, `proxy_id`, `chain_proxy_ids`, `headers`, `body`, `timeout`, `follow_redirects` |
| `proxy_curl` | Simple curl-like fetch through a proxy. Provide a URL and optionally a proxy_id. Uses GET method. Returns status code and response body. | `url`, `proxy_id`, `headers` |
| `proxy_exec` | Run any shell command with proxy environment variables set (HTTP_PROXY, HTTPS_PROXY, ALL_PROXY). Most CLI tools (curl, wget, pip, git, python, nmap --proxies, etc.) respect these variables. Uses the specified proxy_id or the active config. Returns stdout and stderr. | `command`, `proxy_id`, `timeout` |
| `apply_proxy_config` | Set the active proxy configuration. All subsequent proxy_fetch/proxy_curl calls that don't specify an explicit proxy will use this config. Pass a single proxy ID for single-hop, or multiple IDs for a multi-hop chain. The order of IDs defines the chain order. | `proxy_ids`, `proxy_dns`, `timeout` |
| `show_active_config` | Show the currently active proxy configuration that RedAgent uses for proxied requests. | — |
| `clear_active_config` | Remove the active proxy config. All requests will go direct (no proxy) unless explicitly specified. | — |
| `test_dns_leak` | Test a proxy for DNS leaks by comparing IP visibility and DNS resolution paths. | `proxy_id`, `host`, `port`, `timeout_seconds` |
| `check_tls_fingerprint` | Compare TLS certificate fingerprints through a proxy vs direct connection to detect MITM interception. | `proxy_id`, `host`, `port`, `target_host` |
| `check_content_injection` | Detect if a proxy is injecting or modifying HTTP response content (ads, tracking, malware). | `proxy_id`, `host`, `port` |
| `full_security_audit` | Run a comprehensive security audit on a proxy: DNS leak test, TLS fingerprint check, and content injection detection. | `proxy_id`, `host`, `port`, `target_host` |
| `show_pool_stats` | Show summary statistics of the proxy pool: counts, protocols, countries, latency distribution, anonymity breakdown. | — |
| `show_latency_report` | Show a latency ranking of proxies, sorted fastest to slowest. | `top_n` |
| `start_discovery_scheduler` | Start a background task that periodically discovers new proxies and adds them to the pool. Runs in the background while you continue using RedAgent. | `interval_minutes`, `source`, `protocol`, `auto_validate`, `limit` |
| `stop_discovery_scheduler` | Stop the background discovery scheduler. | — |
| `discovery_scheduler_status` | Check the current status of the background discovery scheduler. | — |
