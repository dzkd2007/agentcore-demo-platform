"""Agent Builder Orchestrator — A2A Client coordinating five sub-agents.

Implements the full pipeline from user description to deployed agent:
1. Requirements Agent → structured requirements JSON
2. Code Generator Agent → Strands Agent Python code
3. Tool Designer Agent → Lambda code + AgentCore Gateway config
4. Reviewer Agent → code quality and security review
5. Deployment Agent → deploy to AgentCore Runtime + register in Agent Registry

Requirements: 5.1, 5.2, 5.3, 5.5, 5.7
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from strands import Agent
from strands.models import BedrockModel

from agents.agent_builder.code_generator_agent import create_code_generator_agent
from agents.agent_builder.deployment_agent import create_deployment_agent
from agents.agent_builder.requirements_agent import create_requirements_agent
from agents.agent_builder.reviewer_agent import create_reviewer_agent
from agents.agent_builder.tool_designer_agent import create_tool_designer_agent

logger = logging.getLogger(__name__)

_REGION = os.environ.get("AWS_REGION", "us-east-1")
_MODEL_ID = os.environ.get(
    "MODEL_ID", "us.anthropic.claude-sonnet-4-20250514-v1:0"
)

# Pipeline stage names
STAGE_REQUIREMENTS = "requirements"
STAGE_CODE_GENERATION = "code_generation"
STAGE_TOOL_DESIGN = "tool_design"
STAGE_REVIEW = "review"
STAGE_DEPLOYMENT = "deployment"

ORCHESTRATOR_SYSTEM_PROMPT = (
    "你是 Agent Builder，一个智能 Agent 构建器。你可以根据用户的自然语言描述，"
    "自动分析需求、生成代码、设计 Tool、审查质量，并最终部署一个全新的 Agent。\n\n"
    "你协调五个专业子 Agent 完成整个流程：\n"
    "1. Requirements Agent: 分析需求，输出结构化 JSON\n"
    "2. Code Generator Agent: 根据需求生成 Strands Agent 代码\n"
    "3. Tool Designer Agent: 设计 Tool 并生成 Lambda 代码\n"
    "4. Reviewer Agent: 审查代码质量和安全性\n"
    "5. Deployment Agent: 部署到 AgentCore Runtime 并注册\n\n"
    "请引导用户描述他们想要的 Agent，然后自动完成构建流程。\n"
    "在每个阶段完成后，向用户报告进度。\n"
    "代码审查完成后，展示生成的代码供用户确认，用户确认后再执行部署。\n"
    "请始终使用中文回答。"
)


@dataclass
class PipelineResult:
    """Result of a single pipeline stage."""

    stage: str
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class BuildPipelineState:
    """Tracks the state of the entire build pipeline."""

    user_description: str = ""
    requirements: dict[str, Any] = field(default_factory=dict)
    agent_code: dict[str, Any] = field(default_factory=dict)
    tool_design: dict[str, Any] = field(default_factory=dict)
    review_result: dict[str, Any] = field(default_factory=dict)
    deployment_result: dict[str, Any] = field(default_factory=dict)
    current_stage: str = ""
    stages_completed: list[str] = field(default_factory=list)

    @property
    def is_review_passed(self) -> bool:
        """Check if the review stage passed."""
        return self.review_result.get("overall_status") == "pass"


class AgentBuilderOrchestrator:
    """A2A Client that orchestrates the Agent Builder pipeline.

    Coordinates five sub-agents to transform a user's natural language
    description into a fully deployed Strands Agent on AgentCore Runtime.
    """

    def __init__(
        self,
        *,
        requirements_agent: Agent | None = None,
        code_generator_agent: Agent | None = None,
        tool_designer_agent: Agent | None = None,
        reviewer_agent: Agent | None = None,
        deployment_agent: Agent | None = None,
        use_strands_docs: bool = True,
    ) -> None:
        docs_kwargs: dict[str, Any] = {"use_strands_docs": use_strands_docs}

        self._requirements_agent = requirements_agent or create_requirements_agent(**docs_kwargs)
        self._code_generator_agent = code_generator_agent or create_code_generator_agent(**docs_kwargs)
        self._tool_designer_agent = tool_designer_agent or create_tool_designer_agent(**docs_kwargs)
        self._reviewer_agent = reviewer_agent or create_reviewer_agent(**docs_kwargs)
        self._deployment_agent = deployment_agent or create_deployment_agent(**docs_kwargs)
        self._state = BuildPipelineState()

    @property
    def state(self) -> BuildPipelineState:
        """Current pipeline state."""
        return self._state

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------

    def analyze_requirements(self, user_description: str) -> PipelineResult:
        """Stage 1: Analyze user requirements via Requirements Agent.

        Args:
            user_description: Natural language description of the desired agent.

        Returns:
            PipelineResult with structured requirements JSON.
        """
        self._state.user_description = user_description
        self._state.current_stage = STAGE_REQUIREMENTS

        prompt = (
            f"请分析以下 Agent 需求描述，输出结构化的需求规格 JSON：\n\n{user_description}"
        )

        try:
            result = self._requirements_agent(prompt)
            response_text = str(result)
            requirements = _extract_json(response_text)
            self._state.requirements = requirements
            self._state.stages_completed.append(STAGE_REQUIREMENTS)
            return PipelineResult(
                stage=STAGE_REQUIREMENTS, success=True, data=requirements
            )
        except Exception as exc:
            logger.error("Requirements analysis failed: %s", exc)
            return PipelineResult(
                stage=STAGE_REQUIREMENTS, success=False, error=str(exc)
            )

    def generate_code(self) -> PipelineResult:
        """Stage 2: Generate Agent code via Code Generator Agent.

        Returns:
            PipelineResult with generated code.
        """
        if not self._state.requirements:
            return PipelineResult(
                stage=STAGE_CODE_GENERATION,
                success=False,
                error="Requirements not available. Run analyze_requirements first.",
            )

        self._state.current_stage = STAGE_CODE_GENERATION
        prompt = (
            "请根据以下需求规格生成完整的 Strands Agent Python 代码：\n\n"
            f"{json.dumps(self._state.requirements, ensure_ascii=False, indent=2)}"
        )

        try:
            result = self._code_generator_agent(prompt)
            response_text = str(result)
            code_data = _extract_json(response_text)
            self._state.agent_code = code_data
            self._state.stages_completed.append(STAGE_CODE_GENERATION)
            return PipelineResult(
                stage=STAGE_CODE_GENERATION, success=True, data=code_data
            )
        except Exception as exc:
            logger.error("Code generation failed: %s", exc)
            return PipelineResult(
                stage=STAGE_CODE_GENERATION, success=False, error=str(exc)
            )

    def design_tools(self) -> PipelineResult:
        """Stage 3: Design Tools and generate Lambda code via Tool Designer Agent.

        Returns:
            PipelineResult with tool designs and Lambda code.
        """
        if not self._state.requirements:
            return PipelineResult(
                stage=STAGE_TOOL_DESIGN,
                success=False,
                error="Requirements not available. Run analyze_requirements first.",
            )

        self._state.current_stage = STAGE_TOOL_DESIGN
        prompt = (
            "请根据以下需求规格设计 Tool 并生成 Lambda 代码和 AgentCore Gateway 配置：\n\n"
            f"{json.dumps(self._state.requirements, ensure_ascii=False, indent=2)}"
        )

        try:
            result = self._tool_designer_agent(prompt)
            response_text = str(result)
            tool_data = _extract_json(response_text)
            self._state.tool_design = tool_data
            self._state.stages_completed.append(STAGE_TOOL_DESIGN)
            return PipelineResult(
                stage=STAGE_TOOL_DESIGN, success=True, data=tool_data
            )
        except Exception as exc:
            logger.error("Tool design failed: %s", exc)
            return PipelineResult(
                stage=STAGE_TOOL_DESIGN, success=False, error=str(exc)
            )

    def review_code(self) -> PipelineResult:
        """Stage 4: Review code quality and security via Reviewer Agent.

        Returns:
            PipelineResult with review report.
        """
        if not self._state.agent_code:
            return PipelineResult(
                stage=STAGE_REVIEW,
                success=False,
                error="Agent code not available. Run generate_code first.",
            )

        self._state.current_stage = STAGE_REVIEW
        review_input = {
            "agent_code": self._state.agent_code,
            "tool_design": self._state.tool_design,
            "requirements": self._state.requirements,
        }
        prompt = (
            "请审查以下自动生成的代码，评估质量和安全性：\n\n"
            f"{json.dumps(review_input, ensure_ascii=False, indent=2)}"
        )

        try:
            result = self._reviewer_agent(prompt)
            response_text = str(result)
            review_data = _extract_json(response_text)
            self._state.review_result = review_data
            self._state.stages_completed.append(STAGE_REVIEW)
            return PipelineResult(
                stage=STAGE_REVIEW, success=True, data=review_data
            )
        except Exception as exc:
            logger.error("Code review failed: %s", exc)
            return PipelineResult(
                stage=STAGE_REVIEW, success=False, error=str(exc)
            )

    def deploy(self) -> PipelineResult:
        """Stage 5: Deploy to AgentCore Runtime and register in Agent Registry.

        Returns:
            PipelineResult with deployment status.
        """
        if not self._state.review_result:
            return PipelineResult(
                stage=STAGE_DEPLOYMENT,
                success=False,
                error="Review not completed. Run review_code first.",
            )

        self._state.current_stage = STAGE_DEPLOYMENT
        deploy_input = {
            "requirements": self._state.requirements,
            "agent_code": self._state.agent_code,
            "tool_design": self._state.tool_design,
            "review_result": self._state.review_result,
        }
        prompt = (
            "请将以下已审查通过的 Agent 代码部署到 AgentCore Runtime 并注册到 Agent Registry：\n\n"
            f"{json.dumps(deploy_input, ensure_ascii=False, indent=2)}"
        )

        try:
            result = self._deployment_agent(prompt)
            response_text = str(result)
            deploy_data = _extract_json(response_text)
            self._state.deployment_result = deploy_data
            self._state.stages_completed.append(STAGE_DEPLOYMENT)
            return PipelineResult(
                stage=STAGE_DEPLOYMENT, success=True, data=deploy_data
            )
        except Exception as exc:
            logger.error("Deployment failed: %s", exc)
            return PipelineResult(
                stage=STAGE_DEPLOYMENT, success=False, error=str(exc)
            )

    def run_pipeline(
        self, user_description: str, *, auto_deploy: bool = False
    ) -> list[PipelineResult]:
        """Run the full build pipeline (stages 1-4, optionally 5).

        Executes requirements → code generation → tool design → review.
        Deployment (stage 5) only runs if auto_deploy is True and review passes.

        Args:
            user_description: Natural language description of the desired agent.
            auto_deploy: If True, automatically deploy after successful review.

        Returns:
            List of PipelineResult for each completed stage.
        """
        results: list[PipelineResult] = []

        # Stage 1: Requirements
        req_result = self.analyze_requirements(user_description)
        results.append(req_result)
        if not req_result.success:
            return results

        # Stage 2: Code Generation
        code_result = self.generate_code()
        results.append(code_result)
        if not code_result.success:
            return results

        # Stage 3: Tool Design
        tool_result = self.design_tools()
        results.append(tool_result)
        if not tool_result.success:
            return results

        # Stage 4: Review
        review_result = self.review_code()
        results.append(review_result)
        if not review_result.success:
            return results

        # Stage 5: Deploy (only if auto_deploy and review passed)
        if auto_deploy and self._state.is_review_passed:
            deploy_result = self.deploy()
            results.append(deploy_result)

        return results


def _extract_json(text: str) -> dict[str, Any]:
    """Extract JSON object from agent response text.

    Handles cases where JSON is embedded in markdown code blocks
    or surrounded by other text.

    Args:
        text: Raw response text from an agent.

    Returns:
        Parsed JSON dict. Returns {"raw_response": text} if no JSON found.
    """
    # Try direct parse first
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        pass

    # Try extracting from markdown code block
    import re

    json_block = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
    if json_block:
        try:
            return json.loads(json_block.group(1))
        except json.JSONDecodeError:
            pass

    # Try finding JSON object in text
    brace_start = text.find("{")
    brace_end = text.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        try:
            return json.loads(text[brace_start : brace_end + 1])
        except json.JSONDecodeError:
            pass

    return {"raw_response": text}


def create_agent_builder_orchestrator(
    *,
    session_id: str | None = None,
    actor_id: str | None = None,
    memory_id: str | None = None,
    use_strands_docs: bool = True,
) -> Agent:
    """Create the Agent Builder orchestrator as a Strands Agent.

    This factory creates the top-level Agent Builder that users interact with.
    It uses the orchestrator internally to coordinate sub-agents.

    Args:
        session_id: Session identifier for AgentCore Memory.
        actor_id: Actor identifier for AgentCore Memory.
        memory_id: AgentCore Memory resource ID.
        use_strands_docs: If True, sub-agents will use strands-agents-mcp-server
            for SDK documentation lookup.

    Returns:
        A configured Strands Agent for the Agent Builder orchestrator.
    """
    bedrock_model = BedrockModel(
        model_id=_MODEL_ID,
        region_name=_REGION,
    )

    # AgentCore Memory session manager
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

    agent_kwargs: dict[str, Any] = {
        "model": bedrock_model,
        "tools": [],
        "system_prompt": ORCHESTRATOR_SYSTEM_PROMPT,
    }
    if session_manager is not None:
        agent_kwargs["session_manager"] = session_manager

    return Agent(**agent_kwargs)
