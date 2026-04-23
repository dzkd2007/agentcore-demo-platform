"""AgentCore Runtime entry point for E-Commerce Order Agent.

All heavy initialization (BedrockModel, Agent) is deferred to the first
handler invocation to stay within the 30-second cold start window.
Subsequent invocations reuse the cached instances.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from urllib.request import Request, urlopen

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent
from strands.models.bedrock import BedrockModel
from strands_tools.browser import AgentCoreBrowser

app = BedrockAgentCoreApp()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
MODEL_ID = os.environ.get("MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0")
_GATEWAY_ENDPOINT = os.environ.get("AGENTCORE_GATEWAY_ENDPOINT", "")
_OAUTH_SECRET_NAME = os.environ.get("OAUTH_SECRET_NAME", "agentcore-demo/m2m-credentials")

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
    "请始终使用中文回答。"
)

# Lazy-initialized globals
_agent = None
_browser_client = None
_initialized = False


def _get_agent():
    """Return the cached Agent instance, creating it on first call."""
    global _agent, _browser_client, _initialized
    if _initialized:
        return _agent

    logger.info("Initializing BedrockModel + Agent...")
    model = BedrockModel(model_id=MODEL_ID, region_name=_REGION)

    _browser_client = AgentCoreBrowser(region=_REGION)
    _agent = Agent(model=model, tools=[_browser_client.browser], system_prompt=SYSTEM_PROMPT)
    _initialized = True

    # Try loading Gateway tools (non-blocking)
    _try_load_gateway_tools()

    logger.info("Agent initialized successfully")
    return _agent


class _OAuth2TokenCache:
    def __init__(self):
        self._token = None
        self._expires_at = 0.0

    def get_token(self, creds):
        now = time.time()
        if self._token and now < self._expires_at - 60:
            return self._token
        domain = creds["cognito_domain"]
        client_id = creds["client_id"]
        client_secret = creds["client_secret"]
        token_url = f"https://{domain}.auth.{_REGION}.amazoncognito.com/oauth2/token"
        basic_auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        body = "grant_type=client_credentials&scope=agentcore-gateway/tools.invoke"
        req = Request(
            token_url, data=body.encode("utf-8"),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": f"Basic {basic_auth}",
            },
            method="POST",
        )
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        self._token = data["access_token"]
        self._expires_at = now + data.get("expires_in", 3600)
        return self._token


_token_cache = _OAuth2TokenCache()


def _try_load_gateway_tools():
    if not _GATEWAY_ENDPOINT or not _OAUTH_SECRET_NAME:
        logger.info("Gateway not configured — running without tools")
        return
    try:
        import boto3
        sm = boto3.client("secretsmanager", region_name=_REGION)
        resp = sm.get_secret_value(SecretId=_OAUTH_SECRET_NAME)
        creds = json.loads(resp["SecretString"])
        if not all(k in creds for k in ("client_id", "client_secret", "cognito_domain")):
            return

        from strands.tools.mcp import MCPClient
        from mcp.client.streamable_http import streamablehttp_client

        def _transport_factory():
            token = _token_cache.get_token(creds)
            return streamablehttp_client(
                url=_GATEWAY_ENDPOINT,
                headers={"Authorization": f"Bearer {token}"},
            )

        mcp_client = MCPClient(_transport_factory)
        tools = mcp_client.list_tools()
        if tools and _agent:
            _agent.tools.extend(tools)
            logger.info("Loaded %d tools from Gateway", len(tools))
    except Exception as exc:
        logger.warning("Gateway tools load failed (non-fatal): %s", exc)


@app.entrypoint
def handler(payload, context=None):
    """Handle invocation. The second param MUST be named 'context' so that
    BedrockAgentCoreApp._takes_context() detects it and passes RequestContext
    (which carries session_id from the X-Amzn-Bedrock-AgentCore-Runtime-Session-Id header).
    """
    agent = _get_agent()
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else str(payload)

    # Extract session_id from RequestContext
    session_id = None
    if context is not None:
        session_id = getattr(context, "session_id", None)

    # Extract username from payload for actor_id
    actor_id = "anonymous"
    if isinstance(payload, dict):
        actor_id = payload.get("username", "anonymous")
    logger.info("Handler called: session_id=%s, actor_id=%s", session_id, actor_id)

    # Per-session Memory with LTM retrieval
    mem_id = os.environ.get("AGENTCORE_MEMORY_ID", "")
    browser_session_id = None

    if mem_id and session_id:
        try:
            from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig, RetrievalConfig
            from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager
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
                agent.session_manager = session_manager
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
