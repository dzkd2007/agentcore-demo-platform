"""Agent Builder — A2A Orchestrator with five sub-agents.

Coordinates Requirements Agent, Code Generator Agent, Tool Designer Agent,
Reviewer Agent, and Deployment Agent to automatically build and deploy
new Strands Agents from user descriptions.

Requirements: 5.1, 5.2, 5.3, 5.5, 5.7
"""

from agents.agent_builder.mcp_docs import create_strands_docs_mcp_client
from agents.agent_builder.orchestrator import (
    AgentBuilderOrchestrator,
    create_agent_builder_orchestrator,
)
from agents.agent_builder.requirements_agent import create_requirements_agent
from agents.agent_builder.code_generator_agent import create_code_generator_agent
from agents.agent_builder.tool_designer_agent import create_tool_designer_agent
from agents.agent_builder.reviewer_agent import create_reviewer_agent
from agents.agent_builder.deployment_agent import create_deployment_agent

__all__ = [
    "AgentBuilderOrchestrator",
    "create_agent_builder_orchestrator",
    "create_requirements_agent",
    "create_code_generator_agent",
    "create_tool_designer_agent",
    "create_reviewer_agent",
    "create_deployment_agent",
    "create_strands_docs_mcp_client",
]
