"""Deployment Agent — deploys to AgentCore Runtime and registers in Agent Registry.

Part of the Agent Builder pipeline. Receives reviewed and approved Agent code,
deploys it to AgentCore Runtime, and registers the new agent's metadata in
the Agent Registry DynamoDB table.

Requirements: 5.2, 5.5
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import boto3
from strands import Agent
from strands.models import BedrockModel

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0"
)
_AGENT_REGISTRY_TABLE = os.environ.get("AGENT_REGISTRY_TABLE", "agent_registry")

SYSTEM_PROMPT = (
    "你是一个部署专家，负责将生成的 Agent 代码部署到 AWS Bedrock AgentCore Runtime，"
    "并在 Agent Registry 中注册新 Agent 的元数据。\n\n"
    "部署流程：\n"
    "1. 验证代码审查结果为 pass\n"
    "2. 打包 Agent 代码和依赖\n"
    "3. 调用 AgentCore Runtime API 部署 Agent\n"
    "4. 等待部署完成并获取 endpoint\n"
    "5. 在 Agent Registry DynamoDB 表中注册元数据\n"
    "6. 如果有 Tool，注册到 AgentCore Gateway\n\n"
    "输出格式：返回一个 JSON 对象，包含：\n"
    "- agent_id: 新 Agent 的 ID\n"
    "- endpoint: AgentCore Runtime endpoint\n"
    "- status: 'active' 或 'failed'\n"
    "- gateway_id: AgentCore Gateway ID（如有）\n"
    "- message: 部署结果描述\n\n"
    "请始终使用中文回答。"
)


def register_agent_in_registry(
    *,
    agent_name: str,
    description: str,
    endpoint: str,
    gateway_id: str | None = None,
    table_name: str | None = None,
) -> dict[str, str]:
    """Register a newly deployed agent in the Agent Registry DynamoDB table.

    Args:
        agent_name: Display name of the agent.
        description: Agent description.
        endpoint: AgentCore Runtime endpoint URL.
        gateway_id: Associated AgentCore Gateway ID (optional).
        table_name: DynamoDB table name. Falls back to AGENT_REGISTRY_TABLE env var.

    Returns:
        Dict with agent_id and registration status.
    """
    table = table_name or _AGENT_REGISTRY_TABLE
    agent_id = f"agent-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()

    item: dict[str, Any] = {
        "agent_id": agent_id,
        "name": agent_name,
        "description": description,
        "endpoint": endpoint,
        "agent_type": "custom",
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    if gateway_id:
        item["gateway_id"] = gateway_id

    try:
        dynamodb = boto3.resource("dynamodb", region_name=_REGION)
        ddb_table = dynamodb.Table(table)
        ddb_table.put_item(Item=item)
        logger.info("Registered agent %s (%s) in registry", agent_id, agent_name)
        return {"agent_id": agent_id, "status": "registered"}
    except Exception as exc:
        logger.error("Failed to register agent: %s", exc)
        return {"agent_id": agent_id, "status": "registration_failed", "error": str(exc)}


def create_deployment_agent(
    *,
    use_strands_docs: bool = True,
) -> Agent:
    """Create a Deployment Agent instance.

    Args:
        use_strands_docs: If True, attach the strands-agents-mcp-server
            (search_docs / fetch_doc) via stdio transport.

    Returns:
        A configured Strands Agent for deployment operations.
    """
    bedrock_model = BedrockModel(
        model_id=_MODEL_ID,
        region_name=_REGION,
    )

    tools: list[Any] = []

    if use_strands_docs:
        try:
            from agents.agent_builder.mcp_docs import create_strands_docs_mcp_client

            tools.append(create_strands_docs_mcp_client())
        except Exception as exc:
            logger.warning("Strands docs MCP client init failed (non-fatal): %s", exc)

    return Agent(
        model=bedrock_model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
    )
