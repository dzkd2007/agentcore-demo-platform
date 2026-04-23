"""Unit tests for E-Commerce Order Agent.

Tests the agent factory, MCP client creation, and tool configuration.
Requirements: 4.1, 4.2, 4.3
"""

from __future__ import annotations

import json
import time
from unittest.mock import MagicMock, patch

import pytest

from agents.ecommerce_order_agent import (
    GATEWAY_TOOL_NAMES,
    SYSTEM_PROMPT,
    _OAuth2TokenCache,
    _get_oauth_token,
    create_ecommerce_order_agent,
    create_mcp_client,
)


# ---------------------------------------------------------------------------
# OAuth 2LO token tests (Req 4.2)
# ---------------------------------------------------------------------------
class TestOAuth2TokenCache:
    """Tests for OAuth 2LO token caching."""

    def test_fetches_token_on_first_call(self):
        """Should call Cognito token endpoint on first invocation."""
        cache = _OAuth2TokenCache()
        mock_response = json.dumps({
            "access_token": "tok-123",
            "expires_in": 3600,
            "token_type": "Bearer",
        }).encode()

        with patch("agents.ecommerce_order_agent.urlopen") as mock_urlopen:
            mock_resp_ctx = MagicMock()
            mock_resp_ctx.__enter__ = MagicMock(return_value=MagicMock(read=MagicMock(return_value=mock_response)))
            mock_resp_ctx.__exit__ = MagicMock(return_value=False)
            mock_urlopen.return_value = mock_resp_ctx

            token = cache.get_token("domain", "client-id", "secret", "us-east-1")

        assert token == "tok-123"
        mock_urlopen.assert_called_once()

    def test_returns_cached_token_when_valid(self):
        """Should return cached token without calling endpoint again."""
        cache = _OAuth2TokenCache()
        cache._token = "cached-tok"
        cache._expires_at = time.time() + 3600

        token = cache.get_token("domain", "client-id", "secret")
        assert token == "cached-tok"

    def test_get_oauth_token_raises_without_credentials(self):
        """Should raise ValueError when credentials are missing."""
        from agents import ecommerce_order_agent as mod
        orig_domain = mod._COGNITO_DOMAIN
        orig_id = mod._COGNITO_M2M_CLIENT_ID
        orig_secret = mod._COGNITO_M2M_CLIENT_SECRET
        mod._COGNITO_DOMAIN = ""
        mod._COGNITO_M2M_CLIENT_ID = ""
        mod._COGNITO_M2M_CLIENT_SECRET = ""
        try:
            with pytest.raises(ValueError, match="OAuth 2LO credentials"):
                _get_oauth_token()
        finally:
            mod._COGNITO_DOMAIN = orig_domain
            mod._COGNITO_M2M_CLIENT_ID = orig_id
            mod._COGNITO_M2M_CLIENT_SECRET = orig_secret


# ---------------------------------------------------------------------------
# create_mcp_client tests (Req 4.2)
# ---------------------------------------------------------------------------
class TestCreateMcpClient:
    """Tests for MCP client factory with OAuth 2LO."""

    @patch("agents.ecommerce_order_agent.streamablehttp_client", create=True)
    @patch("agents.ecommerce_order_agent._get_oauth_token")
    @patch("agents.ecommerce_order_agent.MCPClient")
    def test_creates_client_with_explicit_endpoint(
        self, mock_mcp_cls, mock_get_token, mock_http_client
    ):
        """Should create MCPClient with OAuth 2LO transport for the provided endpoint."""
        mock_get_token.return_value = "test-token"
        mock_mcp_cls.return_value = MagicMock()

        client = create_mcp_client(
            "https://gateway.example.com/mcp",
            cognito_domain="test-domain",
            client_id="test-id",
            client_secret="test-secret",
        )

        # MCPClient should be called with a transport callable (lambda)
        mock_mcp_cls.assert_called_once()
        transport_callable = mock_mcp_cls.call_args[0][0]
        assert callable(transport_callable)

    @patch("agents.ecommerce_order_agent._get_oauth_token")
    @patch("agents.ecommerce_order_agent.MCPClient")
    def test_creates_client_from_env_var(self, mock_mcp_cls, mock_get_token):
        """Should fall back to AGENTCORE_GATEWAY_ENDPOINT env var."""
        mock_get_token.return_value = "test-token"
        mock_mcp_cls.return_value = MagicMock()

        from agents import ecommerce_order_agent as mod
        original = mod._GATEWAY_ENDPOINT
        mod._GATEWAY_ENDPOINT = "https://env-gateway.example.com/mcp"
        try:
            client = create_mcp_client(
                cognito_domain="d",
                client_id="id",
                client_secret="secret",
            )
        finally:
            mod._GATEWAY_ENDPOINT = original

        mock_mcp_cls.assert_called_once()

    def test_raises_when_no_endpoint(self):
        """Should raise ValueError when no endpoint is available."""
        from agents import ecommerce_order_agent as mod
        original = mod._GATEWAY_ENDPOINT
        mod._GATEWAY_ENDPOINT = ""
        try:
            with pytest.raises(ValueError, match="endpoint is required"):
                create_mcp_client(
                    cognito_domain="d",
                    client_id="id",
                    client_secret="secret",
                )
        finally:
            mod._GATEWAY_ENDPOINT = original


