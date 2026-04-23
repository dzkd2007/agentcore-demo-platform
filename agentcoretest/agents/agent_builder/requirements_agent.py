"""Requirements Agent — analyzes user needs and outputs structured JSON.

Part of the Agent Builder pipeline. Receives a natural language description
of the desired agent and produces a structured requirements specification
that downstream agents (Code Generator, Tool Designer) consume.

Requirements: 5.2, 5.3
"""

from __future__ import annotations

import logging
import os
from typing import Any

from strands import Agent
from strands.models import BedrockModel

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0"
)
SYSTEM_PROMPT = (
    "你是一个需求分析专家，负责将用户对 Agent 的自然语言描述转化为结构化的需求规格。\n\n"
    "你的输出必须是一个 JSON 对象，包含以下字段：\n"
    "- agent_name: Agent 名称\n"
    "- description: Agent 功能描述\n"
    "- capabilities: 能力列表（字符串数组）\n"
    "- tools: 需要的 Tool 列表，每个 Tool 包含 name、description、parameters（参数列表）\n"
    "- system_prompt_guidelines: 系统提示词的关键要点\n"
    "- data_sources: 需要访问的数据源（DynamoDB 表、S3 桶、API 等）\n"
    "- constraints: 约束条件（安全性、性能等）\n\n"
    "请仔细分析用户需求，确保需求完整、无歧义。如果用户描述不够清晰，"
    "请基于最佳实践做出合理假设并在输出中注明。\n"
    "请始终使用中文回答，但 JSON 字段名使用英文。"
)


def create_requirements_agent(
    *,
    use_strands_docs: bool = True,
) -> Agent:
    """Create a Requirements Agent instance.

    Args:
        use_strands_docs: If True, attach the strands-agents-mcp-server
            (search_docs / fetch_doc) via stdio transport.

    Returns:
        A configured Strands Agent for requirements analysis.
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
