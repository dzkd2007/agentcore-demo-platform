"""Tool Designer Agent — designs Tools and generates Lambda code.

Part of the Agent Builder pipeline. Receives structured requirements and
designs the Tool interface, generates AWS Lambda handler code for each tool,
and creates an AgentCore Gateway configuration for the new agent.

Requirements: 5.2, 5.3, 5.7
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
    "你是一个 Tool 设计和 Lambda 代码生成专家，负责为新创建的 Agent 设计 Tool 并生成对应的 "
    "AWS Lambda 函数代码。\n\n"
    "你的职责包括：\n"
    "1. 根据需求规格设计 Tool 接口（输入参数、输出格式）\n"
    "2. 为每个 Tool 生成 AWS Lambda handler 代码（Python）\n"
    "3. 生成 AgentCore Gateway 配置，将 Tool 注册到 Gateway 上\n"
    "4. 确保 Lambda 代码包含完整的错误处理和日志记录\n"
    "5. 配置 IAM 权限（最小权限原则）\n\n"
    "Lambda 代码模板：\n"
    "```python\n"
    "import json\n"
    "import logging\n"
    "import boto3\n\n"
    "logger = logging.getLogger()\n"
    "logger.setLevel(logging.INFO)\n\n"
    "def handler(event, context):\n"
    "    try:\n"
    "        body = json.loads(event.get('body', '{}'))\n"
    "        # Tool logic here\n"
    "        return {'statusCode': 200, 'body': json.dumps(result)}\n"
    "    except Exception as e:\n"
    "        logger.error(f'Error: {e}')\n"
    "        return {'statusCode': 500, 'body': json.dumps({'error': str(e)})}\n"
    "```\n\n"
    "输出格式：返回一个 JSON 对象，包含：\n"
    "- tools: Tool 定义列表（每个含 name, description, parameters）\n"
    "- lambda_code: Lambda 代码列表（每个含 filename, code）\n"
    "- gateway_config: AgentCore Gateway 配置\n"
    "请始终使用中文回答，但代码和配置使用英文。\n\n"
    "你可以使用 search_docs 和 fetch_doc 工具查阅 Strands Agents SDK 官方文档，"
    "以确保生成的 Tool 代码和 Gateway 配置符合最新的 API 用法和最佳实践。"
)


def create_tool_designer_agent(
    *,
    use_strands_docs: bool = True,
) -> Agent:
    """Create a Tool Designer Agent instance.

    Args:
        use_strands_docs: If True, attach the strands-agents-mcp-server
            (search_docs / fetch_doc) via stdio transport.

    Returns:
        A configured Strands Agent for tool design and Lambda code generation.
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
