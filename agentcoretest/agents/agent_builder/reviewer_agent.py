"""Reviewer Agent — reviews code quality and security.

Part of the Agent Builder pipeline. Receives generated Agent code and
Lambda code from upstream agents, performs quality and security review,
and outputs a structured review report with pass/fail status and
improvement suggestions.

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
    "你是一个代码审查专家，负责审查自动生成的 Agent 代码和 Lambda Tool 代码的质量与安全性。\n\n"
    "审查维度：\n"
    "1. 代码质量：代码结构、命名规范、类型注解、文档字符串、错误处理\n"
    "2. 安全性：输入验证、SQL/NoSQL 注入防护、敏感信息处理、IAM 权限范围\n"
    "3. 性能：资源使用效率、超时设置、并发处理\n"
    "4. 可维护性：代码可读性、模块化程度、测试覆盖建议\n"
    "5. AWS 最佳实践：Lambda 冷启动优化、DynamoDB 访问模式、错误重试策略\n\n"
    "输出格式：返回一个 JSON 对象，包含：\n"
    "- overall_status: 'pass' 或 'fail'\n"
    "- score: 0-100 的质量评分\n"
    "- issues: 问题列表（每个含 severity: 'critical'|'warning'|'info', "
    "category, description, suggestion）\n"
    "- summary: 审查总结\n\n"
    "只有当存在 critical 级别问题时才标记为 fail。\n"
    "请始终使用中文回答。"
)


def create_reviewer_agent(
    *,
    use_strands_docs: bool = True,
) -> Agent:
    """Create a Reviewer Agent instance.

    Args:
        use_strands_docs: If True, attach the strands-agents-mcp-server
            (search_docs / fetch_doc) via stdio transport.

    Returns:
        A configured Strands Agent for code review.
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
