"""Strands Agents MCP documentation server integration.

Provides a shared MCPClient factory that connects to the strands-agents-mcp-server
via stdio transport. This gives sub-agents access to search_docs and fetch_doc
tools for looking up Strands Agents SDK documentation.
"""
from __future__ import annotations

import logging

from strands.tools.mcp import MCPClient

logger = logging.getLogger(__name__)


def create_strands_docs_mcp_client() -> MCPClient:
    """Create an MCPClient connected to strands-agents-mcp-server via stdio.

    The server provides two tools:
    - search_docs: Search Strands Agents documentation with intelligent ranking
    - fetch_doc: Browse document structure and fetch specific sections

    Requires ``uvx`` to be installed (comes with ``uv``).

    Returns:
        MCPClient configured for strands-agents-mcp-server.
    """
    from mcp import stdio_client, StdioServerParameters

    return MCPClient(lambda: stdio_client(
        StdioServerParameters(
            command="uvx",
            args=["strands-agents-mcp-server"],
            env={"FASTMCP_LOG_LEVEL": "ERROR"},
        )
    ))
