"""Unit tests for Agent Builder Orchestrator and sub-agents.

Tests the orchestrator pipeline, sub-agent factories, and helper functions.
Requirements: 5.1, 5.2, 5.3, 5.5, 5.7
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from agents.agent_builder import (
    AgentBuilderOrchestrator,
    create_agent_builder_orchestrator,
    create_code_generator_agent,
    create_deployment_agent,
    create_requirements_agent,
    create_reviewer_agent,
    create_tool_designer_agent,
)
from agents.agent_builder.orchestrator import (
    BuildPipelineState,
    ORCHESTRATOR_SYSTEM_PROMPT,
    PipelineResult,
    STAGE_CODE_GENERATION,
    STAGE_DEPLOYMENT,
    STAGE_REQUIREMENTS,
    STAGE_REVIEW,
    STAGE_TOOL_DESIGN,
    _extract_json,
)
from agents.agent_builder.deployment_agent import (
    SYSTEM_PROMPT as DEPLOYMENT_SYSTEM_PROMPT,
    register_agent_in_registry,
)
from agents.agent_builder.requirements_agent import (
    SYSTEM_PROMPT as REQUIREMENTS_SYSTEM_PROMPT,
)
from agents.agent_builder.code_generator_agent import (
    SYSTEM_PROMPT as CODE_GEN_SYSTEM_PROMPT,
)
from agents.agent_builder.tool_designer_agent import (
    SYSTEM_PROMPT as TOOL_DESIGNER_SYSTEM_PROMPT,
)
from agents.agent_builder.reviewer_agent import (
    SYSTEM_PROMPT as REVIEWER_SYSTEM_PROMPT,
)


# ---------------------------------------------------------------------------
# Sub-agent factory tests (Req 5.2)
# ---------------------------------------------------------------------------
class TestSubAgentFactories:
    """Tests for all five sub-agent factory functions."""

    @patch("agents.agent_builder.requirements_agent.BedrockModel")
    def test_requirements_agent_uses_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_requirements_agent(use_strands_docs=False)
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]
        assert call_kwargs["region_name"] == "us-east-1"

    @patch("agents.agent_builder.requirements_agent.BedrockModel")
    def test_requirements_agent_system_prompt(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_requirements_agent(use_strands_docs=False)
        assert agent.system_prompt == REQUIREMENTS_SYSTEM_PROMPT
        assert "需求分析" in agent.system_prompt

    @patch("agents.agent_builder.code_generator_agent.BedrockModel")
    def test_code_generator_agent_uses_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_code_generator_agent(use_strands_docs=False)
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]

    @patch("agents.agent_builder.code_generator_agent.BedrockModel")
    def test_code_generator_agent_system_prompt(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_code_generator_agent(use_strands_docs=False)
        assert agent.system_prompt == CODE_GEN_SYSTEM_PROMPT
        assert "代码生成" in agent.system_prompt

    @patch("agents.agent_builder.tool_designer_agent.BedrockModel")
    def test_tool_designer_agent_uses_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_tool_designer_agent(use_strands_docs=False)
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]

    @patch("agents.agent_builder.tool_designer_agent.BedrockModel")
    def test_tool_designer_agent_system_prompt(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_tool_designer_agent(use_strands_docs=False)
        assert agent.system_prompt == TOOL_DESIGNER_SYSTEM_PROMPT
        assert "Tool" in agent.system_prompt
        assert "Lambda" in agent.system_prompt

    @patch("agents.agent_builder.reviewer_agent.BedrockModel")
    def test_reviewer_agent_uses_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_reviewer_agent(use_strands_docs=False)
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]

    @patch("agents.agent_builder.reviewer_agent.BedrockModel")
    def test_reviewer_agent_system_prompt(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_reviewer_agent(use_strands_docs=False)
        assert agent.system_prompt == REVIEWER_SYSTEM_PROMPT
        assert "审查" in agent.system_prompt

    @patch("agents.agent_builder.deployment_agent.BedrockModel")
    def test_deployment_agent_uses_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_deployment_agent(use_strands_docs=False)
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]

    @patch("agents.agent_builder.deployment_agent.BedrockModel")
    def test_deployment_agent_system_prompt(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_deployment_agent(use_strands_docs=False)
        assert agent.system_prompt == DEPLOYMENT_SYSTEM_PROMPT
        assert "部署" in agent.system_prompt


# ---------------------------------------------------------------------------
# Sub-agent MCP connection tests (Req 5.2)
# ---------------------------------------------------------------------------
class TestSubAgentMcpConnection:
    """Tests that sub-agents connect to strands-agents-mcp-server for docs tools."""

    @patch("agents.agent_builder.requirements_agent.BedrockModel")
    @patch("agents.agent_builder.mcp_docs.create_strands_docs_mcp_client")
    def test_requirements_agent_connects_to_mcp(self, mock_create_mcp, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        mock_mcp = MagicMock()
        mock_create_mcp.return_value = mock_mcp

        agent = create_requirements_agent(use_strands_docs=True)

        mock_create_mcp.assert_called_once()
        assert agent is not None

    @patch("agents.agent_builder.code_generator_agent.BedrockModel")
    def test_code_generator_agent_without_mcp(self, mock_model_cls):
        """Should create agent without MCP when use_strands_docs is False."""
        mock_model_cls.return_value = MagicMock()
        agent = create_code_generator_agent(use_strands_docs=False)
        assert agent is not None


# ---------------------------------------------------------------------------
# _extract_json helper tests
# ---------------------------------------------------------------------------
class TestExtractJson:
    """Tests for the JSON extraction helper."""

    def test_extracts_direct_json(self):
        text = '{"agent_name": "test", "description": "A test agent"}'
        result = _extract_json(text)
        assert result["agent_name"] == "test"

    def test_extracts_json_from_markdown_block(self):
        text = 'Here is the result:\n```json\n{"status": "ok"}\n```\nDone.'
        result = _extract_json(text)
        assert result["status"] == "ok"

    def test_extracts_json_from_text_with_braces(self):
        text = 'The output is: {"key": "value"} and that is all.'
        result = _extract_json(text)
        assert result["key"] == "value"

    def test_returns_raw_response_when_no_json(self):
        text = "No JSON here, just plain text."
        result = _extract_json(text)
        assert result["raw_response"] == text

    def test_handles_empty_string(self):
        result = _extract_json("")
        assert "raw_response" in result

    def test_extracts_nested_json(self):
        data = {"tools": [{"name": "t1"}, {"name": "t2"}], "count": 2}
        text = f"Result: {json.dumps(data)}"
        result = _extract_json(text)
        assert result["count"] == 2
        assert len(result["tools"]) == 2


# ---------------------------------------------------------------------------
# BuildPipelineState tests
# ---------------------------------------------------------------------------
class TestBuildPipelineState:
    """Tests for pipeline state tracking."""

    def test_initial_state(self):
        state = BuildPipelineState()
        assert state.user_description == ""
        assert state.requirements == {}
        assert state.stages_completed == []
        assert state.current_stage == ""

    def test_is_review_passed_true(self):
        state = BuildPipelineState()
        state.review_result = {"overall_status": "pass", "score": 85}
        assert state.is_review_passed is True

    def test_is_review_passed_false(self):
        state = BuildPipelineState()
        state.review_result = {"overall_status": "fail", "score": 30}
        assert state.is_review_passed is False

    def test_is_review_passed_empty(self):
        state = BuildPipelineState()
        assert state.is_review_passed is False


# ---------------------------------------------------------------------------
# PipelineResult tests
# ---------------------------------------------------------------------------
class TestPipelineResult:
    """Tests for pipeline result dataclass."""

    def test_success_result(self):
        result = PipelineResult(
            stage=STAGE_REQUIREMENTS, success=True, data={"key": "val"}
        )
        assert result.stage == STAGE_REQUIREMENTS
        assert result.success is True
        assert result.error is None

    def test_failure_result(self):
        result = PipelineResult(
            stage=STAGE_CODE_GENERATION, success=False, error="timeout"
        )
        assert result.success is False
        assert result.error == "timeout"


# ---------------------------------------------------------------------------
# AgentBuilderOrchestrator tests (Req 5.1, 5.3)
# ---------------------------------------------------------------------------
class TestAgentBuilderOrchestrator:
    """Tests for the orchestrator pipeline."""

    def _make_orchestrator(self):
        """Create orchestrator with mock sub-agents."""
        return AgentBuilderOrchestrator(
            requirements_agent=MagicMock(),
            code_generator_agent=MagicMock(),
            tool_designer_agent=MagicMock(),
            reviewer_agent=MagicMock(),
            deployment_agent=MagicMock(),
        )

    def test_analyze_requirements_success(self):
        orch = self._make_orchestrator()
        mock_response = json.dumps({
            "agent_name": "Weather Agent",
            "description": "Provides weather info",
            "capabilities": ["weather_query"],
            "tools": [{"name": "get_weather", "description": "Get weather", "parameters": []}],
        })
        orch._requirements_agent.return_value = mock_response

        result = orch.analyze_requirements("我想要一个天气查询 Agent")
        assert result.success is True
        assert result.stage == STAGE_REQUIREMENTS
        assert orch.state.requirements["agent_name"] == "Weather Agent"
        assert STAGE_REQUIREMENTS in orch.state.stages_completed

    def test_analyze_requirements_failure(self):
        orch = self._make_orchestrator()
        orch._requirements_agent.side_effect = Exception("Model error")

        result = orch.analyze_requirements("test")
        assert result.success is False
        assert "Model error" in result.error

    def test_generate_code_requires_requirements(self):
        orch = self._make_orchestrator()
        result = orch.generate_code()
        assert result.success is False
        assert "Requirements not available" in result.error

    def test_generate_code_success(self):
        orch = self._make_orchestrator()
        orch._state.requirements = {"agent_name": "Test", "tools": []}
        mock_response = json.dumps({"filename": "test_agent.py", "code": "..."})
        orch._code_generator_agent.return_value = mock_response

        result = orch.generate_code()
        assert result.success is True
        assert STAGE_CODE_GENERATION in orch.state.stages_completed

    def test_design_tools_requires_requirements(self):
        orch = self._make_orchestrator()
        result = orch.design_tools()
        assert result.success is False

    def test_design_tools_success(self):
        orch = self._make_orchestrator()
        orch._state.requirements = {"agent_name": "Test", "tools": [{"name": "t1"}]}
        mock_response = json.dumps({
            "tools": [{"name": "t1"}],
            "lambda_code": [{"filename": "t1.py", "code": "..."}],
            "gateway_config": {},
        })
        orch._tool_designer_agent.return_value = mock_response

        result = orch.design_tools()
        assert result.success is True
        assert STAGE_TOOL_DESIGN in orch.state.stages_completed

    def test_review_code_requires_agent_code(self):
        orch = self._make_orchestrator()
        result = orch.review_code()
        assert result.success is False

    def test_review_code_success(self):
        orch = self._make_orchestrator()
        orch._state.agent_code = {"filename": "agent.py", "code": "..."}
        orch._state.requirements = {"agent_name": "Test"}
        mock_response = json.dumps({
            "overall_status": "pass",
            "score": 90,
            "issues": [],
            "summary": "Code looks good",
        })
        orch._reviewer_agent.return_value = mock_response

        result = orch.review_code()
        assert result.success is True
        assert orch.state.is_review_passed is True

    def test_deploy_requires_review(self):
        orch = self._make_orchestrator()
        result = orch.deploy()
        assert result.success is False

    def test_deploy_success(self):
        orch = self._make_orchestrator()
        orch._state.review_result = {"overall_status": "pass"}
        orch._state.requirements = {"agent_name": "Test"}
        orch._state.agent_code = {"code": "..."}
        mock_response = json.dumps({
            "agent_id": "agent-abc123",
            "endpoint": "https://runtime.example.com/agent-abc123",
            "status": "active",
        })
        orch._deployment_agent.return_value = mock_response

        result = orch.deploy()
        assert result.success is True
        assert STAGE_DEPLOYMENT in orch.state.stages_completed

    def test_run_pipeline_stops_on_failure(self):
        orch = self._make_orchestrator()
        orch._requirements_agent.side_effect = Exception("fail")

        results = orch.run_pipeline("test description")
        assert len(results) == 1
        assert results[0].success is False

    def test_run_pipeline_completes_four_stages(self):
        orch = self._make_orchestrator()
        # Mock all agents to return valid JSON
        orch._requirements_agent.return_value = json.dumps({"agent_name": "T", "tools": []})
        orch._code_generator_agent.return_value = json.dumps({"filename": "t.py", "code": "x"})
        orch._tool_designer_agent.return_value = json.dumps({"tools": [], "lambda_code": []})
        orch._reviewer_agent.return_value = json.dumps({"overall_status": "pass", "score": 95})

        results = orch.run_pipeline("build me an agent")
        assert len(results) == 4
        assert all(r.success for r in results)

    def test_run_pipeline_with_auto_deploy(self):
        orch = self._make_orchestrator()
        orch._requirements_agent.return_value = json.dumps({"agent_name": "T", "tools": []})
        orch._code_generator_agent.return_value = json.dumps({"filename": "t.py", "code": "x"})
        orch._tool_designer_agent.return_value = json.dumps({"tools": []})
        orch._reviewer_agent.return_value = json.dumps({"overall_status": "pass", "score": 95})
        orch._deployment_agent.return_value = json.dumps({"agent_id": "a-1", "status": "active"})

        results = orch.run_pipeline("build me an agent", auto_deploy=True)
        assert len(results) == 5
        assert results[4].stage == STAGE_DEPLOYMENT

    def test_run_pipeline_skips_deploy_when_review_fails(self):
        orch = self._make_orchestrator()
        orch._requirements_agent.return_value = json.dumps({"agent_name": "T", "tools": []})
        orch._code_generator_agent.return_value = json.dumps({"filename": "t.py", "code": "x"})
        orch._tool_designer_agent.return_value = json.dumps({"tools": []})
        orch._reviewer_agent.return_value = json.dumps({"overall_status": "fail", "score": 20})

        results = orch.run_pipeline("build me an agent", auto_deploy=True)
        # Should complete 4 stages but NOT deploy (review failed)
        assert len(results) == 4
        assert STAGE_DEPLOYMENT not in [r.stage for r in results]


# ---------------------------------------------------------------------------
# register_agent_in_registry tests (Req 5.5)
# ---------------------------------------------------------------------------
class TestRegisterAgentInRegistry:
    """Tests for the agent registry helper."""

    @patch("agents.agent_builder.deployment_agent.boto3")
    def test_registers_agent_successfully(self, mock_boto3):
        mock_table = MagicMock()
        mock_boto3.resource.return_value.Table.return_value = mock_table

        result = register_agent_in_registry(
            agent_name="Weather Agent",
            description="Provides weather info",
            endpoint="https://runtime.example.com/agent-123",
            table_name="test_registry",
        )

        assert result["status"] == "registered"
        assert result["agent_id"].startswith("agent-")
        mock_table.put_item.assert_called_once()

        # Verify the item structure
        put_call = mock_table.put_item.call_args
        item = put_call[1]["Item"]
        assert item["name"] == "Weather Agent"
        assert item["agent_type"] == "custom"
        assert item["status"] == "active"

    @patch("agents.agent_builder.deployment_agent.boto3")
    def test_registers_agent_with_gateway_id(self, mock_boto3):
        mock_table = MagicMock()
        mock_boto3.resource.return_value.Table.return_value = mock_table

        result = register_agent_in_registry(
            agent_name="Test",
            description="Test",
            endpoint="https://example.com",
            gateway_id="gw-abc",
            table_name="test_registry",
        )

        item = mock_table.put_item.call_args[1]["Item"]
        assert item["gateway_id"] == "gw-abc"

    @patch("agents.agent_builder.deployment_agent.boto3")
    def test_handles_dynamodb_error(self, mock_boto3):
        mock_table = MagicMock()
        mock_table.put_item.side_effect = Exception("DynamoDB error")
        mock_boto3.resource.return_value.Table.return_value = mock_table

        result = register_agent_in_registry(
            agent_name="Test",
            description="Test",
            endpoint="https://example.com",
            table_name="test_registry",
        )

        assert result["status"] == "registration_failed"
        assert "DynamoDB error" in result["error"]


# ---------------------------------------------------------------------------
# create_agent_builder_orchestrator factory tests (Req 5.1)
# ---------------------------------------------------------------------------
class TestCreateAgentBuilderOrchestrator:
    """Tests for the top-level orchestrator factory."""

    @patch("agents.agent_builder.orchestrator.BedrockModel")
    def test_creates_agent_with_claude_sonnet_4(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_agent_builder_orchestrator()
        call_kwargs = mock_model_cls.call_args[1]
        assert "claude-sonnet-4" in call_kwargs["model_id"]
        assert call_kwargs["region_name"] == "us-east-1"

    @patch("agents.agent_builder.orchestrator.BedrockModel")
    def test_system_prompt_is_set(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        agent = create_agent_builder_orchestrator()
        assert agent.system_prompt == ORCHESTRATOR_SYSTEM_PROMPT

    @patch("agents.agent_builder.orchestrator.BedrockModel")
    def test_creates_without_memory(self, mock_model_cls):
        mock_model_cls.return_value = MagicMock()
        with patch.dict("os.environ", {"AGENTCORE_MEMORY_ID": ""}, clear=False):
            agent = create_agent_builder_orchestrator()
        assert agent is not None
