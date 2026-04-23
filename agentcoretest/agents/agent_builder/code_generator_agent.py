"""Code Generator Agent — generates Strands Agent code from requirements.

Part of the Agent Builder pipeline. Receives structured requirements JSON
from the Requirements Agent and produces Python source code for a new
Strands Agent, including model configuration, system prompt, and tool
integration.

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
    "你是一个 Strands Agent 代码生成专家，负责根据结构化需求生成完整的 Agent Python 代码。\n\n"
    "你生成的代码必须遵循以下规范：\n"
    "1. 使用 Strands Agents SDK (`from strands import Agent`)\n"
    "2. 使用 BedrockModel 配置 Claude Sonnet 4 模型\n"
    "3. 使用 `@tool` 装饰器定义每个 Tool 函数\n"
    "4. 提供 `create_<agent_name>_agent()` 工厂函数\n"
    "5. 包含完整的类型注解和文档字符串\n"
    "6. 集成 AgentCore Memory (AgentCoreMemorySessionManager)\n"
    "7. 系统提示词使用中文\n\n"
    "代码模板参考：\n"
    "```python\n"
    "from strands import Agent, tool\n"
    "from strands.models import BedrockModel\n\n"
    "@tool\n"
    "def my_tool(param: str) -> dict:\n"
    '    \"\"\"Tool description.\"\"\"\n'
    "    ...\n\n"
    "def create_my_agent() -> Agent:\n"
    "    model = BedrockModel(model_id='us.anthropic.claude-sonnet-4-20250514-v1:0')\n"
    "    return Agent(model=model, tools=[my_tool], system_prompt='...')\n"
    "```\n\n"
    "请确保生成的代码可以直接运行，不包含占位符或 TODO 注释。\n"
    "输出格式：返回一个 JSON 对象，包含 `filename` 和 `code` 字段。\n\n"
    "你可以使用 search_docs 和 fetch_doc 工具查阅 Strands Agents SDK 官方文档，"
    "以确保生成的代码符合最新的 API 用法和最佳实践。"
)


def create_code_generator_agent(
    *,
    use_strands_docs: bool = True,
) -> Agent:
    """Create a Code Generator Agent instance.

    Args:
        use_strands_docs: If True, attach the strands-agents-mcp-server
            (search_docs / fetch_doc) via stdio transport.

    Returns:
        A configured Strands Agent for code generation.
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
