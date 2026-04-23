"""E-Commerce Order Agent — deployed on AgentCore Runtime.

Uses Strands Agents SDK with Claude Sonnet 4 model, connects to
AgentCore Gateway via MCP protocol for tool access.

Tools (8 total, registered on AgentCore Gateway):
  - query_products: Query product catalog
  - get_product_detail: Get product details
  - query_orders: Query orders by ID or user
  - create_order: Create order with stock deduction
  - update_order_status: Update order status
  - cancel_order: Cancel order and restore stock
  - create_product: Create new product entry
  - web_browser: AgentCore Browser for web browsing

Authentication:
  - Inbound (Agent → Gateway): OAuth 2LO client_credentials via Cognito
  - Outbound (Gateway → Tool Lambdas): IAM Role

Integrates AgentCore Memory (AgentCoreMemorySessionManager).

Requirements: 4.1, 4.2, 4.3
"""

from __future__ import annotations

import base64
import logging
import os
import time
from typing import Any
from urllib.request import Request, urlopen
import json

from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (sourced from environment variables at runtime)
# ---------------------------------------------------------------------------
_REGION = os.environ.get("AWS_REGION", "us-east-1")
_MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0"
)
_GATEWAY_ENDPOINT = os.environ.get("AGENTCORE_GATEWAY_ENDPOINT", "")

# OAuth 2LO (client_credentials) configuration for AgentCore Gateway
_COGNITO_DOMAIN = os.environ.get("COGNITO_DOMAIN", "")  # e.g. agentcore-demo
_COGNITO_M2M_CLIENT_ID = os.environ.get("COGNITO_M2M_CLIENT_ID", "")
_COGNITO_M2M_CLIENT_SECRET = os.environ.get("COGNITO_M2M_CLIENT_SECRET", "")

# The 8 tools registered on AgentCore Gateway (Req 4.3)
GATEWAY_TOOL_NAMES = [
    "query_products",
    "get_product_detail",
    "query_orders",
    "create_order",
    "update_order_status",
    "cancel_order",
    "create_product",
    "web_browser",
]

SYSTEM_PROMPT = (
    "你是一个电商订单助手，可以帮助用户查询商品、管理订单。\n"
    "你可以使用以下工具：\n"
    "- query_products: 查询商品列表，支持按名称和制造商搜索\n"
    "- get_product_detail: 获取商品详细信息\n"
    "- query_orders: 查询订单，支持按订单号或用户名查询\n"
    "- create_order: 创建订单（会自动扣减库存）\n"
    "- update_order_status: 更新订单状态\n"
    "- cancel_order: 取消订单（会自动恢复库存）\n"
    "- create_product: 创建新商品条目\n"
    "- web_browser: 浏览网页获取商品信息\n\n"
    "当用户需要搜索网上的商品信息时，使用 web_browser 工具浏览电商网站，"
    "然后可以使用 create_product 工具将搜索到的商品信息写入数据库。\n"
    "请始终使用中文回答。"
)


# ---------------------------------------------------------------------------
# OAuth 2LO token management (Req 4.2)
# ---------------------------------------------------------------------------
class _OAuth2TokenCache:
    """Simple in-memory cache for OAuth 2LO access tokens."""

    def __init__(self) -> None:
        self._token: str | None = None
        self._expires_at: float = 0.0

    def get_token(
        self,
        cognito_domain: str,
        client_id: str,
        client_secret: str,
        region: str = "us-east-1",
    ) -> str:
        """Return a valid access token, refreshing if expired.

        Uses the Cognito /oauth2/token endpoint with client_credentials grant.
        """
        now = time.time()
        if self._token and now < self._expires_at - 60:
            return self._token

        token_url = (
            f"https://{cognito_domain}.auth.{region}.amazoncognito.com"
            f"/oauth2/token"
        )
        credentials = base64.b64encode(
            f"{client_id}:{client_secret}".encode()
        ).decode()

        body = "grant_type=client_credentials&scope=agentcore-gateway/tools.invoke"
        req = Request(
            token_url,
            data=body.encode("utf-8"),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {credentials}",
            },
            method="POST",
        )

        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        self._token = data["access_token"]
        self._expires_at = now + data.get("expires_in", 3600)
        logger.debug("OAuth 2LO token refreshed, expires_in=%s", data.get("expires_in"))
        return self._token


_token_cache = _OAuth2TokenCache()


