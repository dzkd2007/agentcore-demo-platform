"""E-Commerce Order Agent — AgentCore Runtime with MCP Gateway tools."""

from __future__ import annotations

import json
import logging
import os
import requests

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp.mcp_client import MCPClient
from mcp.client.streamable_http import streamablehttp_client
from strands_tools.browser import AgentCoreBrowser
from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig, RetrievalConfig
from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager

app = BedrockAgentCoreApp()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
MODEL_ID = os.environ.get("MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")
_GATEWAY_URL = os.environ.get(
    "AGENTCORE_GATEWAY_URL",
    "https://<GATEWAY_ID>.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp",
)
_OAUTH_SECRET_NAME = os.environ.get("OAUTH_SECRET_NAME", "agentcore-demo/m2m-credentials")

SYSTEM_PROMPT = (
    "你是一个电商订单助手，可以帮助用户查询商品、管理订单。\n"
    "当展示多条商品或订单数据时，请使用 Markdown 表格格式。\n"
    "请始终使用中文回答。"
)

_agent = None
_mcp_client = None
_browser_client = None
_initialized = False


def _fetch_access_token(client_id, client_secret, cognito_domain):
    """Get OAuth 2LO access token from Cognito."""
    import base64
    token_url = f"https://{cognito_domain}.auth.{_REGION}.amazoncognito.com/oauth2/token"
    basic_auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    resp = requests.post(
        token_url,
        data="grant_type=client_credentials&scope=agentcore-gateway/tools.invoke",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {basic_auth}",
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _get_agent(session_manager):
    """Lazy-init: create Agent with MCP Gateway tools on first call."""
    global _agent, _mcp_client, _browser_client, _initialized
    if _initialized:
        return _agent

    logger.info("Initializing agent...")
    model = BedrockModel(model_id=MODEL_ID, region_name=_REGION)

    tools = []
    _mcp_client = _create_mcp_client()
    if _mcp_client:
        tools = [_mcp_client]

    _browser_client = AgentCoreBrowser(region=_REGION)
    tools.append(_browser_client.browser)

    _agent = Agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT, session_manager=session_manager)
    _initialized = True
    logger.info("Agent ready, tools=%s", tools)
    return _agent


def _create_mcp_client():
    """Create MCPClient connected to AgentCore Gateway."""
    if not _GATEWAY_URL or not _OAUTH_SECRET_NAME:
        logger.info("Gateway not configured")
        return None

    try:
        import boto3
        sm = boto3.client("secretsmanager", region_name=_REGION)
        logger.info("Reading OAuth secret...")
        resp = sm.get_secret_value(SecretId=_OAUTH_SECRET_NAME)
        creds = json.loads(resp["SecretString"])

        token = _fetch_access_token(
            creds["client_id"],
            creds["client_secret"],
            creds["cognito_domain"],
        )
        logger.info("OAuth token obtained")

        mcp = MCPClient(
            lambda: streamablehttp_client(
                _GATEWAY_URL,
                headers={"Authorization": f"Bearer {token}"},
            )
        )
        logger.info("MCPClient created for Gateway")
        return mcp
    except Exception as e:
        logger.error("MCP client creation FAILED: %s", e, exc_info=True)
        return None


@app.entrypoint
def handler(payload, context=None):
    """Handle invocation. The second param MUST be named 'context' so that
    BedrockAgentCoreApp._takes_context() detects it and passes RequestContext
    (which carries session_id from the X-Amzn-Bedrock-AgentCore-Runtime-Session-Id header).
    """
    prompt = payload.get("prompt", "Hello") if isinstance(payload, dict) else str(payload)

    # Extract session_id from RequestContext
    session_id = None
    if context is not None:
        session_id = getattr(context, "session_id", None)

    # Extract username from payload for actor_id
    actor_id = "anonymous"
    if isinstance(payload, dict):
        actor_id = payload.get("username", "anonymous")
    logger.info("Handler called: session_id=%s, actor_id=%s", session_id, actor_id)

    # Per-session Memory with LTM retrieval (context manager ensures flush)
    mem_id = os.environ.get("AGENTCORE_MEMORY_ID", "<MEMORY_ID>")
    browser_session_id = None

    if mem_id and session_id:
        try:
            config = AgentCoreMemoryConfig(
                memory_id=mem_id,
                session_id=session_id,
                actor_id=actor_id,
                retrieval_config={
                    "preference/{actorId}/{sessionId}": RetrievalConfig(top_k=5, relevance_score=0.5),
                    "semantic/{actorId}/{sessionId}": RetrievalConfig(top_k=10, relevance_score=0.3),
                    "summary/{actorId}/{sessionId}": RetrievalConfig(top_k=3, relevance_score=0.3),
                },
            )
            with AgentCoreMemorySessionManager(
                agentcore_memory_config=config, region_name=_REGION,
            ) as session_manager:
                agent = _get_agent(session_manager)
                logger.info(agent.session_manager)
                logger.info("Memory attached: memory_id=%s, session_id=%s", mem_id, session_id)
                response = agent(prompt)
        except Exception as exc:
            logger.warning("Memory session failed: %s", exc)
            agent.session_manager = None
            response = agent(prompt)
    else:
        response = agent(prompt)

    if _browser_client is not None and _browser_client._sessions:
        browser_session_id = list(_browser_client._sessions.keys())[-1]
    return {"result": str(response), "browser_session_id": browser_session_id}


if __name__ == "__main__":
    app.run()