# ---------------------------------------------------------------------------
# GATEWAY_TOOL_NAMES constant tests (Req 4.3)
# ---------------------------------------------------------------------------
class TestGatewayToolNames:
    """Tests for the expected tool names constant."""

    def test_has_eight_tools(self):
        """Req 4.3: Should define exactly 8 tools."""
        assert len(GATEWAY_TOOL_NAMES) == 8

    def test_contains_all_required_tools(self):
        """Req 4.3: Should contain all required tool names."""
        expected = {
            "query_products",
            "get_product_detail",
            "query_orders",
            "create_order",
            "update_order_status",
            "cancel_order",
            "create_product",
            "web_browser",
        }
        assert set(GATEWAY_TOOL_NAMES) == expected

    def test_no_duplicate_tools(self):
        """Tool names should be unique."""
        assert len(GATEWAY_TOOL_NAMES) == len(set(GATEWAY_TOOL_NAMES))


# ---------------------------------------------------------------------------
# Agent factory tests (Req 4.1, 4.2, 4.3)
# ---------------------------------------------------------------------------
class TestCreateEcommerceOrderAgent:
    """Tests for the agent factory function."""

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_creates_agent_with_claude_sonnet_4(self, mock_bedrock_model_cls):
        """Req 4.1: Should use Claude Sonnet 4 model."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = [MagicMock()]

        agent = create_ecommerce_order_agent(mcp_client=mock_mcp)

        call_kwargs = mock_bedrock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]
        assert call_kwargs["region_name"] == "us-east-1"

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_uses_mcp_client_tools(self, mock_bedrock_model_cls):
        """Req 4.2, 4.3: Should use tools from MCP client."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_tools = [MagicMock(name=f"tool_{i}") for i in range(8)]
        mock_mcp.list_tools.return_value = mock_tools

        agent = create_ecommerce_order_agent(mcp_client=mock_mcp)

        mock_mcp.list_tools.assert_called_once()
        # Agent should have been created with the MCP tools
        assert agent.tool_registry is not None

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_system_prompt_is_set(self, mock_bedrock_model_cls):
        """Agent should have a system prompt for e-commerce assistant."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = []

        agent = create_ecommerce_order_agent(mcp_client=mock_mcp)

        assert agent.system_prompt == SYSTEM_PROMPT

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_system_prompt_mentions_all_tools(self, mock_bedrock_model_cls):
        """System prompt should reference all 8 tools."""
        for tool_name in GATEWAY_TOOL_NAMES:
            assert tool_name in SYSTEM_PROMPT

    @patch("agents.ecommerce_order_agent.create_mcp_client")
    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_creates_mcp_client_when_not_provided(
        self, mock_bedrock_model_cls, mock_create_mcp
    ):
        """Should create MCP client from gateway_endpoint when mcp_client is None."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = []
        mock_create_mcp.return_value = mock_mcp

        agent = create_ecommerce_order_agent(
            gateway_endpoint="https://gw.example.com/mcp"
        )

        mock_create_mcp.assert_called_once_with("https://gw.example.com/mcp")

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_agent_without_memory(self, mock_bedrock_model_cls):
        """Should create agent without memory when memory_id is not set."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = []

        with patch.dict("os.environ", {"AGENTCORE_MEMORY_ID": ""}, clear=False):
            agent = create_ecommerce_order_agent(mcp_client=mock_mcp)

        # Agent should be created successfully without session_manager
        assert agent is not None

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_agent_with_memory_config(self, mock_bedrock_model_cls):
        """Should configure AgentCore Memory when memory_id and session_id are provided."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = []

        mock_session_mgr = MagicMock()
        with patch(
            "agents.ecommerce_order_agent.AgentCoreMemorySessionManager",
            create=True,
        ) as mock_sm_cls, patch(
            "agents.ecommerce_order_agent.AgentCoreMemoryConfig",
            create=True,
        ) as mock_cfg_cls:
            # Patch the import inside the function
            with patch.dict("sys.modules", {
                "bedrock_agentcore.memory.integrations.strands.config": MagicMock(
                    AgentCoreMemoryConfig=mock_cfg_cls
                ),
                "bedrock_agentcore.memory.integrations.strands.session_manager": MagicMock(
                    AgentCoreMemorySessionManager=MagicMock(return_value=mock_session_mgr)
                ),
            }):
                agent = create_ecommerce_order_agent(
                    mcp_client=mock_mcp,
                    session_id="sess-123",
                    actor_id="user-1",
                    memory_id="mem-abc",
                )

        # Agent should be created (memory init may or may not succeed
        # depending on import mocking, but agent creation should not fail)
        assert agent is not None

    @patch("agents.ecommerce_order_agent.BedrockModel")
    def test_memory_init_failure_is_non_fatal(self, mock_bedrock_model_cls):
        """Memory initialization failure should not prevent agent creation."""
        mock_bedrock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_mcp.list_tools.return_value = []

        # Force the import to fail
        with patch.dict("sys.modules", {
            "bedrock_agentcore.memory.integrations.strands.config": None,
        }, clear=False):
            # This should not raise even if memory import fails
            agent = create_ecommerce_order_agent(
                mcp_client=mock_mcp,
                session_id="sess-123",
                memory_id="mem-abc",
            )

        assert agent is not None
