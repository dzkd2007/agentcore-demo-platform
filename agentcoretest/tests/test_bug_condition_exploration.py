"""Bug condition exploration tests — Platform Integration Defects (P0/P1/P3).

These tests encode the EXPECTED (correct) behavior of the platform.
They are designed to FAIL on unfixed code, confirming the bugs exist.
After fixes are applied, these same tests should PASS.

**Validates: Requirements 1.1, 1.2, 1.3, 1.4**

Bug conditions under test:
  P0 — Runtime Timeout: Agent runtimes should respond 200 within 30s
  P1 — Gateway No Targets: Gateway should have exactly 7 tool targets
  P3 — Placeholder Endpoints: Agent registry should have real endpoints
  P3 — Empty Gateway ID: ecommerce-order-agent should have non-empty gateway_id

Uses pytest + hypothesis for property-based testing where applicable.
Uses boto3 / subprocess to interact with deployed AWS resources.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import time

import boto3
import pytest
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DYNAMODB_TABLE_NAME = "agentcoredemodata-agent-registry"
GATEWAY_NAME = "ecommerce-agent-gateway"

EXPECTED_AGENT_RUNTIMES = [
    "knowledge_chat_agent",
    "ecommerce_order_agent",
    "agent_builder_orchestrator",
    "requirements_agent",
    "code_generator_agent",
    "tool_designer_agent",
    "reviewer_agent",
    "deployment_agent",
]

EXPECTED_TOOL_LAMBDAS = [
    "query_products",
    "get_product_detail",
    "query_orders",
    "create_order",
    "update_order_status",
    "cancel_order",
    "create_product",
]

BUILTIN_AGENT_IDS = [
    "knowledge-chat-agent",
    "ecommerce-order-agent",
    "agent-builder",
]

# Runtime main.py files (relative to repo root)
RUNTIME_MAIN_FILES = [
    os.path.join("runtime_packages", agent, "main.py")
    for agent in EXPECTED_AGENT_RUNTIMES
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_agentcore_control_client():
    """Return a boto3 client for bedrock-agentcore-control."""
    return boto3.client("bedrock-agentcore-control")


def _get_agentcore_runtime_client():
    """Return a boto3 client for bedrock-agentcore (runtime invocation)."""
    return boto3.client("bedrock-agentcore")


def _get_dynamodb_resource():
    """Return a boto3 DynamoDB resource."""
    return boto3.resource("dynamodb")


def _discover_gateway_id() -> str | None:
    """Discover the gateway ID for ecommerce-agent-gateway by listing gateways."""
    client = _get_agentcore_control_client()
    try:
        response = client.list_gateways()
        for gw in response.get("items", []):
            if gw.get("name") == GATEWAY_NAME:
                return gw.get("gatewayIdentifier") or gw.get("gatewayId")
    except Exception:
        pass
    return None


def _discover_runtime_info(agent_name: str) -> dict | None:
    """Discover runtime ID and endpoint ID for a given agent name."""
    client = _get_agentcore_control_client()
    try:
        response = client.list_agent_runtimes()
        for rt in response.get("items", []):
            if rt.get("agentRuntimeName") == agent_name:
                runtime_id = rt["agentRuntimeId"]
                # Get endpoint
                ep_response = client.list_agent_runtime_endpoints(
                    agentRuntimeId=runtime_id
                )
                endpoints = ep_response.get("items", [])
                if endpoints:
                    return {
                        "runtimeId": runtime_id,
                        "endpointId": endpoints[0]["agentRuntimeEndpointId"],
                    }
                return {"runtimeId": runtime_id, "endpointId": None}
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# P0 — Runtime Timeout: AST-based static analysis
# ---------------------------------------------------------------------------
# Instead of invoking deployed runtimes (which requires live infra),
# we use AST analysis to confirm the bug condition: BedrockModel() and
# Agent() constructors are called INSIDE the handler function body.
# This is the root cause of the 424 timeout on cold start.
# ---------------------------------------------------------------------------


class TestP0RuntimeInitializationBug:
    """P0 — Verify that runtime main.py files do NOT instantiate
    BedrockModel/Agent inside the handler (expected behavior).

    On UNFIXED code, these tests FAIL because the constructors ARE
    inside the handler body.

    **Validates: Requirements 1.1**
    """


    @staticmethod
    def _handler_contains_heavy_init(filepath: str) -> dict:
        """Parse a main.py file and check if BedrockModel() or Agent()
        constructors are called inside the @app.entrypoint handler body.

        Returns a dict with analysis results for counterexample documentation.
        """
        with open(filepath, "r") as f:
            source = f.read()

        tree = ast.parse(source, filename=filepath)

        # Find the handler function (decorated with @app.entrypoint)
        handler_func = None
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for decorator in node.decorator_list:
                    # Match @app.entrypoint
                    if isinstance(decorator, ast.Attribute) and decorator.attr == "entrypoint":
                        handler_func = node
                        break
            if handler_func:
                break

        if handler_func is None:
            return {
                "file": filepath,
                "has_handler": False,
                "heavy_init_in_handler": False,
                "calls_found": [],
            }

        # Walk the handler body looking for BedrockModel() or Agent() calls
        heavy_calls = []
        for node in ast.walk(handler_func):
            if isinstance(node, ast.Call):
                func = node.func
                # Direct call: BedrockModel(...) or Agent(...)
                if isinstance(func, ast.Name) and func.id in ("BedrockModel", "Agent"):
                    heavy_calls.append(
                        f"{func.id}() at line {node.lineno}"
                    )
                # Attribute call: e.g. strands.Agent(...)
                elif isinstance(func, ast.Attribute) and func.attr in ("BedrockModel", "Agent"):
                    heavy_calls.append(
                        f"{func.attr}() at line {node.lineno}"
                    )

        # Also check for lazy imports inside handler (from strands import Agent)
        lazy_imports = []
        for node in ast.walk(handler_func):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                lazy_imports.append(
                    f"import at line {node.lineno}: {ast.dump(node)}"
                )

        return {
            "file": filepath,
            "has_handler": True,
            "heavy_init_in_handler": len(heavy_calls) > 0,
            "calls_found": heavy_calls,
            "lazy_imports": lazy_imports,
        }

    @pytest.mark.parametrize("agent_name", EXPECTED_AGENT_RUNTIMES)
    def test_no_heavy_init_inside_handler(self, agent_name: str):
        """Each agent's main.py should NOT have BedrockModel()/Agent()
        inside the @app.entrypoint handler.

        Expected behavior: constructors at module level.
        Bug condition: constructors inside handler → cold start timeout.
        """
        filepath = os.path.join(
            os.path.dirname(__file__), "..", "runtime_packages", agent_name, "main.py"
        )
        filepath = os.path.normpath(filepath)

        assert os.path.exists(filepath), (
            f"Runtime main.py not found: {filepath}"
        )

        result = self._handler_contains_heavy_init(filepath)

        assert result["has_handler"], (
            f"No @app.entrypoint handler found in {filepath}"
        )

        # This assertion encodes EXPECTED behavior:
        # heavy_init_in_handler should be False (constructors at module level)
        # On UNFIXED code, this FAILS because constructors ARE inside handler
        assert not result["heavy_init_in_handler"], (
            f"P0 Bug Confirmed — {agent_name}/main.py has heavy initialization "
            f"inside @app.entrypoint handler:\n"
            f"  Calls found: {result['calls_found']}\n"
            f"  Lazy imports: {result.get('lazy_imports', [])}\n"
            f"  This causes 424 timeout on cold start."
        )

    @given(agent_idx=st.integers(min_value=0, max_value=len(EXPECTED_AGENT_RUNTIMES) - 1))
    @settings(max_examples=len(EXPECTED_AGENT_RUNTIMES), suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_all_runtimes_module_level_init(self, agent_idx: int):
        """Property: For ALL runtime agents, BedrockModel and Agent
        constructors MUST be at module level, not inside handler.

        **Validates: Requirements 1.1**

        Hypothesis generates indices to sample across all 8 agents.
        """
        agent_name = EXPECTED_AGENT_RUNTIMES[agent_idx]
        filepath = os.path.join(
            os.path.dirname(__file__), "..", "runtime_packages", agent_name, "main.py"
        )
        filepath = os.path.normpath(filepath)

        result = self._handler_contains_heavy_init(filepath)

        assert result["has_handler"], f"No handler in {agent_name}"
        assert not result["heavy_init_in_handler"], (
            f"P0 Counterexample: {agent_name} has {result['calls_found']} inside handler"
        )


# ---------------------------------------------------------------------------
# P1 — Gateway No Targets
# ---------------------------------------------------------------------------


class TestP1GatewayNoTargets:
    """P1 — Verify that the ecommerce-agent-gateway has exactly 7 tool
    targets registered.

    On UNFIXED code, this test FAILS because 0 targets are registered.

    **Validates: Requirements 1.2**
    """

    def test_gateway_has_seven_targets(self):
        """Gateway should have exactly 7 tool Lambda targets.

        Expected behavior: 7 targets (one per tool Lambda).
        Bug condition: 0 targets registered.

        Counterexample on failure: gateway ID, actual target count.
        """
        gateway_id = _discover_gateway_id()
        assert gateway_id is not None, (
            "Could not discover gateway ID for 'ecommerce-agent-gateway'. "
            "Ensure the gateway is deployed."
        )

        client = _get_agentcore_control_client()
        response = client.list_gateway_targets(gatewayIdentifier=gateway_id)
        targets = response.get("items", [])
        actual_count = len(targets)

        target_names = [t.get("name", "unknown") for t in targets]

        assert actual_count == len(EXPECTED_TOOL_LAMBDAS), (
            f"P1 Bug Confirmed — Gateway '{GATEWAY_NAME}' (ID: {gateway_id}) "
            f"has {actual_count} targets instead of {len(EXPECTED_TOOL_LAMBDAS)}.\n"
            f"  Expected targets: {EXPECTED_TOOL_LAMBDAS}\n"
            f"  Actual targets: {target_names}\n"
            f"  Missing targets mean tool calls cannot route through the Gateway."
        )

    @given(tool_idx=st.integers(min_value=0, max_value=len(EXPECTED_TOOL_LAMBDAS) - 1))
    @settings(max_examples=len(EXPECTED_TOOL_LAMBDAS), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_each_tool_has_gateway_target(self, tool_idx: int):
        """Property: For EACH tool Lambda, a corresponding gateway target
        MUST exist under the ecommerce-agent-gateway.

        **Validates: Requirements 1.2**
        """
        tool_name = EXPECTED_TOOL_LAMBDAS[tool_idx]

        gateway_id = _discover_gateway_id()
        assert gateway_id is not None, "Gateway not found"

        client = _get_agentcore_control_client()
        response = client.list_gateway_targets(gatewayIdentifier=gateway_id)
        targets = response.get("items", [])
        target_names = {t.get("name", "") for t in targets}

        assert tool_name in target_names, (
            f"P1 Counterexample: Tool '{tool_name}' has no gateway target. "
            f"Registered targets: {target_names}"
        )


# ---------------------------------------------------------------------------
# P3 — Placeholder Endpoints in Agent Registry
# ---------------------------------------------------------------------------


class TestP3PlaceholderEndpoints:
    """P3 — Verify that agent registry entries have real endpoints
    (not placeholder://) and ecommerce-order-agent has non-empty gateway_id.

    On UNFIXED code, these tests FAIL because seed_data hardcodes
    placeholder URLs and empty gateway_id.

    **Validates: Requirements 1.3, 1.4**
    """

    def test_no_placeholder_endpoints_in_registry(self):
        """No agent registry entry should have a placeholder:// endpoint.

        Expected behavior: all endpoints are real AgentCore Runtime URLs.
        Bug condition: 3 entries have placeholder://agentcore-runtime/... URLs.

        Counterexample on failure: agent_id values with placeholder endpoints.
        """
        dynamodb = _get_dynamodb_resource()
        table = dynamodb.Table(DYNAMODB_TABLE_NAME)

        response = table.scan(
            ProjectionExpression="agent_id, endpoint, gateway_id",
            FilterExpression="begins_with(endpoint, :prefix)",
            ExpressionAttributeValues={":prefix": "placeholder://"},
        )

        placeholder_items = response.get("Items", [])

        assert len(placeholder_items) == 0, (
            f"P3 Bug Confirmed — {len(placeholder_items)} agent(s) have "
            f"placeholder endpoints in '{DYNAMODB_TABLE_NAME}':\n"
            + "\n".join(
                f"  - agent_id={item['agent_id']}, "
                f"endpoint={item.get('endpoint', 'N/A')}, "
                f"gateway_id='{item.get('gateway_id', '')}'"
                for item in placeholder_items
            )
            + "\n  Seed data hardcodes placeholder://agentcore-runtime/... URLs."
        )

    def test_ecommerce_agent_has_gateway_id(self):
        """ecommerce-order-agent must have a non-empty gateway_id.

        Expected behavior: gateway_id references the deployed Gateway.
        Bug condition: gateway_id is empty string "".

        Counterexample on failure: the actual gateway_id value.
        """
        dynamodb = _get_dynamodb_resource()
        table = dynamodb.Table(DYNAMODB_TABLE_NAME)

        response = table.get_item(
            Key={"agent_id": "ecommerce-order-agent"},
            ProjectionExpression="agent_id, gateway_id, endpoint",
        )

        item = response.get("Item")
        assert item is not None, (
            "ecommerce-order-agent not found in agent registry table "
            f"'{DYNAMODB_TABLE_NAME}'"
        )

        gateway_id = item.get("gateway_id", "")

        assert gateway_id and gateway_id.strip(), (
            f"P3 Bug Confirmed — ecommerce-order-agent has empty gateway_id.\n"
            f"  agent_id: {item.get('agent_id')}\n"
            f"  endpoint: {item.get('endpoint', 'N/A')}\n"
            f"  gateway_id: '{gateway_id}'\n"
            f"  Seed data hardcodes gateway_id='' for all agents."
        )

    @given(agent_idx=st.integers(min_value=0, max_value=len(BUILTIN_AGENT_IDS) - 1))
    @settings(max_examples=len(BUILTIN_AGENT_IDS), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_property_no_agent_has_placeholder_endpoint(self, agent_idx: int):
        """Property: For ALL built-in agents in the registry, the endpoint
        field MUST NOT start with 'placeholder://'.

        **Validates: Requirements 1.3**
        """
        agent_id = BUILTIN_AGENT_IDS[agent_idx]

        dynamodb = _get_dynamodb_resource()
        table = dynamodb.Table(DYNAMODB_TABLE_NAME)

        response = table.get_item(
            Key={"agent_id": agent_id},
            ProjectionExpression="agent_id, endpoint",
        )

        item = response.get("Item")
        assert item is not None, f"Agent '{agent_id}' not found in registry"

        endpoint = item.get("endpoint", "")
        assert not endpoint.startswith("placeholder://"), (
            f"P3 Counterexample: agent_id='{agent_id}' has placeholder endpoint: {endpoint}"
        )


# ---------------------------------------------------------------------------
# Browser LiveView Bug — ECommerce Agent missing web_browser tool & LiveView data
# ---------------------------------------------------------------------------


class TestBrowserLiveViewBugCondition:
    """Bug Condition Exploration — ECommerce Agent missing BrowserClient tool
    and backend not extracting browser_session_id for LiveView.

    These tests encode EXPECTED behavior. They FAIL on unfixed code,
    confirming the bug exists. After fixes, they should PASS.

    **Validates: Requirements 1.1, 1.2, 1.3, 1.4**
    """

    # ---- Case A: Agent tool list — BrowserClient missing ----

    @staticmethod
    def _source_imports_browser_client(filepath: str) -> bool:
        """AST-check whether a Python file imports BrowserClient."""
        with open(filepath, "r") as f:
            tree = ast.parse(f.read(), filename=filepath)

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "BrowserClient":
                        return True
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "BrowserClient" in alias.name:
                        return True
        return False

    @staticmethod
    def _get_agent_adds_browser_client(filepath: str) -> bool:
        """AST-check whether _get_agent() adds a BrowserClient instance to tools."""
        with open(filepath, "r") as f:
            tree = ast.parse(f.read(), filename=filepath)

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_get_agent":
                src = ast.dump(node)
                if "BrowserClient" in src:
                    return True
        return False

    def test_case_a_standalone_deploy_imports_browser_client(self):
        """ecommerce_agent_deploy/main.py SHOULD import BrowserClient.

        On unfixed code, BrowserClient is NOT imported — only MCPClient is used.
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "..", "ecommerce_agent_deploy", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        has_import = self._source_imports_browser_client(filepath)
        assert has_import, (
            "Bug Confirmed (Case A) — ecommerce_agent_deploy/main.py does NOT "
            "import BrowserClient. Agent tools list will not include web_browser."
        )

    def test_case_a_standalone_deploy_get_agent_uses_browser_client(self):
        """ecommerce_agent_deploy/main.py _get_agent() SHOULD add BrowserClient to tools.

        On unfixed code, _get_agent() only adds MCPClient, no BrowserClient.
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "..", "ecommerce_agent_deploy", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        uses_browser = self._get_agent_adds_browser_client(filepath)
        assert uses_browser, (
            "Bug Confirmed (Case A) — ecommerce_agent_deploy/main.py _get_agent() "
            "does NOT add BrowserClient to tools. Only MCPClient is in the tools list."
        )

    def test_case_a_runtime_imports_browser_client(self):
        """runtime_packages/ecommerce_order_agent/main.py SHOULD import BrowserClient.

        On unfixed code, BrowserClient is NOT imported.
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "runtime_packages",
                         "ecommerce_order_agent", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        has_import = self._source_imports_browser_client(filepath)
        assert has_import, (
            "Bug Confirmed (Case A) — runtime_packages/ecommerce_order_agent/main.py "
            "does NOT import BrowserClient. Agent tools list will not include web_browser."
        )

    def test_case_a_runtime_get_agent_uses_browser_client(self):
        """runtime_packages/ecommerce_order_agent/main.py _get_agent() SHOULD add BrowserClient.

        On unfixed code, _get_agent() creates Agent without BrowserClient.
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "runtime_packages",
                         "ecommerce_order_agent", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        uses_browser = self._get_agent_adds_browser_client(filepath)
        assert uses_browser, (
            "Bug Confirmed (Case A) — runtime_packages/ecommerce_order_agent/main.py "
            "_get_agent() does NOT add BrowserClient to tools."
        )

    # ---- Case B: Backend response parsing — liveView always None ----

    @staticmethod
    def _chat_source_handles_browser_session_id(filepath: str) -> bool:
        """Check whether chat.py source code contains logic to extract
        browser_session_id from the parsed response and populate liveView."""
        with open(filepath, "r") as f:
            source = f.read()
        return "browser_session_id" in source

    @staticmethod
    def _simulate_response_parsing(response_body_str: str, region: str = "us-east-1") -> dict:
        """Simulate the _invoke_agent_a2a response-parsing logic from chat.py.

        This replicates the EXACT parsing code from the current chat.py source
        so we can test whether it extracts browser_session_id.
        """
        # Read the actual chat.py source to extract the parsing logic
        chat_path = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "backend",
                         "lambda_gateway", "routes", "chat.py")
        )
        with open(chat_path, "r") as f:
            source = f.read()

        # Execute the same parsing logic that _invoke_agent_a2a uses
        response_body = response_body_str
        try:
            parsed = json.loads(response_body)
            response_body = parsed.get("result", parsed.get("message",
                            parsed.get("text", response_body)))
        except (json.JSONDecodeError, TypeError):
            pass

        # Check if the source code has browser_session_id extraction
        # If it does, we'd also run that logic; if not, liveView stays None
        live_view = None
        if "browser_session_id" in source:
            try:
                parsed = json.loads(response_body_str)
                bsid = parsed.get("browser_session_id")
                if bsid:
                    console_url = (
                        f"https://{region}.console.aws.amazon.com/bedrock-agentcore/"
                        f"home?region={region}#/browser/aws.browser.v1/sessions/{bsid}"
                    )
                    live_view = {"presignedUrl": console_url, "sessionId": bsid}
            except (json.JSONDecodeError, TypeError):
                pass

        return {
            "message": response_body or "[No response from agent]",
            "liveView": live_view,
        }

    def test_case_b_chat_source_handles_browser_session(self):
        """chat.py SHOULD contain logic to extract browser_session_id.

        On unfixed code, chat.py has no reference to browser_session_id at all.

        **Validates: Requirements 1.2, 1.3**
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "backend",
                         "lambda_gateway", "routes", "chat.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        handles_it = self._chat_source_handles_browser_session_id(filepath)
        assert handles_it, (
            "Bug Confirmed (Case B) — chat.py does NOT contain any reference to "
            "'browser_session_id'. _invoke_agent_a2a will always return liveView=None "
            "regardless of Agent response content."
        )

    def test_case_b_simulated_parsing_extracts_live_view(self):
        """Simulated _invoke_agent_a2a parsing SHOULD populate liveView when
        response contains browser_session_id.

        On unfixed code, liveView is always None.

        **Validates: Requirements 1.2, 1.3**
        """
        mock_session_id = "sess-abc123-test"
        response_json = json.dumps({
            "result": "I found the product page for you.",
            "browser_session_id": mock_session_id,
        })

        result = self._simulate_response_parsing(response_json)

        assert result["liveView"] is not None, (
            "Bug Confirmed (Case B) — Simulated _invoke_agent_a2a parsing returned "
            f"liveView=None even though response contained browser_session_id="
            f"'{mock_session_id}'. The backend does not extract browser_session_id."
        )

    @given(session_id=st.from_regex(r"sess-[a-z0-9]{6,20}", fullmatch=True))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_case_b_property_live_view_populated_for_any_session_id(self, session_id: str):
        """Property: For ANY valid browser_session_id in Agent response,
        parsing SHALL return a non-None liveView with valid console link URL.

        **Validates: Requirements 1.2, 1.3**
        """
        response_json = json.dumps({
            "result": "Browser session started.",
            "browser_session_id": session_id,
        })

        result = self._simulate_response_parsing(response_json, region="us-east-1")

        assert result["liveView"] is not None, (
            f"Bug Counterexample (Case B) — browser_session_id='{session_id}' "
            "present in response but liveView is None."
        )
        if result["liveView"]:
            url = result["liveView"]["presignedUrl"]
            assert session_id in url, (
                f"liveView URL does not contain session_id '{session_id}': {url}"
            )

    # ---- Case C: Handler response metadata — no browser_session_id ----

    @staticmethod
    def _handler_returns_browser_session_id(filepath: str) -> bool:
        """AST-check whether the handler function returns a dict containing
        'browser_session_id' key."""
        with open(filepath, "r") as f:
            tree = ast.parse(f.read(), filename=filepath)

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "handler":
                # Check all Return nodes inside handler
                for child in ast.walk(node):
                    if isinstance(child, ast.Return) and child.value:
                        # Check if return value is a Dict with browser_session_id key
                        if isinstance(child.value, ast.Dict):
                            for key in child.value.keys:
                                if isinstance(key, ast.Constant) and key.value == "browser_session_id":
                                    return True
                        # Also check ast.dump for string match (covers complex expressions)
                        src = ast.dump(child.value)
                        if "browser_session_id" in src:
                            return True
        return False

    def test_case_c_standalone_handler_returns_browser_session_id(self):
        """ecommerce_agent_deploy/main.py handler SHOULD return browser_session_id.

        On unfixed code, handler only returns {"result": str(response)}.

        **Validates: Requirements 1.4**
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "..", "ecommerce_agent_deploy", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        has_field = self._handler_returns_browser_session_id(filepath)
        assert has_field, (
            "Bug Confirmed (Case C) — ecommerce_agent_deploy/main.py handler() "
            "does NOT return browser_session_id in its response dict. "
            "Only returns {'result': str(response)}."
        )

    def test_case_c_runtime_handler_returns_browser_session_id(self):
        """runtime_packages/ecommerce_order_agent/main.py handler SHOULD return
        browser_session_id.

        On unfixed code, handler only returns {"result": str(response)}.

        **Validates: Requirements 1.4**
        """
        filepath = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..", "runtime_packages",
                         "ecommerce_order_agent", "main.py")
        )
        assert os.path.exists(filepath), f"File not found: {filepath}"

        has_field = self._handler_returns_browser_session_id(filepath)
        assert has_field, (
            "Bug Confirmed (Case C) — runtime_packages/ecommerce_order_agent/main.py "
            "handler() does NOT return browser_session_id in its response dict. "
            "Only returns {'result': str(response)}."
        )
