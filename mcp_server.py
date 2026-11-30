#!/usr/bin/env python3
"""Red-Agent MCP server (stdio).

Exposes every tool in Red-Agent's ToolRegistry as an MCP tool, so any MCP
client (Claude Desktop, Claude Code, another agent, ...) can drive the proxy
command center directly — no DeepSeek API key, no interactive chat loop.

The registry is assembled by ``main.build_tool_registry()``, the exact same
assembly the chat application uses, so the MCP surface and the chat surface
can never drift apart. Tool names, descriptions, and input schemas come from
the registry itself (schemas are each tool's pydantic ``parameters_model``
rendered with ``model_json_schema()``).

Run:
    pip install -r requirements.txt -r requirements-mcp.txt
    python mcp_server.py

See MCP.md for client configuration.
"""

import asyncio
import json
import sys

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from main import build_tool_registry

registry = build_tool_registry()


def _mcp_tools() -> list[types.Tool]:
    """Translate the registry's OpenAI-format definitions into MCP tools."""
    tools: list[types.Tool] = []
    for definition in registry.get_tool_definitions():
        fn = definition["function"]
        schema = fn.get("parameters") or {"type": "object", "properties": {}}
        tools.append(
            types.Tool(
                name=fn["name"],
                description=fn.get("description", ""),
                input_schema=schema,
            )
        )
    return tools


async def _on_list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=_mcp_tools())


async def _on_call_tool(ctx, params) -> types.CallToolResult:
    """Execute a registry tool and return its result as JSON text.

    Tool failures (unknown tool, bad arguments, exceptions inside the tool)
    are returned as MCP tool errors carrying the exception message — the
    server itself never crashes on a bad call.
    """
    name = params.name
    arguments = params.arguments or {}
    try:
        result = await registry.execute(name, arguments)
    except Exception as e:  # registry.execute already guards, but be safe
        return types.CallToolResult(
            content=[
                types.TextContent(type="text", text=f"{type(e).__name__}: {e}")
            ],
            is_error=True,
        )

    # ToolRegistry.execute reports failures as {"error": "..."} dicts.
    if isinstance(result, dict) and "error" in result:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=str(result["error"]))],
            is_error=True,
        )

    try:
        text = json.dumps(result, indent=2, default=str)
    except (TypeError, ValueError):
        text = str(result)
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        is_error=False,
    )


server = Server(
    "red-agent",
    on_list_tools=_on_list_tools,
    on_call_tool=_on_call_tool,
)


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    # stdout belongs to the JSON-RPC transport; keep diagnostics on stderr.
    print(
        f"red-agent MCP server: {len(registry.get_tool_definitions())} tools loaded",
        file=sys.stderr,
    )
    asyncio.run(main())
