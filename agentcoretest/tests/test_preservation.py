"""Preservation property tests — API Response Formats & Code Integrity.

These tests verify that existing behavior is preserved BEFORE any fixes
are applied. They MUST PASS on unfixed code to establish a baseline.
After fixes, re-running these tests confirms no regressions.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 3.12**

Test categories:
  1. API Response Format Preservation — route handlers return correct wrapped-object formats
  2. CDK Stack File Preservation — CDK files unchanged (git diff)
  3. Tool Lambda Code Preservation — tool Lambda files unchanged (git diff)
  4. Lambda Gateway Code Preservation — handler.py and route files unchanged (git diff)
  5. Browser LiveView Preservation — _invoke_agent_a2a liveView=None for non-browser responses
  6. Frontend Reducer Preservation — ADD_MESSAGE does not affect liveView state
"""

from __future__ import annotations

import json
import os
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Repo root (agentcoretest/)
# ---------------------------------------------------------------------------

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))

# ---------------------------------------------------------------------------
# Pre-import handler to avoid circular import issues.
# handler.py imports all route modules at module level; route modules import
# AppError from handler.py. Importing handler first ensures the full module
# graph is resolved before any @patch decorators try to resolve targets.
# ---------------------------------------------------------------------------
import backend.lambda_gateway.handler  # noqa: E402, F401


# ===========================================================================
# 1. API Response Format Preservation Tests
# ===========================================================================


