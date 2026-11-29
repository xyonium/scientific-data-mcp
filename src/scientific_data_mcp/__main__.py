"""CLI entry point: stdio MCP by default, streamable HTTP with --http."""

from __future__ import annotations

import argparse
import os

from mcp.server.transport_security import TransportSecuritySettings

from .server import build_server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="scientific-data-mcp",
        description="Free, keyless MCP server for scientific entity data.",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help="serve streamable HTTP instead of stdio (for mcpo/remote clients)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host")
    parser.add_argument("--port", type=int, default=8000, help="HTTP bind port")
    parser.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        help="Host header allowed through DNS-rebinding protection (repeatable)",
    )
    parser.add_argument(
        "--allowed-origin",
        action="append",
        default=[],
        help="Origin header allowed through DNS-rebinding protection (repeatable)",
    )
    args = parser.parse_args(argv)

    mcp = build_server()
    if args.http:
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        allowed_hosts = args.allowed_host or _env_list("MCP_ALLOWED_HOSTS")
        allowed_origins = args.allowed_origin or _env_list("MCP_ALLOWED_ORIGINS")
        if allowed_hosts or allowed_origins:
            mcp.settings.transport_security = TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=allowed_hosts
                or ["127.0.0.1:*", "localhost:*", "[::1]:*"],
                allowed_origins=allowed_origins
                or [
                    "http://127.0.0.1:*",
                    "http://localhost:*",
                    "http://[::1]:*",
                ],
            )
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()


def _env_list(name: str) -> list[str]:
    raw = os.environ.get(name, "")
    return [item.strip() for item in raw.split(",") if item.strip()]