def _get_oauth_token(
    cognito_domain: str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
) -> str:
    """Obtain an OAuth 2LO access token for AgentCore Gateway."""
    domain = cognito_domain or _COGNITO_DOMAIN
    cid = client_id or _COGNITO_M2M_CLIENT_ID
    secret = client_secret or _COGNITO_M2M_CLIENT_SECRET

    if not all([domain, cid, secret]):
        raise ValueError(
            "OAuth 2LO credentials are required. Set COGNITO_DOMAIN, "
            "COGNITO_M2M_CLIENT_ID, and COGNITO_M2M_CLIENT_SECRET "
            "environment variables."
        )

    return _token_cache.get_token(domain, cid, secret, _REGION)


# ---------------------------------------------------------------------------
# MCP Client factory (Req 4.2 — OAuth 2LO + Streamable HTTP)
# ---------------------------------------------------------------------------
def create_mcp_client(
    gateway_endpoint: str | None = None,
    *,
    cognito_domain: str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
) -> MCPClient:
    """Create an MCP client connected to AgentCore Gateway with OAuth 2LO auth.

    Uses Streamable HTTP transport with a Bearer token obtained via
    Cognito client_credentials (OAuth 2LO) flow.

    Args:
        gateway_endpoint: The AgentCore Gateway MCP endpoint URL.
            Falls back to AGENTCORE_GATEWAY_ENDPOINT env var.
        cognito_domain: Cognito domain prefix for token endpoint.
        client_id: OAuth 2LO client ID.
        client_secret: OAuth 2LO client secret.

    Returns:
        Configured MCPClient instance with OAuth 2LO authentication.
    """
    from mcp.client.streamable_http import streamablehttp_client

    endpoint = gateway_endpoint or _GATEWAY_ENDPOINT
    if not endpoint:
        raise ValueError(
            "AgentCore Gateway endpoint is required. "
            "Set AGENTCORE_GATEWAY_ENDPOINT environment variable "
            "or pass gateway_endpoint parameter."
        )

    def _transport_factory():
        token = _get_oauth_token(cognito_domain, client_id, client_secret)
        return streamablehttp_client(
            url=endpoint,
            headers={"Authorization": f"Bearer {token}"},
        )

    return MCPClient(_transport_factory)


# ---------------------------------------------------------------------------
# Agent factory  (Req 4.1, 4.2, 4.3)
# ---------------------------------------------------------------------------
def create_ecommerce_order_agent(
    *,
    session_id: str | None = None,
    actor_id: str | None = None,
    memory_id: str | None = None,
    gateway_endpoint: str | None = None,
    mcp_client: MCPClient | None = None,
    browser_client=None,
) -> Agent:
    """Create an E-Commerce Order Agent instance.

    The agent connects to AgentCore Gateway via MCP protocol to access
    tools registered on the gateway side. Authentication uses OAuth 2LO
    (client credentials) + Cognito for inbound, IAM Role for outbound.

    Args:
        session_id: Session identifier for AgentCore Memory.
        actor_id: Actor identifier for AgentCore Memory.
        memory_id: AgentCore Memory resource ID.
        gateway_endpoint: AgentCore Gateway MCP endpoint URL.
        mcp_client: Pre-configured MCPClient (overrides gateway_endpoint).
        browser_client: Optional BrowserClient instance for web_browser tool.

    Returns:
        A configured Strands Agent ready to handle e-commerce requests.
    """
    # --- Model (Req 4.1) ---
    bedrock_model = BedrockModel(
        model_id=_MODEL_ID,
        region_name=_REGION,
    )

    # --- MCP tools from AgentCore Gateway (Req 4.2, 4.3) ---
    if mcp_client is None:
        mcp_client = create_mcp_client(gateway_endpoint)

    tools = mcp_client.list_tools()

    # Add BrowserClient if provided
    if browser_client is not None:
        tools.append(browser_client)

    # --- AgentCore Memory session manager ---
    session_manager = None
    mem_id = memory_id or os.environ.get("AGENTCORE_MEMORY_ID", "")
    if mem_id and session_id:
        try:
            from bedrock_agentcore.memory.integrations.strands.config import (
                AgentCoreMemoryConfig,
            )
            from bedrock_agentcore.memory.integrations.strands.session_manager import (
                AgentCoreMemorySessionManager,
            )

            agentcore_memory_config = AgentCoreMemoryConfig(
                memory_id=mem_id,
                session_id=session_id,
                actor_id=actor_id or "default_actor",
            )
            session_manager = AgentCoreMemorySessionManager(
                agentcore_memory_config=agentcore_memory_config,
                region_name=_REGION,
            )
        except Exception as exc:
            logger.warning("AgentCore Memory init failed (non-fatal): %s", exc)

    # --- Build Agent ---
    agent_kwargs: dict[str, Any] = {
        "model": bedrock_model,
        "tools": tools,
        "system_prompt": SYSTEM_PROMPT,
    }
    if session_manager is not None:
        agent_kwargs["session_manager"] = session_manager

    return Agent(**agent_kwargs)