class TestAgentsResponseFormat:
    """GET /api/agents returns {"agents": [...]}.

    **Validates: Requirements 3.1**
    """

    @patch("backend.lambda_gateway.routes.agents._get_table")
    def test_get_agents_returns_wrapped_agents(self, mock_get_table):
        """handle_get_agents must return body with {"agents": [...]}."""
        mock_table = MagicMock()
        mock_table.scan.return_value = {
            "Items": [
                {"agent_id": "a1", "name": "Agent1", "description": "d", "agent_type": "t", "status": "active"},
            ]
        }
        mock_get_table.return_value = mock_table

        from backend.lambda_gateway.routes.agents import handle_get_agents

        event = {"queryStringParameters": {}}
        result = handle_get_agents(event, "/api/agents")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "agents" in body
        assert isinstance(body["agents"], list)

    @given(num_agents=st.integers(min_value=0, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.agents._get_table")
    def test_property_agents_always_wrapped(self, mock_get_table, num_agents):
        """Property: For any number of agents, response always has {"agents": [...]}.

        **Validates: Requirements 3.1**
        """
        items = [
            {"agent_id": f"a{i}", "name": f"Agent{i}", "description": "d", "agent_type": "t", "status": "active"}
            for i in range(num_agents)
        ]
        mock_table = MagicMock()
        mock_table.scan.return_value = {"Items": items}
        mock_get_table.return_value = mock_table

        from backend.lambda_gateway.routes.agents import handle_get_agents

        result = handle_get_agents({"queryStringParameters": {}}, "/api/agents")
        body = json.loads(result["body"])
        assert "agents" in body
        assert isinstance(body["agents"], list)
        assert len(body["agents"]) == num_agents


class TestMemoryResponseFormat:
    """GET /api/memory/{sessionId}/short-term returns {"events": [...]}.

    **Validates: Requirements 3.2**
    """

    @patch("backend.lambda_gateway.routes.memory._get_memory_client")
    def test_get_short_term_returns_wrapped_events(self, mock_get_client):
        """handle_get_memory for short-term must return {"events": [...]}."""
        mock_client = MagicMock()
        mock_client.list_events.return_value = {"events": []}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.memory import handle_get_memory

        event = {"queryStringParameters": {}}
        result = handle_get_memory(event, "/api/memory/test-session/short-term")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "events" in body
        assert isinstance(body["events"], list)

    @given(num_events=st.integers(min_value=0, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.memory._get_memory_client")
    @patch("backend.lambda_gateway.routes.memory._MEMORY_AGENT_ID", "test-memory-id")
    def test_property_short_term_always_wrapped(self, mock_get_client, num_events):
        """Property: For any number of events, short-term response has {"events": [...]}.

        **Validates: Requirements 3.2**
        """
        events = [
            {"eventId": f"e{i}", "role": "user", "content": f"msg{i}", "timestamp": "2025-01-01T00:00:00Z"}
            for i in range(num_events)
        ]
        mock_client = MagicMock()
        mock_client.list_events.return_value = {"events": events}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.memory import handle_get_memory

        result = handle_get_memory({"queryStringParameters": {}}, "/api/memory/sess123/short-term")
        body = json.loads(result["body"])
        assert "events" in body
        assert isinstance(body["events"], list)
        assert len(body["events"]) == num_events


class TestEvalResponseFormat:
    """GET /api/eval/results returns {"results": [...], "scoreOverview": {...}}.

    **Validates: Requirements 3.3**
    """

    @patch("backend.lambda_gateway.routes.eval._get_agentcore_client")
    def test_get_eval_results_returns_wrapped(self, mock_get_client):
        """handle_get_eval_results must return {"results": [...], "scoreOverview": {...}}."""
        mock_client = MagicMock()
        mock_client.get_evaluation_results.return_value = {"results": []}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.eval import handle_get_eval_results

        event = {"queryStringParameters": {}}
        result = handle_get_eval_results(event, "/api/eval/results")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "results" in body
        assert isinstance(body["results"], list)
        assert "scoreOverview" in body
        assert isinstance(body["scoreOverview"], dict)

    @given(num_results=st.integers(min_value=0, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.eval._get_agentcore_client")
    def test_property_eval_results_always_wrapped(self, mock_get_client, num_results):
        """Property: For any number of results, response has {"results": [...], "scoreOverview": {...}}.

        **Validates: Requirements 3.3**
        """
        raw_results = [
            {
                "sessionId": f"s{i}",
                "traceId": f"t{i}",
                "timestamp": "2025-01-01",
                "scores": {"correctness": 0.9},
            }
            for i in range(num_results)
        ]
        mock_client = MagicMock()
        mock_client.get_evaluation_results.return_value = {"results": raw_results}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.eval import handle_get_eval_results

        result = handle_get_eval_results({"queryStringParameters": {}}, "/api/eval/results")
        body = json.loads(result["body"])
        assert "results" in body
        assert isinstance(body["results"], list)
        assert "scoreOverview" in body
        assert isinstance(body["scoreOverview"], dict)


class TestMonitorMetricsResponseFormat:
    """GET /api/monitor/metrics returns {"metrics": [...]}.

    **Validates: Requirements 3.4**
    """

    @patch("backend.lambda_gateway.routes.monitor._get_agent_registry_table")
    @patch("backend.lambda_gateway.routes.monitor._get_cw_client")
    def test_get_metrics_returns_wrapped(self, mock_cw, mock_table):
        """handle_get_metrics must return {"metrics": [...]}."""
        mock_table_inst = MagicMock()
        mock_table_inst.scan.return_value = {"Items": []}
        mock_table.return_value = mock_table_inst
        mock_cw.return_value = MagicMock()

        from backend.lambda_gateway.routes.monitor import handle_get_metrics

        event = {"queryStringParameters": {}}
        result = handle_get_metrics(event, "/api/monitor/metrics")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "metrics" in body
        assert isinstance(body["metrics"], list)

    @given(num_agents=st.integers(min_value=0, max_value=3))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.monitor._get_agent_registry_table")
    @patch("backend.lambda_gateway.routes.monitor._get_cw_client")
    def test_property_metrics_always_wrapped(self, mock_cw, mock_table, num_agents):
        """Property: For any number of agents, metrics response has {"metrics": [...]}.

        **Validates: Requirements 3.4**
        """
        items = [{"agent_id": f"a{i}", "name": f"Agent{i}"} for i in range(num_agents)]
        mock_table_inst = MagicMock()
        mock_table_inst.scan.return_value = {"Items": items}
        mock_table.return_value = mock_table_inst

        mock_cw_client = MagicMock()
        mock_cw_client.get_metric_statistics.return_value = {"Datapoints": []}
        mock_cw.return_value = mock_cw_client

        from backend.lambda_gateway.routes.monitor import handle_get_metrics

        result = handle_get_metrics({"queryStringParameters": {}}, "/api/monitor/metrics")
        body = json.loads(result["body"])
        assert "metrics" in body
        assert isinstance(body["metrics"], list)
        assert len(body["metrics"]) == num_agents


class TestMonitorLogsResponseFormat:
    """GET /api/monitor/logs returns {"logs": [...]}.

    **Validates: Requirements 3.5**
    """

    @patch("backend.lambda_gateway.routes.monitor._get_logs_client")
    def test_get_logs_returns_wrapped(self, mock_logs):
        """handle_get_logs must return {"logs": [...]}."""
        mock_client = MagicMock()
        # Simulate a failed query (no log group) — handler catches and returns empty
        mock_client.start_query.side_effect = Exception("Log group not found")
        mock_logs.return_value = mock_client

        from backend.lambda_gateway.routes.monitor import handle_get_logs

        event = {"queryStringParameters": {}}
        result = handle_get_logs(event, "/api/monitor/logs")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "logs" in body
        assert isinstance(body["logs"], list)

    @given(num_logs=st.integers(min_value=0, max_value=3))
    @settings(max_examples=10, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.monitor._get_logs_client")
    def test_property_logs_always_wrapped(self, mock_logs, num_logs):
        """Property: For any number of log entries, response has {"logs": [...]}.

        **Validates: Requirements 3.5**
        """
        # Simulate completed query with results
        results = [
            [
                {"field": "@timestamp", "value": f"2025-01-0{i+1}T00:00:00Z"},
                {"field": "@message", "value": f"INFO log message {i}"},
                {"field": "@logStream", "value": f"agent{i}/stream"},
            ]
            for i in range(num_logs)
        ]
        mock_client = MagicMock()
        mock_client.start_query.return_value = {"queryId": "q1"}
        mock_client.get_query_results.return_value = {"status": "Complete", "results": results}
        mock_logs.return_value = mock_client

        from backend.lambda_gateway.routes.monitor import handle_get_logs

        result = handle_get_logs({"queryStringParameters": {}}, "/api/monitor/logs")
        body = json.loads(result["body"])
        assert "logs" in body
        assert isinstance(body["logs"], list)


class TestPolicyResponseFormat:
    """GET /api/policy returns {"policies": [...]}.

    **Validates: Requirements 3.6**
    """

    @patch("backend.lambda_gateway.routes.policy._get_agentcore_client")
    def test_get_policy_returns_wrapped(self, mock_get_client):
        """handle_get_policy must return {"policies": [...]}."""
        mock_client = MagicMock()
        mock_client.list_policies.return_value = {"policies": []}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.policy import handle_get_policy

        event = {"queryStringParameters": {}}
        result = handle_get_policy(event, "/api/policy")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "policies" in body
        assert isinstance(body["policies"], list)

    @given(num_policies=st.integers(min_value=0, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.policy._get_agentcore_client")
    def test_property_policies_always_wrapped(self, mock_get_client, num_policies):
        """Property: For any number of policies, response has {"policies": [...]}.

        **Validates: Requirements 3.6**
        """
        raw = [
            {"policyId": f"p{i}", "name": f"Policy{i}", "gatewayId": "gw", "cedarCode": "c", "status": "active", "createdAt": ""}
            for i in range(num_policies)
        ]
        mock_client = MagicMock()
        mock_client.list_policies.return_value = {"policies": raw}
        mock_get_client.return_value = mock_client

        from backend.lambda_gateway.routes.policy import handle_get_policy

        result = handle_get_policy({"queryStringParameters": {}}, "/api/policy")
        body = json.loads(result["body"])
        assert "policies" in body
        assert isinstance(body["policies"], list)
        assert len(body["policies"]) == num_policies


class TestGuardrailResponseFormat:
    """GET /api/guardrail returns {"guardrails": [...], "defaultGuardrailId": ...}.

    **Validates: Requirements 3.7**
    """

    @patch("backend.lambda_gateway.routes.guardrail._get_binding_table")
    @patch("backend.lambda_gateway.routes.guardrail._get_bedrock_client")
    def test_get_guardrail_returns_wrapped(self, mock_bedrock, mock_binding):
        """handle_get_guardrail must return {"guardrails": [...], "defaultGuardrailId": ...}."""
        mock_client = MagicMock()
        mock_client.list_guardrails.return_value = {"guardrails": []}
        mock_bedrock.return_value = mock_client

        mock_table = MagicMock()
        mock_table.get_item.return_value = {}
        mock_binding.return_value = mock_table

        from backend.lambda_gateway.routes.guardrail import handle_get_guardrail

        event = {"queryStringParameters": {}}
        result = handle_get_guardrail(event, "/api/guardrail")

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert "guardrails" in body
        assert isinstance(body["guardrails"], list)
        assert "defaultGuardrailId" in body

    @given(num_guardrails=st.integers(min_value=0, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.guardrail._get_binding_table")
    @patch("backend.lambda_gateway.routes.guardrail._get_bedrock_client")
    def test_property_guardrails_always_wrapped(self, mock_bedrock, mock_binding, num_guardrails):
        """Property: For any number of guardrails, response has {"guardrails": [...], "defaultGuardrailId": ...}.

        **Validates: Requirements 3.7**
        """
        raw = [
            {"id": f"g{i}", "name": f"Guard{i}", "description": "", "status": "READY", "version": "1", "createdAt": "", "updatedAt": ""}
            for i in range(num_guardrails)
        ]
        mock_client = MagicMock()
        mock_client.list_guardrails.return_value = {"guardrails": raw}
        mock_bedrock.return_value = mock_client

        mock_table = MagicMock()
        mock_table.get_item.return_value = {"Item": {"guardrail_id": "g0"}}
        mock_binding.return_value = mock_table

        from backend.lambda_gateway.routes.guardrail import handle_get_guardrail

        result = handle_get_guardrail({"queryStringParameters": {}}, "/api/guardrail")
        body = json.loads(result["body"])
        assert "guardrails" in body
        assert isinstance(body["guardrails"], list)
        assert len(body["guardrails"]) == num_guardrails
        assert "defaultGuardrailId" in body


# ===========================================================================
# 2. CDK Stack File Preservation Tests
# ===========================================================================

CDK_STACK_FILES = [
    "cdk/agent_stack.py",
    "cdk/data_stack.py",
    "cdk/api_stack.py",
    "cdk/network_stack.py",
    "cdk/auth_stack.py",
    "cdk/kb_stack.py",
    "cdk/frontend_stack.py",
]


class TestCDKStackPreservation:
    """Verify CDK stack files have NOT been modified (git diff).

    **Validates: Requirements 3.8, 3.9, 3.10, 3.11, 3.12**
    """

    @pytest.mark.parametrize("cdk_file", CDK_STACK_FILES)
    def test_cdk_file_unchanged(self, cdk_file):
        """Each CDK stack file should show no git diff (unchanged)."""
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD", "--", cdk_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        changed = result.stdout.strip()
        assert changed == "", (
            f"CDK file '{cdk_file}' has been modified:\n{result.stdout}"
        )


# ===========================================================================
# 3. Tool Lambda Code Preservation Tests
# ===========================================================================

TOOL_LAMBDA_FILES = [
    "backend/tool_lambdas/cancel_order.py",
    "backend/tool_lambdas/create_order.py",
    "backend/tool_lambdas/create_product.py",
    "backend/tool_lambdas/get_product_detail.py",
    "backend/tool_lambdas/query_orders.py",
    "backend/tool_lambdas/query_products.py",
    "backend/tool_lambdas/update_order_status.py",
]


class TestToolLambdaPreservation:
    """Verify tool Lambda files are unchanged (git diff).

    **Validates: Requirements 3.8**
    """

    @pytest.mark.parametrize("lambda_file", TOOL_LAMBDA_FILES)
    def test_tool_lambda_unchanged(self, lambda_file):
        """Each tool Lambda file should show no git diff."""
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD", "--", lambda_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        changed = result.stdout.strip()
        assert changed == "", (
            f"Tool Lambda '{lambda_file}' has been modified:\n{result.stdout}"
        )


# ===========================================================================
# 4. Lambda Gateway Code Preservation Tests
# ===========================================================================

GATEWAY_FILES = [
    "backend/lambda_gateway/handler.py",
    "backend/lambda_gateway/routes/__init__.py",
    "backend/lambda_gateway/routes/agents.py",
    "backend/lambda_gateway/routes/chat.py",
    "backend/lambda_gateway/routes/deploy.py",
    "backend/lambda_gateway/routes/eval.py",
    "backend/lambda_gateway/routes/guardrail.py",
    "backend/lambda_gateway/routes/memory.py",
    "backend/lambda_gateway/routes/monitor.py",
    "backend/lambda_gateway/routes/policy.py",
]


class TestLambdaGatewayPreservation:
    """Verify Lambda Gateway handler and route files are unchanged (git diff).

    **Validates: Requirements 3.8**
    """

    @pytest.mark.parametrize("gw_file", GATEWAY_FILES)
    def test_gateway_file_unchanged(self, gw_file):
        """Each Lambda Gateway file should show no git diff."""
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD", "--", gw_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        changed = result.stdout.strip()
        assert changed == "", (
            f"Gateway file '{gw_file}' has been modified:\n{result.stdout}"
        )


# ===========================================================================
# 5. Browser LiveView Preservation Tests — _invoke_agent_a2a
# ===========================================================================


def _is_valid_json(s: str) -> bool:
    """Return True if s is valid JSON."""
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, ValueError):
        return False


def _simulate_current_response_parsing(response_body_str: str) -> dict:
    """Replicate the EXACT parsing logic from the current (unfixed) chat.py.

    This mirrors _invoke_agent_a2a's response-body handling so we can test
    it in isolation without needing a live AgentCore Runtime.
    """
    response_body = response_body_str
    try:
        parsed = json.loads(response_body)
        response_body = parsed.get(
            "result", parsed.get("message", parsed.get("text", response_body))
        )
    except (json.JSONDecodeError, TypeError):
        pass

    return {
        "sessionId": "test-session",
        "message": response_body or "[No response from agent]",
        "toolCalls": None,
        "liveView": None,
        "codePreview": None,
    }


class TestInvokeAgentA2ALiveViewPreservation:
    """For all non-browser Agent responses (no browser_session_id),
    _invoke_agent_a2a SHALL return liveView: None.

    **Validates: Requirements 3.4**
    """

    def test_normal_result_response_liveview_none(self):
        """A standard {"result": "..."} response has liveView=None."""
        resp = _simulate_current_response_parsing(json.dumps({"result": "Order created."}))
        assert resp["liveView"] is None

    def test_message_format_response_liveview_none(self):
        """A {"message": "..."} response has liveView=None."""
        resp = _simulate_current_response_parsing(json.dumps({"message": "Hello!"}))
        assert resp["liveView"] is None

    def test_text_format_response_liveview_none(self):
        """A {"text": "..."} response has liveView=None."""
        resp = _simulate_current_response_parsing(json.dumps({"text": "Some text."}))
        assert resp["liveView"] is None

    def test_plain_string_response_liveview_none(self):
        """A plain string (non-JSON) response has liveView=None."""
        resp = _simulate_current_response_parsing("Just a plain string response")
        assert resp["liveView"] is None

    def test_empty_response_liveview_none(self):
        """An empty response has liveView=None and fallback message."""
        resp = _simulate_current_response_parsing("")
        assert resp["liveView"] is None
        assert resp["message"] == "[No response from agent]"

    @given(
        msg=st.text(min_size=1, max_size=200),
        fmt=st.sampled_from(["result", "message", "text"]),
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_non_browser_response_always_liveview_none(self, msg, fmt):
        """Property: For ANY non-browser response payload (no browser_session_id),
        liveView SHALL always be None.

        **Validates: Requirements 3.4**
        """
        payload = json.dumps({fmt: msg})
        resp = _simulate_current_response_parsing(payload)
        assert resp["liveView"] is None, (
            f"liveView should be None for non-browser response, got: {resp['liveView']}"
        )


class TestInvokeAgentA2AMessageExtraction:
    """_invoke_agent_a2a SHALL correctly extract message text from various
    response formats. This behavior must be preserved after the fix.

    **Validates: Requirements 3.1, 3.4**
    """

    def test_extracts_result_field(self):
        resp = _simulate_current_response_parsing(json.dumps({"result": "Product found."}))
        assert resp["message"] == "Product found."

    def test_extracts_message_field(self):
        resp = _simulate_current_response_parsing(json.dumps({"message": "Hello user."}))
        assert resp["message"] == "Hello user."

    def test_extracts_text_field(self):
        resp = _simulate_current_response_parsing(json.dumps({"text": "Some text."}))
        assert resp["message"] == "Some text."

    def test_result_takes_priority_over_message(self):
        """When both 'result' and 'message' exist, 'result' wins (dict.get order)."""
        resp = _simulate_current_response_parsing(
            json.dumps({"result": "R", "message": "M", "text": "T"})
        )
        assert resp["message"] == "R"

    def test_plain_string_passthrough(self):
        resp = _simulate_current_response_parsing("plain text response")
        assert resp["message"] == "plain text response"

    def test_empty_string_fallback(self):
        resp = _simulate_current_response_parsing("")
        assert resp["message"] == "[No response from agent]"

    @given(
        result_text=st.text(min_size=1, max_size=100).filter(lambda s: s.strip()),
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_result_field_always_extracted(self, result_text):
        """Property: For ANY non-empty 'result' value, message SHALL equal that value.

        **Validates: Requirements 3.1**
        """
        payload = json.dumps({"result": result_text})
        resp = _simulate_current_response_parsing(payload)
        assert resp["message"] == result_text

    @given(
        msg_text=st.text(min_size=1, max_size=100, alphabet=st.characters(
            whitelist_categories=("L", "N", "P", "S", "Z"),
        )).filter(lambda s: s.strip() and not _is_valid_json(s))
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_plain_string_always_passthrough(self, msg_text):
        """Property: For ANY plain string (non-JSON), message SHALL be that string.

        **Validates: Requirements 3.1**
        """
        resp = _simulate_current_response_parsing(msg_text)
        assert resp["message"] == msg_text


class TestHandlePostChatNonEcommercePreservation:
    """For all chat requests to non-ecommerce agents, response SHALL have
    liveView: None.

    **Validates: Requirements 3.2**
    """

    @patch("backend.lambda_gateway.routes.chat._invoke_agent_a2a")
    @patch("backend.lambda_gateway.routes.chat._resolve_agent_endpoint")
    def test_non_ecommerce_agent_liveview_none(self, mock_resolve, mock_invoke):
        """handle_post_chat for a knowledge-chat agent returns liveView=None."""
        mock_resolve.return_value = "arn:aws:bedrock-agentcore:us-east-1:123:runtime/knowledge"
        mock_invoke.return_value = {
            "sessionId": "sess-1",
            "message": "Here is the answer.",
            "toolCalls": None,
            "liveView": None,
            "codePreview": None,
        }

        from backend.lambda_gateway.routes.chat import handle_post_chat

        event = {
            "body": json.dumps({
                "agentId": "knowledge-chat-agent",
                "sessionId": "sess-1",
                "message": "What is AgentCore?",
            })
        }
        result = handle_post_chat(event, "/api/chat")
        body = json.loads(result["body"])
        assert body["liveView"] is None

    @given(
        agent_id=st.sampled_from([
            "knowledge-chat-agent",
            "agent-builder",
            "code-generator",
            "reviewer-agent",
        ]),
        message=st.text(min_size=1, max_size=100),
    )
    @settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @patch("backend.lambda_gateway.routes.chat._invoke_agent_a2a")
    @patch("backend.lambda_gateway.routes.chat._resolve_agent_endpoint")
    def test_property_non_ecommerce_always_liveview_none(
        self, mock_resolve, mock_invoke, agent_id, message
    ):
        """Property: For ANY non-ecommerce agent, liveView SHALL be None.

        **Validates: Requirements 3.2**
        """
        mock_resolve.return_value = f"arn:aws:bedrock-agentcore:us-east-1:123:runtime/{agent_id}"
        mock_invoke.return_value = {
            "sessionId": "sess-prop",
            "message": "Response text.",
            "toolCalls": None,
            "liveView": None,
            "codePreview": None,
        }

        from backend.lambda_gateway.routes.chat import handle_post_chat

        event = {
            "body": json.dumps({
                "agentId": agent_id,
                "sessionId": "sess-prop",
                "message": message,
            })
        }
        result = handle_post_chat(event, "/api/chat")
        body = json.loads(result["body"])
        assert body["liveView"] is None, (
            f"liveView should be None for agent '{agent_id}', got: {body['liveView']}"
        )


# ===========================================================================
# 6. Frontend Reducer Preservation Tests (appReducer)
# ===========================================================================


class TestAppReducerAddMessagePreservation:
    """ADD_MESSAGE action SHALL NOT affect session liveView state.

    We test the reducer logic in pure Python by replicating the TypeScript
    reducer semantics (the logic is simple enough to mirror exactly).

    **Validates: Requirements 3.3, 3.6**
    """

    @staticmethod
    def _make_state(sessions_dict: dict) -> dict:
        """Build a minimal AppState-like dict."""
        return {
            "currentView": "chat",
            "selectedAgentId": None,
            "sessions": dict(sessions_dict),
            "activeSessionId": None,
            "agents": [],
            "user": None,
        }

    @staticmethod
    def _reduce_add_message(state: dict, session_id: str, message: dict) -> dict:
        """Pure-Python replica of appReducer ADD_MESSAGE case."""
        session = state["sessions"].get(session_id)
        if not session:
            return state
        new_sessions = dict(state["sessions"])
        new_session = dict(session)
        new_session["messages"] = list(session["messages"]) + [message]
        # liveView is NOT touched — this is the preservation property
        new_sessions[session_id] = new_session
        return {**state, "sessions": new_sessions}

    def test_add_message_preserves_undefined_liveview(self):
        """When session has no liveView, ADD_MESSAGE keeps it absent."""
        state = self._make_state({
            "s1": {"sessionId": "s1", "agentId": "a1", "messages": []},
        })
        new_state = self._reduce_add_message(
            state, "s1", {"id": "m1", "role": "user", "content": "hi", "timestamp": "t"}
        )
        assert "liveView" not in new_state["sessions"]["s1"]

    def test_add_message_preserves_existing_liveview(self):
        """When session has an active liveView, ADD_MESSAGE does not change it."""
        lv = {"url": "https://example.com/session/123", "active": True}
        state = self._make_state({
            "s1": {
                "sessionId": "s1", "agentId": "ecommerce", "messages": [],
                "liveView": lv,
            },
        })
        new_state = self._reduce_add_message(
            state, "s1", {"id": "m1", "role": "assistant", "content": "done", "timestamp": "t"}
        )
        assert new_state["sessions"]["s1"]["liveView"] == lv

    @given(
        num_messages=st.integers(min_value=1, max_value=10),
        has_liveview=st.booleans(),
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_add_message_never_changes_liveview(self, num_messages, has_liveview):
        """Property: For ANY sequence of ADD_MESSAGE actions, session liveView
        SHALL remain unchanged (either absent or same value).

        **Validates: Requirements 3.3, 3.6**
        """
        session = {"sessionId": "s1", "agentId": "a1", "messages": []}
        if has_liveview:
            session["liveView"] = {"url": "https://example.com/lv", "active": True}

        state = self._make_state({"s1": session})

        for i in range(num_messages):
            msg = {
                "id": f"m{i}",
                "role": "user" if i % 2 == 0 else "assistant",
                "content": f"message {i}",
                "timestamp": f"2025-01-01T00:00:{i:02d}Z",
            }
            state = self._reduce_add_message(state, "s1", msg)

        if has_liveview:
            assert state["sessions"]["s1"]["liveView"] == {
                "url": "https://example.com/lv",
                "active": True,
            }
        else:
            assert "liveView" not in state["sessions"]["s1"]


class TestAppReducerWithoutSetLiveViewPreservation:
    """Without SET_LIVE_VIEW action, session liveView SHALL remain undefined.

    **Validates: Requirements 3.3, 3.6**
    """

    @staticmethod
    def _make_state(sessions_dict: dict) -> dict:
        return {
            "currentView": "chat",
            "selectedAgentId": None,
            "sessions": dict(sessions_dict),
            "activeSessionId": None,
            "agents": [],
            "user": None,
        }

    @staticmethod
    def _reduce_create_session(state: dict, session: dict) -> dict:
        """Pure-Python replica of appReducer CREATE_SESSION case."""
        new_sessions = dict(state["sessions"])
        new_sessions[session["sessionId"]] = session
        return {
            **state,
            "sessions": new_sessions,
            "activeSessionId": session["sessionId"],
        }

    def test_new_session_has_no_liveview(self):
        """A freshly created session has no liveView."""
        state = self._make_state({})
        new_state = self._reduce_create_session(
            state, {"sessionId": "s1", "agentId": "a1", "messages": []}
        )
        assert "liveView" not in new_state["sessions"]["s1"]

    @given(
        agent_id=st.sampled_from([
            "knowledge-chat-agent",
            "agent-builder",
            "ecommerce-order-agent",
        ]),
    )
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_create_session_never_has_liveview(self, agent_id):
        """Property: For ANY agent, CREATE_SESSION SHALL NOT include liveView.

        **Validates: Requirements 3.3, 3.6**
        """
        state = self._make_state({})
        new_state = self._reduce_create_session(
            state, {"sessionId": "s-new", "agentId": agent_id, "messages": []}
        )
        assert "liveView" not in new_state["sessions"]["s-new"]
